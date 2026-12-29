"""Run with: uv run --locked python -m tallydiff."""

import json
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Literal

import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from tallydiff import (
    AmountParseError,
    ColumnMapping,
    ComparisonFieldMapping,
    CorrespondenceReason,
    CorrespondenceStatus,
    FindingCategory,
    FindingReview,
    IngestionError,
    KeyNormalizationConfig,
    KeyNormalizationError,
    KeyNormalizationRules,
    NormalizationCollisionError,
    OneToManyPolicy,
    ProfileError,
    ReconciliationFinding,
    ReconciliationIntegrityError,
    ReconciliationMode,
    ReconciliationResult,
    ReportError,
    ReviewBinding,
    ReviewDisposition,
    ReviewSession,
    ReviewSessionError,
    Source,
    SourceRecord,
    bind_review_result,
    build_report,
    export_exceptions_csv,
    export_mapping_profile,
    export_report_html,
    export_report_xlsx,
    export_review_session,
    export_reviewed_exceptions_csv,
    ingest_csv,
    ingest_xlsx,
    inspect_xlsx_sheets,
    load_mapping_profile,
    load_review_session,
    parse_amount,
    reconcile,
)
from tallydiff.discovery import (
    MAX_KEY_DIFFERENCE_CANDIDATES,
    MAX_KEY_DIFFERENCE_ROWS,
    MAX_KEY_DIFFERENCE_SIGNATURE_ENTRIES,
    AmountCompatibility,
    AmountMappingSuggestion,
    AmountSuggestionResult,
    DiscoverySnapshot,
    HeaderCompatibility,
    KeyCompatibility,
    KeyMappingSuggestion,
    KeySuggestionResult,
    PossibleKeyDifferenceResult,
    compare_amount_columns,
    compare_key_mapping,
    discover_csv,
    discover_xlsx,
    find_possible_key_differences,
    suggest_amount_mappings,
    suggest_key_mappings,
)
from tallydiff.presentation import (
    CATEGORY_LABELS,
    CORRESPONDENCE_REASON_LABELS,
    CORRESPONDENCE_STATUS_LABELS,
    EXCEPTION_CATEGORIES,
    EXCEPTION_SORT_LABELS,
    MODE_LABELS,
    NORMALIZATION_LABELS,
    REVIEW_DISPOSITION_LABELS,
    configuration_id,
    decode_upload,
    display_amount,
    evidence_rows,
    filter_review_dispositions,
    finding_rows,
    review_exceptions,
    review_finding_rows,
)
from tallydiff.review import _ReviewExportTooLarge

_NORMALIZATION_HELP = {
    "casefold": "Compare letter case with Unicode casefolding. Accents are preserved.",
    "collapse_whitespace": "Collapse Unicode whitespace runs to one space and trim edges.",
    "remove_punctuation": "Remove Unicode punctuation. "
    "Currency, mathematical symbols and emoji remain.",
    "strip_leading_zeros": "Strip zeros only from ASCII digit-only values at this stage. "
    "All-zero identifiers become 0.",
}
_REVIEW_STATE_KEY = "_review_state"
_REVIEW_BINDING_KEY = "_review_binding"
_REVIEW_NOTE_DRAFTS_KEY = "_review_note_drafts"
_REVIEW_NOTE_ERRORS_KEY = "_review_note_errors"
_REVIEW_EDITOR_SELECTION_KEY = "_review_editor_selection"
_REVIEW_UPLOAD_KEY = "review_session_upload"
_REVIEW_APPLY_KEY = "review_apply_session"
_REVIEW_PREPARE_KEY = "review_prepare_downloads"
_REVIEW_PREPARED_KEY = "_review_prepared_downloads"
_REVIEW_PREPARE_REQUEST_KEY = "_review_prepare_requested"
_REVIEW_PREPARE_ERROR_KEY = "_review_prepare_error"
_REVIEW_IMPORT_ERROR_KEY = "_review_import_error"
_REVIEW_APPLY_NOTICE_KEY = "_review_apply_notice"
_REVIEW_DOWNLOAD_CSV_KEY = "review_download_csv"
_CSV_IMPORT_HELP = (
    "If you open a CSV in a spreadsheet, import the columns as text and disable formula "
    "evaluation. Source fields can contain formula-like text."
)
_REVIEW_DOWNLOAD_SESSION_KEY = "review_download_session"
_REPORT_REQUEST_KEY = "_review_report_request"
_REPORT_ANNOTATIONS_KEY = "review_report_annotations"


@dataclass(frozen=True, slots=True)
class _PreparedReport:
    """One session-local file, tied to the exact run and optional saved review."""

    binding: ReviewBinding
    annotation_revision: int | None
    data: bytes


@dataclass(frozen=True, slots=True)
class _PreparedReviewDownloads:
    """Stable complete committed artifacts, scoped by binding and annotation revision."""

    result_fingerprint: str
    annotation_revision: int
    session_json: bytes | None
    reviewed_csv: bytes


@dataclass(slots=True)
class _ReviewRuntimeState:
    """App-owned annotations; immutable domain snapshots remain the export boundary."""

    binding: ReviewBinding
    reviews_by_key: dict[tuple[str, ...], FindingReview]
    annotation_revision: int = 0
    editor_generation: int = 0

    def snapshot(self) -> ReviewSession:
        """Validate exact dictionary identity/order, then use the public session model."""

        if not isinstance(self.binding, ReviewBinding):
            raise ReviewSessionError("runtime binding must be a ReviewBinding")
        if not isinstance(self.reviews_by_key, dict):
            raise ReviewSessionError("runtime reviews must be a dictionary")
        if tuple(self.reviews_by_key) != self.binding.exception_keys:
            raise ReviewSessionError(
                "runtime reviews must cover the binding exception keys in order"
            )
        for key, review in self.reviews_by_key.items():
            if not isinstance(review, FindingReview) or review.matching_key != key:
                raise ReviewSessionError(
                    "runtime review must be a FindingReview for its dictionary key"
                )
        for counter in (self.annotation_revision, self.editor_generation):
            if type(counter) is not int or counter < 0:
                raise ReviewSessionError(
                    "runtime revisions and generations must be nonnegative integers"
                )
        return ReviewSession(self.binding, tuple(self.reviews_by_key.values()))


def _adopt_review_binding(
    new_binding: ReviewBinding, previous_state: _ReviewRuntimeState | None = None
) -> _ReviewRuntimeState:
    """Transfer complete validated annotations to a new binding, or start fresh.

    Corrupted previous app state is discarded so a valid reconciliation can still
    complete. Errors in a newly constructed binding are handled by the run path.
    """

    if previous_state is not None:
        try:
            previous = _ReviewRuntimeState.snapshot(previous_state)
            if (
                previous.binding.result_fingerprint == new_binding.result_fingerprint
                and previous.binding.exception_keys == new_binding.exception_keys
            ):
                preserved = ReviewSession(new_binding, previous.reviews)
                return _ReviewRuntimeState(
                    new_binding,
                    {review.matching_key: review for review in preserved.reviews},
                    previous_state.annotation_revision,
                    previous_state.editor_generation,
                )
        except (ReviewSessionError, TypeError, AttributeError):
            pass
    initial = ReviewSession.unreviewed(new_binding)
    return _ReviewRuntimeState(
        new_binding, {review.matching_key: review for review in initial.reviews}
    )


def _clear_review_state() -> None:
    """Clear result-scoped ownership, filters, selections, and future review widgets."""

    for key in list(st.session_state):
        if key.startswith(("_review_", "review_", "exceptions_", "tolerated_", "exact_")):
            del st.session_state[key]


def _clear_result() -> None:
    st.session_state.pop("completed", None)
    _clear_review_state()


def _install_review_state(runtime: _ReviewRuntimeState) -> None:
    """Remount the result tables and require fresh consent for annotated reports."""

    st.session_state["_run_sequence"] = st.session_state.get("_run_sequence", 0) + 1
    st.session_state[_REVIEW_BINDING_KEY] = runtime.binding
    st.session_state[_REVIEW_STATE_KEY] = runtime
    if runtime.binding.result.exceptions:
        st.session_state[_REPORT_ANNOTATIONS_KEY] = False


def _invalidate_review_downloads() -> None:
    st.session_state.pop(_REVIEW_PREPARED_KEY, None)


def _clear_review_editor_state() -> None:
    """Discard editors and exception selections while retaining ownership and filters."""

    for key in list(st.session_state):
        if key.startswith(("review_disposition_", "review_note_", "exceptions_")) or key in (
            _REVIEW_NOTE_DRAFTS_KEY,
            _REVIEW_NOTE_ERRORS_KEY,
            _REVIEW_EDITOR_SELECTION_KEY,
        ):
            del st.session_state[key]


def _apply_review_session(runtime: _ReviewRuntimeState, data: bytes) -> None:
    """Validate a complete candidate, then replace all annotations in one installation."""

    _ReviewRuntimeState.snapshot(runtime)
    loaded = load_review_session(data, binding=runtime.binding)
    if loaded.binding is not runtime.binding:
        raise ReviewSessionError("loaded review session must use the active binding")
    validated = ReviewSession(runtime.binding, loaded.reviews)
    replacements = {review.matching_key: review for review in validated.reviews}
    revision = runtime.annotation_revision + 1
    generation = runtime.editor_generation + 1
    runtime.reviews_by_key = replacements
    runtime.annotation_revision = revision
    runtime.editor_generation = generation
    _clear_review_editor_state()
    _invalidate_review_downloads()
    st.session_state.pop(_REVIEW_PREPARE_ERROR_KEY, None)


def _prepare_review_downloads(runtime: _ReviewRuntimeState) -> _PreparedReviewDownloads:
    """Prepare a complete review. Only an oversized JSON export can be omitted."""

    session = _ReviewRuntimeState.snapshot(runtime)
    try:
        session_json = export_review_session(session)
    except _ReviewExportTooLarge:
        session_json = None
    reviewed_csv = export_reviewed_exceptions_csv(runtime.binding, session)
    return _PreparedReviewDownloads(
        runtime.binding.result_fingerprint,
        runtime.annotation_revision,
        session_json,
        reviewed_csv,
    )


def _current_prepared_review_downloads(
    runtime: _ReviewRuntimeState,
) -> _PreparedReviewDownloads | None:
    prepared = st.session_state.get(_REVIEW_PREPARED_KEY)
    if prepared is not None and (
        prepared.result_fingerprint != runtime.binding.result_fingerprint
        or prepared.annotation_revision != runtime.annotation_revision
    ):
        _invalidate_review_downloads()
        return None
    return prepared


def _active_review_runtime() -> _ReviewRuntimeState:
    runtime = st.session_state.get(_REVIEW_STATE_KEY)
    completed = st.session_state.get("completed")
    if runtime is None or completed is None:
        raise ReviewSessionError("there is no active completed review")
    _ReviewRuntimeState.snapshot(runtime)
    if runtime.binding.result is not completed[1]:
        raise ReviewSessionError("active review binding does not own the completed result")
    return runtime


def _retain_active_editor_selection() -> None:
    """Candidate uploads and persistence actions do not change the represented row."""

    selection = st.session_state.get(_REVIEW_EDITOR_SELECTION_KEY)
    runtime = st.session_state.get(_REVIEW_STATE_KEY)
    if (
        selection is not None
        and runtime is not None
        and isinstance(runtime.binding, ReviewBinding)
        and isinstance(runtime.reviews_by_key, dict)
    ):
        if (
            selection[0] == runtime.binding.result_fingerprint
            and selection[2] == runtime.editor_generation
            and selection[1] in runtime.reviews_by_key
        ):
            _retain_editor_selection(*selection[:3])


def _apply_uploaded_review_session() -> None:
    upload = st.session_state.get(_REVIEW_UPLOAD_KEY)
    if upload is None:
        return
    _retain_active_editor_selection()
    try:
        _apply_review_session(_active_review_runtime(), upload.getvalue())
    except ReviewSessionError as exc:
        st.session_state[_REVIEW_IMPORT_ERROR_KEY] = f"Review session: {exc}"
    else:
        st.session_state.pop(_REVIEW_IMPORT_ERROR_KEY, None)
        st.session_state[_REVIEW_APPLY_NOTICE_KEY] = True


def _request_review_downloads() -> None:
    # Defer exports until widget callbacks finish. A selected note is explicitly
    # submitted and validated by its form before this request is made.
    _retain_active_editor_selection()
    st.session_state[_REVIEW_PREPARE_REQUEST_KEY] = True


def _prepare_requested_review_downloads() -> None:
    if not st.session_state.pop(_REVIEW_PREPARE_REQUEST_KEY, False):
        return
    try:
        prepared = _prepare_review_downloads(_active_review_runtime())
    except ReviewSessionError as exc:
        _invalidate_review_downloads()
        st.session_state[_REVIEW_PREPARE_ERROR_KEY] = f"Review state: {exc}"
    else:
        st.session_state[_REVIEW_PREPARED_KEY] = prepared
        st.session_state.pop(_REVIEW_PREPARE_ERROR_KEY, None)


