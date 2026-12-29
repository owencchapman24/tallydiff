"""Complete immutable reports describe stored truth without recomputing it."""

import hashlib
import json
import sys
from dataclasses import FrozenInstanceError, fields, is_dataclass, replace
from decimal import Decimal, Inexact, InvalidOperation, Rounded, localcontext

import pytest

import tallydiff
import tallydiff.discovery as discovery
import tallydiff.engine as engine
import tallydiff.ingest as ingestion
import tallydiff.normalization as normalization
import tallydiff.reporting as reporting
import tallydiff.subset_matching as subset_matching
import tallydiff.xlsx as xlsx
from tallydiff import (
    EXACT_UNIQUE_ONE_TO_MANY_POLICY,
    ColumnMapping,
    ComparisonFieldMapping,
    FindingCategory,
    FindingReview,
    KeyNormalizationConfig,
    KeyNormalizationRules,
    ReconciliationMode,
    ReviewDisposition,
    ReviewSession,
    Source,
    SourceRecord,
    bind_review_result,
    export_exceptions_csv,
    export_mapping_profile,
    export_review_session,
    export_reviewed_exceptions_csv,
    ingest_csv,
    reconcile,
)
from tallydiff.reporting import (
    CategoryTotals,
    ReportError,
    ReportSnapshot,
    ReportSource,
    build_report,
)

MAPPING = ColumnMapping(
    (("vendor", "supplier"), ("document", "reference")),
    "amount",
    "gross",
    comparison_fields=(ComparisonFieldMapping("memo", "description"),),
)
DATA_A, DATA_B = b"original File A bytes", b"original File B bytes"


def _record(source, ordinal, key, amount, memo="USD"):
    names = ("vendor", "document", "amount", "memo")
    if source is Source.B:
        names = ("supplier", "reference", "gross", "description")
    return SourceRecord(
        source,
        ordinal,
        key,
        Decimal(amount),
        dict(zip(names, (*key, amount, memo), strict=True)),
    )


def _mixed_result(mode=ReconciliationMode.UNIQUE):
    # Expectations are specified in decimal ten-thousandths, independently of
    # report category grouping and summation helpers.
    specifications = (
        (("same", "A / B"), ("1.2345",), ("1.2345",), "USD", "USD"),
        (("positive", "1"), ("12",), ("10",), "USD", "USD"),
        (("negative", "1"), ("5",), ("7",), "USD", "USD"),
        (("tolerated", "1"), ("2.0001",), ("2.0000",), "USD", "USD"),
        (("secondary", "1"), ("3",), ("3",), "USD", "CAD"),
        (("duplicate", "1"), ("3",), ("1", "2"), "USD", "USD"),
        (("only-a", "1"), ("4",), (), "USD", "USD"),
        (("only-b", "1"), (), ("4",), "USD", "USD"),
        (("tolerated-secondary", "1"), ("8.0001",), ("8.0000",), "USD", "CAD"),
        (("A / B", "C"), ("0.01",), ("0.01",), "USD", "USD"),
        (("A", "B / C"), ("0.01",), ("0.01",), "USD", "USD"),
    )
    a, b = [], []
    for key, amounts_a, amounts_b, memo_a, memo_b in specifications:
        for records, source, amounts, memo in (
            (a, Source.A, amounts_a, memo_a),
            (b, Source.B, amounts_b, memo_b),
        ):
            for amount in amounts:
                records.append(_record(source, len(records) + 2, key, amount, memo))
    return (
        reconcile(
            a,
            b,
            mode=mode,
            amount_tolerance=Decimal("0.0001"),
            comparison_fields=MAPPING.comparison_fields,
        ),
        tuple(a),
        tuple(b),
    )


def _arguments(**updates):
    values = dict(
        data_a=DATA_A,
        data_b=DATA_B,
        mapping=MAPPING,
        label_a="Ledger A.csv",
        label_b="Ledger B.xlsx",
        format_a="csv",
        format_b="xlsx",
        worksheet_b="Transactions",
    )
    values.update(updates)
    return values


def _binding(result, **updates):
    arguments = _arguments(**updates)
    arguments.pop("label_a")
    arguments.pop("label_b")
    return bind_review_result(result, **arguments)


