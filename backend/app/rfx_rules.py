import re
from collections import defaultdict
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from typing import Annotated, Iterable, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


_PRIVATE = re.compile(
    r"\b(?:budget|price\s+ceiling|walk[ -]?away|internal[ -]+(?:target(?:[ -]+price)?|notes?|approval|information|use only)|"
    r"(?:internal|private|confidential)[ -]+(?:buyer|sourcing|commercial|procurement|negotiation)\b|"
    r"negotiation[ -]+(?:strategy|notes?|playbook)|buyer[ -]+only|do not (?:share|disclose)|"
    r"historic(?:al)?[ -]+(?:spend|purchase prices?)|reservation[ -]+price)\b",
    re.I,
)
_UNRESOLVED = re.compile(
    r"\b(?:unresolved|to be (?:confirmed|determined|decided)|conflicting|not (?:yet )?(?:decided|confirmed|agreed)|"
    r"has not decided|TBD|TBC)\b", re.I,
)
_RESOLVED_PREFIX = re.compile(r"\b(?:no(?:\s+longer)?|without)\s+$", re.I)
_PERCENTAGE = re.compile(r"(?<![\w.])(?P<value>-?\d+(?:\.\d+)?)\s*%\s+(?:to|for|at)\s+(?=\w)", re.I)
_VOLUME = re.compile(r"\b(?:quote|request(?:ed)?(?:\s+quantity)?|estimated(?:\s+annual)?(?:\s+procurement)?\s+volume)[:\s]+"
                     r"([\d,]+(?:\.\d+)?)\s+([^\s,.;%]+)\s+(annually|per\s+year|per\s+contract|for\s+the\s+full\s+term)\b", re.I)

_UNIT_GROUPS = (
    ("piece", "pieces pcs pc pce ea each unit units nos no number numbers item items"),
    ("finished_carton", "finished_cartons carton cartons ctn ctns"),
    ("box", "boxes bx"), ("pair", "pairs pr"), ("set", "sets"), ("kit", "kits"),
    ("pack", "packs packet packets bundle bundles"), ("roll", "rolls"), ("sheet", "sheets"),
    ("bag", "bags sack sacks"), ("pallet", "pallets"), ("case", "cases"), ("lot", "lots"),
    ("kg", "kgs kilogram kilograms"), ("g", "gram grams"), ("mg", "milligram milligrams"),
    ("tonne", "tonnes t mt metric_tonne metric_tonnes"), ("lb", "lbs pound pounds"),
    ("l", "lt ltr ltrs litre litres liter liters"), ("ml", "millilitre millilitres milliliter milliliters"),
    ("gallon", "gallons gal"), ("m", "metre metres meter meters"), ("cm", "centimetre centimetres"),
    ("mm", "millimetre millimetres"), ("ft", "foot feet"), ("m2", "m² sqm sq_m square_metres square_meters"),
    ("m3", "m³ cbm cubic_metres cubic_meters"), ("hour", "hours hr hrs"), ("day", "days"),
    ("month", "months"), ("year", "years"), ("dozen", "dozens doz"),
)
_UNITS = {alias: name for name, aliases in _UNIT_GROUPS for alias in (name, *aliases.split())}


class DeliveryAllocation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
    percent: Decimal = Field(gt=0, le=100, max_digits=7, decimal_places=4)


class ProcurementBasis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity_period: Literal["annual", "contract", "one_time"]
    contract_months: int | None = Field(default=None, ge=1, le=600)
    broader_annual_quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=4)
    allocations: list[DeliveryAllocation] = Field(default_factory=list, max_length=25)
    quantities_are_estimates: bool = False

    @model_validator(mode="after")
    def validate_quantities_and_allocations(self):
        if self.broader_annual_quantity is not None and self.quantity_period != "annual":
            raise ValueError("Broader annual demand requires an annual RFx quantity basis.")
        if self.allocations:
            names = [row.location.casefold() for row in self.allocations]
            if len(names) != len(set(names)):
                raise ValueError("Each delivery location may have only one allocation.")
            if sum(row.percent for row in self.allocations) != 100:
                raise ValueError("Delivery allocations must add up to 100%.")
        return self