def _show_review_persistence(runtime: _ReviewRuntimeState) -> DeltaGenerator:
    st.subheader("Review session", anchor="review-session")
    prepared = _current_prepared_review_downloads(runtime)
    if prepared is None:
        st.caption(
            "Review changes are kept in this session. To resume later, choose Prepare review "
            "downloads, then Download review session. Keep the JSON and both original files."
        )
    with st.expander("Resume a saved review", icon=":material/folder_open:"):
        st.caption(
            "Run with the same files, worksheets and settings first. Upload your review JSON "
            "here. Applying it replaces every disposition and note, including unsaved edits. "
            "Uploading alone changes nothing."
        )
        upload = st.file_uploader(
            "Review session JSON",
            type=["json"],
            key=_REVIEW_UPLOAD_KEY,
            on_change=_retain_active_editor_selection,
        )
        st.button(
            "Apply review session",
            key=_REVIEW_APPLY_KEY,
            disabled=upload is None,
            on_click=_apply_uploaded_review_session,
        )
    if st.session_state.pop(_REVIEW_APPLY_NOTICE_KEY, False):
        st.success("Review session applied.")
    error = st.session_state.pop(_REVIEW_IMPORT_ERROR_KEY, None)
    if error is not None:
        st.error(error)
    prepare_control = st.empty()
    error = st.session_state.pop(_REVIEW_PREPARE_ERROR_KEY, None)
    if error is not None:
        st.error(error)
    if prepared is not None:
        # Native download clicks ignore reruns. AppTest may still request one;
        # keep its existing selection without invoking editors or regenerating bytes.
        if st.session_state.get(_REVIEW_DOWNLOAD_CSV_KEY) or st.session_state.get(
            _REVIEW_DOWNLOAD_SESSION_KEY
        ):
            _retain_active_editor_selection()
        if prepared.session_json is None:
            st.warning(
                "Review session JSON is unavailable because it exceeds the size limit. "
                "The reviewed CSV includes every saved note and disposition, but cannot "
                "restore this session. Download the CSV first. To retry JSON, shorten notes "
                "and prepare the downloads again."
            )
            reviewed = st.container()
        else:
            st.caption(
                "Ready to download. The JSON reopens your review. The CSV lists all exceptions."
            )
            session, reviewed = st.columns(2)
            with session:
                st.download_button(
                    "Download review session",
                    data=prepared.session_json,
                    file_name="tallydiff_review_session.json",
                    mime="application/json",
                    key=_REVIEW_DOWNLOAD_SESSION_KEY,
                    on_click="ignore",
                    icon=":material/download:",
                    width="stretch",
                )
        with reviewed:
            st.download_button(
                "Download reviewed exception report",
                data=prepared.reviewed_csv,
                file_name="tallydiff_reviewed_exceptions.csv",
                mime="text/csv; charset=utf-8",
                key=_REVIEW_DOWNLOAD_CSV_KEY,
                help=_CSV_IMPORT_HELP,
                on_click="ignore",
                icon=":material/download:",
                width="stretch",
            )
    return prepare_control


def _ensure_review_state(result: ReconciliationResult) -> bool:
    """Reuse the successful-run binding and recover missing/corrupted annotations.

    The separate cached binding retains successful-run identity even if the
    mutable holder is lost. Ordinary reruns never recompute it. A completed
    result without any matching successful-run binding cannot be displayed.
    """

    binding = st.session_state.get(_REVIEW_BINDING_KEY)
    runtime = st.session_state.get(_REVIEW_STATE_KEY)
    if not isinstance(binding, ReviewBinding) or binding.result is not result:
        candidate = getattr(runtime, "binding", None)
        if isinstance(candidate, ReviewBinding) and candidate.result is result:
            binding = candidate
            st.session_state[_REVIEW_BINDING_KEY] = binding
        else:
            _clear_result()
            st.error(
                "Review binding integrity check failed: completed run has no matching binding."
            )
            return False
    try:
        snapshot = _ReviewRuntimeState.snapshot(runtime)
    except (ReviewSessionError, TypeError, AttributeError):
        snapshot = None
    if snapshot is None or snapshot.binding is not binding:
        # A fresh review can reuse revision zero. Drop pending exports, cached
        # reports and old editors before installing it on the same result.
        _clear_review_state()
        _install_review_state(_adopt_review_binding(binding))
        st.warning(
            "The review was reset because its annotations were missing or invalid. "
            "Restore a saved review session or review the findings again before exporting."
        )
    return True


def _review_widget_key(
    field: Literal["disposition", "note", "note_form", "note_save", "note_prepare"],
    fingerprint: str,
    matching_key: tuple[str, ...],
    generation: int,
) -> str:
    """Scope compact editor identity to a completed run, canonical key, and generation."""

    key_json = json.dumps(matching_key, ensure_ascii=False, separators=(",", ":"))
    key_digest = sha256(key_json.encode("utf-8")).hexdigest()
    return f"review_{field}_{fingerprint}_{generation}_{key_digest}"


def _callback_review_state(
    fingerprint: str, matching_key: tuple[str, ...], generation: int
) -> _ReviewRuntimeState | None:
    """Ignore obsolete callbacks; validate complete current ownership before edits."""

    runtime = st.session_state.get(_REVIEW_STATE_KEY)
    completed = st.session_state.get("completed")
    if runtime is None or completed is None:
        return None
    if not isinstance(runtime.binding, ReviewBinding):
        raise ReviewSessionError("active runtime has an invalid review binding")
    if runtime.binding.result_fingerprint != fingerprint or runtime.editor_generation != generation:
        return None
    _ReviewRuntimeState.snapshot(runtime)
    if runtime.binding.result is not completed[1]:
        raise ReviewSessionError("active review binding does not own the completed result")
    if matching_key not in runtime.reviews_by_key:
        return None
    return runtime


def _commit_review_disposition(
    fingerprint: str, matching_key: tuple[str, ...], generation: int
) -> None:
    """Commit only this field, retaining the authoritative note rather than a draft."""

    runtime = _callback_review_state(fingerprint, matching_key, generation)
    if runtime is None:
        return
    _retain_editor_selection(fingerprint, matching_key, generation)
    widget_key = _review_widget_key("disposition", fingerprint, matching_key, generation)
    current = runtime.reviews_by_key[matching_key]
    replacement = FindingReview(matching_key, st.session_state[widget_key], current.note)
    if replacement != current:
        runtime.reviews_by_key[matching_key] = replacement
        runtime.annotation_revision += 1
        _invalidate_review_downloads()


def _commit_review_note(fingerprint: str, matching_key: tuple[str, ...], generation: int) -> bool:
    """Validate a note draft without reading or committing a disposition widget."""

    runtime = _callback_review_state(fingerprint, matching_key, generation)
    if runtime is None:
        return False
    _retain_editor_selection(fingerprint, matching_key, generation)
    widget_key = _review_widget_key("note", fingerprint, matching_key, generation)
    candidate = st.session_state[widget_key]
    current = runtime.reviews_by_key[matching_key]
    try:
        replacement = FindingReview(matching_key, current.disposition, candidate)
    except (TypeError, ValueError) as exc:
        # Widget keys are cleaned up when their row is no longer rendered. Keep
        # invalid drafts separately so navigating away cannot erase corrections.
        st.session_state.setdefault(_REVIEW_NOTE_DRAFTS_KEY, {})[widget_key] = candidate
        st.session_state.setdefault(_REVIEW_NOTE_ERRORS_KEY, {})[widget_key] = (
            f"Analyst note: {exc}"
        )
        return False
    st.session_state.get(_REVIEW_NOTE_DRAFTS_KEY, {}).pop(widget_key, None)
    st.session_state.get(_REVIEW_NOTE_ERRORS_KEY, {}).pop(widget_key, None)
    if replacement != current:
        runtime.reviews_by_key[matching_key] = replacement
        runtime.annotation_revision += 1
        _invalidate_review_downloads()
    return True


def _commit_review_note_and_prepare(
    fingerprint: str, matching_key: tuple[str, ...], generation: int
) -> None:
    """Commit the form's submitted note before requesting a complete snapshot."""

    try:
        valid = _commit_review_note(fingerprint, matching_key, generation)
    except ReviewSessionError as exc:
        _invalidate_review_downloads()
        st.session_state[_REVIEW_PREPARE_ERROR_KEY] = f"Review state: {exc}"
        return
    if valid:
        _request_review_downloads()


def _retain_editor_selection(
    fingerprint: str, matching_key: tuple[str, ...], generation: int
) -> None:
    """Carry the represented row through a commit only in its existing table scope.

    A changed ordered visible population produces a different table key, so this
    cannot restore a positional selection onto a successor after disposition filtering.
    """

    selection = st.session_state.get(_REVIEW_EDITOR_SELECTION_KEY)
    if selection is not None and selection[:3] == (fingerprint, matching_key, generation):
        table_key, row_index = selection[3:]
        st.session_state[table_key] = {
            "selection": {"rows": [row_index], "columns": [], "cells": []}
        }


def _show_analyst_review(finding: ReconciliationFinding, runtime: _ReviewRuntimeState) -> None:
    """Display scoped editors before long evidence, preserving uncommitted invalid drafts."""

    review = runtime.reviews_by_key[finding.key]
    fingerprint = runtime.binding.result_fingerprint
    generation = runtime.editor_generation
    scope = (fingerprint, finding.key, generation)
    disposition_key = _review_widget_key("disposition", *scope)
    note_key = _review_widget_key("note", *scope)
    # Disposition follows committed state. Initialize the note only when absent:
    # unrelated reruns must not reset the form's still-unsubmitted frontend text.
    st.session_state[disposition_key] = review.disposition
    if note_key not in st.session_state:
        st.session_state[note_key] = st.session_state.get(_REVIEW_NOTE_DRAFTS_KEY, {}).get(
            note_key, review.note
        )
    st.subheader("Analyst review", anchor="analyst-review")
    st.caption(
        "Analyst review does not change the reconciliation category, financial delta, "
        "secondary evidence, or inferred-correspondence status."
    )
    st.selectbox(
        "Analyst disposition",
        tuple(ReviewDisposition),
        index=None,
        format_func=REVIEW_DISPOSITION_LABELS.__getitem__,
        key=disposition_key,
        on_change=_commit_review_disposition,
        args=scope,
    )
    with st.form(
        _review_widget_key("note_form", *scope), clear_on_submit=False, enter_to_submit=False
    ):
        st.caption(
            "Dispositions update immediately. Save note keeps your text in this tab. "
            "Prepare review downloads also saves the note and prepares the files. "
            "Use either before switching rows. Unsaved text stays out of reports."
        )
        st.text_area("Analyst note", value=None, key=note_key)
        save, prepare = st.columns(2)
        with save:
            saved = st.form_submit_button(
                "Save note",
                key=_review_widget_key("note_save", *scope),
                on_click=_commit_review_note,
                args=scope,
            )
        with prepare:
            prepared = st.form_submit_button(
                "Prepare review downloads",
                key=_review_widget_key("note_prepare", *scope),
                on_click=_commit_review_note_and_prepare,
                args=scope,
            )
    error = st.session_state.get(_REVIEW_NOTE_ERRORS_KEY, {}).get(note_key)
    if error is not None:
        st.error(error)
        st.caption(
            "This note was not saved. Existing prepared downloads still contain saved notes."
        )
    elif saved or prepared:
        st.caption("Note saved.")
        downloads = _current_prepared_review_downloads(runtime) if prepared else None
        if downloads is not None:
            if downloads.session_json is None:
                st.markdown("[Download your reviewed CSV](#review-session) · JSON unavailable")
            else:
                st.markdown("[Download your review files](#review-session)")


def _show_review_progress(session: ReviewSession) -> None:
    st.subheader("Review progress")
    metrics = (
        ("Review items", session.total),
        ("Unreviewed", session.unreviewed_count),
        ("Needs follow-up", session.needs_follow_up_count),
        ("Review complete", session.complete_count),
    )
    for column, (label, count) in zip(st.columns(4), metrics, strict=True):
        column.metric(label, str(count))
    st.caption(f"Reviewed: {session.reviewed_count} · Open review items: {session.open_count}")


def _clear_discovery_ui() -> None:
    for key in ("discovery_key_candidate", "discovery_amount_candidate"):
        st.session_state[key] = None
    st.session_state.pop("_discovery_notice", None)


def _reset_mapping(*, reset_discovery: bool = True) -> None:
    _clear_result()
    if reset_discovery:
        _clear_discovery_ui()
        # The previous Continue button does not represent the new files or sheet.
        st.session_state.pop("to_mapping", None)
        st.session_state.workflow = "Files"
        st.session_state.pop("_configuration_evidence", None)
        st.session_state.pop("_possible_key_differences", None)
    for key in list(st.session_state):
        if key.startswith(("map_", "norm_")):
            del st.session_state[key]
    st.session_state.key_count = 1
    st.session_state.comparison_count = 0
    # Deletion alone does not send a reset to an existing keyed frontend widget.
    # Explicit assignments synchronize surviving controls and prevent old browser
    # values from becoming a partially restored configuration on the next rerun.
    for key in ("map_key_a_0", "map_key_b_0", "map_amount_a", "map_amount_b"):
        st.session_state[key] = None
    for name in NORMALIZATION_LABELS:
        st.session_state[f"norm_{name}_0"] = False


def _change_key_count(change: int) -> None:
    st.session_state.key_count += change
    if change < 0:
        for side in ("a", "b"):
            st.session_state.pop(f"map_key_{side}_{st.session_state.key_count}", None)
    else:
        for side in ("a", "b"):
            st.session_state[f"map_key_{side}_{st.session_state.key_count - 1}"] = None
    index = st.session_state.key_count if change < 0 else st.session_state.key_count - 1
    for name in NORMALIZATION_LABELS:
        if change < 0:
            st.session_state.pop(f"norm_{name}_{index}", None)
        else:
            st.session_state[f"norm_{name}_{index}"] = False
    _clear_result()


