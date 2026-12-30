"""Smoke the exact installed release wheel, from an isolated environment outside checkout.

Copy this file into a temporary directory, install locked runtime requirements and
the built wheel into a fresh virtual environment, then run its Python with ``-I``.
Use TallyDiff's root public API and installed openpyxl, without checkout imports.
"""

import argparse
import csv
import hashlib
import json
import sys
from decimal import Decimal
from html import escape
from importlib.metadata import distribution
from io import BytesIO, StringIO
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname
from xml.etree import ElementTree
from zipfile import ZipFile

from openpyxl import load_workbook

import tallydiff
from tallydiff import (
    EXACT_UNIQUE_ONE_TO_MANY_POLICY,
    ColumnMapping,
    CorrespondenceStatus,
    FindingCategory,
    FindingReview,
    ReconciliationMode,
    ReportError,
    ReviewDisposition,
    ReviewSession,
    Source,
    WorkbookExportError,
    bind_review_result,
    build_report,
    export_exceptions_csv,
    export_mapping_profile,
    export_report_html,
    export_report_xlsx,
    export_review_session,
    export_reviewed_exceptions_csv,
    ingest_csv,
    load_mapping_profile,
    load_review_session,
    reconcile,
)

BASE_HEADERS = [
    "Category",
    "Matching key",
    "File A amount",
    "File B amount",
    "Delta (A - B)",
    "File A records",
    "File B records",
]
REVIEW_HEADERS = ["Review disposition", "Review note"]
MAPPING = ColumnMapping((("id", "id"),), "amount", "amount")
FOLLOW_UP_KEY = ("=1+2",)
NOTE = '=1+2\n\u78ba\u8a8d caf\u00e9 \U0001f600\r\nFollow-up with "quotes" and a comma, intact.'


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def _provenance(wheel: Path, checkout: Path, expected_version: str) -> dict[str, str | int]:
    wheel = wheel.resolve(strict=True)
    checkout = checkout.resolve(strict=True)
    _check(wheel.suffix == ".whl", "Expected an actual built wheel artifact")
    _check(sys.flags.isolated == 1, "Run the smoke with Python -I")
    _check(sys.prefix != sys.base_prefix, "Run the smoke in a fresh virtual environment")
    package_path = Path(tallydiff.__file__).resolve(strict=True)
    for path in (Path.cwd(), Path(__file__), Path(sys.prefix), package_path):
        _check(not path.resolve().is_relative_to(checkout), f"Path is inside checkout: {path}")
    for entry in sys.path:
        _check(
            not Path(entry).resolve().is_relative_to(checkout),
            f"Import search path is inside checkout: {entry}",
        )
    installed = distribution("tallydiff")
    _check(installed.version == expected_version, "Installed distribution version differs")
    _check(
        package_path == Path(installed.locate_file("tallydiff/__init__.py")).resolve(strict=True),
        "Imported package does not belong to the installed distribution",
    )
    _check(
        package_path.is_relative_to(Path(sys.prefix).resolve()),
        "Imported package is outside the isolated virtual environment",
    )
    direct_url_text = installed.read_text("direct_url.json")
    _check(direct_url_text is not None, "Installed wheel provenance is missing")
    direct_url = json.loads(direct_url_text)
    _check("dir_info" not in direct_url, "Installation came from a directory or editable project")
    url = urlsplit(direct_url["url"])
    _check(url.scheme == "file" and url.netloc in ("", "localhost"), "Expected local wheel URL")
    installed_from = Path(url2pathname(url.path)).resolve(strict=True)
    _check(installed_from == wheel, "Installed distribution came from a different artifact")
    wheel_hash = hashlib.sha256(wheel.read_bytes()).hexdigest()
    recorded_hash = direct_url.get("archive_info", {}).get("hashes", {}).get("sha256")
    if recorded_hash is not None:
        _check(recorded_hash == wheel_hash, "Installed wheel provenance SHA256 differs")
    # uv can leave archive_info empty even after a hash-required wheel install.
    # Prove the installed runtime bytes belong to the exact artifact independently.
    with ZipFile(wheel) as archive:
        package_members = [
            member
            for member in archive.infolist()
            if member.filename.startswith("tallydiff/") and not member.is_dir()
        ]
        names = {member.filename for member in package_members}
        _check(len(names) == len(package_members), "Wheel has duplicate runtime members")
        _check("tallydiff/__init__.py" in names, "Wheel is missing the package entry point")
        installed_modules = {
            str(member)
            for member in installed.files or ()
            if str(member).startswith("tallydiff/") and str(member).endswith(".py")
        }
        _check(
            installed_modules == {name for name in names if name.endswith(".py")},
            "Installed runtime module set differs from the wheel",
        )
        for member in package_members:
            installed_path = Path(installed.locate_file(member.filename)).resolve(strict=True)
            _check(
                installed_path.is_relative_to(Path(sys.prefix).resolve()),
                f"Installed runtime member is outside the virtual environment: {member.filename}",
            )
            _check(
                installed_path.read_bytes() == archive.read(member),
                f"Installed runtime bytes differ from the exact wheel: {member.filename}",
            )
    return {
        "version": installed.version,
        "python": sys.version.split()[0],
        "package_path": str(package_path),
        "wheel": str(wheel),
        "wheel_sha256": wheel_hash,
        "installed_runtime_members_verified": len(package_members),
    }


