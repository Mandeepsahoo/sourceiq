"""Buyer-reviewed award scenarios based on an immutable comparison snapshot."""
import csv
import io
import json
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session, select

from app.award_recommendation import AwardProposal, propose_award
from app.comparison import ComparisonData
from app.comparison_api import _build
from app.models import (Allocation, AllocationSiteQuantity, AuditEvent, AwardScenario,
                        ComparisonSnapshot, RFxVersion, SourcingEvent, utc_now)

router = APIRouter(prefix="/api/distribution/events/{event_id}/versions/{version_id}/comparison/{snapshot_id}/award-scenarios", tags=["award-scenarios"])


def _csv_safe(value):
    if not isinstance(value, str):
        return value
    if value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


class ScenarioCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    strategy: str = Field(pattern="^(single_supplier|lowest_eligible_per_line|lowest_eligible_per_location)$")


class ScenarioApproval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=10, max_length=1000)
    actor: str = Field(default="Category Buyer", min_length=1, max_length=160)


def _scope(session: Session, event_id: UUID, version_id: UUID, snapshot_id: UUID):
    event = session.get(SourcingEvent, event_id)
    version = session.get(RFxVersion, version_id)
    snapshot = session.get(ComparisonSnapshot, snapshot_id)
    if not event or not version or version.event_id != event_id or version.status != "published":
        raise HTTPException(404, "Published RFx version not found for this event.")
    if not snapshot or snapshot.event_id != event_id or snapshot.version_id != version_id:
        raise HTTPException(404, "Comparison snapshot not found for this RFx version.")
    try:
        data = ComparisonData.model_validate_json(snapshot.data_json)
    except Exception as error:
        raise HTTPException(409, "The pinned comparison snapshot is invalid and cannot be used for an award scenario.") from error
    return version, snapshot, data


def _read(session: Session, scenario: AwardScenario):
    allocations = session.exec(select(Allocation).where(Allocation.scenario_id == scenario.id).order_by(Allocation.rfx_line_id)).all()
    allocation_ids = [row.id for row in allocations]
    site_rows = session.exec(select(AllocationSiteQuantity).where(
        AllocationSiteQuantity.allocation_id.in_(allocation_ids)).order_by(
            AllocationSiteQuantity.location)).all() if allocation_ids else []
    sites_by_allocation: dict[UUID, list[AllocationSiteQuantity]] = {}
    for site in site_rows:
        sites_by_allocation.setdefault(site.allocation_id, []).append(site)
    return {"id": scenario.id, "event_id": scenario.event_id, "snapshot_id": json.loads(scenario.constraints_json).get("comparison_snapshot_id"),
        "strategy": scenario.objective, "eligibility_policy": scenario.eligibility_policy,
        "calculation_version": scenario.calculation_version, "completeness": scenario.completeness,
        "total_cost": str(scenario.total_cost) if scenario.total_cost is not None else None,
        "currency": json.loads(scenario.constraints_json).get("currency"), "blockers": json.loads(scenario.constraints_json).get("blockers", []),
        "excluded_terms": json.loads(scenario.constraints_json).get("excluded_terms", []),
        "excluded_offers": json.loads(scenario.constraints_json).get("excluded_offers", []),
        "allocations": [{"rfx_line_id": row.rfx_line_id, "line_code": json.loads(row.evidence_reference_json).get("line_code"),
            "vendor_id": row.vendor_id, "vendor_code": json.loads(row.evidence_reference_json).get("vendor_code"),
            "unit_rate": json.loads(row.evidence_reference_json).get("unit_rate"),
            "delivery_location": json.loads(row.evidence_reference_json).get("delivery_location"),
            "quantity": str(row.quantity) if row.quantity is not None else None,
            "estimated_cost": str(row.calculated_cost) if row.calculated_cost is not None else None,
            "site_quantities": [{"location": site.location, "percentage": str(site.percentage),
                "quantity": str(site.quantity), "supplier_coverage": site.supplier_coverage_status}
                for site in sites_by_allocation.get(row.id, [])],
            "status": row.status} for row in allocations],
        "approval_status": scenario.approval_status, "approved_by": scenario.approved_by,
        "approved_at": scenario.approved_at, "created_at": scenario.created_at}


