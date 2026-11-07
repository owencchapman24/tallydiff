"""Deterministic, offline HTML summaries of completed reporting snapshots."""

import json
from collections.abc import Iterable, Sequence
from decimal import Decimal
from html import escape

from tallydiff.models import OneToManyPolicy, ReconciliationFinding, SourceRecord, SubsetSolution
from tallydiff.presentation import CATEGORY_LABELS, MODE_LABELS, REVIEW_DISPOSITION_LABELS
from tallydiff.reporting import REPORT_FORMAT_VERSION, ReportSnapshot

_STYLE = """
:root { color-scheme: light; font-family: system-ui, sans-serif; color: #172333; }
body { margin: 0 auto; max-width: 88rem; padding: 2rem; line-height: 1.5; }
h1, h2, h3 { line-height: 1.2; color: #183b56; }
h1 { margin-bottom: .4rem; } h2 { margin-top: 2rem; }
table { width: 100%; border-collapse: collapse; margin: 1rem 0; table-layout: fixed; }
caption { text-align: left; font-weight: 600; margin-bottom: .4rem; }
th, td { border: 1px solid #bcc6d0; padding: .5rem; vertical-align: top;
    text-align: left; overflow-wrap: anywhere; }
th { background: #edf2f6; } .amount { display: block; text-align: right;
    font-variant-numeric: tabular-nums;
    font-family: ui-monospace, monospace; }
code { font-family: ui-monospace, monospace; font-size: .9em; white-space: pre-wrap;
    overflow-wrap: anywhere; }
.notice { border-left: .25rem solid #486b85; padding: .6rem 1rem; background: #f4f7fa; }
footer { border-top: 1px solid #bcc6d0; margin-top: 2rem; padding-top: 1rem; }
@media print {
    @page { margin: 15mm; }
    body { max-width: none; padding: 0; font-size: 9pt; }
    h2, h3, caption { break-after: avoid; }
    thead { display: table-header-group; } tr { break-inside: avoid; }
    th { background: #eee; } .notice { background: none; }
}
"""


def _json(value: object) -> str:
    """Expose arbitrary strings reversibly, without raw HTML or control characters."""

    text = json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    return '<code class="json">' + escape(text, quote=True) + "</code>"


def _text(value: str) -> str:
    return escape(value, quote=True)


def _amount(value: Decimal, *, signed: bool = False) -> str:
    text = format(value, "+f" if signed and value > 0 else "f")
    return '<span class="amount">' + _text(text) + "</span>"


def _table(
    identifier: str,
    caption: str,
    headers: Sequence[str],
    rows: Iterable[Sequence[str]],
) -> str:
    """Assemble static markup and already-escaped cell contents."""

    parts = [
        f'<table id="{identifier}"><caption>{caption}</caption><thead><tr>',
        *(f'<th scope="col">{header}</th>' for header in headers),
        "</tr></thead><tbody>",
    ]
    for row in rows:
        parts.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>")
    parts.append("</tbody></table>")
    return "".join(parts)


def _policy(policy: OneToManyPolicy) -> dict[str, object]:
    return {
        "policy_id": policy.policy_id,
        "max_candidate_rows": policy.max_candidate_rows,
        "minimum_accepted_subset_rows": policy.minimum_accepted_subset_rows,
        "max_planned_combinations_per_run": policy.max_planned_combinations_per_run,
        "max_ambiguity_witnesses": policy.max_ambiguity_witnesses,
        "exact_amounts_only": policy.exact_amounts_only,
        "physical_row_uniqueness": policy.physical_row_uniqueness,
        "singleton_rivals_count": policy.singleton_rivals_count,
    }


def _reference(row: SourceRecord) -> dict[str, object]:
    return {
        "source": row.source.value,
        "source_row": row.source_row,
        "original_key": row.key,
        "amount": format(row.amount, "f"),
    }


def _solution(solution: SubsetSolution) -> dict[str, object]:
    return {
        "amount": format(solution.amount, "f"),
        "rows_a": [_reference(row) for row in solution.rows_a],
        "rows_b": [_reference(row) for row in solution.rows_b],
    }


def _correspondence(finding: ReconciliationFinding) -> dict[str, object]:
    analysis = finding.correspondence_analysis
    assert analysis is not None
    anchor = None
    if len(finding.rows_a) == 1 and len(finding.rows_b) > 1:
        anchor = finding.rows_a[0]
    elif len(finding.rows_b) == 1 and len(finding.rows_a) > 1:
        anchor = finding.rows_b[0]
    return {
        "policy_id": analysis.policy.policy_id,
        "status": analysis.status.value,
        "reason": analysis.reason.value if analysis.reason is not None else None,
        "anchor": _reference(anchor) if anchor is not None else None,
        "accepted_solution": (
            _solution(analysis.accepted_solution)
            if analysis.accepted_solution is not None
            else None
        ),
        "unassigned_rows_a": [_reference(row) for row in analysis.unassigned_rows_a],
        "unassigned_rows_b": [_reference(row) for row in analysis.unassigned_rows_b],
        "ambiguity_witnesses": [_solution(witness) for witness in analysis.ambiguity_witnesses],
        "planned_combinations": analysis.planned_combinations,
        "examined_combinations": analysis.examined_combinations,
        "reserved_combinations": analysis.reserved_combinations,
        "search_complete": analysis.search_complete,
    }