def _records(data: bytes, source: Source):
    return ingest_csv(
        data.decode("utf-8"), source=source, key_columns=("id",), amount_column="amount"
    )


def _csv_rows(data: bytes) -> list[list[str]]:
    return list(csv.reader(StringIO(data.decode("utf-8"), newline="")))


def _workbook_rows(worksheet):
    headers = tuple(cell.value for cell in worksheet[1])
    _check(len(headers) == len(set(headers)), "Workbook headers are not unique")
    return [dict(zip(headers, row, strict=True)) for row in worksheet.iter_rows(min_row=2)]


def _workbook(snapshot) -> bytes:
    _check(issubclass(WorkbookExportError, ReportError), "Workbook error must extend ReportError")
    binding_before = snapshot.binding
    categories_before = snapshot.categories
    data = export_report_xlsx(snapshot)
    _check(isinstance(data, bytes), "Workbook export must return bytes")
    _check(
        snapshot.binding is binding_before and snapshot.categories is categories_before,
        "Workbook export mutated the reporting snapshot",
    )
    with ZipFile(BytesIO(data)) as archive:
        for name in archive.namelist():
            _check(
                not any(
                    token in name.casefold()
                    for token in ("vbaproject", "externallinks", "connections", "embeddings")
                ),
                f"Workbook contains an executable or external part: {name}",
            )
            if name.endswith((".xml", ".rels")):
                for element in ElementTree.fromstring(archive.read(name)).iter():
                    _check(
                        element.tag.rsplit("}", 1)[-1]
                        not in {"f", "hyperlink", "externalLink", "oleObject", "connection"},
                        f"Workbook contains executable or external XML: {name}",
                    )
                    _check(
                        element.attrib.get("TargetMode") != "External"
                        and "hyperlink" not in element.attrib.get("Type", "").casefold(),
                        f"Workbook contains an external relationship: {name}",
                    )
    workbook = load_workbook(BytesIO(data), data_only=False)
    try:
        expected_sheets = ["Summary", "Configuration", "Findings", "Source evidence"]
        if snapshot.review_session is not None:
            expected_sheets.append("Analyst review")
        _check(workbook.sheetnames == expected_sheets, "Workbook sheet membership/order differs")
        for worksheet in workbook:
            for row in worksheet:
                for cell in row:
                    _check(cell.data_type not in {"f", "e"}, "Workbook cell is a formula/error")
                    _check(cell.hyperlink is None, "Workbook cell has an inferred hyperlink")
                    if isinstance(cell.value, str):
                        _check(cell.data_type == "s", "Workbook text is not a literal string")
        summary = {cells["Measure"].value: cells for cells in _workbook_rows(workbook["Summary"])}
        for name, expected in (
            ("Workbook format version", 1),
            ("Reconciliation mode", snapshot.result.mode.value),
            ("File A control total", format(snapshot.total_a, "f")),
            ("File B control total", format(snapshot.total_b, "f")),
            (
                "Control difference (A - B)",
                format(
                    snapshot.control_difference, "+f" if snapshot.control_difference > 0 else "f"
                ),
            ),
            ("Finding count", snapshot.finding_count),
            ("Review-required finding count", snapshot.review_required_count),
            ("Accepted tolerance variance count", snapshot.accepted_variance_count),
            (
                "Net accepted variance (A - B)",
                format(snapshot.accepted_variance, "+f" if snapshot.accepted_variance > 0 else "f"),
            ),
            ("Secondary mismatch finding count", len(snapshot.result.secondary_mismatch_findings)),
            (
                "Inferred correspondence finding count",
                len(snapshot.result.inferred_correspondence_findings),
            ),
            (
                "Analyst review snapshot",
                "attached" if snapshot.review_session is not None else "not attached",
            ),
        ):
            _check(summary[name]["Value"].value == expected, f"Workbook summary changed {name}")
        _check(
            json.loads(summary["Application version"]["Value"].value)
            == snapshot.application_version,
            "Workbook changed the application version",
        )
        for category in snapshot.categories:
            cells = summary[category.category.value]
            _check(cells["Value"].value == category.count, "Workbook category count differs")
            for name, amount in (
                ("File A total text", category.total_a),
                ("File B total text", category.total_b),
                ("Net delta text", category.net_difference),
            ):
                expected = format(amount, "+f" if name == "Net delta text" and amount > 0 else "f")
                _check(cells[name].value == expected, "Workbook category monetary text differs")
        findings = _workbook_rows(workbook["Findings"])
        _check(len(findings) == snapshot.finding_count, "Workbook omitted complete findings")
        for cells, finding in zip(findings, snapshot.result.findings, strict=True):
            _check(
                json.loads(cells["Matching key JSON"].value) == list(finding.key),
                "Workbook finding lost canonical key components",
            )
            _check(cells["Category"].value == finding.category.value, "Workbook category changed")
            _check(
                cells["Review required"].value is finding.is_exception,
                "Workbook review-required status changed",
            )
            for side, label in (("a", "File A"), ("b", "File B")):
                rows = getattr(finding, "rows_" + side)
                amount = getattr(finding, "amount_" + side)
                _check(
                    cells[label + " amount text"].value == (format(amount, "f") if rows else None),
                    "Workbook changed exact financial text or missing-side distinction",
                )
                _check(
                    cells[label + " row count"].value == len(rows),
                    "Workbook changed original source-row counts",
                )
                _check(
                    json.loads(cells[label + " references JSON"].value)
                    == [[row.source.value, row.source_row] for row in rows],
                    "Workbook source references differ from complete finding evidence",
                )
            _check(
                cells["Delta text"].value
                == format(finding.delta, "+f" if finding.delta > 0 else "f"),
                "Workbook changed exact signed finding delta",
            )
            _check(
                json.loads(cells["Secondary status JSON"].value)
                == [comparison.status.value for comparison in finding.field_comparisons],
                "Workbook changed stored secondary status",
            )
            status = finding.correspondence_status
            _check(
                cells["Correspondence status"].value == (status.value if status else "none"),
                "Workbook changed stored correspondence status",
            )
            evidence = json.loads(cells["Correspondence evidence JSON"].value)
            if finding.correspondence_analysis is None:
                _check(evidence is None, "Workbook invented correspondence evidence")
            else:
                analysis = finding.correspondence_analysis
                _check(evidence["status"] == analysis.status.value, "Correspondence JSON differs")
                for name in (
                    "planned_combinations",
                    "examined_combinations",
                    "reserved_combinations",
                    "search_complete",
                ):
                    _check(
                        evidence[name] == getattr(analysis, name), "Stored search evidence differs"
                    )
        expected_records = {
            (record.source.value, record.source_row): (finding.key, record)
            for finding in snapshot.result.findings
            for record in (*finding.rows_a, *finding.rows_b)
        }
        source_rows = _workbook_rows(workbook["Source evidence"])
        _check(len(source_rows) == len(expected_records), "Workbook omitted source records")
        seen_records = set()
        for cells in source_rows:
            identity = (cells["Source"].value, cells["Source row"].value)
            _check(identity not in seen_records, "Workbook duplicated a source record")
            seen_records.add(identity)
            _check(identity in expected_records, "Workbook invented a source record")
            key, record = expected_records[identity]
            _check(
                json.loads(cells["Matching key JSON"].value) == list(key),
                "Workbook source evidence lost the canonical matching key",
            )
            _check(
                json.loads(cells["Original key JSON"].value) == list(record.key),
                "Workbook source evidence changed the original key",
            )
            _check(
                cells["Original amount text"].value == format(record.amount, "f"),
                "Workbook source evidence changed exact original monetary text",
            )
            _check(
                json.loads(cells["Raw fields JSON"].value)
                == [[name, value] for name, value in record.raw_fields.items()],
                "Workbook source evidence changed ordered original fields",
            )
        if snapshot.review_session is not None:
            review_rows = _workbook_rows(workbook["Analyst review"])
            _check(
                len(review_rows) == snapshot.review_session.total,
                "Workbook omitted review-required annotations",
            )
            for cells, review in zip(review_rows, snapshot.review_session.reviews, strict=True):
                _check(
                    json.loads(cells["Matching key JSON"].value) == list(review.matching_key),
                    "Workbook review key changed",
                )
                _check(
                    json.loads(cells["Note JSON"].value) == review.note,
                    "Workbook changed the exact analyst note",
                )
                _check(
                    cells["Disposition"].value == review.disposition.value,
                    "Workbook changed the saved analyst disposition",
                )
    finally:
        workbook.close()
    return data


