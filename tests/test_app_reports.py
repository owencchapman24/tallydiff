"""Reports belong to a completed run and optionally its full committed review."""

import json
from hashlib import sha256
from io import BytesIO

import pytest
import streamlit as st
from openpyxl import load_workbook
from test_app import _exception_table, _simple_mapping, _uploaded_app, _worksheet
from test_app_review import _save_note, _select, _widget
from test_app_review_persistence import _apply, _mixed_session, _prepare
from test_app_review_persistence import downloads as downloads
from test_app_review_state import DATA_A, DATA_B, MAPPING, _assert_active, _run_app

import tallydiff
import tallydiff.app as ui
import tallydiff.report_xlsx as workbook
from tallydiff import (
    ReconciliationMode,
    ReviewDisposition,
    build_report,
    export_report_html,
    export_review_session,
)


def _report(app, downloads, kind):
    app.button(key=f"review_prepare_{kind}").click().run()
    assert not app.exception and not app.error
    label = f"Download {kind.upper()}"
    assert app.download_button(key=f"review_download_{kind}").label == label
    captured = downloads[label]
    assert captured["file_name"] == f"tallydiff_reconciliation.{kind}"
    assert captured["on_click"] == "ignore"
    assert captured["mime"] == (
        "text/html; charset=utf-8"
        if kind == "html"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return captured["data"]


def _no_prepared_reports(app):
    assert not app.exception
    for kind in ("html", "xlsx"):
        assert f"_review_report_{kind}" not in app.session_state
        assert not any(b.key == f"review_download_{kind}" for b in app.download_button)


@pytest.mark.parametrize("kind", ["html", "xlsx"])
@pytest.mark.parametrize("damage", ["missing", "corrupt"])
def test_review_recovery_cancels_report_and_discards_stale_editors(kind, damage, downloads):
    app = _run_app()
    _select(app)
    _save_note(app, "Saved before review damage")
    app.toggle(key=ui._REPORT_ANNOTATIONS_KEY).set_value(True).run()
    _report(app, downloads, "html" if kind == "xlsx" else "xlsx")
    assert _widget(app, "Analyst note").value == "Saved before review damage"
    if damage == "missing":
        del app.session_state[ui._REVIEW_STATE_KEY]
    else:
        _assert_active(app).reviews_by_key.clear()
    app.button(key=f"review_prepare_{kind}").click().run()
    _no_prepared_reports(app)
    assert any("review was reset" in warning.value for warning in app.warning)
    assert not app.text_area and not app.toggle(key=ui._REPORT_ANNOTATIONS_KEY).value
    assert f"Download {kind.upper()}" not in downloads
    _select(app)
    assert _widget(app, "Analyst note").value == ""
    _report(app, downloads, kind)


def test_identical_run_remounts_table_and_requires_report_opt_in_again():
    app = _run_app()
    _select(app)
    _save_note(app, "Keep on equivalent run")
    app.toggle(key=ui._REPORT_ANNOTATIONS_KEY).set_value(True).run()
    previous_key = _exception_table(app).key
    app.button(key="run").click().run()
    assert not app.exception and not app.text_area
    assert not app.toggle(key=ui._REPORT_ANNOTATIONS_KEY).value
    assert _exception_table(app).key != previous_key
    _select(app)
    assert _widget(app, "Analyst note").value == "Keep on equivalent run"


def test_result_links_follow_the_available_reports_and_review_controls():
    app = _run_app()

    def destinations():
        return {
            link
            for link in ("#reports", "#exceptions", "#review-session", "#analyst-review")
            if any(f"]({link})" in item.value for item in app.markdown)
        }

    assert destinations() == {"#reports", "#exceptions", "#review-session"}
    _select(app)
    assert "#analyst-review" in destinations()
    assert any("Download review session" in item.value for item in app.caption)
    app.text_input(key="amount_tolerance").set_value("0.03").run()
    assert not app.exception and not destinations()


def test_review_reminder_only_on_editable_steps_and_cleared_on_invalidation():
    app = _run_app()

    def reminders():
        return [item.value for item in app.info if "clears your review" in item.value]

    app.session_state.workflow = "Mapping"
    app.run()
    assert not reminders()
    app.session_state.workflow = "Results"
    app.run()
    _select(app)
    _save_note(app, "Keep the invoice copy.")
    assert len(reminders()) == 3
    assert all("Prepare review downloads" in message for message in reminders())
    assert not any("clears your review" in item.value for item in app.tabs[3].info)
    _save_note(app, "")
    assert not reminders()
    _save_note(app, "Keep the invoice copy.")
    _prepare(app)
    for step in ("Files", "Mapping", "Run"):
        app.session_state.workflow = step
        app.run()
        assert len(reminders()) == 3 and "review session JSON" in reminders()[0]
        active = next(tab for tab in app.tabs if tab.label == step)
        assert any("clears your review" in item.value for item in active.info)
        runtime = _assert_active(app)
        assert (
            runtime.reviews_by_key[runtime.binding.exception_keys[0]].note
            == "Keep the invoice copy."
        )
    app.text_input(key="amount_tolerance").set_value("0.03").run()
    assert not app.exception and "completed" not in app.session_state and not reminders()


@pytest.mark.parametrize("rows", [b"", b"A,1.23\n", b"A,1.24\n"])
def test_empty_clean_and_tolerated_runs_offer_both_reports_without_review(rows, downloads):
    header = b"id,amount\n"
    app = _uploaded_app(header + rows, header + (b"A,1.23\n" if rows else b""))
    _simple_mapping(app)
    app.text_input(key="amount_tolerance").set_value("0.01").run()
    app.button(key="run").click().run()
    result = _assert_active(app).binding.result
    assert not result.exceptions
    links = " ".join(item.value for item in app.markdown)
    assert "](#reports)" in links
    assert "](#exceptions)" not in links and "](#review-session)" not in links
    assert not any(t.key == ui._REPORT_ANNOTATIONS_KEY for t in app.toggle)
    _no_prepared_reports(app)
    html = _report(app, downloads, "html")
    assert b"No analyst review snapshot attached" in html
    content = _report(app, downloads, "xlsx")
    book = load_workbook(BytesIO(content))
    try:
        assert book.sheetnames == ["Summary", "Configuration", "Findings", "Source evidence"]
        assert book["Findings"].max_row == 1 + len(result.findings)
    finally:
        book.close()


@pytest.mark.parametrize("mode", list(ReconciliationMode))
def test_prepare_is_explicit_unfiltered_and_stable_across_reruns(monkeypatch, downloads, mode):
    calls = []

    def capture(*args, **kwargs):
        calls.append(kwargs)
        return build_report(*args, **kwargs)

    monkeypatch.setattr(tallydiff, "build_report", capture)
    app = _run_app(mode=mode)
    runtime = _assert_active(app)
    assert not calls
    assert not app.toggle(key=ui._REPORT_ANNOTATIONS_KEY).value
    _widget(app, "Search matching keys").set_value("hidden-all").run()
    assert not calls and _exception_table(app) is None

    def unexpected(*args, **kwargs):
        pytest.fail("Report preparation must not rerun ingestion or matching")

    monkeypatch.setattr(tallydiff, "ingest_csv", unexpected)
    monkeypatch.setattr(tallydiff, "reconcile", unexpected)
    data = _report(app, downloads, "html")
    assert len(calls) == 1
    expected = build_report(
        runtime.binding.result,
        data_a=DATA_A,
        data_b=DATA_B,
        mapping=MAPPING,
        label_a="file_a.csv",
        label_b="file_b.csv",
        format_a="csv",
        format_b="csv",
    )
    assert data == export_report_html(expected)
    _widget(app, "Search matching keys").set_value("").run()
    _select(app)
    _save_note(app, "internal only")
    app.download_button(key="review_download_html").click().run()
    assert not app.exception
    assert len(calls) == 1 and downloads["Download HTML"]["data"] is data
    assert _widget(app, "Analyst note").value == "internal only"
    app.toggle(key=ui._REPORT_ANNOTATIONS_KEY).set_value(True).run()
    _no_prepared_reports(app)


def test_report_preparation_does_not_reopen_a_deselected_row(downloads):
    app = _run_app()
    table = _select(app)
    app.session_state[table] = {"selection": {"rows": [], "columns": [], "cells": []}}
    app.run()
    assert not app.text_area
    _report(app, downloads, "html")
    assert not app.text_area
    assert ui._REVIEW_EDITOR_SELECTION_KEY not in app.session_state


def test_annotations_are_opt_in_committed_and_invalidated_by_edits_and_import(downloads):
    app = _run_app()
    runtime = _assert_active(app)
    _select(app)
    _save_note(app, "analyst <private>")
    assert b"private" not in _report(app, downloads, "html")
    app.toggle(key=ui._REPORT_ANNOTATIONS_KEY).set_value(True).run()
    _no_prepared_reports(app)
    _save_note(app, "invalid\x00draft")
    assert app.error
    _widget(app, "Search matching keys").set_value("B").run()
    html = _report(app, downloads, "html")
    assert b"analyst &lt;private&gt;" in html and b"draft" not in html
    data = _report(app, downloads, "xlsx")
    book = load_workbook(BytesIO(data))
    try:
        rows = list(book["Analyst review"].values)
        assert len(rows) == 1 + len(runtime.binding.exception_keys)
        assert json.loads(rows[1][2]) == "analyst <private>"
        assert book["Findings"].max_row == 1 + len(runtime.binding.result.findings)
    finally:
        book.close()
    _select(app)
    _widget(app, "Analyst disposition").set_value(ReviewDisposition.REVIEW_COMPLETE).run()
    _no_prepared_reports(app)
    _report(app, downloads, "html")
    _save_note(app, "new note")
    _no_prepared_reports(app)
    _report(app, downloads, "xlsx")
    _apply(app, export_review_session(_mixed_session(runtime)))
    _no_prepared_reports(app)
    assert b"Imported 0" in _report(app, downloads, "html")
    app.toggle(key=ui._REPORT_ANNOTATIONS_KEY).set_value(False).run()
    _no_prepared_reports(app)
    assert b"Imported 0" not in _report(app, downloads, "html")
    app.button(key="run").click().run()
    _no_prepared_reports(app)


@pytest.mark.parametrize("kind,other", [("xlsx", "html"), ("html", "xlsx")])
def test_interrupted_export_preserves_review_and_requires_explicit_retry(
    kind, other, monkeypatch, downloads
):
    app = _run_app()
    _select(app)
    _save_note(app, "Saved before interruption")
    app.toggle(key=ui._REPORT_ANNOTATIONS_KEY).set_value(True).run()
    review = _prepare(app)
    ready = _report(app, downloads, other)
    attempts = []
    exporter = getattr(tallydiff, f"export_report_{kind}")

    def interrupt_once(report):
        attempts.append(report)
        if len(attempts) == 1:
            st.rerun()
        return exporter(report)

    monkeypatch.setattr(tallydiff, f"export_report_{kind}", interrupt_once)
    app.button(key=f"review_prepare_{kind}").click().run()
    assert not app.exception and not app.error
    assert app.button(key=f"review_prepare_{kind}")
    assert f"_review_report_{kind}" not in app.session_state
    assert f"Download {kind.upper()}" not in downloads
    assert downloads[f"Download {other.upper()}"]["data"] is ready
    assert app.session_state[ui._REVIEW_PREPARED_KEY] is review
    assert _widget(app, "Analyst note").value == "Saved before interruption"
    assert len(attempts) == 1
    assert _report(app, downloads, kind)
    assert len(attempts) == 2


def test_bounded_workbook_failure_leaves_review_csv_and_html_available(monkeypatch, downloads):
    app = _run_app()
    review = _prepare(app)
    html = _report(app, downloads, "html")
    plain = downloads["Download exception report"]["data"]
    monkeypatch.setattr(workbook, "MAX_REPORT_ROWS", 1)
    app.button(key="review_prepare_xlsx").click().run()
    assert not app.exception
    assert any("Could not prepare XLSX" in e.value for e in app.error)
    assert app.button(key="review_prepare_xlsx")
    assert "_review_report_xlsx" not in app.session_state
    assert "Download XLSX" not in downloads
    assert downloads["Download HTML"]["data"] is html
    assert downloads["Download exception report"]["data"] == plain
    assert app.session_state[ui._REVIEW_PREPARED_KEY] is review


def test_mixed_inputs_capture_original_filename_selected_sheet_and_digest(xlsx_bytes, downloads):
    source = xlsx_bytes(
        {
            "Ignored": [["id", "amount"], ["Other", 9]],
            "Ledger": [["id", "amount"], ["A", 1]],
        }
    )
    app = _uploaded_app(b"id,amount\nA,2\n", source, name_b="books.xlsx")
    _worksheet(app, "B").set_value("Ledger").run()
    _simple_mapping(app)
    app.button(key="run").click().run()
    html = _report(app, downloads, "html")
    assert b"books.xlsx" in html and b"Ledger" in html and b"Ignored" not in html
    assert sha256(source).hexdigest().encode() in html
    _worksheet(app, "B").set_value("Ignored").run()
    _no_prepared_reports(app)
    assert "completed" not in app.session_state
