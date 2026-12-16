from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from app.config import PROJECT_ROOT


@dataclass(frozen=True)
class SourceSpec:
    document_id: str
    title: str
    short_title: str
    document_type: str
    jurisdiction: str
    year: int
    issuing_authority: str
    landing_page_url: str
    direct_file_url: str
    expected_filename: str
    source_version: str
    publication_date: date | None = None

    @property
    def file_path(self) -> Path:
        return PROJECT_ROOT / "data" / "raw" / self.expected_filename

    def public_record(self) -> dict[str, object]:
        data = asdict(self)
        if self.publication_date is not None:
            data["publication_date"] = self.publication_date.isoformat()
        return data | {"file_path": str(self.file_path)}


@dataclass(frozen=True)
class SupportingSourceSpec:
    """Metadata placeholder for future commencement, amendment, and corrigenda tracking."""

    supporting_id: str
    related_document_id: str
    title: str
    category: str
    official_url: str
    verification_status: str
    notes: str


SOURCES: tuple[SourceSpec, ...] = (
    SourceSpec(
        "IT_ACT_2000",
        "Information Technology Act, 2000",
        "IT Act, 2000",
        "act",
        "India",
        2000,
        "Ministry of Electronics and Information Technology / India Code",
        "https://indiacode.gov.in/handle/123456789/496511",
        "https://indiacode.gov.in/server/api/core/bitstreams/770a7d02-48f2-4274-bab9-10d0f48ee264/content",
        "IT_ACT_2000.pdf",
        "India Code official compilation (PDF header states: As on the 27th June, 2025)",
        date(2000, 6, 9),
    ),
    SourceSpec(
        "DPDP_ACT_2023",
        "Digital Personal Data Protection Act, 2023",
        "DPDP Act, 2023",
        "act",
        "India",
        2023,
        "Ministry of Electronics and Information Technology",
        "https://www.meity.gov.in/static/uploads/2024/02/Digital-Personal-Data-Protection-Act-2023.pdf",
        "https://www.meity.gov.in/static/uploads/2024/02/Digital-Personal-Data-Protection-Act-2023.pdf",
        "DPDP_ACT_2023.pdf",
        "Gazette of India Extraordinary, Part II Section 1, No. 25 (11 August 2023); commencement status tracked separately",
        date(2023, 8, 11),
    ),
    SourceSpec(
        "SPDI_RULES_2011",
        "Information Technology (Reasonable Security Practices and Procedures and Sensitive Personal Data or Information) Rules, 2011",
        "IT SPDI Rules, 2011",
        "rules",
        "India",
        2011,
        "Ministry of Electronics and Information Technology / India Code",
        "https://indiacode.gov.in/handle/123456789/510187",
        "https://indiacode.gov.in/server/api/core/bitstreams/e9545daf-b012-49cd-a697-388039b9b7e0/content",
        "SPDI_RULES_2011.pdf",
        "G.S.R. 313(E), dated 11 April 2011 (under Section 43A of the IT Act, 2000)",
        date(2011, 4, 11),
    ),
    SourceSpec(
        "DPDP_RULES_2025",
        "Digital Personal Data Protection Rules, 2025",
        "DPDP Rules, 2025",
        "rules",
        "India",
        2025,
        "Ministry of Electronics and Information Technology",
        "https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf",
        "https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf",
        "DPDP_RULES_2025.pdf",
        "G.S.R. 846(E), dated 13 November 2025",
        date(2025, 11, 13),
    ),
)

SOURCE_BY_ID = {source.document_id: source for source in SOURCES}

SUPPORTING_SOURCES: tuple[SupportingSourceSpec, ...] = (
    SupportingSourceSpec(
        supporting_id="DPDP_COMMENCEMENT_PENDING_VERIFICATION",
        related_document_id="DPDP_ACT_2023",
        title="DPDP Act, 2023 Commencement Notifications",
        category="commencement_notification",
        official_url="https://www.meity.gov.in/",
        verification_status="metadata_only_unverified",
        notes="Placeholder for verified Gazette commencement notifications; effective dates are not claimed until verified.",
    ),
    SupportingSourceSpec(
        supporting_id="IT_ACT_AMENDMENTS_PENDING_VERIFICATION",
        related_document_id="IT_ACT_2000",
        title="IT Act, 2000 Amending Acts and Corrigenda",
        category="amendment",
        official_url="https://indiacode.gov.in/handle/123456789/496511",
        verification_status="metadata_only_unverified",
        notes="Placeholder for tracking amending enactments (e.g., 2008 Amendment) and corrigenda.",
    ),
)