def _report_exports(
    result, data_a: bytes, data_b: bytes, *, review_session=None
) -> tuple[bytes, bytes]:
    label_a = 'File A <audit> & "source".csv'
    label_b = "File B café.csv"
    snapshot = build_report(
        result,
        data_a=data_a,
        data_b=data_b,
        mapping=MAPPING,
        label_a=label_a,
        label_b=label_b,
        format_a="csv",
        format_b="csv",
        review_session=review_session,
    )
    _check(snapshot.result is result, "Reporting replaced the completed result")
    _check(snapshot.review_session is review_session, "Reporting changed the review snapshot")
    _check(snapshot.finding_count == len(result.findings), "Reporting omitted findings")
    _check(
        snapshot.review_required_count == len(result.exceptions),
        "Reporting changed review-required membership",
    )
    _check(
        snapshot.accepted_variance == result.tolerated_delta_total,
        "Reporting changed accepted tolerance variance",
    )
    _check(
        tuple(row.category for row in snapshot.categories) == tuple(FindingCategory),
        "Report category totals are not complete and ordered",
    )
    _check(
        sum(row.count for row in snapshot.categories) == len(result.findings),
        "Report category counts do not conserve complete findings",
    )
    for source, label, data, count in (
        (snapshot.source_a, label_a, data_a, sum(len(f.rows_a) for f in result.findings)),
        (snapshot.source_b, label_b, data_b, sum(len(f.rows_b) for f in result.findings)),
    ):
        _check(
            source.label == label and source.input_format == "csv", "Report source labels changed"
        )
        _check(source.worksheet is None, "CSV report source has an invented worksheet")
        _check(source.sha256 == hashlib.sha256(data).hexdigest(), "Report source digest differs")
        _check(source.record_count == count, "Report source record count differs")
    html = export_report_html(snapshot)
    _check(isinstance(html, bytes), "HTML report must return bytes")
    text = html.decode("utf-8")
    _check(html == export_report_html(snapshot), "HTML report is not deterministic")
    _check("TallyDiff" in text and "</html>" in text, "HTML report is incomplete")
    _check(escape("<audit>") in text and label_a not in text, "HTML source label is not escaped")
    _check("<script" not in text.lower(), "HTML report contains executable script markup")
    workbook = _workbook(snapshot)
    _check(export_report_html(snapshot) == html, "Workbook export changed existing HTML bytes")
    return html, workbook


