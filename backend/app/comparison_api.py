"""Version-pinned comparative statement and snapshot-consistent CSV export."""

import csv
import io
import json
from hashlib import sha256
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel
from sqlmodel import Session, select

from app.comparison import ComparisonData, assemble_comparison
from app.models import (AuditEvent, ComparisonSnapshot, ExtractionSourceRun, Invitation, MailboxMessage, QuestionnaireQuestion,
    QuoteFieldCorrection, QuoteLineMapping, QuoteLineMoqApplication, QuoteNormalizationSnapshot, RFxLine, RFxVersion,
    QuoteTermReviewDecision, SupplierDeliveryCoverageDecision,
    Submission, SupplierQualificationSnapshot, Vendor, SourcingEvent)
from app.quote_normalization import NormalizationResult
from app.rfx_versions import procurement_basis


router = APIRouter(prefix="/api/distribution/events/{event_id}/versions/{version_id}/comparison",
                   tags=["comparison"])
CALCULATION_VERSION = "comparison-1.5"


class ComparisonSnapshotRead(BaseModel):
    snapshot_id: UUID
    fingerprint: str
    calculation_version: str
    data: ComparisonData


def _build(session: Session, event_id: UUID, version_id: UUID):
    event = session.get(SourcingEvent, event_id)
    version = session.get(RFxVersion, version_id)
    if not event or not version or version.event_id != event_id:
        raise HTTPException(404, "RFx version not found for this event.")
    if version.status != "published" or version.published_at is None:
        raise HTTPException(409, "Comparison requires an immutable published RFx version.")
    lines = list(session.exec(select(RFxLine).where(RFxLine.version_id == version_id).order_by(RFxLine.line_code)))
    try:
        procurement = procurement_basis(version)
    except (ValueError, TypeError) as error:
        raise HTTPException(409, "Published procurement quantity allocations are invalid; comparison cannot be built.") from error
    delivery_allocations = procurement.allocations if procurement else []
    has_mandatory_questions = bool(session.exec(select(QuestionnaireQuestion).where(
        QuestionnaireQuestion.version_id == version_id, QuestionnaireQuestion.mandatory.is_(True))).first())
    invitations = session.exec(select(Invitation, Vendor).join(Vendor, Invitation.vendor_id == Vendor.id)
        .where(Invitation.version_id == version_id).order_by(Vendor.vendor_code)).all()
    submissions = session.exec(select(Submission).where(Submission.version_id == version_id)
        .order_by(Submission.revision_number.desc(), Submission.received_at.desc())).all()
    latest_submission: dict[UUID, Submission] = {}
    for row in submissions:
        latest_submission.setdefault(row.vendor_id, row)
    invitation_by_vendor = {vendor.id: (invitation, vendor) for invitation, vendor in invitations}
    for vendor_id in latest_submission:
        if vendor_id not in invitation_by_vendor:
            vendor = session.get(Vendor, vendor_id)
            if vendor:
                invitation_by_vendor[vendor_id] = (None, vendor)
    latest_sources: dict[UUID, list[ExtractionSourceRun]] = {}
    all_source_ids: list[UUID] = []
    normalized_ids: list[UUID] = []
    qualification_ids: list[UUID] = []
    supplier_rows = []
    offer_inputs = []
    for invitation, vendor in sorted(invitation_by_vendor.values(), key=lambda pair: pair[1].vendor_code):
        submission = latest_submission.get(vendor.id)
        status = "received" if submission else "no_response"
        qualification = "pending"
        supplier_source_runs: list[ExtractionSourceRun] = []
        if submission:
            response_message = session.exec(select(MailboxMessage).where(
                MailboxMessage.submission_id == submission.id, MailboxMessage.direction == "inbound")).first()
            source_rows = list(session.exec(select(ExtractionSourceRun).where(
                ExtractionSourceRun.submission_id == submission.id).order_by(ExtractionSourceRun.queued_at.desc())))
            per_source: dict[UUID, ExtractionSourceRun] = {}
            for source in source_rows:
                per_source.setdefault(source.source_id, source)
            supplier_source_runs = list(per_source.values())
            latest_sources[submission.id] = supplier_source_runs
            all_source_ids.extend(source.run_id for source in supplier_source_runs)
            qual_rows = session.exec(select(SupplierQualificationSnapshot).where(
                SupplierQualificationSnapshot.submission_id == submission.id).order_by(
                    SupplierQualificationSnapshot.created_at.desc(), SupplierQualificationSnapshot.id.desc())).all()
            if qual_rows:
                qualification = qual_rows[0].status
                qualification_ids.append(qual_rows[0].id)
            elif not has_mandatory_questions:
                qualification = "not_required"
            has_quote = False
            unresolved_candidate = False
            coverage_by_location: dict[str, list[SupplierDeliveryCoverageDecision]] = {}
            if supplier_source_runs and delivery_allocations:
                coverage_rows = session.exec(select(SupplierDeliveryCoverageDecision).where(
                    SupplierDeliveryCoverageDecision.submission_id == submission.id,
                    SupplierDeliveryCoverageDecision.source_run_id.in_([source.run_id for source in supplier_source_runs]),
                    SupplierDeliveryCoverageDecision.location.in_([row.location for row in delivery_allocations]),
                ).order_by(SupplierDeliveryCoverageDecision.created_at.desc(),
                           SupplierDeliveryCoverageDecision.id.desc())).all()
                for row in coverage_rows:
                    coverage_by_location.setdefault(row.location.casefold(), []).append(row)
            delivery_coverage = []
            for location in delivery_allocations:
                rows = coverage_by_location.get(location.location.casefold(), [])
                latest_by_source = {}
                for row in rows:
                    latest_by_source.setdefault(row.source_run_id, row)
                effective_rows = list(latest_by_source.values())
                outcomes = {row.outcome for row in effective_rows}
                latest_decision = rows[0] if rows else None
                outcome = (next(iter(outcomes)) if len(outcomes) == 1 else "review_required") if effective_rows else "not_assessed"
                if outcome == "defer":
                    outcome = "review_required"
                delivery_coverage.append({"location": location.location, "outcome": outcome,
                    "decision_id": latest_decision.id if latest_decision else None,
                    "source_run_id": latest_decision.source_run_id if latest_decision else None,
                    "raw_source_value": latest_decision.raw_source_value if latest_decision else None,
                    "reason": latest_decision.reason if latest_decision else None})
            for source in supplier_source_runs:
                if not source.extraction_json:
                    continue
                try:
                    extraction = json.loads(source.extraction_json)
                except (ValueError, TypeError):
                    continue
                purposes = extraction.get("business_purposes", [])
                has_quote = has_quote or any(purpose in {"commercial_quotation", "revised_quotation"} for purpose in purposes)
                mapping_rows = session.exec(select(QuoteLineMapping).where(
                    QuoteLineMapping.source_run_id == source.run_id)).all()
                mapped_indexes = {row.line_index for row in mapping_rows}
                if len(extraction.get("lines", [])) > len(mapped_indexes):
                    unresolved_candidate = True
                corrections = session.exec(select(QuoteFieldCorrection).where(
                    QuoteFieldCorrection.source_run_id == source.run_id).order_by(
                        QuoteFieldCorrection.created_at, QuoteFieldCorrection.id)).all()
                latest_corrections: dict[tuple[int, str], QuoteFieldCorrection] = {}
                for correction in corrections:
                    latest_corrections[(correction.line_index, correction.field_name)] = correction
                snapshots = session.exec(select(QuoteNormalizationSnapshot).where(
                    QuoteNormalizationSnapshot.source_run_id == source.run_id).order_by(
                        QuoteNormalizationSnapshot.created_at.desc(), QuoteNormalizationSnapshot.id.desc())).all()
                latest_norm: dict[int, QuoteNormalizationSnapshot] = {}
                for snapshot in snapshots:
                    latest_norm.setdefault(snapshot.line_index, snapshot)
                for mapping in mapping_rows:
                    target_id = mapping.confirmed_rfx_line_id if mapping.status == "buyer_confirmed" else mapping.suggested_rfx_line_id
                    if target_id is None:
                        unresolved_candidate = True
                        continue
                    if mapping.status != "buyer_confirmed":
                        unresolved_candidate = True
                    moq_fact = (extraction.get("lines", [])[mapping.line_index].get("minimum_order_quantity")
                                if mapping.line_index < len(extraction.get("lines", [])) else None)
                    moq_status = "not_assessed"
                    moq_quantity = None
                    if not isinstance(moq_fact, dict) or moq_fact.get("status") in {"not_stated", "not_applicable"}:
                        moq_status = moq_fact.get("status") if isinstance(moq_fact, dict) else "not_assessed"
                    else:
                        moq_decision = session.exec(select(QuoteTermReviewDecision).where(
                            QuoteTermReviewDecision.source_run_id == source.run_id,
                            QuoteTermReviewDecision.field_path == f"lines.{mapping.line_index}.minimum_order_quantity"
                        ).order_by(QuoteTermReviewDecision.created_at.desc(), QuoteTermReviewDecision.id.desc())).first()
                        moq_app = None
                        if moq_decision and moq_decision.action == "accept":
                            moq_app = session.exec(select(QuoteLineMoqApplication).where(
                                QuoteLineMoqApplication.decision_id == moq_decision.id)).first()
                        if moq_app and mapping.status == "buyer_confirmed":
                            moq_status, moq_quantity = "accepted", moq_app.quantity
                        else:
                            moq_status = "review_required"
                    snap = latest_norm.get(mapping.line_index)
                    if snap is None:
                        offer_inputs.append({"vendor_id": vendor.id, "rfx_line_id": target_id,
                            "status": "needs_review", "raw_amounts": [], "source_run_ids": [source.run_id],
                            "normalization_snapshot_ids": [], "correction_ids": [],
                            "minimum_order_quantity": moq_quantity, "minimum_order_quantity_status": moq_status})
                        continue
                    try:
                        raw = json.loads(snap.source_values_json)
                        result = NormalizationResult.model_validate_json(snap.result_json)
                    except (ValueError, TypeError):
                        continue
                    normalized_ids.append(snap.id)
                    correction_ids = [UUID(value) for value in raw.get("correction_ids", {}).values()]
                    current_ids = [row.id for (line_idx, _), row in latest_corrections.items() if line_idx == mapping.line_index]
                    mapping_current = mapping.status == "buyer_confirmed" and raw.get("buyer_line_id") == str(mapping.confirmed_rfx_line_id)
                    corrections_current = set(correction_ids) == set(current_ids)
                    snapshot_ready = result.state == "ready" and mapping_current and corrections_current
                    if result.state == "ready" and not (mapping_current and corrections_current):
                        state = "needs_review"
                    else:
                        state = "ready" if snapshot_ready else "blocked"
                    offer_inputs.append({"vendor_id": vendor.id, "rfx_line_id": target_id,
                        "status": state, "raw_amounts": [str(result.source_amount)] if result.source_amount is not None else [],
                        "gross_normalized_unit_rate": result.gross_normalized_unit_rate if snapshot_ready else None,
                        "line_discount_percent_applied": result.line_discount_percent_applied if snapshot_ready else None,
                        "line_discount_amount_per_unit": result.line_discount_amount_per_unit if snapshot_ready else None,
                        "normalized_unit_rate": result.normalized_unit_rate if snapshot_ready else None,
                        "freight_normalized_amount_per_unit": result.freight_normalized_amount_per_unit if snapshot_ready else None,
                        "pre_tax_landed_unit_rate": result.pre_tax_landed_unit_rate if snapshot_ready else None,
                        "minimum_order_quantity": moq_quantity,
                        "minimum_order_quantity_status": moq_status,
                        "blockers": result.blockers + ([] if corrections_current and mapping_current else ["The mapping or correction changed after this normalization snapshot; recalculate it."]),
                        "excluded_terms": result.excluded_terms, "source_run_ids": [source.run_id],
                        "normalization_snapshot_ids": [snap.id], "correction_ids": correction_ids})
            supplier_rows.append({"vendor_id": vendor.id, "vendor_name": vendor.display_name,
                "vendor_code": vendor.vendor_code, "response_status": status,
                "submission_id": submission.id, "message_id": response_message.id if response_message else None,
                "revision_number": submission.revision_number, "qualification_status": qualification,
                "has_processed_quote": has_quote, "has_unresolved_candidate": unresolved_candidate,
                "delivery_coverage": delivery_coverage})
        else:
            supplier_rows.append({"vendor_id": vendor.id, "vendor_name": vendor.display_name,
                "vendor_code": vendor.vendor_code, "response_status": status, "revision_number": None,
                "qualification_status": "pending", "has_processed_quote": False, "has_unresolved_candidate": False,
                "delivery_coverage": [{"location": row.location, "outcome": "not_assessed"} for row in delivery_allocations]})
    data = assemble_comparison(event_id=event_id, version_id=version_id, rfx_title=version.snapshot_title or event.title,
        base_currency=version.base_currency, canonical_lines=[{"id": line.id, "line_code": line.line_code,
            "description": line.description, "requested_quantity": line.requested_quantity, "requested_uom": line.requested_uom} for line in lines],
        supplier_rows=supplier_rows, offers=offer_inputs, source_run_ids=sorted(set(all_source_ids), key=str),
        normalization_snapshot_ids=sorted(set(normalized_ids), key=str), qualification_snapshot_ids=sorted(set(qualification_ids), key=str),
        delivery_allocations=delivery_allocations)
    fingerprint = sha256(data.model_dump_json().encode("utf-8")).hexdigest()
    return data, fingerprint