def _change_comparison_count(change: int) -> None:
    previous = st.session_state.comparison_count
    count = max(0, previous + change)
    st.session_state.comparison_count = count
    # Clear both removed and newly added slots so selections cannot resurrect.
    for index in range(min(previous, count), max(previous, count)):
        for side in ("a", "b"):
            key = f"map_comparison_{side}_{index}"
            if change < 0:
                st.session_state.pop(key, None)
            else:
                st.session_state[key] = None
    _clear_result()


@dataclass(frozen=True)
class _Input:
    name: str
    data: bytes
    columns: tuple[str, ...]
    input_format: Literal["csv", "xlsx"]
    discovery: DiscoverySnapshot
    worksheet: str | None = None
    text: str | None = None
    is_sample: bool = False

    @property
    def label(self) -> str:
        return (
            self.name if self.worksheet is None else f"{self.name} — worksheet {self.worksheet!r}"
        )


def _discovery_identity(
    source: Source, data: bytes, input_format: Literal["csv", "xlsx"], worksheet: str | None
) -> tuple[Source, bytes, str, str | None]:
    # Built-in tuple equality survives app.py being executed again on each rerun.
    return source, data, input_format, worksheet


@dataclass(frozen=True, slots=True)
class _DiscoverySourceCache:
    identity: tuple[Source, bytes, str, str | None]
    snapshot: DiscoverySnapshot
    text: str | None


@dataclass(frozen=True, slots=True)
class _DiscoveryPairCache:
    identity: tuple[tuple[Source, bytes, str, str | None], ...]
    keys: KeySuggestionResult
    amounts: AmountSuggestionResult


def _cached_discovery(
    source: Source, data: bytes, input_format: Literal["csv", "xlsx"], worksheet: str | None
) -> _DiscoverySourceCache:
    identity = _discovery_identity(source, data, input_format, worksheet)
    cache_key = f"_discovery_source_{source.value}"
    cached = st.session_state.get(cache_key)
    if cached is not None and cached.identity == identity:
        return cached
    # Drop the previous side even if the new input cannot be discovered.
    st.session_state.pop(cache_key, None)
    text = decode_upload(data, source=source) if input_format == "csv" else None
    snapshot = (
        discover_csv(text, source=source)
        if input_format == "csv"
        else discover_xlsx(data, source=source, worksheet=worksheet)
    )
    cached = _DiscoverySourceCache(identity, snapshot, text)
    st.session_state[cache_key] = cached
    return cached


# Both rankers examine every A × B column pair and retain complete leading ties.
# Limit automatic UI work before ranking, even when the expander is collapsed.
_MAX_AUTOMATIC_COLUMN_PAIRS = 1_024


def _cached_suggestions(file_a: _Input, file_b: _Input) -> _DiscoveryPairCache | None:
    if len(file_a.columns) * len(file_b.columns) > _MAX_AUTOMATIC_COLUMN_PAIRS:
        _clear_discovery_ui()
        st.session_state.pop("_discovery_pair", None)
        return None
    identity = tuple(
        _discovery_identity(
            file.discovery.profile.source, file.data, file.input_format, file.worksheet
        )
        for file in (file_a, file_b)
    )
    cached = st.session_state.get("_discovery_pair")
    if cached is not None and cached.identity == identity:
        return cached
    _clear_discovery_ui()
    st.session_state.pop("_discovery_pair", None)
    cached = _DiscoveryPairCache(
        identity,
        suggest_key_mappings(file_a.discovery, file_b.discovery, max_suggestions=8),
        suggest_amount_mappings(file_a.discovery, file_b.discovery, max_suggestions=8),
    )
    st.session_state["_discovery_pair"] = cached
    return cached


# Keep the three-row walkthrough available in an installed wheel too. Tests
# compare these text fixtures against the downloadable sample_data CSVs.
_SAMPLE_CSV = {
    Source.A: (
        b"Vendor ID,Invoice Number,Invoice Amount\nV001,1042,1250\nV002,1043,800\nV003,1044,500\n"
    ),
    Source.B: b"Supplier,Invoice Ref,Gross Amount\nV001,1042,1205\nV002,1043,800\nV004,1045,300\n",
}
_SAMPLE_MAPPING = ColumnMapping(
    (("Vendor ID", "Supplier"), ("Invoice Number", "Invoice Ref")),
    "Invoice Amount",
    "Gross Amount",
)


def _switch_sample() -> None:
    _reset_mapping()
    for source in Source:
        st.session_state.pop(f"_discovery_sheets_{source.value}", None)
        st.session_state.pop(f"_discovery_source_{source.value}", None)
    st.session_state.pop("_discovery_pair", None)
    st.session_state.reconciliation_mode = ReconciliationMode.UNIQUE
    st.session_state.amount_tolerance = "0"
    st.session_state.pop("profile_upload", None)


def _choose_file(source: Source, *, sample: bool = False) -> _Input | None:
    st.subheader(f"File {source.value}")
    if sample:
        data = _SAMPLE_CSV[source]
        cached = _cached_discovery(source, data, "csv", None)
        columns = tuple(column.name for column in cached.snapshot.profile.columns)
        name = f"file_{source.value.lower()}.csv"
        st.caption(f"{name} · 3 synthetic invoices")
        st.code(cached.text, language=None)
        return _Input(name, data, columns, "csv", cached.snapshot, text=cached.text, is_sample=True)
    upload = st.file_uploader(
        f"File {source.value} CSV or XLSX",
        type=["csv", "xlsx"],
        key=f"upload_{source.value}",
        on_change=_reset_mapping,
        label_visibility="collapsed",
    )
    if upload is None:
        # Replacing a browser upload briefly removes its old file before the new
        # bytes arrive. Keep the bounded memo inert while no input is available;
        # its identity is checked again before any evidence can be displayed.
        return None
    st.text(upload.name)
    data = upload.getvalue()
    suffix = Path(upload.name).suffix.lower()
    worksheet = None
    text = None
    try:
        if suffix == ".csv":
            input_format = "csv"
            st.caption("Detected file type: CSV")
            st.session_state.pop(f"_discovery_sheets_{source.value}", None)
        elif suffix == ".xlsx":
            input_format = "xlsx"
            st.caption("Detected file type: XLSX")
            sheets_key = f"_discovery_sheets_{source.value}"
            sheet_cache = st.session_state.get(sheets_key)
            workbook_changed = sheet_cache is None or sheet_cache[0] != data
            if workbook_changed:
                st.session_state.pop(sheets_key, None)
                sheet_cache = (data, inspect_xlsx_sheets(data, source=source))
                st.session_state[sheets_key] = sheet_cache
            sheets = sheet_cache[1]
            sheet_key = f"sheet_{source.value}_{sha256(data).hexdigest()}"
            default_sheet = sheets[0] if len(sheets) == 1 else None
            cached_source = st.session_state.get(f"_discovery_source_{source.value}")
            if (
                not workbook_changed
                and cached_source is not None
                and cached_source.identity[:3] == (source, data, "xlsx")
            ):
                # Widget cleanup during an absent-upload run may remove the key.
                # Recover only the last explicitly selected, same-content sheet.
                default_sheet = cached_source.identity[3]
            selected_sheet = (
                default_sheet
                if workbook_changed
                else st.session_state.get(sheet_key, default_sheet)
            )
            # Keep role/content identity across renames, but explicitly synchronize
            # the retained selection even if the uploader remounts the frontend.
            # New bytes must not resurrect a historical multi-sheet selection.
            st.session_state[sheet_key] = selected_sheet if selected_sheet in sheets else None
            worksheet = st.selectbox(
                f"File {source.value} worksheet",
                sheets,
                index=0 if len(sheets) == 1 else None,
                key=sheet_key,
                placeholder="Choose a worksheet",
                on_change=_reset_mapping,
                help="A single worksheet is selected automatically. "
                "For multiple worksheets, choose explicitly. "
                "Hidden worksheets are included.",
            )
            if worksheet is None:
                st.session_state.pop(f"_discovery_source_{source.value}", None)
                st.info(f"Choose a worksheet for File {source.value} to detect its columns.")
                return None
        else:
            raise IngestionError(source, "upload a .csv or .xlsx file")
        cached = _cached_discovery(source, data, input_format, worksheet)
        columns = tuple(column.name for column in cached.snapshot.profile.columns)
        text = cached.text
    except IngestionError as exc:
        st.session_state.pop(f"_discovery_source_{source.value}", None)
        st.error(str(exc))
        return None
    st.caption(f"{cached.snapshot.profile.row_count:,} rows · {len(columns):,} columns")
    with st.expander("Detected columns"):
        st.text(" | ".join(columns))
    return _Input(upload.name, data, columns, input_format, cached.snapshot, worksheet, text)


def _profile_rows(snapshot: DiscoverySnapshot) -> list[dict[str, str | int]]:
    return [
        {
            "Column": column.name,
            "Blank rows": column.blank_count,
            "Distinct nonblank evidence": column.distinct_evidence_count,
            "Key-eligible rows": column.key_eligible_count,
            "Distinct baseline keys": column.distinct_key_count,
            "Duplicate excess": column.duplicate_excess_count,
            "Amount-parseable rows": column.amount_parseable_count,
            "Candidate amount total": (
                display_amount(column.amount_total) if column.amount_total is not None else "—"
            ),
        }
        for column in snapshot.profile.columns
    ]


def _key_candidate_label(suggestion: KeyMappingSuggestion) -> str:
    return " / ".join(f"{name_a} ↔ {name_b}" for name_a, name_b in suggestion.key_pairs)


def _header_evidence(headers: tuple[HeaderCompatibility, ...]) -> str:
    exact = sum(
        bool(header.normalized_a) and bool(header.normalized_b) and header.exact_normalized_match
        for header in headers
    )
    shared = " / ".join(
        ", ".join(header.shared_tokens) if header.shared_tokens else "—" for header in headers
    )
    return f"Nonempty exact component matches: {exact}; shared tokens: {shared}"


def _key_candidate_rows(result: KeySuggestionResult) -> list[dict[str, str | int]]:
    rows = []
    for number, suggestion in enumerate(result.suggestions, start=1):
        facts = suggestion.compatibility
        rows.append(
            {
                "Candidate": number,
                "Key mapping": _key_candidate_label(suggestion),
                "Cardinality": len(suggestion.key_pairs),
                "Eligible A / total A": f"{facts.eligible_row_count_a} / {facts.row_count_a}",
                "Eligible B / total B": f"{facts.eligible_row_count_b} / {facts.row_count_b}",
                "Overlap rows A / eligible A": (
                    f"{facts.overlap_row_count_a} / {facts.eligible_row_count_a}"
                ),
                "Overlap rows B / eligible B": (
                    f"{facts.overlap_row_count_b} / {facts.eligible_row_count_b}"
                ),
                "Distinct overlapping keys": facts.overlap_distinct_count,
                "Duplicate excess A": facts.duplicate_excess_count_a,
                "Duplicate excess B": facts.duplicate_excess_count_b,
                "Header evidence": _header_evidence(suggestion.headers),
            }
        )
    return rows


def _amount_candidate_rows(result: AmountSuggestionResult) -> list[dict[str, str | int]]:
    rows = []
    for number, suggestion in enumerate(result.suggestions, start=1):
        facts = suggestion.compatibility
        rows.append(
            {
                "Candidate": number,
                "File A column": suggestion.column_a,
                "File B column": suggestion.column_b,
                "Parseable A / total A": f"{facts.parseable_count_a} / {facts.row_count_a}",
                "Parseable B / total B": f"{facts.parseable_count_b} / {facts.row_count_b}",
                "Candidate total A": display_amount(facts.total_a),
                "Candidate total B": display_amount(facts.total_b),
                "A - B control difference": display_amount(facts.control_difference, signed=True),
                "Header evidence": _header_evidence((suggestion.header,)),
            }
        )
    return rows


def _apply_key_suggestion(suggestion: KeyMappingSuggestion) -> None:
    count = st.session_state.get("key_count", 1)
    current = tuple(
        (st.session_state.get(f"map_key_a_{index}"), st.session_state.get(f"map_key_b_{index}"))
        for index in range(count)
    )
    changed = current != suggestion.key_pairs or any(
        st.session_state.get(f"norm_{name}_{index}", False)
        for index in range(count)
        for name in NORMALIZATION_LABELS
    )
    for key in list(st.session_state):
        if key.startswith(("map_key_", "norm_")):
            del st.session_state[key]
    st.session_state.key_count = len(suggestion.key_pairs)
    for index, (name_a, name_b) in enumerate(suggestion.key_pairs):
        st.session_state[f"map_key_a_{index}"] = name_a
        st.session_state[f"map_key_b_{index}"] = name_b
        for name in NORMALIZATION_LABELS:
            st.session_state[f"norm_{name}_{index}"] = False
    if changed:
        _clear_result()
    st.session_state["_discovery_notice"] = (
        "Key mapping candidate applied. Review or edit it before running reconciliation."
    )


def _apply_amount_suggestion(suggestion: AmountMappingSuggestion) -> None:
    current = st.session_state.get("map_amount_a"), st.session_state.get("map_amount_b")
    st.session_state.map_amount_a = suggestion.column_a
    st.session_state.map_amount_b = suggestion.column_b
    if current != (suggestion.column_a, suggestion.column_b):
        _clear_result()
    st.session_state["_discovery_notice"] = (
        "Amount mapping candidate applied. Review or edit it before running reconciliation."
    )