def _clean_and_empty_reports() -> dict[str, int]:
    empty = b"id,amount\n"
    empty_result = reconcile(_records(empty, Source.A), _records(empty, Source.B))
    _check(empty_result.total_a == empty_result.total_b == 0, "Empty controls differ")
    empty_html, empty_xlsx = _report_exports(empty_result, empty, empty)
    clean = b"id,amount\n0000123,123456789012345678901234567890.00100\n"
    clean_result = reconcile(_records(clean, Source.A), _records(clean, Source.B))
    _check(len(clean_result.findings) == 1, "Clean finding was omitted")
    _check(not clean_result.exceptions, "Clean result unexpectedly requires review")
    clean_html, clean_xlsx = _report_exports(clean_result, clean, clean)
    _check(
        b"123456789012345678901234567890.00100" in clean_html,
        "HTML lost exact high-precision monetary text",
    )
    _check(b"0000123" in clean_html, "HTML lost the original leading-zero identifier")
    return {
        "empty_html_bytes": len(empty_html),
        "clean_html_bytes": len(clean_html),
        "empty_xlsx_bytes": len(empty_xlsx),
        "clean_xlsx_bytes": len(clean_xlsx),
    }


def _unique_review() -> dict[str, int]:
    data_a = b"id,amount\n=1+2,12.00\ncomplete,5.00\nclean,2.00\n"
    data_b = b"id,amount\nclean,2.00\ncomplete,4.00\n=1+2,10.00\n"
    result = reconcile(_records(data_a, Source.A), _records(data_b, Source.B))
    _check(result.mode is ReconciliationMode.UNIQUE, "Default reconciliation is not UNIQUE")
    _check(len(result.exceptions) == 2, "Expected exactly two UNIQUE exceptions")
    original = export_exceptions_csv(result)
    original_rows = _csv_rows(original)
    _check(original_rows[0] == BASE_HEADERS, "Original exception evidence headers changed")
    _check(
        original_rows[1:]
        == [
            ["Amount mismatch", "=1+2", "12.00", "10.00", "+2.00", "2", "4"],
            ["Amount mismatch", "complete", "5.00", "4.00", "+1.00", "3", "3"],
        ],
        "Original exception CSV evidence cells differ from the fixture",
    )
    binding = bind_review_result(
        result, data_a=data_a, data_b=data_b, mapping=MAPPING, format_a="csv", format_b="csv"
    )
    _check(binding.result is result, "Binding changed the reconciliation result")
    session = ReviewSession.unreviewed(binding)
    _check(session.total == session.unreviewed_count == 2, "Default annotations are incomplete")
    session = session.with_review(
        FindingReview(FOLLOW_UP_KEY, ReviewDisposition.NEEDS_FOLLOW_UP, NOTE)
    ).with_review(FindingReview(("complete",), ReviewDisposition.REVIEW_COMPLETE))
    _check(
        (session.unreviewed_count, session.needs_follow_up_count, session.complete_count)
        == (0, 1, 1),
        "Replacement annotations or workflow counts differ",
    )
    session_json = export_review_session(session)
    document = json.loads(session_json)
    _check(
        document["format"] == "tallydiff-review-session" and document["version"] == 1,
        "Review-session schema identity changed",
    )
    _check(document["reviews"][0]["note"] == NOTE, "JSON changed the exact analyst note")
    restored = load_review_session(session_json, binding=binding)
    _check(restored.binding is binding and restored == session, "Session restore changed state")
    _check(export_review_session(restored) == session_json, "JSON round-trip is not byte exact")
    reviewed_csv = export_reviewed_exceptions_csv(binding, restored)
    reviewed_rows = _csv_rows(reviewed_csv)
    _check(reviewed_rows[0] == BASE_HEADERS + REVIEW_HEADERS, "Reviewed CSV headers changed")
    _check(
        [row[:-2] for row in reviewed_rows[1:]] == original_rows[1:],
        "Reviewed CSV changed original evidence cells",
    )
    _check(
        [row[-2:] for row in reviewed_rows[1:]]
        == [["Needs follow-up", "Note: " + NOTE], ["Review complete", ""]],
        "Reviewed CSV labels, exact note, or literal Note: prefix differ",
    )
    _check(export_exceptions_csv(result) == original, "Analyst review changed original CSV bytes")
    original_html, original_xlsx = _report_exports(result, data_a, data_b)
    reviewed_html, reviewed_xlsx = _report_exports(result, data_a, data_b, review_session=restored)
    _check(original_html != reviewed_html, "Attached analyst review is absent from the HTML")
    _check(
        export_review_session(restored) == session_json
        and export_reviewed_exceptions_csv(binding, restored) == reviewed_csv
        and export_exceptions_csv(result) == original,
        "Reporting changed existing CSV or review JSON bytes",
    )
    return {
        "unique_exceptions": session.total,
        "review_json_bytes": len(session_json),
        "reviewed_csv_bytes": len(reviewed_csv),
        "exception_html_bytes": len(original_html),
        "reviewed_html_bytes": len(reviewed_html),
        "exception_xlsx_bytes": len(original_xlsx),
        "reviewed_xlsx_bytes": len(reviewed_xlsx),
    }


