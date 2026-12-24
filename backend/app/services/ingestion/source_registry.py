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
    SourceSpec(
        "IT_INTERMEDIARY_RULES_2021",
        "Information Technology (Intermediary Guidelines and Digital Media Ethics Code) Rules, 2021",
        "IT Intermediary Rules, 2021",
        "rules",
        "India",
        2021,
        "Ministry of Electronics and Information Technology",
        "https://www.meity.gov.in/documents/gazettes-notifications/information-technology-intermediary-guidelines-and-digital-media-ethics-code-rules-2021-it-rules-2021-IjM5QjMtQWa",
        "https://www.meity.gov.in/static/uploads/2026/03/0b576f2071694b52e4cd6bb1b6dfab1e.pdf",
        "IT_INTERMEDIARY_RULES_2021.pdf",
        "Official MeitY consolidated rules [updated as on 10.02.2026] with corrigenda dated 26.02.2026 (G.S.R. 148(E); SHA-256 verified 2026-12-25)",
        date(2026, 2, 26),
    ),
    SourceSpec(
        "IT_INTERMEDIARY_AMENDMENT_2026",
        "Information Technology (Intermediary Guidelines and Digital Media Ethics Code) Amendment Rules, 2026",
        "IT Rules Amendment, 2026",
        "amendment_rules",
        "India",
        2026,
        "Ministry of Electronics and Information Technology",
        "https://www.meity.gov.in/documents/gazettes-notifications/information-technology-intermediary-guidelines-and-digital-media-ethics-code-rules-2021-it-rules-2021-IjM5QjMtQWa",
        "https://www.meity.gov.in/static/uploads/2026/02/f55fe52418b03f58b0669f6a8bc03b6d.pdf",
        "IT_INTERMEDIARY_AMENDMENT_2026.pdf",
        "G.S.R. 120(E), dated 10 February 2026 (Synthetically Generated Information amendment; SHA-256 verified 2026-12-24)",
        date(2026, 2, 10),
    ),
    SourceSpec(
        "IT_INTERMEDIARY_CORRIGENDUM_2026",
        "Corrigendum to the Information Technology (Intermediary Guidelines and Digital Media Ethics Code) Amendment Rules, 2026",
        "IT Intermediary Corrigendum, 2026",
        "notification",
        "India",
        2026,
        "Ministry of Electronics and Information Technology",
        "https://www.meity.gov.in/documents/gazettes-notifications/information-technology-intermediary-guidelines-and-digital-media-ethics-code-rules-2021-it-rules-2021-IjM5QjMtQWa",
        "https://www.meity.gov.in/static/uploads/2026/03/20c30107195f68865104dd4e16176f4d.pdf",
        "IT_INTERMEDIARY_CORRIGENDUM_2026.pdf",
        "G.S.R. 148(E), Gazette Issue No. 142 dated 26 February 2026 (CG-DL-E-26022026-270525; SHA-256 verified 2026-12-25)",
        date(2026, 2, 26),
    ),
    SourceSpec(
        "DPDP_COMMENCEMENT_2025",
        "Digital Personal Data Protection Act, 2023 Commencement Notification (G.S.R. 843(E))",
        "DPDP Commencement, 2025",
        "notification",
        "India",
        2025,
        "Ministry of Electronics and Information Technology",
        "https://egazette.gov.in/WriteReadData/2025/267647.pdf",
        "https://egazette.gov.in/WriteReadData/2025/267647.pdf",
        "DPDP_COMMENCEMENT_2025.pdf",
        "G.S.R. 843(E), Gazette No. 757 dated 13 Nov 2025 (CG-DL-E-14112025-267647, signed 14 Nov 2025; SHA-256 verified 2026-12-24)",
        date(2025, 11, 13),
    ),
)

SOURCE_BY_ID = {source.document_id: source for source in SOURCES}

SUPPORTING_SOURCES: tuple[SupportingSourceSpec, ...] = (
    SupportingSourceSpec(
        supporting_id="DPDP_RULES_CORRIGENDUM_GSR_892E",
        related_document_id="DPDP_RULES_2025",
        title="Corrigendum to DPDP Rules, 2025 (G.S.R. 892(E), Dec 2025)",
        category="corrigendum",
        official_url="https://www.meity.gov.in/documents/act-and-policies/digital-personal-data-protection-rules-2025-gDOxUjMtQWa",
        verification_status="metadata_only_unverified",
        notes="Official MeitY corrigendum indexed ~16 Dec 2025 (minor typographical corrections). Direct PDF URL not yet extracted from JS-rendered MeitY portal.",
    ),
    SupportingSourceSpec(
        supporting_id="IT_ACT_AMENDMENTS_PENDING_VERIFICATION",
        related_document_id="IT_ACT_2000",
        title="IT Act, 2000 Post-June 2025 Amendments and Corrigenda",
        category="amendment",
        official_url="https://indiacode.gov.in/handle/123456789/496511",
        verification_status="metadata_only_unverified",
        notes="Registered IT Act PDF compilation header states 'As on the 27th June, 2025'; post-June 2025 status unverified.",
    ),
)