def _show_discovery(file_a: _Input, file_b: _Input, bundle: _DiscoveryPairCache | None) -> None:
    st.subheader("Discovery — advisory")
    if bundle is not None:
        st.caption(
            "TallyDiff profiles the uploaded data and ranks mapping candidates using deterministic "
            "evidence. Suggestions are not accounting decisions and are never applied "
            "automatically."
        )
    st.caption(
        "A candidate amount total is available only when every row parses under amount semantics. "
        "This does not establish that the column is an amount field. — means unavailable."
    )
    for file in (file_a, file_b):
        profile = file.discovery.profile
        with st.expander(f"File {profile.source.value} column profile"):
            st.caption(
                f"File {profile.source.value}: {profile.row_count} rows · "
                f"{len(profile.columns)} columns"
            )
            st.table(_profile_rows(file.discovery))

    if bundle is None:
        return
    keys = bundle.keys
    st.subheader("Key mapping candidates")
    if keys.leading_count == 1:
        st.caption(
            "One candidate leads under the deterministic discovery evidence. "
            "This is not proof that it is the correct mapping."
        )
    elif keys.leading_count > 1:
        st.caption(
            f"{keys.leading_count} candidates are tied for the strongest discovery evidence. "
            "Their displayed order within the tie is deterministic only."
        )
    st.caption(
        f"{keys.evaluated_single_count} single-column candidates evaluated · "
        f"{keys.evaluated_composite_count} two-column candidates evaluated. "
        "Two-field discovery is intentionally bounded."
    )
    if keys.composite_search_truncated:
        st.warning(
            "The bounded two-field search was truncated by the discovery tie/evaluation policy."
        )
    with st.expander("Key candidate evidence"):
        st.table(_key_candidate_rows(keys))
    key_index = st.selectbox(
        "Key mapping candidate",
        range(len(keys.suggestions)),
        index=None,
        key="discovery_key_candidate",
        placeholder="Choose a key mapping candidate",
        format_func=lambda index: f"{index + 1}. {_key_candidate_label(keys.suggestions[index])}",
    )
    if (
        st.button("Use selected key mapping", key="discovery_apply_key", disabled=key_index is None)
        and key_index is not None
        and 0 <= key_index < len(keys.suggestions)
    ):
        _apply_key_suggestion(keys.suggestions[key_index])

    amounts = bundle.amounts
    st.subheader("Amount mapping candidates")
    st.caption(
        "Candidate totals and control differences are factual diagnostics and do not "
        "affect suggestion ordering."
    )
    st.caption(f"{amounts.evaluated_count} amount column pairs evaluated.")
    if amounts.leading_count == 1:
        st.caption(
            "One candidate leads under the limited header evidence. "
            "This is not proof of amount semantics."
        )
    elif amounts.leading_count > 1:
        st.caption(
            f"{amounts.leading_count} candidates are tied for the strongest amount header evidence."
            " Their displayed order within the tie is deterministic only."
        )
    if amounts.suggestions:
        with st.expander("Amount candidate evidence"):
            st.table(_amount_candidate_rows(amounts))
    else:
        st.info(
            "No fully runnable amount mapping candidates. You can still choose columns manually."
        )
    amount_index = st.selectbox(
        "Amount mapping candidate",
        range(len(amounts.suggestions)),
        index=None,
        key="discovery_amount_candidate",
        placeholder="Choose an amount mapping candidate",
        disabled=not amounts.suggestions,
        format_func=lambda index: (
            f"{index + 1}. {amounts.suggestions[index].column_a} ↔ "
            f"{amounts.suggestions[index].column_b}"
        ),
    )
    if (
        st.button(
            "Use selected amount mapping",
            key="discovery_apply_amount",
            disabled=amount_index is None,
        )
        and amount_index is not None
        and 0 <= amount_index < len(amounts.suggestions)
    ):
        _apply_amount_suggestion(amounts.suggestions[amount_index])
    notice = st.session_state.pop("_discovery_notice", None)
    if notice is not None:
        st.success(notice)


def _profile_controls(columns_a: tuple[str, ...], columns_b: tuple[str, ...]) -> None:
    st.subheader("Mapping profile")
    st.caption(
        "Reuse column mappings, secondary comparisons, amount tolerance, reconciliation mode, "
        "and key normalization "
        "with a local JSON profile (up to 8 MiB). "
        "Profiles contain no uploaded records or reconciliation results."
    )
    upload = st.file_uploader("Mapping profile JSON", type=["json"], key="profile_upload")
    if st.button("Apply profile", key="apply_profile", disabled=upload is None):
        try:
            profile = load_mapping_profile(upload.getvalue())
            profile.validate_columns(columns_a, columns_b)
        except ProfileError as exc:
            st.error(str(exc))
        else:
            # These widgets have not been instantiated on this run. Validate everything
            # before replacing any state, so failed application cannot partially apply.
            _reset_mapping(reset_discovery=False)
            st.session_state.key_count = len(profile.mapping.key_pairs)
            for index, (a, b) in enumerate(profile.mapping.key_pairs):
                st.session_state[f"map_key_a_{index}"] = a
                st.session_state[f"map_key_b_{index}"] = b
                rules = (
                    profile.key_normalization.component_rules[index]
                    if profile.key_normalization is not None
                    else KeyNormalizationRules()
                )
                for name in NORMALIZATION_LABELS:
                    st.session_state[f"norm_{name}_{index}"] = getattr(rules, name)
            st.session_state.comparison_count = len(profile.mapping.comparison_fields)
            for index, comparison in enumerate(profile.mapping.comparison_fields):
                st.session_state[f"map_comparison_a_{index}"] = comparison.file_a
                st.session_state[f"map_comparison_b_{index}"] = comparison.file_b
            st.session_state.map_amount_a = profile.mapping.amount_a
            st.session_state.map_amount_b = profile.mapping.amount_b
            st.session_state.amount_tolerance = format(profile.amount_tolerance, "f")
            st.session_state.reconciliation_mode = profile.reconciliation_mode
            st.session_state.profile_notice = True
            st.rerun()
    if st.session_state.pop("profile_notice", False):
        st.success("Mapping profile applied. You can still edit any configuration value.")


def _map_columns(columns_a: tuple[str, ...], columns_b: tuple[str, ...]) -> ColumnMapping:
    st.subheader("Matching keys")
    st.caption(
        "Pair the columns that identify a record. Add fields to match on several values together."
    )
    pairs = []
    for index in range(st.session_state.key_count):
        left, right = st.columns(2)
        with left:
            a = st.selectbox(
                f"File A key field {index + 1}",
                columns_a,
                index=None,
                key=f"map_key_a_{index}",
                placeholder="Choose a column",
            )
        with right:
            b = st.selectbox(
                f"File B key field {index + 1}",
                columns_b,
                index=None,
                key=f"map_key_b_{index}",
                placeholder="Choose a column",
            )
        pairs.append((a, b))
        enabled = sum(
            st.session_state.get(f"norm_{name}_{index}", False) for name in NORMALIZATION_LABELS
        )
        status = f"{enabled} active" if enabled else "off"
        with st.expander(f"Key {index + 1} normalization · {status}", key=f"rules_{index}"):
            st.caption("Optional rules for this key pair only; apply equally to File A and File B.")
            st.caption(
                "Enabled rules always run in this fixed order: casefold → collapse whitespace → "
                "remove punctuation → strip leading zeros from ASCII digit-only values. "
                "Punctuation removal can expose digits to zero stripping: "
                "-001 → 1 when both rules are enabled."
            )
            rule_columns = st.columns(2)
            for rule_index, (name, label) in enumerate(NORMALIZATION_LABELS.items()):
                with rule_columns[rule_index % 2]:
                    st.checkbox(
                        label,
                        value=False,
                        key=f"norm_{name}_{index}",
                        help=_NORMALIZATION_HELP[name],
                        on_change=_clear_result,
                    )
    add, remove = st.columns(2)
    add.button(
        "+ Add key field",
        key="add_key",
        on_click=_change_key_count,
        args=(1,),
        disabled=st.session_state.key_count >= min(len(columns_a), len(columns_b)),
    )
    remove.button(
        "Remove last key field",
        key="remove_key",
        on_click=_change_key_count,
        args=(-1,),
        disabled=st.session_state.key_count == 1,
    )
    st.subheader("Amounts")
    left, right = st.columns(2)
    with left:
        amount_a = st.selectbox(
            "File A amount field",
            columns_a,
            index=None,
            key="map_amount_a",
            placeholder="Choose an amount column",
        )
    with right:
        amount_b = st.selectbox(
            "File B amount field",
            columns_b,
            index=None,
            key="map_amount_b",
            placeholder="Choose an amount column",
        )
    count = st.session_state.comparison_count
    with st.expander(f"Secondary comparison fields · {count} configured", key="secondary_options"):
        comparisons = _map_comparisons(columns_a, columns_b, amount_a, amount_b, count)
    return ColumnMapping(tuple(pairs), amount_a, amount_b, comparison_fields=comparisons)


def _map_comparisons(
    columns_a: tuple[str, ...],
    columns_b: tuple[str, ...],
    amount_a: str | None,
    amount_b: str | None,
    count: int,
) -> tuple[ComparisonFieldMapping, ...]:
    st.caption(
        "Compare additional fields after records are matched. "
        "Each numbered pair maps a File A column ↔ a File B column. "
        "Differences require review but do not change the financial delta."
    )
    if count == 0:
        st.caption("No secondary comparison fields configured.")
    # Snapshot every selection before rendering: earlier pairs must also exclude
    # selections in later pairs, while preserving their own value on conflicts.
    selections = {
        side: [st.session_state.get(f"map_comparison_{side}_{index}") for index in range(count)]
        for side in ("a", "b")
    }
    comparisons = []
    for index in range(count):
        values = []
        for column, side, columns, amount in zip(
            st.columns(2), ("a", "b"), (columns_a, columns_b), (amount_a, amount_b), strict=True
        ):
            current = selections[side][index]
            others = {value for other, value in enumerate(selections[side]) if other != index}
            options = [
                name
                for name in columns
                if name == current or (name != amount and name not in others)
            ]
            if current is not None and current not in options:
                options.append(current)
            with column:
                values.append(
                    st.selectbox(
                        f"File {side.upper()} comparison field {index + 1}",
                        options,
                        index=None,
                        key=f"map_comparison_{side}_{index}",
                        placeholder="Choose a comparison column",
                        on_change=_clear_result,
                    )
                )
        comparisons.append(ComparisonFieldMapping(*values))
    add, remove = st.columns(2)
    add.button(
        "+ Add comparison field",
        key="add_comparison",
        on_click=_change_comparison_count,
        args=(1,),
        disabled=count >= max(0, min(len(columns_a), len(columns_b)) - 1),
    )
    remove.button(
        "Remove last comparison field",
        key="remove_comparison",
        on_click=_change_comparison_count,
        args=(-1,),
        disabled=count == 0,
    )
    return tuple(comparisons)


def _normalization_config() -> KeyNormalizationConfig | None:
    component_rules = tuple(
        KeyNormalizationRules(
            **{name: st.session_state[f"norm_{name}_{index}"] for name in NORMALIZATION_LABELS}
        )
        for index in range(st.session_state.key_count)
    )
    if not any(getattr(rules, name) for rules in component_rules for name in NORMALIZATION_LABELS):
        return None
    return KeyNormalizationConfig(component_rules)


@dataclass(frozen=True, slots=True)
class _ConfigurationEvidence:
    identity: tuple[object, ...]
    key: KeyCompatibility
    amount: AmountCompatibility


def _cached_configuration_evidence(
    file_a: _Input, file_b: _Input, mapping: ColumnMapping
) -> _ConfigurationEvidence | None:
    if mapping.problem(file_a.columns, file_b.columns) is not None:
        st.session_state.pop("_configuration_evidence", None)
        return None
    identity = (
        _discovery_identity(Source.A, file_a.data, file_a.input_format, file_a.worksheet),
        _discovery_identity(Source.B, file_b.data, file_b.input_format, file_b.worksheet),
        mapping.key_pairs,
        mapping.amount_a,
        mapping.amount_b,
    )
    cached = st.session_state.get("_configuration_evidence")
    if cached is not None and cached.identity == identity:
        return cached
    st.session_state.pop("_configuration_evidence", None)
    cached = _ConfigurationEvidence(
        identity,
        compare_key_mapping(file_a.discovery, file_b.discovery, key_pairs=mapping.key_pairs),
        compare_amount_columns(
            file_a.discovery, file_b.discovery, column_a=mapping.amount_a, column_b=mapping.amount_b
        ),
    )
    st.session_state["_configuration_evidence"] = cached
    return cached


