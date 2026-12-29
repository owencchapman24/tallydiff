"""Keep the documented walkthrough and comparison profile usable."""

import json
import re
import subprocess
import sys
from contextlib import closing
from decimal import Decimal
from html import unescape
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook

import tallydiff as td
from scripts.benchmark import comparison_mapping
from scripts.build_case_study import ARCHIVE, example_files
from scripts.synthetic_data import COMPARISON_HEADERS_A, COMPARISON_HEADERS_B

DOCS = Path(__file__).resolve().parents[1] / "docs"


def _example(document: str, heading: str, language: str) -> str:
    section = document.partition(f"\n## {heading}\n")[2].partition("\n## ")[0]
    blocks = re.findall(rf"^```{language}\n(.*?)^```$", section, re.MULTILINE | re.DOTALL)
    assert len(blocks) == 1, f"Expected one {language} example under {heading}"
    return blocks[0]


def test_csv_to_report_walkthrough(tmp_path):
    guide = (DOCS / "python-api.md").read_text(encoding="utf-8")
    walkthrough = _example(guide, "From CSV to a report", "python")
    xlsx = _example(guide, "XLSX reporting", "python")
    # Keep the snapshot in scope, but require each example to produce its own workbook.
    script = f"""
{walkthrough}
from pathlib import Path
Path("report.html").write_bytes(html_bytes)
Path("first.xlsx").write_bytes(workbook_bytes)
del workbook_bytes
{xlsx}
Path("second.xlsx").write_bytes(workbook_bytes)
"""
    subprocess.run(
        [sys.executable, "-I", "-"], input=script.encode(), cwd=tmp_path, check=True, timeout=60
    )
    html = unescape((tmp_path / "report.html").read_text(encoding="utf-8"))
    assert '["V001","001042"]' in html
    assert "Amount mismatch" in html and "+45.00" in html
    for name in ("first.xlsx", "second.xlsx"):
        with closing(load_workbook(tmp_path / name, read_only=True)) as workbook:
            headers, row = workbook["Findings"].values
            finding = dict(zip(headers, row, strict=True))
            assert json.loads(finding["Matching key JSON"]) == ["V001", "001042"]
            assert finding["Delta text"] == "+45.00"


def test_reference_profile_matches_comparison_workload():
    reference = (DOCS / "reference.md").read_text(encoding="utf-8")
    profile = td.load_mapping_profile(_example(reference, "Portable mapping profiles", "json"))
    profile.validate_columns(COMPARISON_HEADERS_A, COMPARISON_HEADERS_B)
    assert profile.mapping == comparison_mapping()


def _workbook_cells(data: bytes) -> dict:
    # XLSX container and core-property timestamps change between exports.
    with closing(load_workbook(BytesIO(data), read_only=True)) as workbook:
        return {
            sheet.title: [
                [(cell.value, cell.data_type, cell.number_format) for cell in row] for row in sheet
            ]
            for sheet in workbook
        }


def test_downloadable_case_study_matches_the_sample_and_current_exports():
    expected = example_files()
    with ZipFile(DOCS / ARCHIVE) as archive:
        assert sorted(archive.namelist()) == sorted(expected)
        for name in ("invoices.csv", "payments.csv"):
            sample = (DOCS.parent / "sample_data" / name).read_bytes()
            assert archive.read(name).splitlines() == sample.splitlines()
        for name, data in expected.items():
            if name == "report.xlsx":
                stored = archive.read(name)
                with ZipFile(BytesIO(stored)) as actual_zip, ZipFile(BytesIO(data)) as fresh_zip:
                    assert sorted(actual_zip.namelist()) == sorted(fresh_zip.namelist())
                actual = _workbook_cells(stored)
                reference = _workbook_cells(data)
                assert list(actual) == list(reference)
                assert actual == reference
            else:
                assert archive.read(name) == data, name


def test_case_study_reopens_with_only_the_downloaded_files():
    with ZipFile(DOCS / ARCHIVE) as archive:
        a = archive.read("invoices.csv")
        b = archive.read("payments.csv")
        profile = td.load_mapping_profile(archive.read("mapping.json"))
        review = archive.read("review.json")

    mapping = profile.mapping
    result = td.reconcile(
        td.ingest_csv(
            a.decode(),
            source=td.Source.A,
            key_columns=mapping.keys_a,
            amount_column=mapping.amount_a,
        ),
        td.ingest_csv(
            b.decode(),
            source=td.Source.B,
            key_columns=mapping.keys_b,
            amount_column=mapping.amount_b,
        ),
        mode=profile.reconciliation_mode,
        amount_tolerance=profile.amount_tolerance,
        key_normalization=profile.key_normalization,
        comparison_fields=mapping.comparison_fields,
    )
    assert result.total_a == result.total_b == Decimal("415.50")
    assert [finding.key for finding in result.exceptions] == [("INV-4101",)]
    binding = td.bind_review_result(
        result, data_a=a, data_b=b, format_a="csv", format_b="csv", mapping=mapping
    )
    session = td.load_review_session(review, binding=binding)
    assert session.reviews == (
        td.FindingReview(
            ("INV-4101",),
            td.ReviewDisposition.NEEDS_FOLLOW_UP,
            "Confirm receipts PM-71 and PM-73 with Treasury.",
        ),
    )
    assert td.export_review_session(session) == review