@pytest.mark.parametrize("mode", tuple(ReconciliationMode))
def test_complete_categories_counts_controls_and_original_evidence(mode):
    result, a, b = _mixed_result(mode)
    report = build_report(result, **_arguments())
    assert report.result is result and report.binding.result is result
    assert report.total_a == Decimal("38.2547")
    assert report.total_b == Decimal("38.2545")
    assert report.control_difference == Decimal("0.0002")
    assert report.finding_count == 11
    assert report.review_required_count == (6 if mode is ReconciliationMode.GROUPED_BY_KEY else 7)
    assert (report.accepted_variance_count, report.accepted_variance) == (1, Decimal("0.0001"))
    assert report.review_session is None
    assert tuple(item.category for item in report.categories) == tuple(FindingCategory)
    unique = mode is ReconciliationMode.UNIQUE
    expected = {
        FindingCategory.EXACT_MATCH: (
            4 if unique else 5,
            "4.2545" if unique else "7.2545",
            "4.2545" if unique else "7.2545",
            "0",
        ),
        FindingCategory.WITHIN_TOLERANCE: (2, "10.0002", "10.0000", "0.0002"),
        FindingCategory.AMOUNT_MISMATCH: (2, "17", "17", "0"),
        FindingCategory.A_ONLY: (1, "4", "0", "4"),
        FindingCategory.B_ONLY: (1, "0", "4", "-4"),
        FindingCategory.DUPLICATE_AMBIGUOUS: (
            1 if unique else 0,
            "3" if unique else "0",
            "3" if unique else "0",
            "0",
        ),
    }
    for item in report.categories:
        count, total_a, total_b, delta = expected[item.category]
        assert (item.count, item.total_a, item.total_b, item.net_difference) == (
            count,
            Decimal(total_a),
            Decimal(total_b),
            Decimal(delta),
        )
    assert sum(item.count for item in report.categories) == 11
    assert sum((item.net_difference for item in report.categories), Decimal(0)) == Decimal("0.0002")
    assert report.source_a.record_count == len(a) == 10
    assert report.source_b.record_count == len(b) == 11
    original = {(row.source, row.source_row): row for row in (*a, *b)}
    for finding in report.result.findings:
        for row in (*finding.rows_a, *finding.rows_b):
            assert row is original[row.source, row.source_row]
    inferred = next(item for item in report.result.findings if item.key == ("duplicate", "1"))
    if mode is ReconciliationMode.BOUNDED_ONE_TO_MANY:
        assert report.result.one_to_many_policy is EXACT_UNIQUE_ONE_TO_MANY_POLICY
        assert inferred.has_inferred_correspondence and inferred.is_exception
        assert inferred.inferred_solution.rows_b == inferred.rows_b
    else:
        assert report.result.one_to_many_policy is None


@pytest.mark.parametrize("mode", tuple(ReconciliationMode))
@pytest.mark.parametrize("empty", (False, True), ids=("clean", "header-only"))
def test_clean_and_header_only_reports_keep_complete_population(mode, empty):
    a = () if empty else (_record(Source.A, 2, ("clean", "1"), "10.1234"),)
    b = () if empty else (_record(Source.B, 2, ("clean", "1"), "10.1234"),)
    result = reconcile(a, b, mode=mode, comparison_fields=MAPPING.comparison_fields)
    report = build_report(result, **_arguments())
    assert report.finding_count == (0 if empty else 1)
    assert report.review_required_count == report.accepted_variance_count == 0
    assert report.total_a == report.total_b == Decimal("0" if empty else "10.1234")
    assert report.control_difference == report.accepted_variance == 0
    assert len(report.categories) == len(FindingCategory)
    assert sum(item.count for item in report.categories) == report.finding_count
    assert all(item.net_difference == 0 for item in report.categories)
    assert report.review_session is None