def _configuration_warnings(
    key: KeyCompatibility, amount: AmountCompatibility, mode: ReconciliationMode
) -> tuple[str, ...]:
    """Apply advisory integer thresholds to existing baseline facts, without ingestion."""

    warnings = []
    sides = (
        ("A", key.eligible_row_count_a, key.row_count_a),
        ("B", key.eligible_row_count_b, key.row_count_b),
    )
    for side, eligible, total in sides:
        if total > 0 and eligible == 0:
            warnings.append(
                f"File {side} has no eligible baseline key rows under the selected key "
                f"({eligible} / {total} rows)."
            )
    if key.eligible_row_count_a > 0 and key.eligible_row_count_b > 0:
        if key.overlap_distinct_count == 0:
            warnings.append(
                "The selected keys have no exact baseline overlap. This may indicate an "
                "unsuitable mapping or genuinely nonoverlapping source populations; "
                "it is not proof that the mapping is wrong."
            )
        elif (
            key.overlap_row_count_a * 10 < key.eligible_row_count_a
            and key.overlap_row_count_b * 10 < key.eligible_row_count_b
        ):
            warnings.append(
                "The selected keys have very low baseline overlap: "
                f"File A {key.overlap_row_count_a} / {key.eligible_row_count_a} eligible rows; "
                f"File B {key.overlap_row_count_b} / {key.eligible_row_count_b} eligible rows. "
                "Both are below 10%. Partial source overlap can be legitimate."
            )
    for side, eligible, total in sides:
        if total > 0 and eligible * 10 < total * 9:
            warnings.append(
                f"File {side} has poor baseline key eligibility: {eligible} / {total} rows "
                "are eligible under the selected key (below 90%)."
            )
    if mode is ReconciliationMode.UNIQUE and (
        key.duplicate_excess_count_a > 0 or key.duplicate_excess_count_b > 0
    ):
        warnings.append(
            "In Unique records mode, duplicate keys may produce ambiguous findings requiring "
            f"review. Baseline duplicate excess: File A {key.duplicate_excess_count_a}; "
            f"File B {key.duplicate_excess_count_b}. "
            "This does not establish that a different reconciliation mode is appropriate."
        )
    for side, parseable, total in (
        ("A", amount.parseable_count_a, amount.row_count_a),
        ("B", amount.parseable_count_b, amount.row_count_b),
    ):
        if parseable < total:
            warnings.append(
                f"File {side}'s selected amount column contains values incompatible with amount "
                f"parsing: {parseable} / {total} rows parse. "
                "Existing ingestion validation may reject this configuration during Run."
            )
    return tuple(warnings)


def _show_configuration_diagnostics(
    file_a: _Input,
    file_b: _Input,
    mapping: ColumnMapping,
    mode: ReconciliationMode,
    key_normalization: KeyNormalizationConfig | None,
) -> None:
    evidence = _cached_configuration_evidence(file_a, file_b, mapping)
    if evidence is None:
        st.session_state.pop("_possible_key_differences", None)
        return
    key, amount = evidence.key, evidence.amount
    st.subheader("Configuration diagnostics — advisory")
    with st.expander("Key overlap, duplicate counts and amount coverage"):
        st.caption(
            "These counts describe the selected mapping using baseline key values before optional "
            "normalization. They are independent of reconciliation mode and amount tolerance."
        )
        if key_normalization is not None:
            st.caption(
                "Normalization is enabled. Overlap and duplication diagnostics reflect baseline "
                "values and may differ from reconciliation outcomes. "
                "Zero baseline overlap does not guarantee zero final matches."
            )
        st.markdown("**Selected key mapping**")
        st.table(
            [
                {
                    "Key mapping": " / ".join(f"{a} ↔ {b}" for a, b in key.key_pairs),
                    "Eligible A / total A": f"{key.eligible_row_count_a} / {key.row_count_a}",
                    "Eligible B / total B": f"{key.eligible_row_count_b} / {key.row_count_b}",
                    "Overlap rows A / eligible A": (
                        f"{key.overlap_row_count_a} / {key.eligible_row_count_a}"
                    ),
                    "Overlap rows B / eligible B": (
                        f"{key.overlap_row_count_b} / {key.eligible_row_count_b}"
                    ),
                    "Distinct overlapping keys": key.overlap_distinct_count,
                    "Duplicate excess A": key.duplicate_excess_count_a,
                    "Duplicate excess B": key.duplicate_excess_count_b,
                }
            ]
        )
        st.caption(
            "Duplicate excess counts eligible rows beyond one per distinct baseline key; "
            "it is not the number of distinct duplicated keys."
        )
        st.markdown("**Selected amount mapping**")
        st.table(
            [
                {
                    "File A column": amount.column_a,
                    "File B column": amount.column_b,
                    "Parseable A / total A": f"{amount.parseable_count_a} / {amount.row_count_a}",
                    "Parseable B / total B": f"{amount.parseable_count_b} / {amount.row_count_b}",
                }
            ]
        )
    warnings = _configuration_warnings(key, amount, mode)
    for warning in warnings:
        st.warning(warning)
    if not warnings:
        st.caption("No baseline warnings were detected. This does not verify the mapping.")
    with st.expander("Inspect possible key differences"):
        _show_possible_key_differences(file_a, file_b, mapping, key_normalization)


@dataclass(frozen=True, slots=True)
class _PossibleKeyDifferenceCache:
    identity: tuple[object, ...]
    result: PossibleKeyDifferenceResult


def _possible_key_difference_identity(
    file_a: _Input, file_b: _Input, mapping: ColumnMapping
) -> tuple[object, ...] | None:
    if mapping.problem(file_a.columns, file_b.columns) is not None or len(mapping.key_pairs) < 2:
        return None
    return (
        _discovery_identity(Source.A, file_a.data, file_a.input_format, file_a.worksheet),
        _discovery_identity(Source.B, file_b.data, file_b.input_format, file_b.worksheet),
        mapping.key_pairs,
    )


def _current_possible_key_differences(
    file_a: _Input, file_b: _Input, mapping: ColumnMapping
) -> _PossibleKeyDifferenceCache | None:
    """Read or evict the current request without ever starting a search."""

    identity = _possible_key_difference_identity(file_a, file_b, mapping)
    cached = st.session_state.get("_possible_key_differences")
    if identity is None or (cached is not None and cached.identity != identity):
        st.session_state.pop("_possible_key_differences", None)
        return None
    return cached


def _inspect_possible_key_differences(
    file_a: _Input, file_b: _Input, mapping: ColumnMapping
) -> _PossibleKeyDifferenceCache | None:
    cached = _current_possible_key_differences(file_a, file_b, mapping)
    if cached is not None:
        return cached
    identity = _possible_key_difference_identity(file_a, file_b, mapping)
    if identity is None:
        return None
    cached = _PossibleKeyDifferenceCache(
        identity,
        find_possible_key_differences(
            file_a.discovery, file_b.discovery, key_pairs=mapping.key_pairs
        ),
    )
    st.session_state["_possible_key_differences"] = cached
    return cached


def _possible_key_difference_rows(result: PossibleKeyDifferenceResult) -> list[dict[str, str]]:
    return [
        {
            "File A baseline key": json.dumps(candidate.key_a, ensure_ascii=False),
            "File B baseline key": json.dumps(candidate.key_b, ensure_ascii=False),
            "Differing key component": (
                f"{candidate.component_index + 1}: {candidate.column_a} ↔ {candidate.column_b}"
            ),
            "Exact shared-component evidence": json.dumps(
                [
                    {"component": index + 1, "column_a": a, "column_b": b, "value": value}
                    for index, ((a, b), value) in enumerate(
                        zip(result.key_pairs, candidate.key_a, strict=True)
                    )
                    if index != candidate.component_index
                ],
                ensure_ascii=False,
            ),
        }
        for candidate in result.candidates
    ]


def _show_possible_key_differences(
    file_a: _Input,
    file_b: _Input,
    mapping: ColumnMapping,
    key_normalization: KeyNormalizationConfig | None,
) -> None:
    cached = _current_possible_key_differences(file_a, file_b, mapping)
    if mapping.problem(file_a.columns, file_b.columns) is not None:
        return
    st.markdown("#### Possible key differences — advisory")
    if len(mapping.key_pairs) < 2:
        st.caption(
            "This diagnostic requires a composite key with at least two selected components."
        )
        return
    st.caption(
        "These are possible key differences, not verified matches. Agreement on the other "
        "selected components does not establish that the records represent the same transaction."
    )
    st.caption(
        "Only complete unmatched baseline keys occurring exactly once in their source can be "
        "displayed. Repeated baseline keys are excluded from display, remain in the original "
        "source evidence, and can suppress ambiguous relationships."
    )
    st.caption(
        f"Search limits: {MAX_KEY_DIFFERENCE_ROWS:,} rows per file, "
        f"{MAX_KEY_DIFFERENCE_SIGNATURE_ENTRIES:,} combined signature entries, and "
        f"{MAX_KEY_DIFFERENCE_CANDIDATES} displayed pairs."
    )
    if key_normalization is not None:
        st.caption(
            "These diagnostics use baseline values before normalization and may not reflect "
            "final reconciliation behavior."
        )
    if st.button("Inspect possible key differences", key="inspect_possible_key_differences"):
        cached = _inspect_possible_key_differences(file_a, file_b, mapping)
    if cached is None:
        return
    result = cached.result
    if not result.evaluated:
        reasons = {
            "requires_composite_key": "at least two key components are required",
            "source_row_limit": f"a source exceeds {MAX_KEY_DIFFERENCE_ROWS:,} rows",
            "signature_entry_limit": (
                f"more than {MAX_KEY_DIFFERENCE_SIGNATURE_ENTRIES:,} combined signature entries "
                "would be required"
            ),
        }
        st.info(
            "Possible-key-difference diagnostic was not evaluated: "
            f"{reasons.get(result.skip_reason, result.skip_reason)}."
        )
        return
    if result.ambiguity_suppressed:
        st.caption("Cross-file signature ambiguity suppressed possible candidates.")
    if not result.candidates:
        st.info(
            "No qualifying possible key differences were identified. "
            "This does not verify the data or selected mapping."
        )
        return
    if result.display_truncated:
        st.caption(
            f"Showing the first {len(result.candidates)} of {result.total_candidate_count} "
            "qualifying possible key differences; the display is truncated."
        )
    else:
        st.caption(
            f"{result.total_candidate_count} qualifying possible key differences identified."
        )
    st.caption(
        "Keys are shown as JSON arrays; quoting and escapes preserve their exact baseline strings."
    )
    rows = _possible_key_difference_rows(result)
    st.dataframe(
        rows,
        hide_index=True,
        width="stretch",
        column_config={column: st.column_config.TextColumn() for column in rows[0]},
        key="possible_key_differences_table",
    )


def _show_evidence(rows: tuple[SourceRecord, ...], source: Source) -> None:
    st.subheader(f"File {source.value} evidence")
    if not rows:
        st.info(f"No File {source.value} records for this key.")
    for row in rows:
        with st.container(border=True):
            st.caption(f"Source record {row.source_row}")
            st.dataframe(evidence_rows(row), hide_index=True, width="stretch")


def _show_normalization_collisions(error: NormalizationCollisionError) -> None:
    st.error(str(error))
    st.caption(
        "Distinct original keys in the same file collapse to the same normalized key, "
        "so TallyDiff refuses to merge them automatically."
    )
    for source, collisions in ((Source.A, error.collisions_a), (Source.B, error.collisions_b)):
        if not collisions:
            continue
        st.subheader(f"File {source.value} normalization collisions")
        for collision in collisions:
            matching_key = json.dumps(collision.normalized_key, ensure_ascii=False)
            st.text(f"Normalized matching key: {matching_key}")
            st.dataframe(
                [
                    {
                        "Original key": json.dumps(original.original_key, ensure_ascii=False),
                        "Source records": ", ".join(
                            str(row.source_row) for row in original.records
                        ),
                    }
                    for original in collision.originals
                ],
                hide_index=True,
                width="stretch",
            )
            with st.expander("Inspect original source records"):
                for original in collision.originals:
                    st.text(
                        f"Original key: {json.dumps(original.original_key, ensure_ascii=False)}"
                    )
                    _show_evidence(original.records, source)


def _reference_rows(rows: tuple[SourceRecord, ...]) -> list[dict[str, str | int]]:
    """Compact original record references; full raw evidence remains below."""

    return [
        {
            "Source": f"File {row.source.value}",
            "Source row": row.source_row,
            "Amount": display_amount(row.amount),
            "Original key": json.dumps(row.key, ensure_ascii=False),
        }
        for row in rows
    ]


def _show_references(label: str, rows: tuple[SourceRecord, ...]) -> None:
    st.markdown(f"**{label}**")
    st.dataframe(_reference_rows(rows), hide_index=True, width="stretch")


