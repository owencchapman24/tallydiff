"""Check synthetic workflow controls without any performance thresholds."""

import json
import tracemalloc

import pytest

from scripts import workflow_benchmark as workflow
from tallydiff import IngestionError, Source


def test_small_run_checks_both_reports_and_stops_on_the_expected_blank(capsys):
    workflow.main(["--small"])
    cases = json.loads(capsys.readouterr().out)["cases"]
    assert not tracemalloc.is_tracing()
    assert [(c["case"], c["formats"], c["columns_per_side"]) for c in cases] == [
        ("tall_csv", ["csv", "csv"], 4),
        ("tall_xlsx", ["xlsx", "xlsx"], 4),
        ("wide_mixed", ["csv", "xlsx"], 64),
        ("sparse_xlsx", ["xlsx", "xlsx"], 128),
        ("interior_blank", ["csv", "xlsx"], 4),
    ]
    for case in cases:
        assert case["rows_per_side"] == 3
        assert len(case["input_bytes"]) == 2 and all(case["input_bytes"])
        for fmt, stored, unpacked in zip(
            case["formats"], case["input_bytes"], case["uncompressed_input_bytes"], strict=True
        ):
            assert unpacked > stored if fmt == "xlsx" else unpacked == stored
        assert case["python_peak_bytes"] > 0
    for case in cases[:-1]:
        assert case["totals"] == ["7", "6"]
        assert case["findings"] == 3 and case["exceptions"] == 1
        assert case["html_bytes"] and case["xlsx_bytes"]
        assert list(case["elapsed_seconds"]) == [
            "discovery",
            "ingestion",
            "reconciliation",
            "snapshot",
            "html",
            "xlsx",
        ]
    failure = cases[-1]
    assert list(failure["elapsed_seconds"]) == ["discovery", "ingestion"]
    assert failure["discovery_error"] == failure["ingestion_error"]
    assert "worksheet row 3: wholly blank interior data row" in failure["ingestion_error"]
    assert not {"totals", "html_bytes", "xlsx_bytes"}.intersection(failure)


def test_an_unrelated_error_is_never_a_successful_rejection(monkeypatch):
    def broken_reader(data, *, source, worksheet, **kwargs):
        raise IngestionError(source, "different error", source_row=3, worksheet=worksheet)

    monkeypatch.setattr(workflow, "ingest_xlsx", broken_reader)
    with pytest.raises(IngestionError, match="different error"):
        workflow.benchmark(workflow.CASES[-1])


def test_damaged_unmapped_evidence_is_detected_even_when_totals_match():
    case = workflow.Case("tiny", 3, 4, ("csv", "csv"))
    a, b = [workflow._fixture(case, source, "csv") for source in Source]
    _, facts, exports = workflow._run(case, [a, b.replace(b"B-1", b"changed")])
    assert facts["totals"] == ["7", "6"]
    with pytest.raises(AssertionError, match="Incorrect XLSX source evidence"):
        workflow._verify_exports(case, facts, *exports)
