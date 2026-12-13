"""Decide whether a notice is an insurance tender, using CPV codes.

CPV (Common Procurement Vocabulary) codes form a tree: the more leading digits two codes
share, the closer they are. 66000000 is "Financial and insurance services" (too broad on
its own: it also covers banking), 66510000 is "Insurance services", and its children
(66514110 motor, 66516000 liability, ...) all start with 6651.

Rule (DECISIONS.md D007): a release is insurance if ANY CPV code on the tender or its
items starts with 6651, or is exactly the generic parent 66000000.
"""

from tender_bid_agent.ingestion.models import Release

INSURANCE_CPV_PREFIX = "6651"
GENERIC_FINANCIAL_AND_INSURANCE_CPV = "66000000"


def is_insurance_cpv(code: str) -> bool:
    # CPV codes are sometimes published with a check digit suffix ("66510000-8").
    base = code.split("-", 1)[0].strip()
    return base.startswith(INSURANCE_CPV_PREFIX) or base == GENERIC_FINANCIAL_AND_INSURANCE_CPV


def is_insurance_release(release: Release) -> bool:
    return any(is_insurance_cpv(code) for code in release.cpv_codes())