@router.post("", response_model=ComparisonSnapshotRead)
def create_comparison(event_id: UUID, version_id: UUID, request: Request):
    with Session(request.app.state.engine) as session:
        data, fingerprint = _build(session, event_id, version_id)
        existing = session.exec(select(ComparisonSnapshot).where(ComparisonSnapshot.event_id == event_id,
            ComparisonSnapshot.version_id == version_id, ComparisonSnapshot.fingerprint == fingerprint)).first()
        if existing:
            return ComparisonSnapshotRead(snapshot_id=existing.id, fingerprint=existing.fingerprint,
                calculation_version=existing.calculation_version, data=ComparisonData.model_validate_json(existing.data_json))
        row = ComparisonSnapshot(event_id=event_id, version_id=version_id, fingerprint=fingerprint,
            calculation_version=CALCULATION_VERSION, data_json=data.model_dump_json())
        session.add(row)
        session.flush()
        session.add(AuditEvent(event_id=event_id, entity_type="comparison_snapshot", entity_id=row.id,
            action="comparison_snapshot_created", actor="system", after_json=json.dumps({"fingerprint": fingerprint,
                "version_id": str(version_id), "source_run_ids": [str(value) for value in data.source_run_ids]})))
        session.commit()
        return ComparisonSnapshotRead(snapshot_id=row.id, fingerprint=row.fingerprint,
            calculation_version=row.calculation_version, data=data)


