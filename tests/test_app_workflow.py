"""Acceptance checks across the four mounted Streamlit steps."""

from decimal import Decimal
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest
from test_app import (
    _acceptance_mapping,
    _review_widget,
    _simple_mapping,
    _uploaded_app,
    _worksheet,
)
from test_app_review import _save_note, _select, _widget
from test_app_review_persistence import _apply, _prepare
from test_xlsx import rewrite_xml

import tallydiff
import tallydiff.app as ui
import tallydiff.profiles as profiles
from tallydiff import Source

ROOT = Path(__file__).resolve().parents[1]


def _preparing_mapping(app: AppTest) -> bool:
    return any("Preparing column mapping" in item.value for item in app.tabs[0].caption)


def test_released_review_requires_the_original_sheet_and_restores_exact_notes():
    fixtures = ROOT / "tests" / "fixtures" / "upgrade"
    app = _uploaded_app(
        (fixtures / "invoices.xlsx").read_bytes(),
        (fixtures / "payments.csv").read_bytes(),
        name_a="renamed.xlsx",
    )
    profile = (fixtures / "profile-v0.9.0.json").read_bytes()
    session = (fixtures / "review-v0.9.0.json").read_bytes()
    for sheet in ("Archive", "Current"):
        _worksheet(app, "A").set_value(sheet).run()
        app.button(key="to_mapping").click().run()
        app.file_uploader(key="profile_upload").set_value(
            ("profile.json", profile, "application/json")
        ).run()
        app.button(key="apply_profile").click().run()
        app.button(key="to_run").click().run()
        app.button(key="run").click().run()
        assert app.session_state.completed[1].control_difference == Decimal("0.01")
        _apply(app, session)
        if sheet == "Archive":
            assert any("fingerprint" in error.value for error in app.error)
            assert _prepare(app).session_json != session
            app.session_state.workflow = "Files"
            app.run()

    assert not app.error and any("Review session applied" in msg.value for msg in app.success)
    _select(app, 1)
    assert _widget(app, "Analyst note").value == "Check Ops vs Support.\nContact Renée."
    assert _prepare(app).session_json == session


def test_oversized_profile_preserves_mapping_run_and_downloads(monkeypatch):
    app = _uploaded_app(b"id,amount\nX,2\n", b"id,amount\nX,3\n")
    _simple_mapping(app)
    profile = profiles.export_mapping_profile(
        tallydiff.ColumnMapping((("id", "id"),), "amount", "amount")
    )
    with monkeypatch.context() as limits:
        limits.setattr(profiles, "_MAX_PROFILE_BYTES", len(profile) - 1)
        app.file_uploader(key="profile_upload").set_value(
            ("profile.json", profile, "application/json")
        ).run()
        app.button(key="apply_profile").click().run()
        assert any("Mapping profile input exceeds" in e.value for e in app.error)
        assert any("Mapping profile download unavailable" in w.value for w in app.warning)
        assert not app.button(key="run").disabled
        app.button(key="run").click().run()
        assert not app.exception
        result = app.session_state.completed[1]
        assert result.control_difference == -1
        labels = {button.label for button in app.download_button}
        assert "Download mapping profile" not in labels
        assert "Download exception report" in labels

    app.run()
    assert not app.exception and app.download_button(key="download_profile")
    assert app.session_state.completed[1] == result