def test_equal_control_totals_do_not_hide_opposing_financial_exceptions():
    a = (
        _record(Source.A, 2, ("positive", "1"), "13"),
        _record(Source.A, 3, ("negative", "1"), "7"),
    )
    b = (
        _record(Source.B, 2, ("positive", "1"), "10"),
        _record(Source.B, 3, ("negative", "1"), "10"),
    )
    report = build_report(
        reconcile(a, b), **_arguments(mapping=replace(MAPPING, comparison_fields=()))
    )
    assert report.total_a == report.total_b == Decimal("20")
    assert report.control_difference == 0
    assert report.review_required_count == report.finding_count == 2
    assert tuple(finding.delta for finding in report.result.findings) == (
        Decimal("-3"),
        Decimal("3"),
    )
    mismatch = next(
        item for item in report.categories if item.category is FindingCategory.AMOUNT_MISMATCH
    )
    assert mismatch.count == 2 and mismatch.net_difference == 0


def test_source_manifest_is_exact_ordered_and_does_not_retain_uploaded_bytes():
    result, _, _ = _mixed_result()
    label = '=SUM(A1:A2) <script>\r\n"caf\u00e9".csv'
    report = build_report(result, **_arguments(label_a=label))
    assert report.source_a.label == label
    assert (report.source_a.source, report.source_a.input_format, report.source_a.worksheet) == (
        Source.A,
        "csv",
        None,
    )
    assert (report.source_b.source, report.source_b.input_format, report.source_b.worksheet) == (
        Source.B,
        "xlsx",
        "Transactions",
    )
    assert report.source_a.sha256 == hashlib.sha256(DATA_A).hexdigest()
    assert report.source_b.sha256 == hashlib.sha256(DATA_B).hexdigest()
    assert report.key_pairs == MAPPING.key_pairs
    assert (report.amount_a, report.amount_b) == ("amount", "gross")
    assert report.result.comparison_fields is result.comparison_fields
    renamed = build_report(result, **_arguments(label_a="renamed.csv"))
    assert renamed.binding.result_fingerprint == report.binding.result_fingerprint
    keys = tuple(finding.key for finding in report.result.findings)
    assert ("A / B", "C") in keys and ("A", "B / C") in keys
    assert len({" / ".join(key) for key in keys}) < len(keys)

    def contains_bytes(value):
        if isinstance(value, bytes | bytearray | memoryview):
            return True
        if is_dataclass(value):
            return any(contains_bytes(getattr(value, item.name)) for item in fields(value))
        if isinstance(value, tuple):
            return any(contains_bytes(item) for item in value)
        return False

    assert not contains_bytes(report)


def test_snapshot_and_derived_category_models_are_frozen_slotted_and_versioned():
    report = build_report(_mixed_result()[0], **_arguments())
    assert report.application_version == "0.9.0"
    for model in (report, report.source_a, report.categories[0]):
        assert is_dataclass(model) and not hasattr(model, "__dict__")
        attribute = fields(model)[0].name
        with pytest.raises((FrozenInstanceError, TypeError, AttributeError)):
            setattr(model, attribute, None)
    assert isinstance(report, ReportSnapshot)
    assert isinstance(report.source_a, ReportSource)
    assert all(isinstance(item, CategoryTotals) for item in report.categories)
    assert isinstance(report.categories, tuple)


def test_exact_categories_and_normalization_survive_hostile_decimal_context():
    normalization_config = KeyNormalizationConfig(
        (KeyNormalizationRules(casefold=True), KeyNormalizationRules())
    )
    a = (_record(Source.A, 2, ("INVOICE", "001"), "12345678901234567890.12345678901234567890"),)
    b = (_record(Source.B, 2, ("invoice", "001"), "12345678901234567890.12345678901234567889"),)
    result = reconcile(a, b, key_normalization=normalization_config)
    with localcontext() as context:
        context.prec, context.Emin, context.Emax = 1, -1, 1
        for signal in (Inexact, InvalidOperation, Rounded):
            context.traps[signal] = True
        context.clear_flags()
        report = build_report(result, **_arguments(mapping=replace(MAPPING, comparison_fields=())))
        assert report.control_difference == Decimal("0.00000000000000000001")
        mismatch = next(item for item in report.categories if item.count)
        assert mismatch.net_difference == Decimal("0.00000000000000000001")
        assert mismatch.total_a.as_tuple() == a[0].amount.as_tuple()
        assert not any(context.flags.values())
    assert report.result.key_normalization is normalization_config
    assert report.result.findings[0].rows_a[0] is a[0]
    assert a[0].key == ("INVOICE", "001")