@router.post("")
def create_scenario(event_id: UUID, version_id: UUID, snapshot_id: UUID, payload: ScenarioCreate, request: Request):
    with Session(request.app.state.engine) as session:
        _, snapshot, data = _scope(session, event_id, version_id, snapshot_id)
        proposal: AwardProposal = propose_award(data, payload.strategy,
            delivery_allocations=data.delivery_allocations)
        constraints = {"comparison_snapshot_id": str(snapshot.id), "snapshot_fingerprint": snapshot.fingerprint,
            "currency": proposal.currency, "blockers": proposal.blockers, "excluded_terms": proposal.excluded_terms,
            "excluded_offers": [row.model_dump(mode="json") for row in proposal.excluded_offers]}
        scenario = AwardScenario(event_id=event_id, objective=proposal.strategy, constraints_json=json.dumps(constraints),
            eligibility_policy="buyer_reviewed_qualification_and_normalization", calculation_version=proposal.calculation_version,
            completeness=proposal.completeness, total_cost=proposal.total_cost, approval_status="proposed")
        session.add(scenario); session.flush()
        for row in proposal.allocations:
            allocation = Allocation(scenario_id=scenario.id, rfx_line_id=row.rfx_line_id, vendor_id=row.vendor_id,
                quantity=row.quantity, calculated_cost=row.estimated_cost, status="proposed",
                evidence_reference_json=json.dumps({"comparison_snapshot_id": str(snapshot.id), "fingerprint": snapshot.fingerprint,
                    "line_code": row.line_code, "vendor_code": row.vendor_code, "unit_rate": str(row.unit_rate),
                    "delivery_location": row.delivery_location}))
            session.add(allocation)
            session.flush()
            for site in row.site_quantities:
                session.add(AllocationSiteQuantity(allocation_id=allocation.id, location=site.location,
                    percentage=site.percentage, quantity=site.quantity,
                    supplier_coverage_status=site.supplier_coverage))
        session.add(AuditEvent(event_id=event_id, entity_type="award_scenario", entity_id=scenario.id,
            action="award_scenario_proposed", actor="system", after_json=json.dumps({"snapshot_id": str(snapshot.id),
                "fingerprint": snapshot.fingerprint, "strategy": proposal.strategy, "completeness": proposal.completeness})))
        session.commit(); session.refresh(scenario)
        return _read(session, scenario)


@router.get("")
def list_scenarios(event_id: UUID, version_id: UUID, snapshot_id: UUID, request: Request):
    with Session(request.app.state.engine) as session:
        _scope(session, event_id, version_id, snapshot_id)
        rows = session.exec(select(AwardScenario).where(AwardScenario.event_id == event_id).order_by(AwardScenario.created_at.desc())).all()
        return [_read(session, row) for row in rows if json.loads(row.constraints_json).get("comparison_snapshot_id") == str(snapshot_id)]


