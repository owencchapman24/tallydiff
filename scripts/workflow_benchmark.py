"""Run fixed synthetic file pairs with uv run --locked python -m scripts.workflow_benchmark.

Time one pass from input bytes through report generation. Measure Python allocation
peak with tracemalloc on a second pass. Both exclude fixture creation and export
read-back. This exercises the library with explicit mappings, without Streamlit.
"""

import argparse
import csv
import gc
import json
import platform
import re
import time
import tracemalloc
from contextlib import closing
from dataclasses import dataclass, replace
from io import BytesIO, StringIO
from zipfile import ZipFile

import openpyxl
from openpyxl import Workbook, load_workbook

from tallydiff import (
    ColumnMapping,
    IngestionError,
    Source,
    build_report,
    export_report_html,
    export_report_xlsx,
    ingest_csv,
    ingest_xlsx,
    reconcile,
)
from tallydiff.discovery import discover_csv, discover_xlsx

MAPPING = ColumnMapping((("id", "id"),), "amount", "amount")
SHEET = "Ledger"


@dataclass(frozen=True)
class Case:
    name: str
    rows: int
    columns: int
    formats: tuple[str, str]
    sparse: bool = False
    blank_row: bool = False


CASES = (
    Case("tall_csv", 1_000, 4, ("csv", "csv")),
    Case("tall_xlsx", 1_000, 4, ("xlsx", "xlsx")),
    Case("wide_mixed", 24, 64, ("csv", "xlsx")),
    Case("sparse_xlsx", 60, 128, ("xlsx", "xlsx"), sparse=True),
    Case("interior_blank", 3, 4, ("csv", "xlsx"), blank_row=True),
)


def _fixture(case, source, fmt):
    # Reverse B so a key match and the physical source row are independently testable.
    fields = [f"field{i}" for i in range(case.columns - 3)]
    rows = [["id", "amount", *fields, "marker"]]
    for row in range(1, case.rows + 1):
        index = row if source == Source.A else case.rows + 1 - row
        amount = index + int(source == Source.A and index == 1)
        values = [None if case.sparse else f"{field}-{index}" for field in fields]
        rows.append([f"T{index:05}", amount, *values, f"{source}-{index}"])
    if case.blank_row and source == Source.B:
        rows[2] = [None]
    if fmt == "csv":
        text = StringIO(newline="")
        csv.writer(text).writerows(rows)
        return text.getvalue().encode()
    data = BytesIO()
    with closing(Workbook()) as book:
        book.active.title = SHEET
        for row in rows:
            book.active.append(row)
        book.save(data)
    return data.getvalue()


def _read(case, inputs, *, discovery):
    pair = []
    for source, fmt, data in zip(Source, case.formats, inputs, strict=True):
        options = {}
        if not discovery:
            options = {
                "key_columns": MAPPING.keys_a if source == Source.A else MAPPING.keys_b,
                "amount_column": MAPPING.amount_a if source == Source.A else MAPPING.amount_b,
            }
        try:
            if fmt == "csv":
                read = discover_csv if discovery else ingest_csv
                pair.append(read(data.decode(), source=source, **options))
            else:
                read = discover_xlsx if discovery else ingest_xlsx
                pair.append(read(data, source=source, worksheet=SHEET, **options))
        except IngestionError as exc:
            if not case.blank_row or (exc.source, exc.worksheet, exc.source_row, exc.reason) != (
                Source.B,
                SHEET,
                3,
                "wholly blank interior data row",
            ):
                raise
            return str(exc)
    if case.blank_row:
        raise AssertionError("Expected File B worksheet row 3 to fail")
    return pair