@router.get("/{snapshot_id}", response_model=ComparisonData)
def get_comparison(event_id: UUID, version_id: UUID, snapshot_id: UUID, request: Request):
    with Session(request.app.state.engine) as session:
        row = session.get(ComparisonSnapshot, snapshot_id)
        if row is None or row.event_id != event_id or row.version_id != version_id:
            raise HTTPException(404, "Comparison snapshot not found for this RFx version.")
        return ComparisonData.model_validate_json(row.data_json)


@router.get("/{snapshot_id}/export.csv")
def export_comparison(event_id: UUID, version_id: UUID, snapshot_id: UUID, request: Request):
    with Session(request.app.state.engine) as session:
        row = session.get(ComparisonSnapshot, snapshot_id)
        if row is None or row.event_id != event_id or row.version_id != version_id:
            raise HTTPException(404, "Comparison snapshot not found for this RFx version.")
        data = ComparisonData.model_validate_json(row.data_json)
    response_status = {supplier.vendor_id: supplier.response_status for supplier in data.suppliers}
    coverage_by_vendor = {supplier.vendor_id: supplier.delivery_coverage for supplier in data.suppliers}
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["rfx_line_id", "sku", "description", "requested_quantity", "uom", "vendor_code", "vendor_name",
        "response_status", "qualification_status", "offer_status", "raw_amounts", "gross_normalized_unit_rate",
        "line_discount_percent_applied", "line_discount_amount_per_unit", "normalized_unit_rate",
        "freight_normalized_amount_per_unit", "pre_tax_landed_unit_rate", "pre_tax_landed_estimated_line_amount",
        "minimum_order_quantity", "minimum_order_quantity_status", "delivery_coverage", "estimated_line_amount", "currency", "eligible_for_award", "blockers", "excluded_terms", "source_run_ids", "normalization_snapshot_ids"])
    for line in data.lines:
        for offer in line.offers:
            writer.writerow([str(line.rfx_line_id), line.line_code, line.description,
                str(line.requested_quantity) if line.requested_quantity is not None else "", line.requested_uom,
                offer.vendor_code, offer.vendor_name, response_status.get(offer.vendor_id, "not_assessed"), offer.qualification_status, offer.status,
                " | ".join(offer.raw_amounts),
                str(offer.gross_normalized_unit_rate) if offer.gross_normalized_unit_rate is not None else "",
                str(offer.line_discount_percent_applied) if offer.line_discount_percent_applied is not None else "",
                str(offer.line_discount_amount_per_unit) if offer.line_discount_amount_per_unit is not None else "",
                str(offer.normalized_unit_rate) if offer.normalized_unit_rate is not None else "",
                str(offer.freight_normalized_amount_per_unit) if offer.freight_normalized_amount_per_unit is not None else "",
                str(offer.pre_tax_landed_unit_rate) if offer.pre_tax_landed_unit_rate is not None else "",
                str(offer.pre_tax_landed_estimated_line_amount) if offer.pre_tax_landed_estimated_line_amount is not None else "",
                str(offer.minimum_order_quantity) if offer.minimum_order_quantity is not None else "",
                offer.minimum_order_quantity_status,
                " | ".join(f"{row.location}: {row.outcome}" for row in coverage_by_vendor.get(offer.vendor_id, [])),
                str(offer.estimated_line_amount) if offer.estimated_line_amount is not None else "", offer.base_currency,
                str(offer.eligible_for_award), " | ".join(offer.blockers), " | ".join(offer.excluded_terms),
                " | ".join(str(value) for value in offer.source_run_ids),
                " | ".join(str(value) for value in offer.normalization_snapshot_ids)])
    return Response(content=output.getvalue(), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="comparison-{snapshot_id}.csv"',
                 "Cache-Control": "private, no-store"})
