"""Foundation-level checks that do not depend on uploaded business data."""

from pathlib import Path

from saleq import __version__
from saleq.config import APP_NAME, FOOTER_TEXT, SUPPORTED_UPLOAD_SUFFIXES, TAGLINE


ROOT = Path(__file__).resolve().parents[1]


def test_brand_and_version_are_defined() -> None:
    assert __version__ == "0.1.0"
    assert APP_NAME == "SaleIQ — Sales Analytics"
    assert TAGLINE == "Understand Sales. Drive Growth."
    assert FOOTER_TEXT == "SaleIQ — Sales Analytics"


def test_only_planned_tabular_upload_formats_are_listed() -> None:
    assert SUPPORTED_UPLOAD_SUFFIXES == (".csv", ".xlsx", ".xls")


def test_foundation_has_documented_entry_point_and_roadmap() -> None:
    assert (ROOT / "app.py").is_file()
    assert "Phase 15" in (ROOT / "docs" / "ROADMAP.md").read_text(encoding="utf-8")
    assert "never" in (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")


def test_bundled_sample_has_provenance_and_license_documentation() -> None:
    sample = ROOT / "data" / "sample" / "UCI_Online_Retail.xlsx"
    documentation = (ROOT / "data" / "sample" / "README.md").read_text(encoding="utf-8")
    assert sample.is_file()
    assert "UCI Machine Learning Repository" in documentation
    assert "CC BY 4.0" in documentation
    assert "SHA-256" in documentation