def uom_key(value: str | None) -> str | None:
    return _UNITS.get(re.sub(r"[\s-]+", "_", (value or "").strip().casefold()))


def require_unique_skus(codes: Iterable[str]) -> None:
    seen: set[str] = set()
    for code in codes:
        key = code.strip().casefold()
        if not key:
            raise ValueError("Line item codes cannot be blank.")
        if key in seen:
            raise ValueError(f"Duplicate line item code: {code.strip()}. Keep one row per SKU.")
        seen.add(key)


def protected_fields(fields: Iterable[tuple[str, str]]) -> list[str]:
    return list(dict.fromkeys(field for field, text in fields if _PRIVATE.search(text or "")))


def public_text_blockers(objective: str, terms: str, specifications: Iterable[tuple[str, str]]) -> list[str]:
    findings = []
    for label, value in [("sourcing objective", objective), ("supplier commercial terms", terms), *specifications]:
        if any(not _RESOLVED_PREFIX.search((value or "")[:match.start()]) for match in _UNRESOLVED.finditer(value or "")):
            findings.append(f"Resolve or remove the open requirement in {label} before publishing.")
    volume = defaultdict(set)
    for value, unit, period in _VOLUME.findall(terms or ""):
        period_key = "annual" if period.casefold() in {"annually", "per year"} else "contract"
        volume[(uom_key(unit) or unit.casefold(), period_key)].add(Decimal(value.replace(",", "")))
    if any(len(values) > 1 for values in volume.values()):
        findings.append("Resolve the conflicting quotation quantities for the same unit and period.")
    for clause in re.split(r"[;\n]|(?<=\.)\s+", terms or ""):
        if not re.search(r"\b(?:allocat\w*|deliver\w*|warehouse\w*|locations?|sites?)\b", clause, re.I):
            continue
        shares = [Decimal(match["value"]) for match in _PERCENTAGE.finditer(clause)]
        if len(shares) >= 2 and (sum(shares) != 100 or any(share <= 0 or share > 100 for share in shares)):
            findings.append("Delivery allocations in the commercial terms must add up to 100%. Record the confirmed site shares.")
    return findings


def total_by_unit(quantities: Iterable[tuple[str | None, Decimal | None]]) -> dict[str, Decimal]:
    totals: dict[str, Decimal] = defaultdict(Decimal)
    for unit, quantity in quantities:
        if unit and quantity is not None:
            totals[uom_key(unit) or unit] += quantity
    return dict(totals)


def allocated_quantities(quantity: Decimal, allocations: list[DeliveryAllocation]) -> list[Decimal]:
    if not allocations:
        return []
    shares = [quantity * row.percent / 100 for row in allocations]
    if quantity != quantity.to_integral_value():
        # Decimal context rounding can leave a tiny remainder for repeating
        # percentages. Put the residual on the last stable location so the
        # site quantities always reconcile exactly to the source quantity.
        shares[-1] += quantity - sum(shares, Decimal("0"))
        return shares
    whole = [share.to_integral_value(rounding=ROUND_DOWN) for share in shares]
    order = sorted(range(len(shares)), key=lambda index: shares[index] - whole[index], reverse=True)
    for index in order[:int(quantity - sum(whole))]:
        whole[index] += 1
    return whole


def quantity_schedule(basis: ProcurementBasis, quantities: Iterable[tuple[str | None, Decimal | None]]) -> dict:
    totals = total_by_unit(quantities)
    schedule = []
    for unit, quantity in totals.items():
        factor = Decimal(basis.contract_months) / 12 if basis.quantity_period == "annual" and basis.contract_months else None
        contract = (quantity * factor).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP) if factor is not None else None
        schedule.append({"unit": unit, "quotation_quantity": quantity, "estimated_contract_quantity": contract})
    return {"quantity_period": basis.quantity_period, "contract_months": basis.contract_months,
            "quantities_are_estimates": basis.quantities_are_estimates, "allocations": basis.allocations, "totals": schedule}