def _run(case, inputs):
    elapsed = {}
    previous = time.perf_counter()

    def mark(phase):
        nonlocal previous
        now = time.perf_counter()
        elapsed[phase] = now - previous
        previous = now

    snapshots = _read(case, inputs, discovery=True)
    mark("discovery")
    records = _read(case, inputs, discovery=False)
    mark("ingestion")
    if case.blank_row:
        return elapsed, {"discovery_error": snapshots, "ingestion_error": records}, None

    result = reconcile(*records)
    mark("reconciliation")
    a, b = case.formats
    report = build_report(
        result,
        data_a=inputs[0],
        data_b=inputs[1],
        mapping=MAPPING,
        label_a=f"A.{a}",
        label_b=f"B.{b}",
        format_a=a,
        format_b=b,
        worksheet_a=SHEET if a == "xlsx" else None,
        worksheet_b=SHEET if b == "xlsx" else None,
    )
    mark("snapshot")
    html = export_report_html(report)
    mark("html")
    xlsx = export_report_xlsx(report)
    mark("xlsx")
    expected_b = case.rows * (case.rows + 1) // 2
    totals = (expected_b + 1, expected_b)
    for snapshot, total in zip(snapshots, totals, strict=True):
        profile = snapshot.profile
        blanks = sum(column.blank_count for column in profile.columns)
        if (
            profile.row_count != case.rows
            or len(profile.columns) != case.columns
            or profile.columns[1].amount_total != total
            or blanks != (case.rows * (case.columns - 3) if case.sparse else 0)
        ):
            raise AssertionError("Wrong discovery dimensions, blanks or amount total")
    if (
        (result.total_a, result.total_b) != totals
        or result.control_difference != 1
        or len(result.findings) != case.rows
        or [f.key for f in result.exceptions] != [("T00001",)]
    ):
        raise AssertionError("Wrong financial controls or exception population")
    return (
        elapsed,
        {
            "totals": [str(result.total_a), str(result.total_b)],
            "exceptions": len(result.exceptions),
            "findings": len(result.findings),
        },
        (html, xlsx),
    )


def _verify_exports(case, facts, html, xlsx):
    keys = re.findall(rb"\[&quot;(T[0-9]+)&quot;\]", html)
    if keys != [f"T{i:05}".encode() for i in range(1, case.rows + 1)]:
        raise AssertionError("Missing HTML finding evidence")
    seen = set()
    with closing(load_workbook(BytesIO(xlsx), read_only=True)) as book:
        summary = {row[0]: row[1] for row in book["Summary"].values}
        if (
            [summary[f"File {side} control total"] for side in Source] != facts["totals"]
            or summary["Finding count"] != facts["findings"]
            or summary["Review-required finding count"] != facts["exceptions"]
        ):
            raise AssertionError("Incorrect XLSX summary")
        for side, row, key, original, amount, raw in book["Source evidence"].iter_rows(
            min_row=2, values_only=True
        ):
            index = row - 1 if side == "A" else case.rows + 2 - row
            expected = [["id", f"T{index:05}"], ["amount", amount]]
            for number in range(case.columns - 3):
                field = f"field{number}"
                expected.append([field, "" if case.sparse else f"{field}-{index}"])
            expected.append(["marker", f"{side}-{index}"])
            if (
                side not in ("A", "B")
                or not 1 <= index <= case.rows
                or (side, row) in seen
                or json.loads(key) != [f"T{index:05}"]
                or original != key
                or amount != str(index + int(side == "A" and index == 1))
                or json.loads(raw) != expected
            ):
                raise AssertionError("Incorrect XLSX source evidence")
            seen.add((side, row))
    if len(seen) != 2 * case.rows:
        raise AssertionError("Incomplete XLSX source evidence")


def benchmark(case):
    if tracemalloc.is_tracing():
        raise RuntimeError("Start the benchmark without an active tracemalloc session")
    inputs = [_fixture(case, s, f) for s, f in zip(Source, case.formats, strict=True)]
    unpacked = []
    for data, fmt in zip(inputs, case.formats, strict=True):
        if fmt == "xlsx":
            with ZipFile(BytesIO(data)) as archive:
                unpacked.append(sum(part.file_size for part in archive.infolist()))
        else:
            unpacked.append(len(data))
    gc.collect()
    elapsed, facts, exports = _run(case, inputs)
    if exports:
        _verify_exports(case, facts, *exports)
        # ZIP timestamps can affect compressed lengths, even for identical evidence.
        sizes = {"html_bytes": len(exports[0]), "xlsx_bytes": len(exports[1])}
    else:
        sizes = {}
    del exports
    gc.collect()
    tracemalloc.start()
    try:
        _, repeated, exports = _run(case, inputs)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if repeated != facts:
        raise AssertionError("Workload changed between timing and memory passes")
    if exports:
        _verify_exports(case, facts, *exports)
    return {
        "case": case.name,
        "rows_per_side": case.rows,
        "columns_per_side": case.columns,
        "formats": case.formats,
        "input_bytes": list(map(len, inputs)),
        "uncompressed_input_bytes": unpacked,
        "elapsed_seconds": elapsed,
        "total_seconds": sum(elapsed.values()),
        "python_peak_bytes": peak,
        **facts,
        **sizes,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--small", action="store_true", help="Use three rows per side")
    args = parser.parse_args(argv)
    document = {
        "python": platform.python_version(),
        "openpyxl": openpyxl.__version__,
        "os": platform.platform(),
        "cases": [benchmark(replace(case, rows=3) if args.small else case) for case in CASES],
    }
    print(json.dumps(document, indent=2))


if __name__ == "__main__":
    main()
