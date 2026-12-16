from __future__ import annotations

from dataclasses import asdict, dataclass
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
    publication_date: str | None = None

    @property
    def file_path(self) -> Path:
        return PROJECT_ROOT / "data" / "raw" / self.expected_filename

    def public_record(self) -> dict[str, object]:
        return asdict(self) | {"file_path": str(self.file_path)}


SOURCES: tuple[SourceSpec, ...] = (
    SourceSpec(
        "IT_ACT_2000", "Information Technology Act, 2000", "IT Act, 2000", "act", "India", 2000,
        "Ministry of Electronics and Information Technology",
        "https://www.indiacode.nic.in/indiacode/handle/123456789/1999?locale=en",
        "https://upload.indiacode.nic.in/showfile?actid=AC_TR_87_1042_00001_00001_1557988247449&filename=it_act_2000_0.pdf&type=actfile",
        "IT_ACT_2000.pdf", "Official source version not independently verified",
    ),
    SourceSpec(
        "DPDP_ACT_2023", "Digital Personal Data Protection Act, 2023", "DPDP Act, 2023", "act", "India", 2023,
        "Ministry of Electronics and Information Technology",
        "https://www.meity.gov.in/static/uploads/2024/02/Digital-Personal-Data-Protection-Act-2023.pdf",
        "https://www.meity.gov.in/static/uploads/2024/02/Digital-Personal-Data-Protection-Act-2023.pdf",
        "DPDP_ACT_2023.pdf", "Official PDF source; consolidated status not independently verified",
    ),
    SourceSpec(
        "SPDI_RULES_2011", "Information Technology (Reasonable Security Practices and Procedures and Sensitive Personal Data or Information) Rules, 2011",
        "IT SPDI Rules, 2011", "rules", "India", 2011, "Ministry of Electronics and Information Technology",
        "https://www.meity.gov.in/content/sensitive-personal-data-or-information-rules-2011",
        "https://meity.gov.in/sites/upload_files/dit/files/GSR313E_10511%281%29.pdf",
        "SPDI_RULES_2011.pdf", "G.S.R. 313(E), dated 11 April 2011",
    ),
    SourceSpec(
        "DPDP_RULES_2025", "Digital Personal Data Protection Rules, 2025", "DPDP Rules, 2025", "rules", "India", 2025,
        "Ministry of Electronics and Information Technology",
        "https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf",
        "https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf",
        "DPDP_RULES_2025.pdf", "G.S.R. 846(E), dated 13 November 2025",
    ),
)

SOURCE_BY_ID = {source.document_id: source for source in SOURCES}
