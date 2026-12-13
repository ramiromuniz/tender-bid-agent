"""Pydantic models for the parts of an OCDS release we use.

OCDS (Open Contracting Data Standard) is the JSON format Find a Tender publishes.
A *release* is one notice at one point in time. We model only the fields we need and
ignore the rest: the full raw JSON is stored separately, so nothing is lost.

External data is untrusted and inconsistent (e.g. some lots have a value, some don't),
so almost everything optional is typed ``X | None`` and mypy forces callers to handle it.
"""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class OCDSModel(BaseModel):
    """Base: accept camelCase JSON keys, ignore unknown fields, immutable once parsed."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="ignore",
        frozen=True,
    )


class Classification(OCDSModel):
    scheme: str
    id: str
    description: str | None = None


class Money(OCDSModel):
    # Decimal, never float: money must be exact.
    amount: Decimal
    currency: str


class Period(OCDSModel):
    start_date: datetime | None = None
    end_date: datetime | None = None


class OrganizationReference(OCDSModel):
    id: str | None = None
    name: str


class Item(OCDSModel):
    """A line of what is being bought. Find a Tender puts per-lot CPV codes here."""

    id: str
    related_lot: str | None = None
    classification: Classification | None = None
    additional_classifications: list[Classification] = Field(default_factory=list)

    def cpv_codes(self) -> set[str]:
        classifications = [*self.additional_classifications]
        if self.classification is not None:
            classifications.append(self.classification)
        return {c.id for c in classifications if c.scheme.upper() == "CPV"}


class Lot(OCDSModel):
    """A separately biddable part of a tender, e.g. 'Lot 2: Motor Fleet Insurance'."""

    id: str
    title: str | None = None
    description: str | None = None
    status: str | None = None
    value: Money | None = None
    contract_period: Period | None = None
    has_renewal: bool | None = None


class Tender(OCDSModel):
    id: str
    title: str | None = None
    description: str | None = None
    status: str | None = None
    classification: Classification | None = None
    value: Money | None = None
    tender_period: Period | None = None
    procurement_method_details: str | None = None
    submission_method_details: str | None = None
    lots: list[Lot] = Field(default_factory=list)
    items: list[Item] = Field(default_factory=list)

    def cpv_codes(self) -> set[str]:
        """All CPV codes on the tender: the main classification plus every item's codes."""
        codes: set[str] = set()
        if self.classification is not None and self.classification.scheme.upper() == "CPV":
            codes.add(self.classification.id)
        for item in self.items:
            codes |= item.cpv_codes()
        return codes

    def lot_cpv_codes(self, lot_id: str) -> set[str]:
        """CPV codes for one lot, found via items whose ``relatedLot`` points at it."""
        codes: set[str] = set()
        for item in self.items:
            if item.related_lot == lot_id:
                codes |= item.cpv_codes()
        return codes


class Release(OCDSModel):
    """One notice. ``id`` is the notice id (e.g. 117384-2026); ``ocid`` groups all
    notices about the same procurement (e.g. ocds-h6vhtk-07d00c)."""

    id: str
    ocid: str
    date: datetime
    tag: list[str] = Field(default_factory=list)
    buyer: OrganizationReference | None = None
    tender: Tender | None = None

    def cpv_codes(self) -> set[str]:
        return self.tender.cpv_codes() if self.tender is not None else set()