def _bounded_and_profile() -> dict[str, int]:
    data_a = b"id,amount\ninferred,3\n"
    data_b = b"id,amount\ninferred,1\ninferred,2\n"
    result = reconcile(
        _records(data_a, Source.A),
        _records(data_b, Source.B),
        mode=ReconciliationMode.BOUNDED_ONE_TO_MANY,
    )
    _check(len(result.exceptions) == 1, "Bounded inferred match ceased to be an exception")
    finding = result.exceptions[0]
    _check(finding.category is FindingCategory.EXACT_MATCH, "Expected inferred Exact match")
    _check(finding.is_exception, "Inferred correspondence no longer requires review")
    analysis = finding.correspondence_analysis
    _check(analysis is not None, "Stored bounded correspondence analysis is absent")
    _check(analysis.status is CorrespondenceStatus.UNIQUE_EXACT, "Inference was not unique exact")
    _check(analysis.accepted_solution is not None, "Accepted bounded subset is absent")
    _check(
        analysis.policy is EXACT_UNIQUE_ONE_TO_MANY_POLICY,
        "Bounded inference policy changed",
    )
    original_rows = _csv_rows(export_exceptions_csv(result))
    _check(
        original_rows[0] == BASE_HEADERS + ["Correspondence status", "Correspondence evidence"],
        "Bounded exception evidence columns changed",
    )
    _check(original_rows[1][-2] == "unique_exact", "Bounded CSV lost inferred correspondence")
    binding = bind_review_result(
        result, data_a=data_a, data_b=data_b, mapping=MAPPING, format_a="csv", format_b="csv"
    )
    _check(ReviewSession.unreviewed(binding).total == 1, "Inferred exception is not a review item")
    bounded_html, bounded_xlsx = _report_exports(result, data_a, data_b)
    profile_json = export_mapping_profile(
        MAPPING,
        amount_tolerance=Decimal("0.0100"),
        reconciliation_mode=ReconciliationMode.BOUNDED_ONE_TO_MANY,
    )
    document = json.loads(profile_json)
    _check(
        document["format"] == "tallydiff-mapping-profile" and document["version"] == 5,
        "Mapping profile v5 schema identity changed",
    )
    _check(document["one_to_many_policy"] == "exact_unique_v1", "Profile policy changed")
    profile = load_mapping_profile(profile_json)
    _check(profile.mapping == MAPPING, "Profile changed the directional column mapping")
    _check(
        profile.reconciliation_mode is ReconciliationMode.BOUNDED_ONE_TO_MANY
        and profile.one_to_many_policy is EXACT_UNIQUE_ONE_TO_MANY_POLICY,
        "Profile restore changed bounded mode or policy",
    )
    _check(
        profile.amount_tolerance.as_tuple() == Decimal("0.0100").as_tuple(),
        "Profile restore lost exact tolerance digits",
    )
    _check(
        export_mapping_profile(
            profile.mapping,
            amount_tolerance=profile.amount_tolerance,
            reconciliation_mode=profile.reconciliation_mode,
            key_normalization=profile.key_normalization,
        )
        == profile_json,
        "Mapping profile v5 round-trip is not byte exact",
    )
    return {
        "bounded_inferred_exceptions": 1,
        "bounded_html_bytes": len(bounded_html),
        "bounded_xlsx_bytes": len(bounded_xlsx),
        "mapping_profile_version": 5,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True, help="Exact built wheel installed")
    parser.add_argument(
        "--checkout-root", type=Path, required=True, help="Excluded source checkout"
    )
    parser.add_argument("--expected-version", default="1.0.0")
    args = parser.parse_args()
    report = _provenance(args.wheel, args.checkout_root, args.expected_version)
    report.update(_clean_and_empty_reports())
    report.update(_unique_review())
    report.update(_bounded_and_profile())
    print(json.dumps({"installed_wheel_smoke": "PASS", **report}, indent=2))


if __name__ == "__main__":
    main()