def _show_correspondence(finding: ReconciliationFinding, policy: OneToManyPolicy) -> None:
    """Display the stored analysis without searching or reallocating parent records."""

    analysis = finding.correspondence_analysis
    st.subheader("Correspondence analysis")
    st.text(f"Status: {CORRESPONDENCE_STATUS_LABELS[analysis.status]}")
    if analysis.reason is not None:
        st.text(f"Reason: {CORRESPONDENCE_REASON_LABELS[analysis.reason]}")
    st.text(
        f"Search complete: {'Yes' if analysis.search_complete else 'No'}\n"
        f"Planned combinations: {analysis.planned_combinations:,}\n"
        f"Examined combinations: {analysis.examined_combinations:,}\n"
        f"Reserved combinations: {analysis.reserved_combinations:,}"
    )
    # A singleton witness has no intrinsic direction; the complete parent does.
    anchor = None
    if len(finding.rows_a) == 1 and len(finding.rows_b) > 1:
        anchor = finding.rows_a[0]
    elif len(finding.rows_b) == 1 and len(finding.rows_a) > 1:
        anchor = finding.rows_b[0]
    if anchor is not None:
        _show_references("Search anchor", (anchor,))

    if analysis.status is CorrespondenceStatus.UNIQUE_EXACT:
        st.markdown("**Inferred exact correspondence — reconciliation exception**")
        solution = analysis.accepted_solution
        selected = solution.rows_b if anchor.source is Source.A else solution.rows_a
        _show_references("Selected subset records", selected)
        residuals = analysis.unassigned_rows_a + analysis.unassigned_rows_b
        if residuals:
            st.subheader("Unassigned residual records")
            st.caption(
                "These records remain part of the parent finding and its complete financial delta."
            )
            st.dataframe(_reference_rows(residuals), hide_index=True, width="stretch")
    elif analysis.status is CorrespondenceStatus.AMBIGUOUS:
        st.caption(
            "At least two physical-row exact solutions were found; TallyDiff did not choose one."
        )
        if not analysis.search_complete:
            st.caption(
                "At least two exact solutions were found; enumeration stopped once ambiguity "
                "was proven."
            )
        for index, witness in enumerate(analysis.ambiguity_witnesses, start=1):
            _show_references(f"Candidate witness {index}", witness.rows_a + witness.rows_b)
    elif analysis.status is CorrespondenceStatus.SINGLETON_ONLY:
        st.caption(
            "A one-row candidate solution exists, but bounded one-to-many mode does not "
            "promote one-to-one matching inside a duplicate group."
        )
        witness = analysis.ambiguity_witnesses[0]
        _show_references("Singleton candidate witness", witness.rows_a + witness.rows_b)
    elif analysis.status is CorrespondenceStatus.NO_EXACT_SUBSET:
        st.caption(
            "The complete bounded search found no physical-row subset whose amount equals "
            "the anchor exactly."
        )
    elif analysis.reason is CorrespondenceReason.CANDIDATE_ROW_LIMIT:
        st.caption(
            f"This group exceeds the policy limit of {policy.max_candidate_rows:,} candidate rows. "
            "The search was not started."
        )
    elif analysis.reason is CorrespondenceReason.RUN_BUDGET_EXHAUSTED:
        st.caption(
            "The complete search for this group was not started because its full planned cost "
            "could not be reserved under the deterministic per-run budget."
        )
    elif analysis.reason is CorrespondenceReason.BOTH_SIDES_MULTIPLE:
        st.caption("v0.6 does not perform many-to-many allocation or partition search.")
    elif analysis.reason is CorrespondenceReason.MISSING_OPPOSITE_SIDE:
        st.caption(
            "This duplicate group lacks an opposite-side anchor and cannot undergo "
            "one-to-many inference."
        )
    if analysis.status is not CorrespondenceStatus.UNIQUE_EXACT:
        _show_references(
            "Unassigned parent records", analysis.unassigned_rows_a + analysis.unassigned_rows_b
        )


def _show_finding_table(
    findings: tuple[ReconciliationFinding, ...],
    *,
    table_key: str,
    one_to_many_policy: OneToManyPolicy | None = None,
    review_state: _ReviewRuntimeState | None = None,
) -> bool:
    st.caption("Select a row to inspect its original source records below.")
    event = st.dataframe(
        finding_rows(findings)
        if review_state is None
        else review_finding_rows(findings, review_state.reviews_by_key),
        hide_index=True,
        width="stretch",
        key=table_key,
        on_select="rerun",
        selection_mode="single-row",
        lazy=False,
        height=min(440, 35 * (len(findings) + 1) + 3),
    )
    if event.selection.rows:
        selected_index = event.selection.rows[0]
        if type(selected_index) is not int or not 0 <= selected_index < len(findings):
            return False
        finding = findings[selected_index]
        st.text(f"Selected key: {' / '.join(finding.key)}")
        if review_state is not None:
            st.session_state[_REVIEW_EDITOR_SELECTION_KEY] = (
                review_state.binding.result_fingerprint,
                finding.key,
                review_state.editor_generation,
                table_key,
                selected_index,
            )
            _show_analyst_review(finding, review_state)
        if finding.correspondence_analysis is not None:
            _show_correspondence(finding, one_to_many_policy)
        if finding.field_comparisons:
            st.subheader("Secondary comparison details")
            st.dataframe(
                [
                    {
                        "Comparison": index,
                        "File A field": comparison.mapping.file_a,
                        "File B field": comparison.mapping.file_b,
                        "File A distinct values": json.dumps(
                            comparison.values_a, ensure_ascii=False
                        ),
                        "File B distinct values": json.dumps(
                            comparison.values_b, ensure_ascii=False
                        ),
                        "Status": comparison.status.value,
                    }
                    for index, comparison in enumerate(finding.field_comparisons, start=1)
                ],
                hide_index=True,
                width="stretch",
            )
            if finding.correspondence_analysis is not None:
                st.caption(
                    "Secondary fields are retained as evidence but were not used to select "
                    "or disambiguate this correspondence."
                )
        st.caption(
            "CSV evidence preserves parsed text; source numbers count logical records. "
            "XLSX evidence shows underlying cell values, not display formatting; "
            "source numbers are worksheet row numbers."
        )
        left, right = st.columns(2)
        with left:
            _show_evidence(finding.rows_a, Source.A)
        with right:
            _show_evidence(finding.rows_b, Source.B)
        return review_state is not None
    return False


def _show_exception_review(
    findings: tuple[ReconciliationFinding, ...],
    *,
    identity: str,
    one_to_many_policy: OneToManyPolicy | None = None,
    review_state: _ReviewRuntimeState | None = None,
) -> bool:
    # Callbacks already consumed the prior selection. Only the visible table can
    # re-establish it, so report preparation cannot reopen a deselected editor.
    if review_state is not None:
        st.session_state.pop(_REVIEW_EDITOR_SELECTION_KEY, None)
    search, minimum_control, sort = st.columns((4, 2, 3))
    query = search.text_input(
        "Search matching keys",
        key=f"review_search_{identity}",
        help="Case-insensitive substring search within each matching-key component.",
    )
    category_options = EXCEPTION_CATEGORIES + tuple(
        category
        for category in (FindingCategory.EXACT_MATCH, FindingCategory.WITHIN_TOLERANCE)
        if any(finding.category is category for finding in findings)
    )
    category_filter, disposition_filter = st.columns((3, 2))
    categories = category_filter.multiselect(
        "Exception categories",
        category_options,
        default=category_options,
        format_func=CATEGORY_LABELS.__getitem__,
        key=f"review_categories_{identity}",
    )
    dispositions = (
        disposition_filter.multiselect(
            "Review disposition",
            tuple(ReviewDisposition),
            default=tuple(ReviewDisposition),
            format_func=REVIEW_DISPOSITION_LABELS.__getitem__,
            key=f"review_dispositions_{identity}",
        )
        if review_state is not None
        else None
    )
    has_comparisons = any(finding.field_comparisons for finding in findings)
    secondary_only = (
        st.checkbox("Has secondary field mismatch", value=False, key=f"review_secondary_{identity}")
        if has_comparisons
        else False
    )
    minimum_text = minimum_control.text_input(
        "Minimum absolute delta",
        value="0",
        key=f"review_minimum_{identity}",
        help="Display groups at or above this absolute difference. "
        "Zero includes zero-delta exceptions. This does not change amount tolerance.",
    )
    sort_order = sort.selectbox(
        "Exception sort order",
        tuple(EXCEPTION_SORT_LABELS),
        format_func=EXCEPTION_SORT_LABELS.__getitem__,
        key=f"review_sort_{identity}",
    )
    group_label = "exception group" if len(findings) == 1 else "exception groups"
    try:
        minimum = parse_amount(minimum_text.strip() or "0")
        if minimum < 0:
            raise AmountParseError("must be zero or greater")
    except AmountParseError as exc:
        st.error(f"Minimum absolute delta: {exc}.")
        st.caption(f"Showing 0 of {len(findings):,} {group_label}.")
        st.info("Enter a valid minimum absolute delta to display exception groups.")
        return False
    visible = review_exceptions(
        findings,
        query=query,
        categories=categories,
        minimum_abs_delta=minimum,
        sort_order=sort_order,
        secondary_mismatches_only=secondary_only,
    )
    if review_state is not None:
        visible = filter_review_dispositions(visible, review_state.reviews_by_key, dispositions)
    st.caption(f"Showing {len(visible):,} of {len(findings):,} {group_label}.")
    if not visible:
        st.info("No exception groups match the current review filters.")
        return False
    # A different view must not reuse a selection index from another row order.
    view_state = [query, [category.value for category in categories], minimum_text, sort_order]
    if has_comparisons:
        view_state.append(secondary_only)
    if review_state is not None:
        view_state.extend(
            (
                review_state.binding.result_fingerprint,
                review_state.editor_generation,
                [disposition.value for disposition in dispositions],
            )
        )
    # Annotation changes can alter membership without changing filter widgets.
    # Hash exact ordered canonical keys, never notes or displayed key strings.
    view_state.append([finding.key for finding in visible])
    view_id = sha256(json.dumps(view_state).encode("utf-8")).hexdigest()
    return _show_finding_table(
        visible,
        table_key=f"exceptions_{identity}_{view_id}",
        one_to_many_policy=one_to_many_policy,
        review_state=review_state,
    )


def _request_report(kind: Literal["html", "xlsx"]) -> None:
    """Defer work until the completed run and its current review have been validated."""

    _retain_active_editor_selection()
    st.session_state[_REPORT_REQUEST_KEY] = kind


def _render_report(
    kind: Literal["html", "xlsx"],
    inputs: tuple[_Input, _Input],
    mapping: ColumnMapping,
    binding: ReviewBinding,
    review: ReviewSession | None,
) -> bytes:
    """Only use inputs admitted by the completed configuration and review binding."""

    file_a, file_b = inputs
    report = build_report(
        binding.result,
        data_a=file_a.data,
        data_b=file_b.data,
        mapping=mapping,
        label_a=file_a.name,
        label_b=file_b.name,
        format_a=file_a.input_format,
        format_b=file_b.input_format,
        worksheet_a=file_a.worksheet,
        worksheet_b=file_b.worksheet,
        review_session=review,
    )
    if report.binding.result_fingerprint != binding.result_fingerprint:
        raise ReportError("The report inputs do not match the completed reconciliation.")
    return export_report_html(report) if kind == "html" else export_report_xlsx(report)


def _show_reports(
    inputs: tuple[_Input, _Input],
    mapping: ColumnMapping,
    session: ReviewSession,
    annotation_revision: int,
) -> None:
    st.subheader("Reconciliation reports", anchor="reports")
    st.caption(
        "Both reports include all findings, regardless of filters. HTML is an offline "
        "summary for reading or printing. XLSX also includes all raw source fields."
    )
    include_review = bool(session.total) and st.toggle(
        "Include saved notes and dispositions",
        key=_REPORT_ANNOTATIONS_KEY,
        help="Use Save note first. Report preparation never submits a draft.",
        on_change=_retain_active_editor_selection,
    )
    revision = annotation_revision if include_review else None
    requested = st.session_state.pop(_REPORT_REQUEST_KEY, None)
    formats = (
        ("html", "text/html; charset=utf-8"),
        ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    )
    for column, (kind, mime) in zip(st.columns(2), formats, strict=True):
        cache_key = f"_review_report_{kind}"
        download_key = f"review_download_{kind}"
        prepared = st.session_state.get(cache_key)
        if prepared is not None and (
            prepared.binding is not session.binding or prepared.annotation_revision != revision
        ):
            del st.session_state[cache_key]
            prepared = None
        with column:
            if requested == kind and prepared is None:
                try:
                    with st.spinner(f"Preparing {kind.upper()}…"):
                        data = _render_report(
                            kind,
                            inputs,
                            mapping,
                            session.binding,
                            session if include_review else None,
                        )
                except (ReportError, TypeError) as exc:
                    st.error(f"Could not prepare {kind.upper()}. {exc}")
                else:
                    prepared = _PreparedReport(session.binding, revision, data)
                    st.session_state[cache_key] = prepared
            if prepared is None:
                st.button(
                    f"Prepare {kind.upper()}",
                    key=f"review_prepare_{kind}",
                    on_click=_request_report,
                    args=(kind,),
                    width="stretch",
                )
            else:
                if st.session_state.get(download_key):
                    _retain_active_editor_selection()
                st.download_button(
                    f"Download {kind.upper()}",
                    data=prepared.data,
                    file_name=f"tallydiff_reconciliation.{kind}",
                    mime=mime,
                    key=download_key,
                    on_click="ignore",
                    icon=":material/download:",
                    width="stretch",
                )