@router.get("/{scenario_id}/export")
def export_scenario(event_id: UUID, version_id: UUID, snapshot_id: UUID, scenario_id: UUID, request: Request):
    """Export the persisted proposal; never recalculate against newer supplier data."""
    with Session(request.app.state.engine) as session:
        _, snapshot, _ = _scope(session, event_id, version_id, snapshot_id)
        scenario = session.get(AwardScenario, scenario_id)
        if (not scenario or scenario.event_id != event_id
                or json.loads(scenario.constraints_json).get("comparison_snapshot_id") != str(snapshot.id)):
            raise HTTPException(404, "Award scenario not found for this comparison snapshot.")
        proposal = _read(session, scenario)
        fingerprint = json.loads(scenario.constraints_json).get("snapshot_fingerprint")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["record_type", "scenario_id", "comparison_snapshot_id", "snapshot_fingerprint",
        "strategy", "calculation_version", "completeness", "approval_status", "currency", "total_cost",
        "rfx_line_id", "sku", "vendor_id", "vendor_code", "delivery_location", "quantity", "allocation_percent",
        "unit_rate", "estimated_cost", "supplier_coverage", "blockers", "excluded_terms", "offer_status", "qualification_status"])
    allocations = proposal["allocations"]
    if not allocations:
        writer.writerow([_csv_safe(value) for value in ["summary", str(scenario_id), str(snapshot_id), fingerprint, proposal["strategy"],
            proposal["calculation_version"], proposal["completeness"], proposal["approval_status"],
            proposal["currency"], proposal["total_cost"] or "", "", "", "", "", "", "", "", "", "", "",
            " | ".join(proposal["blockers"]), " | ".join(proposal["excluded_terms"]), "", ""]])
    for allocation in allocations:
        sites = allocation["site_quantities"] or [None]
        for site in sites:
            writer.writerow([_csv_safe(value) for value in ["allocation", str(scenario_id), str(snapshot_id), fingerprint, proposal["strategy"],
                proposal["calculation_version"], proposal["completeness"], proposal["approval_status"],
                proposal["currency"], proposal["total_cost"] or "", str(allocation["rfx_line_id"]),
                allocation["line_code"], str(allocation["vendor_id"]), allocation["vendor_code"],
                site["location"] if site else allocation["delivery_location"] or "",
                site["quantity"] if site else allocation["quantity"], site["percentage"] if site else "",
                allocation["unit_rate"], allocation["estimated_cost"],
                site["supplier_coverage"] if site else "", " | ".join(proposal["blockers"]),
                " | ".join(proposal["excluded_terms"]), "", ""]])
    for excluded in proposal["excluded_offers"]:
        writer.writerow([_csv_safe(value) for value in ["excluded_offer", str(scenario_id), str(snapshot_id), fingerprint,
            proposal["strategy"], proposal["calculation_version"], proposal["completeness"], proposal["approval_status"],
            proposal["currency"], proposal["total_cost"] or "", "", excluded["line_code"], excluded["vendor_id"],
            excluded["vendor_code"], excluded["delivery_location"] or "", "", "", "", "", "",
            " | ".join(excluded["reasons"]), "", excluded["offer_status"], excluded["qualification_status"]]])
    return Response(content=output.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="award-scenario-{scenario_id}.csv"',
                 "Cache-Control": "private, no-store"})


@router.post("/{scenario_id}/approve")
def approve_scenario(event_id: UUID, version_id: UUID, snapshot_id: UUID, scenario_id: UUID, payload: ScenarioApproval, request: Request):
    with Session(request.app.state.engine) as session:
        _, snapshot, _ = _scope(session, event_id, version_id, snapshot_id)
        scenario = session.get(AwardScenario, scenario_id)
        if not scenario or scenario.event_id != event_id or json.loads(scenario.constraints_json).get("comparison_snapshot_id") != str(snapshot.id):
            raise HTTPException(404, "Award scenario not found for this comparison snapshot.")
        constraints = json.loads(scenario.constraints_json)
        if scenario.approval_status == "approved":
            return _read(session, scenario)
        _, current_fingerprint = _build(session, event_id, version_id)
        if current_fingerprint != snapshot.fingerprint:
            session.add(AuditEvent(event_id=event_id, entity_type="award_scenario", entity_id=scenario.id,
                action="award_scenario_stale_approval_blocked", actor=payload.actor.strip(),
                before_json=json.dumps({"snapshot_fingerprint": snapshot.fingerprint}),
                after_json=json.dumps({"current_fingerprint": current_fingerprint}), reason=payload.reason.strip()))
            session.commit()
            raise HTTPException(409, "This proposal is stale because response or review data changed after its comparison snapshot. Build a current comparison and proposal before approval.")
        if scenario.completeness != "complete" or constraints.get("blockers") or constraints.get("excluded_terms"):
            raise HTTPException(409, "This scenario is incomplete or excludes commercial terms. Resolve blockers and build a comparable scenario before approval.")
        before = {"approval_status": scenario.approval_status}
        scenario.approval_status = "approved"; scenario.approved_by = payload.actor.strip(); scenario.approved_at = utc_now()
        session.add(AuditEvent(event_id=event_id, entity_type="award_scenario", entity_id=scenario.id,
            action="award_scenario_approved", actor=payload.actor.strip(), before_json=json.dumps(before),
            after_json=json.dumps({"approval_status": "approved", "snapshot_id": str(snapshot.id)}), reason=payload.reason.strip()))
        session.commit(); session.refresh(scenario)
        return _read(session, scenario)
