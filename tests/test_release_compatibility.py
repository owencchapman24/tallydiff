"""Replay files produced by tagged versions. Also runs with an isolated wheel."""

import json
import unittest
from decimal import Decimal
from html import escape
from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook

import tallydiff as td

FILES = Path(__file__).resolve().parent / "fixtures" / "upgrade"
SPLIT_NOTE = "Two payments confirmed."
TEAM_NOTE = "Check Ops vs Support.\nContact Renée."


def _replay(*, worksheet="Current", line_ending=b"\n"):
    a = (FILES / "invoices.xlsx").read_bytes()
    b = (FILES / "payments.csv").read_bytes().replace(b"\n", line_ending)
    profile = td.load_mapping_profile((FILES / "profile-v0.9.0.json").read_bytes())
    mapping = profile.mapping
    left = td.ingest_xlsx(
        a,
        source=td.Source.A,
        worksheet=worksheet,
        key_columns=mapping.keys_a,
        amount_column=mapping.amount_a,
        comparison_columns=mapping.comparisons_a,
    )
    right = td.ingest_csv(
        b.decode("utf-8"),
        source=td.Source.B,
        key_columns=mapping.keys_b,
        amount_column=mapping.amount_b,
        comparison_columns=mapping.comparisons_b,
    )
    result = td.reconcile(
        left,
        right,
        mode=profile.reconciliation_mode,
        key_normalization=profile.key_normalization,
        amount_tolerance=profile.amount_tolerance,
        comparison_fields=mapping.comparison_fields,
    )
    manifest = dict(
        data_a=a, data_b=b, format_a="xlsx", worksheet_a=worksheet, format_b="csv", mapping=mapping
    )
    return td.bind_review_result(result, **manifest), manifest


class SavedFileUpgrade(unittest.TestCase):
    def test_released_mapping_profiles(self):
        for schema, tag, mode in (
            (1, "v0.2.0", td.ReconciliationMode.UNIQUE),
            (2, "v0.3.0", td.ReconciliationMode.GROUPED_BY_KEY),
            (3, "v0.4.0", td.ReconciliationMode.GROUPED_BY_KEY),
            (4, "v0.5.0", td.ReconciliationMode.GROUPED_BY_KEY),
            (5, "v0.9.0", td.ReconciliationMode.BOUNDED_ONE_TO_MANY),
        ):
            with self.subTest(release=tag):
                source = (FILES / f"profile-{tag}.json").read_bytes()
                self.assertEqual(json.loads(source)["version"], schema)
                profile = td.load_mapping_profile(source)
                comparisons = (td.ComparisonFieldMapping("Team", "Dept"),) if schema >= 4 else ()
                self.assertEqual(
                    profile.mapping,
                    td.ColumnMapping(
                        (("Invoice", "Ref"),), "Due", "Paid", comparison_fields=comparisons
                    ),
                )
                self.assertIs(profile.reconciliation_mode, mode)
                self.assertEqual(str(profile.amount_tolerance), "0.0100")
                self.assertEqual(
                    profile.key_normalization,
                    td.KeyNormalizationConfig((td.KeyNormalizationRules(casefold=True),))
                    if schema >= 3
                    else None,
                )
                self.assertEqual(
                    profile.one_to_many_policy,
                    td.EXACT_UNIQUE_ONE_TO_MANY_POLICY if schema == 5 else None,
                )
                migrated = td.export_mapping_profile(
                    profile.mapping,
                    amount_tolerance=profile.amount_tolerance,
                    reconciliation_mode=profile.reconciliation_mode,
                    key_normalization=profile.key_normalization,
                )
                self.assertEqual(td.load_mapping_profile(migrated), profile)
                if schema == 5:
                    self.assertEqual(migrated, source)

    def test_saved_review_restores_both_zero_delta_exceptions(self):
        binding, manifest = _replay()
        result = binding.result
        self.assertEqual(result.control_difference, Decimal("0.01"))
        self.assertEqual([f.key for f in result.exceptions], [("inv-01",), ("inv-02",)])
        source = (FILES / "review-v0.9.0.json").read_bytes()
        session = td.load_review_session(source, binding=binding)
        self.assertEqual(
            session.reviews,
            (
                td.FindingReview(("inv-01",), td.ReviewDisposition.REVIEW_COMPLETE, SPLIT_NOTE),
                td.FindingReview(("inv-02",), td.ReviewDisposition.NEEDS_FOLLOW_UP, TEAM_NOTE),
            ),
        )
        self.assertEqual(td.export_review_session(session), source)
        report = td.build_report(
            result, **manifest, label_a="Renamed.xlsx", label_b="Paid.csv", review_session=session
        )
        html = td.export_report_html(report).decode("utf-8")
        for note in (SPLIT_NOTE, TEAM_NOTE):
            self.assertIn(escape(json.dumps(note)), html)
        book = load_workbook(BytesIO(td.export_report_xlsx(report)), read_only=True)
        try:
            rows = list(book["Analyst review"].values)
            self.assertEqual([json.loads(row[2]) for row in rows[1:]], [SPLIT_NOTE, TEAM_NOTE])
        finally:
            book.close()

    def test_equivalent_values_do_not_override_source_identity(self):
        # Both worksheets have identical rows. The selected sheet and original CSV
        # line endings still belong to the saved review's identity.
        source = (FILES / "review-v0.9.0.json").read_bytes()
        for change in ({"worksheet": "Archive"}, {"line_ending": b"\r\n"}):
            with self.subTest(change=change):
                binding, _ = _replay(**change)
                with self.assertRaises(td.ReviewSessionError):
                    td.load_review_session(source, binding=binding)


if __name__ == "__main__":
    unittest.main()