def test_review_is_optional_exact_and_separate_from_financial_truth():
    result, _, _ = _mixed_result()
    binding = _binding(result)
    note = " =1+2 <b>caf\u00e9</b>\r\n\tline \U0001f9fe"
    session = ReviewSession.unreviewed(binding)
    session = session.with_review(
        FindingReview(binding.exception_keys[0], ReviewDisposition.REVIEW_COMPLETE, note)
    )
    report = build_report(result, **_arguments(review_session=session))
    assert report.review_session is session
    assert report.review_session.reviews[0].note == note
    assert report.review_session.complete_count == 1
    assert report.review_session.total == report.review_required_count == 7
    assert report.result is result
    assert report.categories == build_report(result, **_arguments()).categories
    # A separately constructed valid binding is accepted only for this exact result.
    assert report.binding is not binding and report.binding.result is binding.result
    equivalent = ReviewSession.unreviewed(_binding(result))
    assert (
        build_report(result, **_arguments(review_session=equivalent)).review_session is equivalent
    )


@pytest.mark.parametrize(
    "mismatch", ("input", "result-identity", "forged-fingerprint", "population")
)
def test_mismatched_or_corrupted_review_snapshot_is_rejected(mismatch):
    result, _, _ = _mixed_result()
    binding = (
        _binding(result, data_a=b"different bytes") if mismatch == "input" else _binding(result)
    )
    if mismatch == "result-identity":
        binding = _binding(replace(result))
        assert binding.result == result and binding.result is not result
    elif mismatch == "forged-fingerprint":
        binding = replace(binding, result_fingerprint="0" * 64)
    session = ReviewSession.unreviewed(binding)
    if mismatch == "population":
        object.__setattr__(session, "reviews", session.reviews[:-1])
    with pytest.raises(ReportError):
        build_report(result, **_arguments(review_session=session))


@pytest.mark.parametrize(
    "updates",
    (
        {"format_a": "CSV"},
        {"worksheet_a": "unexpected"},
        {"worksheet_b": None},
        {"label_a": ""},
        {"mapping": replace(MAPPING, key_pairs=())},
    ),
)
def test_invalid_same_run_metadata_is_rejected(updates):
    with pytest.raises(ReportError):
        build_report(_mixed_result()[0], **_arguments(**updates))


@pytest.mark.parametrize(
    "updates", ({"data_a": "not bytes"}, {"label_a": 1}, {"review_session": object()})
)
def test_builder_rejects_wrong_argument_types(updates):
    with pytest.raises(TypeError):
        build_report(_mixed_result()[0], **_arguments(**updates))


def test_direct_snapshot_rejects_wrong_source_counts_roles_and_incomplete_mapping():
    report = build_report(_mixed_result()[0], **_arguments())
    for updates in (
        {"source_a": replace(report.source_a, record_count=99)},
        {"source_a": report.source_b},
        {"key_pairs": (("vendor", "supplier"),)},
        {"amount_a": ""},
    ):
        with pytest.raises(ReportError):
            replace(report, **updates)
    with pytest.raises(ReportError):
        replace(report.categories[0], net_difference=Decimal("999"))


def test_inconsistent_stored_result_is_rejected_without_repair():
    result, _, _ = _mixed_result()
    malformed = replace(result, total_a=Decimal("999"))
    with pytest.raises(ReportError):
        build_report(malformed, **_arguments())
    assert malformed.total_a == Decimal("999")
    assert result.total_a == Decimal("38.2547")


