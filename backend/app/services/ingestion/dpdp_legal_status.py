from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import LegalStatus, Section

DPDP_COMMENCEMENT_SOURCE_ID = "DPDP_COMMENCEMENT_2025"
DPDP_COMMENCEMENT_VERIFIED_AT = datetime(2026, 12, 24, tzinfo=timezone.utc)

# Aggregate section-level phased commencement schedule transcribed verbatim from
# Gazette of India G.S.R. 843(E), No. 757, dated 13 November 2025
# (CG-DL-E-14112025-267647, digitally signed 2025-11-14;
# SHA-256 6df25cd8c76ac8eb18cae81835d51d51128ffbf2ed13262843395efddf0998e5).
#
# Note: The LegalStatus table stores one aggregate row per Section, not per
# subsection. Each section is evaluated chronologically against all phases
# that apply to it:
#   - Phase 1 (2025-11-13): S.1(2), S.2, S.18-26, S.35, S.38-43, S.44(1), S.44(3)
#   - Phase 2 (2026-11-13): S.6(9), S.27(1)(d)
#   - Phase 3 (2027-05-13): S.3-5, S.6(1)-(8)&(10), S.7-17, S.27 (rest),
#                           S.28-34, S.36-37, S.44(2)
_PHASE_1_DATE = date(2025, 11, 13)  # Clause (a): immediate on publication
_PHASE_2_DATE = date(2026, 11, 13)  # Clause (b): one year from publication
_PHASE_3_DATE = date(2027, 5, 13)   # Clause (c): eighteen months from publication

_PHASE_1_FULL_SECTIONS = (
    {"2"}
    | {str(n) for n in range(18, 27)}
    | {"35", "38", "39", "40", "41", "42", "43"}
)
_PHASE_3_FULL_SECTIONS = (
    {str(n) for n in range(3, 6)}
    | {str(n) for n in range(7, 18)}
    | {str(n) for n in range(28, 35)}
    | {"36", "37"}
)
# Sections whose commencement spans two phases and becomes fully "in_force"
# once the final phase date arrives: section -> (partial_date, full_date).
_MULTI_PHASE_SECTIONS: dict[str, tuple[date, date]] = {
    "6": (_PHASE_2_DATE, _PHASE_3_DATE),   # S.6(9) 13 Nov 2026; rest 13 May 2027
    "27": (_PHASE_2_DATE, _PHASE_3_DATE),  # S.27(1)(d) 13 Nov 2026; rest 13 May 2027
    "44": (_PHASE_1_DATE, _PHASE_3_DATE),  # S.44(1),(3) 13 Nov 2025; S.44(2) 13 May 2027
}


def classify_dpdp_section_status(
    provision_number: str,
    *,
    as_of: date | None = None,
) -> tuple[date, str] | None:
    """Return aggregate (effective_from, status) for a DPDP Act 2023 section under G.S.R. 843(E)."""
    today = as_of or date.today()
    num = provision_number.strip().upper()
    if num == "1":
        # G.S.R. 843(E) explicitly notifies only sub-section 1(2) on 13 Nov 2025;
        # it does not provide a commencement date for the entire Section 1, so
        # aggregate status remains "partially_in_force" (never auto-promoted).
        return _PHASE_1_DATE, ("partially_in_force" if today >= _PHASE_1_DATE else "not_yet_in_force")
    if num in _MULTI_PHASE_SECTIONS:
        partial_date, full_date = _MULTI_PHASE_SECTIONS[num]
        if today >= full_date:
            return full_date, "in_force"
        if today >= partial_date:
            return partial_date, "partially_in_force"
        return partial_date, "not_yet_in_force"
    if num in _PHASE_1_FULL_SECTIONS:
        return _PHASE_1_DATE, ("in_force" if today >= _PHASE_1_DATE else "not_yet_in_force")
    if num in _PHASE_3_FULL_SECTIONS:
        return _PHASE_3_DATE, ("in_force" if today >= _PHASE_3_DATE else "not_yet_in_force")
    return None


def sync_dpdp_legal_status(session: Session, *, as_of: date | None = None) -> int:
    """Idempotently populate LegalStatus rows for indexed DPDP Act 2023 sections from G.S.R. 843(E)."""
    sections = session.scalars(
        select(Section).where(Section.document_id == "DPDP_ACT_2023")
    ).all()
    if not sections:
        return 0

    upserted = 0
    for sec in sections:
        classified = classify_dpdp_section_status(sec.provision_number, as_of=as_of)
        if classified is None:
            continue
        eff_date, status_label = classified
        ls_id = f"LS_{sec.id}_{DPDP_COMMENCEMENT_SOURCE_ID}"
        existing = session.get(LegalStatus, ls_id)
        if existing is None:
            session.add(
                LegalStatus(
                    id=ls_id,
                    provision_id=sec.id,
                    effective_from=eff_date,
                    effective_to=None,
                    status=status_label,
                    notification_source_id=DPDP_COMMENCEMENT_SOURCE_ID,
                    verified_at=DPDP_COMMENCEMENT_VERIFIED_AT,
                )
            )
        else:
            existing.effective_from = eff_date
            existing.status = status_label
            existing.notification_source_id = DPDP_COMMENCEMENT_SOURCE_ID
            existing.verified_at = DPDP_COMMENCEMENT_VERIFIED_AT
        upserted += 1

    if upserted:
        session.commit()
    return upserted