def _configuration(report: ReportSnapshot) -> str:
    result = report.result
    normalization = None
    if result.key_normalization is not None:
        normalization = [
            {
                "casefold": rules.casefold,
                "collapse_whitespace": rules.collapse_whitespace,
                "remove_punctuation": rules.remove_punctuation,
                "strip_leading_zeros": rules.strip_leading_zeros,
            }
            for rules in result.key_normalization.component_rules
        ]
    rows = [
        ("Mode", _text(MODE_LABELS[result.mode])),
        ("Amount tolerance (exact decimal text)", _amount(result.amount_tolerance)),
        ("Ordered key mappings [File A, File B]", _json(report.key_pairs)),
        ("Amount mappings [File A, File B]", _json((report.amount_a, report.amount_b))),
        ("Key normalization (null means exact)", _json(normalization)),
        (
            "Ordered secondary mappings [File A, File B]",
            _json([(mapping.file_a, mapping.file_b) for mapping in result.comparison_fields]),
        ),
        (
            "Bounded correspondence policy (null means disabled)",
            _json(_policy(result.one_to_many_policy) if result.one_to_many_policy else None),
        ),
    ]
    return _table("configuration", "Configuration used for this result", ("Setting", "Value"), rows)


def _findings(report: ReportSnapshot) -> str:
    return _table(
        "findings",
        "Complete findings: every matching key group, including clean groups",
        (
            "Matching key (ordered JSON array)",
            "Financial category",
            "Requires review",
            "File A amount",
            "File B amount",
            "Delta (A - B)",
            "File A source records",
            "File B source records",
        ),
        (
            (
                _json(finding.key),
                _text(CATEGORY_LABELS[finding.category]),
                "Yes" if finding.is_exception else "No",
                _amount(finding.amount_a) if finding.rows_a else "Absent",
                _amount(finding.amount_b) if finding.rows_b else "Absent",
                _amount(finding.delta, signed=True),
                _json([row.source_row for row in finding.rows_a]),
                _json([row.source_row for row in finding.rows_b]),
            )
            for finding in report.result.findings
        ),
    )


def _details(report: ReportSnapshot) -> str:
    result = report.result
    parts = []
    if result.comparison_fields:
        parts.append(
            _table(
                "secondary-evidence",
                "Stored secondary comparison evidence for all findings",
                ("Matching key (ordered JSON array)", "Comparison evidence (JSON)"),
                (
                    (
                        _json(finding.key),
                        _json(
                            [
                                {
                                    "mapping": [
                                        comparison.mapping.file_a,
                                        comparison.mapping.file_b,
                                    ],
                                    "values_a": comparison.values_a,
                                    "values_b": comparison.values_b,
                                    "status": comparison.status.value,
                                }
                                for comparison in finding.field_comparisons
                            ]
                        ),
                    )
                    for finding in result.findings
                ),
            )
        )
    if result.one_to_many_policy is not None:
        parts.append(
            _table(
                "correspondence-evidence",
                "Stored bounded correspondence evidence (policy defined in configuration)",
                ("Matching key (ordered JSON array)", "Correspondence evidence (JSON)"),
                (
                    (_json(finding.key), _json(_correspondence(finding)))
                    for finding in result.findings
                    if finding.correspondence_analysis is not None
                ),
            )
        )
    return "".join(parts)


def _review(report: ReportSnapshot) -> str:
    parts = ['<section id="analyst-review"><h2>Analyst annotations</h2>']
    parts.append(
        "<p>Analyst dispositions and notes describe workflow only. They do not change "
        "financial categories, deltas, source evidence or review requirements.</p>"
    )
    session = report.review_session
    if session is None:
        parts.append(
            "<p>No analyst review snapshot attached. No review completion or analyst approval "
            "is implied.</p>"
        )
    else:
        parts.append(
            _table(
                "review-progress",
                "Attached saved review snapshot: complete review-required population",
                ("Workflow measure", "Finding count"),
                (
                    ("Total review-required", str(session.total)),
                    ("Unreviewed", str(session.unreviewed_count)),
                    ("Needs follow-up", str(session.needs_follow_up_count)),
                    ("Review complete", str(session.complete_count)),
                    ("Reviewed (follow-up or complete)", str(session.reviewed_count)),
                    ("Open (unreviewed or follow-up)", str(session.open_count)),
                ),
            )
        )
        parts.append(
            _table(
                "review-notes",
                "Saved analyst annotations, separate from financial findings",
                ("Matching key (ordered JSON array)", "Review disposition", "Exact note (JSON)"),
                (
                    (
                        _json(review.matching_key),
                        _text(REVIEW_DISPOSITION_LABELS[review.disposition]),
                        _json(review.note),
                    )
                    for review in session.reviews
                ),
            )
        )
    parts.append("</section>")
    return "".join(parts)