def test_reporting_never_reingests_profiles_normalizes_searches_or_reconciles(monkeypatch):
    result, _, _ = _mixed_result(ReconciliationMode.BOUNDED_ONE_TO_MANY)
    session = ReviewSession.unreviewed(_binding(result))
    targets = {
        id(function)
        for module, names in (
            (engine, ("reconcile",)),
            (ingestion, ("ingest_csv", "inspect_csv_columns")),
            (xlsx, ("ingest_xlsx", "inspect_xlsx_columns", "inspect_xlsx_sheets")),
            (normalization, ("normalize_key", "find_normalization_collisions")),
            (subset_matching, ("analyze_bounded_one_to_many",)),
            (
                discovery,
                (
                    "discover_csv",
                    "discover_xlsx",
                    "profile_csv",
                    "profile_xlsx",
                    "suggest_key_mappings",
                    "suggest_amount_mappings",
                    "compare_key_mapping",
                    "compare_amount_columns",
                    "find_possible_key_differences",
                ),
            ),
        )
        for function in (getattr(module, name) for name in names)
    }
    patched = []

    def forbidden(*args, **kwargs):
        pytest.fail("Reporting must describe the completed result without recalculating it")

    # Patch definition modules and every already-imported product alias by identity.
    for module_name, module in tuple(sys.modules.items()):
        if module_name == "tallydiff" or module_name.startswith("tallydiff."):
            for name, value in tuple(vars(module).items()):
                if id(value) in targets:
                    monkeypatch.setattr(module, name, forbidden)
                    patched.append((module_name, name))
    assert ("tallydiff", "reconcile") in patched
    assert ("tallydiff.engine", "reconcile") in patched
    assert ("tallydiff.subset_matching", "analyze_bounded_one_to_many") in patched
    report = build_report(result, **_arguments(review_session=session))
    assert report.result is result and report.review_session is session
    assert report.finding_count == 11
    # A filtered UI view is not an input into construction and cannot narrow it.
    assert (
        len(tuple(finding for finding in result.exceptions if finding.key == ("only-a", "1"))) == 1
    )
    assert report.review_required_count == 7


def test_reporting_preserves_existing_csv_binding_session_and_profile_goldens():
    import test_review_sessions as legacy_session
    import test_reviewed_export as legacy_csv

    # Reuse frozen pre-reporting fixture digests rather than replace their goldens.
    for name in ("plain_unique", "correspondence", "zero"):
        result = legacy_csv._baseline_result(name)
        mapping = ColumnMapping((("id1", "id1"),), "amount", "amount")
        before = export_exceptions_csv(result)
        build_report(result, **_arguments(mapping=mapping))
        assert hashlib.sha256(before).hexdigest() == legacy_csv.ORIGINAL_BYTE_DIGESTS[name]
        assert export_exceptions_csv(result) == before

    a, b = (
        ingest_csv(data.decode(), source=source, key_columns=("id",), amount_column="amount")
        for source, data in ((Source.A, legacy_session.DATA_A), (Source.B, legacy_session.DATA_B))
    )
    result = reconcile(a, b, amount_tolerance=Decimal("1"))
    arguments = _arguments(
        data_a=legacy_session.DATA_A,
        data_b=legacy_session.DATA_B,
        mapping=legacy_session.MAPPING,
        format_b="csv",
        worksheet_b=None,
    )
    binding = _binding(result, **{key: value for key, value in arguments.items()})
    session = (
        ReviewSession.unreviewed(binding)
        .with_review(
            FindingReview(
                ("B",),
                ReviewDisposition.NEEDS_FOLLOW_UP,
                " Confirm \u00e9 e\u0301 \U0001f600\t\r\n",
            )
        )
        .with_review(
            FindingReview(("C",), ReviewDisposition.REVIEW_COMPLETE, 'Quoted "text" \\ =1+2')
        )
    )
    profile = export_mapping_profile(legacy_session.MAPPING, amount_tolerance=Decimal("1"))
    original = export_exceptions_csv(result)
    reviewed = export_reviewed_exceptions_csv(binding, session)
    report = build_report(result, **arguments, review_session=session)
    assert report.binding.result_fingerprint == legacy_session.FINGERPRINT
    assert export_review_session(session) == legacy_session.EXPECTED
    assert export_exceptions_csv(result) == original
    assert export_reviewed_exceptions_csv(binding, session) == reviewed
    assert export_mapping_profile(legacy_session.MAPPING, amount_tolerance=Decimal("1")) == profile
    assert json.loads(profile)["version"] == 5
    assert reporting.build_report is build_report and tallydiff.reconcile is reconcile