def test_ambiguous_workbook_replacement_clears_old_downloads_and_can_recover(xlsx_bytes):
    data = xlsx_bytes({"Data": [["id", "amount"], ["X", 4]]})
    broken = rewrite_xml(
        data, "xl/worksheets/sheet1.xml", lambda xml: xml.replace(b'r="B2"', b'r="A2"')
    )
    app = _uploaded_app(data, b"id,amount\nX,3\n", name_a="ledger.xlsx")
    _simple_mapping(app)
    app.button(key="run").click().run()
    app.button(key="review_prepare_html").click().run()
    assert app.download_button(key="review_download_html")

    def replace_upload(contents):
        app.file_uploader(key="upload_A").set_value(
            (
                "ledger.xlsx",
                contents,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        ).run()
        assert not app.exception
        assert not app.metric and not app.download_button
        assert "completed" not in app.session_state
        assert "_review_report_html" not in app.session_state

    replace_upload(broken)
    assert any("worksheet row 2" in e.value and "cell columns" in e.value for e in app.error)
    assert "_discovery_source_A" not in app.session_state
    assert not _preparing_mapping(app) and not app.tabs[0].button
    replace_upload(data)
    assert not app.error and app.tabs[0].button(key="to_mapping")
    _simple_mapping(app)
    app.button(key="run").click().run()
    assert app.session_state.completed[1].control_difference == 1


def test_entering_sample_mode_drops_cached_workbook_bytes(xlsx_bytes):
    data = xlsx_bytes({"Ledger": [["id", "amount"], ["X", 4]]})
    app = _uploaded_app(data, data, name_a="a.xlsx", name_b="b.xlsx")
    for side in ("A", "B"):
        assert app.session_state[f"_discovery_sheets_{side}"][0] == data
        app.file_uploader(key=f"upload_{side}").set_value(None).run()
    app.toggle(key="use_sample").set_value(True).run()
    assert not app.exception
    for side in ("A", "B"):
        assert f"_discovery_sheets_{side}" not in app.session_state
        assert (
            app.session_state[f"_discovery_source_{side}"].identity[1]
            == ui._SAMPLE_CSV[Source(side)]
        )


@pytest.mark.parametrize("invalid", ["NaN", "-1", ""])
def test_run_with_pending_invalid_tolerance_keeps_the_error_visible(invalid):
    app = _uploaded_app(b"id,amount\nX,2\n", b"id,amount\nX,3\n")
    _simple_mapping(app)
    app.button(key="to_run").click().run()
    app.text_input(key="amount_tolerance").set_value(invalid)
    app.button(key="run").click().run()
    assert not app.exception
    assert app.session_state.workflow == "Run"
    assert any("Amount tolerance:" in error.value for error in app.error)
    assert "completed" not in app.session_state and app.button(key="run").disabled


def test_switching_between_valid_worksheets_shows_mapping_progress(xlsx_bytes, monkeypatch):
    data = xlsx_bytes({"Jan": [["id", "amount"], ["X", 1]], "Feb": [["id", "amount"], ["X", 2]]})
    app = AppTest.from_string("from tallydiff.app import main\nmain()", default_timeout=20).run()
    app.file_uploader(key="upload_A").set_value(
        ("a.xlsx", data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    )
    app.file_uploader(key="upload_B").set_value(("b.csv", b"id,amount\nX,1\n", "text/csv")).run()
    _worksheet(app, "A").set_value("Jan").run()
    assert app.tabs[0].button(key="to_mapping")
    monkeypatch.setattr(ui, "_show_mapping", lambda *_: st.stop())
    _worksheet(app, "A").set_value("Feb")
    app.button(key="to_mapping").click().run()
    assert not app.exception and _preparing_mapping(app) and not app.tabs[0].button
    assert app.session_state.workflow == "Files"


def test_removing_a_file_overrides_a_simultaneous_continue_click():
    app = _uploaded_app(b"id,amount\nX,1\n", b"id,amount\nX,2\n")
    app.file_uploader(key="upload_B").set_value(None)
    app.button(key="to_mapping").click().run()
    assert not app.exception and app.session_state.workflow == "Files"
    assert not app.tabs[0].button and not _preparing_mapping(app)


def test_saved_review_warning_precedes_even_an_interrupted_results_render(monkeypatch):
    app = AppTest.from_string("from tallydiff.app import main\nmain()", default_timeout=20).run()
    app.toggle(key="use_sample").set_value(True).run()
    app.button(key="use_sample_columns").click().run()
    app.button(key="run").click().run()
    _select(app)
    monkeypatch.setattr(ui, "_show_results", lambda *a, **kw: st.stop())
    _save_note(app, "Keep this before changing the mapping.")
    assert not app.exception
    for tab in app.tabs[:3]:
        assert any("clears your review" in item.value for item in tab.info)
    assert not app.tabs[3].info


def test_files_navigation_waits_for_mapping_but_not_run(monkeypatch):
    # Stop at each render boundary to inspect the Files tab without timing assumptions.
    app = AppTest.from_string("from tallydiff.app import main\nmain()", default_timeout=20).run()

    assert not _preparing_mapping(app) and not app.tabs[0].button
    with monkeypatch.context() as setup:
        setup.setattr(ui, "_show_mapping", lambda *_: st.stop())
        app.toggle(key="use_sample").set_value(True).run()
        assert not app.exception and _preparing_mapping(app) and not app.tabs[0].button

    with monkeypatch.context() as ready:
        ready.setattr(ui, "_show_run", lambda *_: st.stop())
        app.run()
        assert not app.exception and not _preparing_mapping(app)
        assert app.tabs[1].button(key="use_sample_columns")
        app.tabs[0].button(key="to_mapping").click().run()
        assert not app.exception and app.session_state.workflow == "Mapping"

    with monkeypatch.context() as warm:
        warm.setattr(ui, "_normalization_config", st.stop)
        app.run()
        assert not app.exception and not _preparing_mapping(app) and not app.tabs[0].button


def test_sample_round_trip_never_adopts_or_runs_without_user_action():
    for source in Source:
        csv = ROOT / f"sample_data/file_{source.value.lower()}.csv"
        assert ui._SAMPLE_CSV[source].decode() == csv.read_text(encoding="utf8")
    app = AppTest.from_file(str(ROOT / "src/tallydiff/app.py"), default_timeout=20).run()
    assert [tab.label for tab in app.tabs] == ["Files", "Mapping", "Run", "Results"]
    assert app.session_state.workflow == "Files"
    assert not app.button and not app.download_button
    app.toggle(key="use_sample").set_value(True).run()
    app.button(key="to_mapping").click().run()
    assert app.session_state.workflow == "Mapping"
    assert all(widget.value is None for widget in app.selectbox)
    assert app.button(key="to_run").disabled and app.button(key="run").disabled
    _acceptance_mapping(app)
    app.button(key="to_run").click().run()
    assert app.session_state.workflow == "Run"
    assert not app.metric and "completed" not in app.session_state
    assert any("Key 2: Invoice Ref" in text.value for text in app.text)
    app.button(key="run").click().run()
    assert app.session_state.workflow == "Results"
    assert app.session_state.completed[1].control_difference == 245
    app.button(key="review_prepare_html").click().run()
    assert app.download_button(key="review_download_html")
    app.session_state.workflow = "Files"
    app.run()
    app.toggle(key="use_sample").set_value(False).run()
    assert not app.exception and not app.metric and not app.download_button
    assert "completed" not in app.session_state
    assert "_review_report_html" not in app.session_state
    assert "_review_exception_csv" not in app.session_state
    assert app.file_uploader(key="upload_A").value is None
    assert app.file_uploader(key="upload_B").value is None


def _open_sample_mapping():
    app = AppTest.from_file(str(ROOT / "src/tallydiff/app.py"), default_timeout=20).run()
    app.toggle(key="use_sample").set_value(True).run()
    app.button(key="to_mapping").click().run()
    assert not app.exception
    return app


def test_sample_columns_are_explicit_editable_and_preserve_the_review_on_return():
    app = _open_sample_mapping()
    assert app.button(key="use_sample_columns").label == "Use sample columns"
    assert all(widget.value is None for widget in app.selectbox)
    pairs = (
        ("Vendor ID", "Supplier"),
        ("Invoice Number", "Invoice Ref"),
        ("Invoice Amount", "Gross Amount"),
    )
    for a, b in pairs:
        assert any(f"{a} ↔ {b}" in msg.value for msg in app.info)

    app.button(key="use_sample_columns").click().run()
    assert not app.exception and app.session_state.workflow == "Mapping"
    assert not any(button.key == "use_sample_columns" for button in app.button)
    selected = tuple(
        tuple(app.selectbox(key=key.format(side)).value for side in ("a", "b"))
        for key in ("map_key_{}_0", "map_key_{}_1", "map_amount_{}")
    )
    assert selected == pairs
    app.selectbox(key="map_key_b_1").set_value("Supplier").run()
    assert app.button(key="to_run").disabled
    app.selectbox(key="map_key_b_1").set_value("Invoice Ref").run()
    app.button(key="to_run").click().run()
    assert app.session_state.workflow == "Run" and "completed" not in app.session_state
    app.button(key="run").click().run()
    result = app.session_state.completed[1]
    assert result.control_difference == 245 and len(result.exceptions) == 3
    _select(app)
    _save_note(app, "Ask about the invoice.")
    prepared = _prepare(app)
    app.session_state.workflow = "Mapping"
    app.run()
    assert not app.exception and app.session_state.completed[1] is result
    assert not any(button.key == "use_sample_columns" for button in app.button)
    assert app.session_state[ui._REVIEW_PREPARED_KEY] is prepared
    assert _widget(app, "Analyst note").value == "Ask about the invoice."


@pytest.mark.parametrize("field", ["map_amount_b", "map_key_b_0"])
def test_sample_columns_cannot_overwrite_an_edit_submitted_with_the_click(field):
    app = _open_sample_mapping()
    app.selectbox(key=field).set_value("Invoice Ref")
    app.button(key="use_sample_columns").click().run()
    assert not app.exception and app.button(key="to_run").disabled
    assert app.selectbox(key=field).value == "Invoice Ref"
    assert app.selectbox(key="map_key_a_0").value is None
    assert not any(button.key == "use_sample_columns" for button in app.button)


@pytest.mark.parametrize(
    "source,field",
    [("key", "map_key_a_0"), ("amount", "map_amount_a"), ("profile", "map_amount_b")],
)
def test_sample_shortcut_disappears_immediately_on_adoption(source, field):
    app = _open_sample_mapping()
    if source == "profile":
        profile = tallydiff.export_mapping_profile(ui._SAMPLE_MAPPING)
        app.file_uploader(key="profile_upload").set_value(
            ("sample.json", profile, "application/json")
        ).run()
        apply = "apply_profile"
    else:
        app.selectbox(key=f"discovery_{source}_candidate").select_index(0).run()
        apply = f"discovery_apply_{source}"
    assert app.button(key="use_sample_columns")
    app.button(key=apply).click().run()
    assert not app.exception and app.selectbox(key=field).value is not None
    assert not any(button.key == "use_sample_columns" for button in app.button)


def test_identical_uploaded_files_do_not_offer_the_sample_shortcut():
    app = _uploaded_app(ui._SAMPLE_CSV[Source.A], ui._SAMPLE_CSV[Source.B])
    app.button(key="to_mapping").click().run()
    assert not app.exception and app.button(key="to_run").disabled
    assert not any(button.key == "use_sample_columns" for button in app.button)


def test_tabs_preserve_explicit_worksheet_and_settings_until_a_real_edit(xlsx_bytes):
    data = xlsx_bytes(
        {
            "Skip": [["id", "amount"], ["X", 1]],
            "Selected": [["id", "amount"], ["X", 4]],
        }
    )
    app = _uploaded_app(data, b"id,amount\nX,3\n", name_a="ledger.xlsx")
    assert _worksheet(app, "A").value is None
    assert not _preparing_mapping(app) and not app.button
    _worksheet(app, "A").set_value("Selected").run()
    app.button(key="to_mapping").click().run()
    _simple_mapping(app)
    app.checkbox(key="norm_casefold_0").set_value(True).run()
    app.button(key="to_run").click().run()
    app.text_input(key="amount_tolerance").set_value("0.01").run()
    app.button(key="run").click().run()
    original = app.session_state.completed[1]
    for step in ("Files", "Mapping", "Run", "Results"):
        app.session_state.workflow = step
        app.run()
        assert not app.exception and app.session_state.workflow == step
        assert app.session_state.completed[1] is original
        assert _worksheet(app, "A").value == "Selected"
        assert app.selectbox(key="map_key_a_0").value == "id"
        assert app.checkbox(key="norm_casefold_0").value
        assert app.text_input(key="amount_tolerance").value == "0.01"
    _worksheet(app, "A").set_value("Skip").run()
    assert not app.metric and not app.download_button
    assert app.button(key="to_run").disabled and app.button(key="run").disabled
    assert app.selectbox(key="map_key_a_0").value is None


def test_financial_csv_cached_only_for_active_result(monkeypatch):
    exported = []
    original = tallydiff.export_exceptions_csv

    def capture(result):
        exported.append(result)
        return original(result)

    monkeypatch.setattr(tallydiff, "export_exceptions_csv", capture)
    app = _uploaded_app(b"id,amount\nX,2\n", b"id,amount\nX,3\n")
    _simple_mapping(app)
    app.button(key="run").click().run()
    result = app.session_state.completed[1]
    _review_widget(app, "Search matching keys").set_value("absent").run()
    app.button(key="review_prepare_html").click().run()
    assert not app.exception
    assert exported == [result]
    assert app.session_state["_review_exception_csv"][1] == original(result)
    app.text_input(key="amount_tolerance").set_value("0.03").run()
    assert "_review_exception_csv" not in app.session_state
    app.button(key="run").click().run()
    assert len(exported) == 2 and exported[1] is not result