def export_report_html(report: ReportSnapshot) -> bytes:
    """Return a complete offline UTF-8 summary without changing stored evidence.

    Arbitrary text is represented as ASCII-escaped JSON inside escaped HTML. JSON
    decoding recovers included strings exactly, including control characters and
    original line endings. Raw source-field collections stay on the snapshot;
    this summary is not a complete source archive. Identical snapshots produce
    identical bytes. No filesystem, network, clock or reconciliation is used.
    """

    if not isinstance(report, ReportSnapshot):
        raise TypeError("report must be a ReportSnapshot")
    parts = [
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>TallyDiff reconciliation summary</title><style>",
        _STYLE,
        "</style></head><body><header><h1>TallyDiff reconciliation summary</h1>",
        f"<p>Report format version {REPORT_FORMAT_VERSION}. Application version ",
        _json(report.application_version),
        ". All monetary values are exact decimal text.</p></header><main>",
        '<p class="notice">This report describes reconciliation evidence within the configured '
        "semantics. Equal control totals do not prove that all findings are clean. "
        "It does not establish accounting authority or approval.</p>",
        '<section id="representation"><h2>Reading exact text and source references</h2>',
        "<p>JSON quotes and backslash escapes are literal notation, not changes to evidence. "
        "Decode JSON to recover included strings exactly, including Unicode, control characters "
        "and CR/LF line endings. Composite keys are ordered JSON arrays, never joined labels. "
        "Source records refer to logical CSV record ordinals or actual XLSX worksheet rows; "
        "the header is record/row 1.</p>",
        "<p>This HTML summary is not a full raw-source archive. Complete original source-field "
        "evidence remains in the reporting snapshot and original inputs. Keep the original "
        "files and selected worksheets. The caller must supply source bytes and mappings "
        "from the same successful run; source labels are presentation metadata.</p></section>",
        '<section id="sources"><h2>Source manifest</h2>',
        _table(
            "source-manifest",
            "Original inputs and selected worksheets",
            ("Source", "Label (JSON)", "Format", "Worksheet (JSON)", "SHA-256", "Source records"),
            (
                (
                    f"File {source.source.value}",
                    _json(source.label),
                    _json(source.input_format),
                    _json(source.worksheet),
                    _json(source.sha256),
                    str(source.record_count),
                )
                for source in (report.source_a, report.source_b)
            ),
        ),
        "</section><section><h2>Reconciliation configuration</h2>",
        _configuration(report),
        "</section><section><h2>Financial controls and complete category totals</h2>",
        _table(
            "financial-controls",
            "Complete result, independent of any UI filters or analyst dispositions",
            ("Measure", "Value"),
            (
                ("File A control total", _amount(report.total_a)),
                ("File B control total", _amount(report.total_b)),
                ("Control difference (A - B)", _amount(report.control_difference, signed=True)),
                (
                    "Sum of all finding deltas (A - B)",
                    _amount(report.result.finding_delta_sum, signed=True),
                ),
                ("Complete finding count (key groups)", str(report.finding_count)),
                ("Review-required finding count", str(report.review_required_count)),
                ("Accepted tolerance variance count", str(report.accepted_variance_count)),
                ("Net accepted variance (A - B)", _amount(report.accepted_variance, signed=True)),
            ),
        ),
        _table(
            "category-totals",
            "Financial categories: counts are key groups, not source records",
            ("Category", "Finding count", "File A total", "File B total", "Net delta (A - B)"),
            (
                (
                    _text(CATEGORY_LABELS[category.category]),
                    str(category.count),
                    _amount(category.total_a),
                    _amount(category.total_b),
                    _amount(category.net_difference, signed=True),
                )
                for category in report.categories
            ),
        ),
        "<p>Accepted tolerance variance is included in control totals. Opposing accepted "
        "deltas can cancel. Exception-only deltas need not equal the control difference. "
        "Secondary mismatches and accepted inferred correspondence also require review, "
        "including when their financial delta is zero.</p></section>",
        '<section id="complete-findings"><h2>Complete financial findings</h2>',
        _findings(report),
        "<h3>Secondary comparison and correspondence boundaries</h3>",
        "<p>Secondary fields compare exact distinct evidence values. In grouped mode these "
        "are independent sets, not occurrence counts, cross-field associations or allocations. "
        "Other modes compare only eligible one-row-per-side groups; analyzed duplicate "
        "correspondence retains not_comparable secondary evidence.</p>",
        "<p>When enabled, bounded one-to-many correspondence uses the fixed policy shown above. "
        "Accepted "
        "inferences require review; residual rows remain in their parent finding. Ambiguity "
        "witnesses are alternatives, not allocations. Incomplete or bounded searches are "
        "not proof that no exact subset exists. Reporting does not search or infer matches. "
        "Discovery is advisory and does not change reconciliation truth.</p>",
        _details(report),
        "</section>",
        _review(report),
        "</main><footer><p>Generated only from the complete stored reporting snapshot. "
        "Analyst workflow annotations remain separate from financial findings. "
        "No accounting approval is asserted.</p></footer></body></html>\n",
    ]
    return "".join(parts).encode("utf-8")