def _show_result_configuration(
    result: ReconciliationResult,
    mapping: ColumnMapping,
    name_a: str,
    name_b: str,
) -> None:
    st.text(f"File A: {name_a}\nFile B: {name_b}")
    st.text(
        "Key normalization: Exact — no transformations"
        if result.key_normalization is None
        else "Key normalization: Enabled by key component"
    )
    for index, (left, right) in enumerate(mapping.key_pairs, start=1):
        st.text(f"Key {index}: {left}  \u2194  {right}")
        if result.key_normalization is not None:
            rules = result.key_normalization.component_rules[index - 1]
            labels = [label for name, label in NORMALIZATION_LABELS.items() if getattr(rules, name)]
            st.text(
                f"Normalization: {', '.join(labels) if labels else 'Exact — no transformations'}"
            )
    if result.key_normalization is not None:
        st.caption(
            "Displayed matching keys may be normalized. "
            "Source evidence retains original source values. "
            "Rules apply equally to both files."
        )
    st.text(f"Amount: {mapping.amount_a}  \u2194  {mapping.amount_b}")
    st.text(f"Amount tolerance: {display_amount(result.amount_tolerance)} (absolute difference)")
    st.text(f"Reconciliation mode: {MODE_LABELS[result.mode]}")
    if result.mode is ReconciliationMode.GROUPED_BY_KEY:
        st.caption(
            "Grouped results compare totals for each matching key; "
            "they do not claim that individual rows correspond."
        )
    elif result.mode is ReconciliationMode.BOUNDED_ONE_TO_MANY:
        policy = result.one_to_many_policy
        st.text(
            f"Inferred correspondence policy: {policy.policy_id}\n"
            f"Maximum candidate rows: {policy.max_candidate_rows:,}\n"
            f"Maximum planned combinations per run: {policy.max_planned_combinations_per_run:,}\n"
            f"Exact amounts only: {'Yes' if policy.exact_amounts_only else 'No'}\n"
            f"Physical-row uniqueness: {'Yes' if policy.physical_row_uniqueness else 'No'}\n"
            "Singleton alternatives count as rivals: "
            f"{'Yes' if policy.singleton_rivals_count else 'No'}"
        )
        st.caption(
            "Correspondence is inferred under this fixed policy. An accepted subset proves "
            "amount consistency under this policy. It does not establish which source is "
            "authoritative or prove business transaction identity."
        )

    if result.comparison_fields:
        st.text("Secondary comparisons: exact original evidence")
        for index, comparison in enumerate(result.comparison_fields, start=1):
            st.text(f"Comparison {index}: {comparison.file_a} ↔ {comparison.file_b}")
        st.caption("Secondary differences require review but do not alter financial deltas.")
        st.caption(
            "Each secondary field compares independent sets of distinct values on each side. "
            "This does not compare row correspondence, occurrence counts, cross-field "
            "combinations, or amount allocation."
            if result.mode is ReconciliationMode.GROUPED_BY_KEY
            else "Secondary equality is evaluated only for deterministic one-row-per-side matches."
        )


def _exception_csv(result: ReconciliationResult) -> bytes:
    """Reuse one unfiltered financial export across filters and annotation edits."""
    cached = st.session_state.get("_review_exception_csv")
    if cached is None or cached[0] is not result:
        cached = result, export_exceptions_csv(result)
        st.session_state["_review_exception_csv"] = cached
    return cached[1]


def _show_results(
    result: ReconciliationResult,
    mapping: ColumnMapping,
    identity: str,
    name_a: str,
    name_b: str,
    review_state: _ReviewRuntimeState | None = None,
    *,
    report_inputs: tuple[_Input, _Input] | None = None,
) -> None:
    # A new Run clears the editor, so its tables and filters must also remount
    # even when the configuration and every displayed row are identical.
    identity = f"{identity}_{st.session_state.get('_run_sequence', 0)}"
    session = None
    if review_state is not None:
        if review_state.binding.result is not result:
            raise ReviewSessionError("review runtime must own the displayed result")
        session = _ReviewRuntimeState.snapshot(review_state)
    exceptions = result.exceptions
    st.header("4. Review results", anchor="results")
    links = []
    if exceptions:
        links.append("[Inspect exceptions](#exceptions)")
        if session is not None:
            links.append("[Save or resume a review](#review-session)")
    if session is not None and report_inputs is not None:
        links.append("[Export reports](#reports)")
    if links:
        st.markdown(" · ".join(links))
    with st.expander("Configuration used for this reconciliation", icon=":material/tune:"):
        _show_result_configuration(result, mapping, name_a, name_b)
    a, b, difference = st.columns(3)
    a.metric("File A control total", display_amount(result.total_a))
    b.metric("File B control total", display_amount(result.total_b))
    difference.metric(
        "Net difference (A - B)", display_amount(result.control_difference, signed=True)
    )
    counts = Counter(finding.category for finding in result.findings)
    for column, category in zip(st.columns(len(FindingCategory)), FindingCategory, strict=True):
        column.metric(CATEGORY_LABELS[category], str(counts[category]))
    st.caption("Counts are matching key groups. Each group can contain multiple source rows.")
    if result.comparison_fields:
        st.metric("Secondary field differences", str(len(result.secondary_mismatch_findings)))
        st.caption(
            "Primary category counts describe amount/presence. "
            "An Exact match or Within tolerance group may still require secondary review."
        )
    if result.mode is ReconciliationMode.BOUNDED_ONE_TO_MANY:
        st.subheader("Correspondence summary")
        analyzed = result.correspondence_analysis_findings
        left, right = st.columns(2)
        left.metric("Analyzed duplicate groups", str(len(analyzed)))
        right.metric("Inferred correspondences", str(len(result.inferred_correspondence_findings)))
        statuses = Counter(finding.correspondence_status for finding in analyzed)
        st.caption(
            "Unresolved analyzed groups: "
            + "; ".join(
                f"{label}: {statuses[status]:,}"
                for status, label in CORRESPONDENCE_STATUS_LABELS.items()
                if status is not CorrespondenceStatus.UNIQUE_EXACT
            )
        )

    tolerated = result.tolerated_findings
    if not result.findings:
        st.info("Both files contain headers only; there are no data records to reconcile.")
    elif not exceptions:
        if result.comparison_fields:
            st.success(
                "Reconciled within configured amount tolerance. "
                "Configured secondary fields passed where comparable. No exceptions to review."
                if tolerated
                else "All matching key totals agree exactly. "
                "Configured secondary fields passed where comparable. No exceptions to review."
            )
        elif tolerated:
            st.success("Reconciled within configured tolerance. No exceptions to review.")
        else:
            st.success(
                "All matching key totals agree exactly. No exceptions to review."
                if result.mode is ReconciliationMode.GROUPED_BY_KEY
                else "All key groups match exactly. No exceptions to review."
            )
    elif result.control_difference == 0:
        st.warning(
            "Control totals agree, but 1 key group still requires review."
            if len(exceptions) == 1
            else f"Control totals agree, but {len(exceptions)} key groups still require review."
        )
    else:
        st.warning(
            "1 key group requires review."
            if len(exceptions) == 1
            else f"{len(exceptions)} key groups require review."
        )
    prepare_control = None
    if session is not None:
        if exceptions:
            _show_review_progress(session)
        if report_inputs is not None:
            panels = st.columns(2 if exceptions else 1, border=True)
            with panels[0]:
                _show_reports(report_inputs, mapping, session, review_state.annotation_revision)
            if exceptions:
                with panels[1]:
                    prepare_control = _show_review_persistence(review_state)
        elif exceptions:
            prepare_control = _show_review_persistence(review_state)
    if exceptions:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.subheader("Exceptions", anchor="exceptions")
            st.download_button(
                "Download exception report",
                data=_exception_csv(result),
                file_name="tallydiff_exceptions.csv",
                mime="text/csv; charset=utf-8",
                key=f"download_{identity}",
                help=_CSV_IMPORT_HELP,
                on_click="ignore",
                icon=":material/download:",
            )
        st.caption(
            "Review filters affect the displayed table only. The exception export remains complete."
        )
        has_note_editor = _show_exception_review(
            exceptions,
            identity=identity,
            one_to_many_policy=result.one_to_many_policy,
            review_state=review_state,
        )
        if prepare_control is not None:
            if has_note_editor:
                prepare_control.markdown(
                    "Use Prepare review downloads beside the [selected note](#analyst-review)."
                )
            else:
                with prepare_control:
                    st.button(
                        "Prepare review downloads",
                        key=_REVIEW_PREPARE_KEY,
                        on_click=_request_review_downloads,
                    )
    if tolerated:
        st.subheader("Within tolerance")
        st.metric(
            "Net accepted variance (A - B)",
            display_amount(result.tolerated_delta_total, signed=True),
        )
        st.caption(
            "Accepted amount differences did not produce a configured secondary mismatch. "
            "They are included in control totals and excluded from the exception report. "
            "Opposing accepted deltas can cancel in this net amount."
            if result.comparison_fields
            else "Accepted nonzero differences are included in control totals and excluded "
            "from the exception report. Opposing accepted deltas can cancel in this net amount."
        )
        _show_finding_table(tolerated, table_key=f"tolerated_{identity}")
    if result.mode is ReconciliationMode.GROUPED_BY_KEY:
        exact = tuple(
            finding
            for finding in result.findings
            if finding.category is FindingCategory.EXACT_MATCH
            and (len(finding.rows_a) > 1 or len(finding.rows_b) > 1)
            and not finding.is_exception
        )
        if exact:
            st.subheader("Grouped exact key totals")
            _show_finding_table(exact, table_key=f"exact_{identity}")


def _navigate(step: str) -> None:
    # A file or worksheet change can share a rerun with the previous button.
    # Its reset takes precedence regardless of callback order.
    if step == "Mapping" and not st.session_state.get("to_mapping"):
        return
    st.session_state.workflow = step


def _parse_tolerance(text: str) -> Decimal:
    amount = parse_amount(text)
    if amount < 0:
        raise AmountParseError("must be zero or greater")
    return amount


def _request_run() -> None:
    # Clicking Run can submit an edit before the button's disabled state updates.
    try:
        _parse_tolerance(st.session_state.amount_tolerance)
    except AmountParseError:
        _navigate("Run")
    else:
        _navigate("Results")


def _show_files() -> tuple[_Input | None, _Input | None]:
    st.header("1. Choose files")
    st.caption(
        "Use UTF-8 CSV or XLSX with headers in row 1. Choose one worksheet per workbook. "
        "Export formulas as values before uploading."
    )
    sample = False
    if not any(st.session_state.get(f"upload_{side}") is not None for side in ("A", "B")):
        sample = st.toggle(
            "Try sample files",
            key="use_sample",
            on_change=_switch_sample,
            help="Explore six synthetic records. Switching back clears the sample and its review.",
        )
        st.caption(
            "Try three invoices per file and find out why File A totals 245 more than File B."
        )
    left, right = st.columns(2)
    with left.container(border=True):
        file_a = _choose_file(Source.A, sample=sample)
    with right.container(border=True):
        file_b = _choose_file(Source.B, sample=sample)
    return file_a, file_b


def _show_sample_columns() -> None:
    supplier, invoice = _SAMPLE_MAPPING.key_pairs
    st.info(
        "Different suppliers can use the same invoice number. Match on both fields, "
        "then compare the amounts. You can edit the choices below.\n\n"
        f"**Supplier** · {supplier[0]} ↔ {supplier[1]}  \n"
        f"**Invoice** · {invoice[0]} ↔ {invoice[1]}  \n"
        f"**Amount** · {_SAMPLE_MAPPING.amount_a} ↔ {_SAMPLE_MAPPING.amount_b}"
    )
    # Check current selections on the click rerun, before rendering any mapping
    # widgets. A pending edit must win even if the previous page had the button.
    state = st.session_state
    if (
        "completed" in state
        or state.key_count != 1
        or state.comparison_count
        or any(state.get(f"norm_{name}_0") for name in NORMALIZATION_LABELS)
        or any(
            state.get(key) is not None
            for key in ("map_key_a_0", "map_key_b_0", "map_amount_a", "map_amount_b")
        )
    ):
        return
    if st.button("Use sample columns", key="use_sample_columns"):
        state.key_count = len(_SAMPLE_MAPPING.key_pairs)
        for index, (a, b) in enumerate(_SAMPLE_MAPPING.key_pairs):
            state[f"map_key_a_{index}"] = a
            state[f"map_key_b_{index}"] = b
        state.map_amount_a = _SAMPLE_MAPPING.amount_a
        state.map_amount_b = _SAMPLE_MAPPING.amount_b
        st.rerun()


def _show_mapping(file_a: _Input, file_b: _Input) -> ColumnMapping:
    columns_a, columns_b = file_a.columns, file_b.columns
    st.header("2. Map columns")
    # Keep the shortcut first, but check eligibility after applying any suggestion or profile.
    sample_columns = st.container() if file_a.is_sample and file_b.is_sample else None
    bundle = _cached_suggestions(file_a, file_b)
    label = "Explore mapping suggestions and column profiles"
    if bundle is None:
        label = "Explore column profiles"
        st.info(
            f"Automatic suggestions skipped for {len(columns_a) * len(columns_b):,} column pairs "
            f"(limit {_MAX_AUTOMATIC_COLUMN_PAIRS:,}). Choose columns below or apply a profile."
        )
    with st.expander(label, icon=":material/search:"):
        _show_discovery(file_a, file_b, bundle)
    with st.expander("Reuse a mapping profile", icon=":material/folder_open:"):
        _profile_controls(columns_a, columns_b)
    if sample_columns is not None:
        with sample_columns:
            _show_sample_columns()
    mapping = _map_columns(columns_a, columns_b)
    problem = mapping.problem(columns_a, columns_b)
    if problem:
        st.info(problem)
    st.button(
        "Continue to run",
        key="to_run",
        type="primary",
        disabled=problem is not None,
        icon=":material/arrow_forward:",
        on_click=_navigate,
        args=("Run",),
    )
    return mapping


def _review_reminder() -> str | None:
    runtime = st.session_state.get(_REVIEW_STATE_KEY)
    if not getattr(runtime, "annotation_revision", 0):
        return None
    reviews = getattr(runtime, "reviews_by_key", None)
    if not isinstance(reviews, dict) or not any(
        isinstance(review, FindingReview)
        and (review.note or review.disposition is not ReviewDisposition.UNREVIEWED)
        for review in reviews.values()
    ):
        return None
    prepared = st.session_state.get(_REVIEW_PREPARED_KEY)
    if prepared is None:
        action = "choose Prepare review downloads, then save the available files."
    elif prepared.session_json is None:
        action = "download the reviewed CSV. This review is too large to resume from JSON."
    else:
        action = "download the review session JSON to keep your notes and dispositions."
    return (
        "Changing files or settings clears your review. Applying a profile does too. "
        f"Before editing, go to **Results** and {action}"
    )


def main() -> None:
    st.set_page_config(page_title="TallyDiff", page_icon=":material/balance:", layout="wide")
    # Interrupted border and header transitions can keep removed panels in
    # Streamlit's transition tracker. Preserve native toggling and widget styles.
    st.html(
        "<style>.stExpander > details, .stExpander > details > summary "
        "{ transition: none !important; }</style>"
    )
    with st.container(horizontal=True, vertical_alignment="center"):
        st.title(":material/balance: TallyDiff", anchor=False)
        st.badge("Local session", icon=":material/lock:", color="green")
    st.caption("Compare two exports and trace each difference to the original records.")
    st.session_state.setdefault("key_count", 1)
    st.session_state.setdefault("comparison_count", 0)
    # Retain and synchronize these controls even during an absent-upload rerun.
    # None is an uninitialized widget value; an intentionally blank tolerance
    # remains blank and is still rejected by the ordinary amount validation.
    for key, default in (
        ("reconciliation_mode", ReconciliationMode.UNIQUE),
        ("amount_tolerance", "0"),
    ):
        current = st.session_state.get(key)
        st.session_state[key] = default if current is None else current
    # Mount every tab on each run. Skipping hidden tabs would let Streamlit
    # discard their uploads, worksheet choices, mappings and review editors.
    files, mapping_tab, run_tab, results = st.tabs(
        ["Files", "Mapping", "Run", "Results"],
        key="workflow",
        on_change="rerun",
    )
    # Mount the warning before any editable control, even on currently hidden tabs.
    # A slow report render should not leave an unprotected window after a tab switch.
    message = _review_reminder()
    notices = []
    if message:
        for tab in (files, mapping_tab, run_tab):
            notice = tab.empty()
            notice.info(message, icon=":material/save:")
            notices.append(notice)
    _show_workflow(files, mapping_tab, run_tab, results)
    # A profile, file change or completed export can change the guidance in this run.
    if notices and (updated := _review_reminder()) != message:
        for notice in notices:
            if updated:
                notice.info(updated, icon=":material/save:")
            else:
                notice.empty()


def _show_workflow(
    files: DeltaGenerator,
    mapping_tab: DeltaGenerator,
    run_tab: DeltaGenerator,
    results: DeltaGenerator,
) -> None:
    with files:
        file_a, file_b = _show_files()
    if file_a is None or file_b is None:
        _clear_result()
        _clear_discovery_ui()
        if any(
            st.session_state.get(f"_discovery_source_{source.value}") is None
            for source in (Source.A, Source.B)
        ):
            st.session_state.pop("_discovery_pair", None)
        st.session_state.pop("_configuration_evidence", None)
        st.session_state.pop("_possible_key_differences", None)
        for tab in (mapping_tab, run_tab, results):
            tab.info("Go to Files, upload both exports and select any required worksheets.")
        return
    # A click can interrupt the first render of the discovery tables. Replace
    # the Files action only once the current mapping controls have been queued.
    next_step = files.empty()
    if "to_mapping" not in st.session_state:
        next_step.caption("Preparing column mapping…")
    with mapping_tab:
        mapping = _show_mapping(file_a, file_b)
        key_normalization = _normalization_config()
    next_step.button(
        "Continue to mapping",
        key="to_mapping",
        type="primary",
        icon=":material/arrow_forward:",
        on_click=_navigate,
        args=("Mapping",),
    )
    with run_tab:
        _show_run(file_a, file_b, mapping, key_normalization, results)


def _show_run_summary(
    file_a: _Input,
    file_b: _Input,
    mapping: ColumnMapping,
    key_normalization: KeyNormalizationConfig | None,
) -> None:
    # Never interpolate filenames or column names into Markdown.
    with st.container(border=True):
        left, right = st.columns(2)
        for col, source, file, keys, amount, comparisons in (
            (left, "A", file_a, mapping.keys_a, mapping.amount_a, mapping.comparisons_a),
            (right, "B", file_b, mapping.keys_b, mapping.amount_b, mapping.comparisons_b),
        ):
            col.caption(f"File {source} · {file.discovery.profile.row_count:,} rows")
            lines = [file.label]
            lines.extend(f"Key {index}: {key}" for index, key in enumerate(keys, 1))
            lines.append(f"Amount: {amount}")
            lines.extend(f"Compare {index}: {field}" for index, field in enumerate(comparisons, 1))
            col.text("\n".join(lines))
        if key_normalization is not None:
            for index, rules in enumerate(key_normalization.component_rules, 1):
                enabled = [
                    label for name, label in NORMALIZATION_LABELS.items() if getattr(rules, name)
                ]
                if enabled:
                    st.caption(f"Key {index} normalization · {', '.join(enabled)}")


def _run_and_bind(
    file_a: _Input,
    file_b: _Input,
    mapping: ColumnMapping,
    mode: ReconciliationMode,
    amount_tolerance: Decimal,
    key_normalization: KeyNormalizationConfig | None,
) -> ReviewBinding | None:
    """Compute a candidate without touching the current run or its saved review."""
    records = []
    for source, input_file, keys, amount, comparisons in (
        (Source.A, file_a, mapping.keys_a, mapping.amount_a, mapping.comparisons_a),
        (Source.B, file_b, mapping.keys_b, mapping.amount_b, mapping.comparisons_b),
    ):
        try:
            if input_file.input_format == "csv":
                parsed = ingest_csv(
                    input_file.text,
                    source=source,
                    key_columns=keys,
                    amount_column=amount,
                    comparison_columns=comparisons,
                )
            else:
                parsed = ingest_xlsx(
                    input_file.data,
                    source=source,
                    worksheet=input_file.worksheet,
                    key_columns=keys,
                    amount_column=amount,
                    comparison_columns=comparisons,
                )
            records.append(parsed)
        except IngestionError as exc:
            st.error(str(exc))
    if len(records) != 2:
        return None
    try:
        result = reconcile(
            records[0],
            records[1],
            amount_tolerance=amount_tolerance,
            mode=mode,
            key_normalization=key_normalization,
            comparison_fields=mapping.comparison_fields,
        )
    except NormalizationCollisionError as exc:
        _show_normalization_collisions(exc)
    except KeyNormalizationError as exc:
        st.error(f"Key normalization blocked: {exc}")
    except ReconciliationIntegrityError as exc:
        st.error(f"Reconciliation integrity check failed: {exc}")
    else:
        try:
            return bind_review_result(
                result,
                data_a=file_a.data,
                data_b=file_b.data,
                mapping=mapping,
                format_a=file_a.input_format,
                format_b=file_b.input_format,
                worksheet_a=file_a.worksheet,
                worksheet_b=file_b.worksheet,
            )
        except ReviewSessionError as exc:
            st.error(f"Review binding integrity check failed: {exc}")
    return None


def _show_run(
    file_a: _Input,
    file_b: _Input,
    mapping: ColumnMapping,
    key_normalization: KeyNormalizationConfig | None,
    results: DeltaGenerator,
) -> None:
    st.header("3. Run reconciliation")
    columns_a, columns_b = file_a.columns, file_b.columns
    if mapping.problem(columns_a, columns_b) is None:
        _show_run_summary(file_a, file_b, mapping, key_normalization)
    mode_panel, tolerance_panel = st.columns([3, 1])
    mode = mode_panel.radio(
        "Reconciliation mode",
        (
            ReconciliationMode.UNIQUE,
            ReconciliationMode.GROUPED_BY_KEY,
            ReconciliationMode.BOUNDED_ONE_TO_MANY,
        ),
        format_func=MODE_LABELS.__getitem__,
        key="reconciliation_mode",
        horizontal=True,
        on_change=_clear_result,
    )
    if mode is ReconciliationMode.UNIQUE:
        st.caption("Duplicate matching keys remain ambiguous and require review.")
    elif mode is ReconciliationMode.GROUPED_BY_KEY:
        st.caption(
            "Rows sharing the same matching key are totaled on each side "
            "and the key totals are compared. "
            "This does not claim that individual rows correspond."
        )
    else:
        st.caption(
            "TallyDiff may explain one source row using one uniquely determined exact subset "
            "of rows on the opposite side, within fixed search limits. "
            "Inferred correspondence is always treated as a reconciliation exception."
        )
        st.caption(
            "Ordinary deterministic one-row-per-side groups retain normal secondary comparison. "
            "Duplicate-shaped groups undergoing correspondence analysis report secondary fields "
            "as NOT_COMPARABLE. Secondary fields do not select, rank, or disambiguate "
            "financial subsets."
        )
    tolerance_text = tolerance_panel.text_input(
        "Amount tolerance",
        value=None,
        key="amount_tolerance",
        help="Maximum absolute difference between amounts for a matching key, "
        "in your amount units. "
        "The boundary is inclusive; 0 requires exact equality. Actual deltas stay visible.",
        on_change=_clear_result,
    )
    if mode is ReconciliationMode.BOUNDED_ONE_TO_MANY:
        st.caption(
            "Amount tolerance applies only to ordinary one-row-per-side comparisons. "
            "Subset inference requires exact Decimal equality. Residual-bearing inferred groups "
            "remain Amount mismatch even when their residual delta is within tolerance."
        )
    try:
        amount_tolerance = _parse_tolerance(tolerance_text)
    except AmountParseError as exc:
        st.error(f"Amount tolerance: {exc}.")
        amount_tolerance = None
    identity = (
        configuration_id(
            file_a.data,
            file_b.data,
            mapping,
            name_a=file_a.name,
            name_b=file_b.name,
            worksheet_a=file_a.worksheet,
            worksheet_b=file_b.worksheet,
            amount_tolerance=amount_tolerance,
            reconciliation_mode=mode,
            key_normalization=key_normalization,
        )
        if amount_tolerance is not None
        else None
    )
    completed = st.session_state.get("completed")
    problem = mapping.problem(columns_a, columns_b)
    if problem or identity is None or completed is None or completed[0] != identity:
        _clear_result()
    if problem:
        st.info(f"Return to Mapping. {problem}")
    _show_configuration_diagnostics(file_a, file_b, mapping, mode, key_normalization)
    with st.container(horizontal=True):
        run = st.button(
            "Run reconciliation",
            type="primary",
            key="run",
            icon=":material/play_arrow:",
            disabled=problem is not None or amount_tolerance is None,
            on_click=_request_run,
        )
        if not problem and amount_tolerance is not None:
            try:
                profile_json = export_mapping_profile(
                    mapping,
                    amount_tolerance=amount_tolerance,
                    reconciliation_mode=mode,
                    key_normalization=key_normalization,
                )
            except ProfileError as exc:
                st.warning(f"Mapping profile download unavailable. {exc}")
            else:
                st.download_button(
                    "Download mapping profile",
                    data=profile_json,
                    file_name="tallydiff_profile.json",
                    mime="application/json",
                    key="download_profile",
                    on_click="ignore",
                )
    with results:
        if run and problem is None and amount_tolerance is not None:
            # A tab change can interrupt a long same-configuration run. Keep its
            # committed review available until a replacement or a genuine failure.
            previous = st.session_state.get(_REVIEW_STATE_KEY)
            try:
                binding = _run_and_bind(
                    file_a, file_b, mapping, mode, amount_tolerance, key_normalization
                )
                runtime = _adopt_review_binding(binding, previous) if binding is not None else None
            except Exception:
                _clear_result()
                raise
            _clear_result()
            if runtime is not None:
                _install_review_state(runtime)
                st.session_state.completed = (identity, runtime.binding.result)
        _prepare_requested_review_downloads()
        completed = st.session_state.get("completed")
        if completed is not None and completed[0] == identity:
            persistence_error = st.session_state.get(
                _REVIEW_IMPORT_ERROR_KEY
            ) or st.session_state.get(_REVIEW_PREPARE_ERROR_KEY)
            if persistence_error is not None:
                try:
                    _active_review_runtime()
                except ReviewSessionError:
                    # Do not let ordinary Stage-5 recovery replace corrupt annotations
                    # after an explicit persistence failure. Keep the error visible until
                    # a valid explicit Run or repair; financial evidence stays available.
                    st.error(persistence_error)
                    _show_results(completed[1], mapping, identity, file_a.label, file_b.label)
                    return
            if not _ensure_review_state(completed[1]):
                return
            _show_results(
                completed[1],
                mapping,
                identity,
                file_a.label,
                file_b.label,
                review_state=st.session_state[_REVIEW_STATE_KEY],
                report_inputs=(file_a, file_b),
            )
        elif run:
            st.caption("Resolve the issue above, then return to Run and try again.")
        else:
            st.info("Complete your mapping and select Run reconciliation on the Run tab.")


if __name__ == "__main__":
    main()
