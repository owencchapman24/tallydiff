from collections import Counter
from datetime import date, datetime, time
from decimal import Decimal, localcontext
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from openpyxl.styles import Font

from tallydiff import (
    ColumnMapping,
    FindingCategory,
    IngestionError,
    Source,
    export_exceptions_csv,
    export_mapping_profile,
    ingest_csv,
    ingest_xlsx,
    inspect_xlsx_columns,
    inspect_xlsx_sheets,
    load_mapping_profile,
    reconcile,
)
from tallydiff.discovery import discover_xlsx


def ingest(data, **kwargs):
    return ingest_xlsx(
        data,
        source=Source.B,
        worksheet="Data",
        key_columns=["id"],
        amount_column="amount",
        **kwargs,
    )


def rewrite_xml(data, path, transform):
    with BytesIO() as output, ZipFile(BytesIO(data)) as original:
        with ZipFile(output, "w") as rewritten:
            for name in original.namelist():
                content = original.read(name)
                if name == path:
                    mutated = transform(content)
                    assert mutated != content, "fixture XML mutation must change the input"
                    content = mutated
                rewritten.writestr(name, content)
        return output.getvalue()


def test_sheet_names_order_hidden_and_single_sheet(xlsx_bytes):
    one = xlsx_bytes({" Export é ": [["id", "amount"]]})
    assert inspect_xlsx_sheets(one, source=Source.A) == (" Export é ",)
    many = xlsx_bytes(
        {"Second": [["id", "amount"]], " First é ": [["ref", "gross"]]},
        configure=lambda book: setattr(book[" First é "], "sheet_state", "hidden"),
    )
    assert inspect_xlsx_sheets(many, source=Source.B) == ("Second", " First é ")
    assert inspect_xlsx_columns(many, source=Source.B, worksheet=" First é ") == ("ref", "gross")
    with pytest.raises(IngestionError, match="does not exist"):
        inspect_xlsx_columns(many, source=Source.A, worksheet="First é")


@pytest.mark.parametrize(
    "header,reason",
    [
        (["id", "amount", "id"], "duplicate"),
        (["id", None, "amount"], "nonblank text"),
        (["id", "  ", "amount"], "nonblank text"),
        ([123, "amount"], "nonblank text"),
        ([date(2026, 1, 2), "amount"], "nonblank text"),
        (["=1+1", "amount"], "nonblank text"),
        ([], "missing header"),
    ],
)
def test_header_validation(xlsx_bytes, header, reason):
    with pytest.raises(IngestionError, match=reason) as error:
        inspect_xlsx_columns(xlsx_bytes({"Data": [header]}), source=Source.A, worksheet="Data")
    assert error.value.source_row == 1
    assert error.value.worksheet == "Data"


def test_exact_header_names_header_only_and_missing_selected_column(xlsx_bytes):
    data = xlsx_bytes({"Data": [[" id ", "amount"]]})
    assert inspect_xlsx_columns(data, source=Source.A, worksheet="Data") == (" id ", "amount")
    assert (
        ingest_xlsx(
            data, source=Source.A, worksheet="Data", key_columns=[" id "], amount_column="amount"
        )
        == ()
    )
    with pytest.raises(IngestionError, match="selected column is missing"):
        ingest(data)


@pytest.mark.parametrize(
    "value,expected",
    [
        ("  000123  ", "000123"),
        ("a  B-1", "a  B-1"),
        (123, "123"),
        (123.0, "123"),
        (123.25, "123.25"),
        (1e-7, "0.0000001"),
        (date(2026, 1, 2), "2026-01-02"),
        (datetime(2026, 1, 2, 3, 4, 5), "2026-01-02T03:04:05"),
        (time(3, 4, 5), "03:04:05"),
    ],
)
def test_key_conversion(xlsx_bytes, value, expected):
    record = ingest(xlsx_bytes({"Data": [["id", "amount"], [value, 1]]}))[0]
    assert record.key == (expected,)
    if isinstance(value, str):
        assert record.raw_fields["id"] == value


def test_numeric_key_format_does_not_reconstruct_leading_zeroes(xlsx_bytes):
    data = xlsx_bytes(
        {"Data": [["id", "amount"], [123, 1], ["000123", 2]]},
        configure=lambda book: setattr(book["Data"]["A2"], "number_format", "000000"),
    )
    assert [row.key for row in ingest(data)] == [("123",), ("000123",)]


@pytest.mark.parametrize(
    "value,expected",
    [
        (" $1,200.00 ", "1200.00"),
        ("(42.50)", "-42.50"),
        (100, "100"),
        (100.01, "100.01"),
        (-42.5, "-42.5"),
        (0, "0"),
        (0.1, "0.1"),
        (1234.12345678901, "1234.12345678901"),
        (1e-12, "0.000000000001"),
    ],
)
def test_amounts_use_decimal_text_never_binary_float_construction(xlsx_bytes, value, expected):
    data = xlsx_bytes(
        {"Data": [["id", "amount"], ["INV", value]]},
        configure=lambda book: setattr(book["Data"]["B2"], "number_format", "$#,##0.00"),
    )
    with localcontext() as context:
        context.prec = 2
        record = ingest(data)[0]
    assert record.amount == Decimal(expected)
    if value == 100.01:
        assert str(record.amount) == "100.01"
    if value == 100:
        assert str(record.amount) == "100"


@pytest.mark.parametrize(
    "column,value,reason",
    [
        ("id", None, "nonblank text"),
        ("id", "  ", "blank after trimming"),
        ("amount", None, "blank/boolean"),
        ("amount", "", "blank/boolean"),
        ("id", True, "nonblank text"),
        ("amount", False, "blank/boolean"),
        ("id", "=1+1", "formula"),
        ("amount", "=100+1", "formula"),
        ("id", "#N/A", "Excel error"),
        ("amount", "#DIV/0!", "Excel error"),
        ("amount", date(2026, 1, 2), "monetary text"),
        ("amount", "NaN", "amount"),
    ],
)
def test_selected_invalid_fields_have_full_context(xlsx_bytes, column, value, reason):
    row = [value, 1] if column == "id" else ["INV", value]
    data = xlsx_bytes({"Data": [["id", "amount"], row]})
    with pytest.raises(IngestionError, match=reason) as error:
        ingest(data)
    assert error.value.source is Source.B
    assert error.value.worksheet == "Data"
    assert error.value.source_row == 2
    assert error.value.column == column
    assert "File B, worksheet 'Data', worksheet row 2" in str(error.value)


@pytest.mark.parametrize("column", ["A", "B"])
def test_nonfinite_numeric_cell_rejected(xlsx_bytes, column):
    data = xlsx_bytes({"Data": [["id", "amount"], [123, 100.01]]})
    data = rewrite_xml(
        data,
        "xl/worksheets/sheet1.xml",
        lambda xml: xml.replace(
            (b"<v>123</v>" if column == "A" else b"<v>100.01</v>"), b"<v>1e309</v>"
        ),
    )
    with pytest.raises(IngestionError, match="finite") as error:
        ingest(data)
    assert error.value.source_row == 2


def test_cell_value_evidence_is_deterministic_and_immutable(xlsx_bytes):
    data = xlsx_bytes(
        {
            "Data": [
                ["id", "amount", "formula", "date", "datetime", "bool", "blank", "error", "memo"],
                [
                    " 000123 ",
                    1234.5,
                    "=SUM(B2:B2)",
                    date(2026, 1, 2),
                    datetime(2026, 1, 2, 3, 4, 5),
                    True,
                    None,
                    "#N/A",
                    'Café, "memo"\nnext',
                ],
            ]
        }
    )
    record = ingest(data)[0]
    assert dict(record.raw_fields) == {
        "id": " 000123 ",
        "amount": "1234.5",
        "formula": "=SUM(B2:B2)",
        "date": "2026-01-02",
        "datetime": "2026-01-02T03:04:05",
        "bool": "TRUE",
        "blank": "",
        "error": "#N/A",
        "memo": 'Café, "memo"\nnext',
    }
    assert ingest(data) == (record,)
    assert record.source_row == 2
    with pytest.raises(TypeError):
        record.raw_fields["id"] = "changed"


def test_trailing_formatted_rows_and_columns_ignored(xlsx_bytes):
    def format_trailing(book):
        book["Data"]["B5000"].number_format = "0.00"
        book["Data"]["Z1"].font = Font(bold=True)

    data = xlsx_bytes({"Data": [["id", "amount"], ["INV", 1]]}, configure=format_trailing)
    assert inspect_xlsx_columns(data, source=Source.A, worksheet="Data") == ("id", "amount")
    assert [row.source_row for row in ingest(data)] == [2]


@pytest.mark.parametrize(
    "original,replacement,reason,number",
    [
        (b'<row r="3">', b'<row r="2">', "row numbers", 2),
        (b'<row r="3">', b'<row r="1">', "row numbers", 1),
        (b'<row r="3">', b'<row r="1048577">', "row numbers", 1048577),
        (b'r="B3"', b'r="B4"', "cell reference", 3),
        (b'r="B3"', b'r="XFE3"', "cell columns", 3),
        (
            b"</v></c></row></sheetData>",
            b'</v></c><c r="B3" t="n"><v>100</v></c></row></sheetData>',
            "cell columns",
            3,
        ),
        (b'r="A3"', b'r="C3"', "cell columns", 3),
    ],
)
def test_ambiguous_coordinates_fail_both_reads(xlsx_bytes, original, replacement, reason, number):
    data = xlsx_bytes({"Data": [["id", "amount"], ["A", 1], ["B", 2]]})
    broken = rewrite_xml(
        data, "xl/worksheets/sheet1.xml", lambda xml: xml.replace(original, replacement)
    )
    assert inspect_xlsx_columns(broken, source=Source.B, worksheet="Data") == ("id", "amount")
    for read in (ingest, lambda data: discover_xlsx(data, source=Source.B, worksheet="Data")):
        with pytest.raises(IngestionError, match=reason) as error:
            read(broken)
        assert error.value.source is Source.B
        assert error.value.worksheet == "Data"
        assert error.value.source_row == number


def test_duplicate_header_coordinate_cannot_hide_a_column(xlsx_bytes):
    data = xlsx_bytes({"Data": [["id", "amount"]]})
    data = rewrite_xml(
        data, "xl/worksheets/sheet1.xml", lambda xml: xml.replace(b'r="B1"', b'r="A1"')
    )
    with pytest.raises(IngestionError, match="cell columns") as error:
        inspect_xlsx_columns(data, source=Source.B, worksheet="Data")
    assert error.value.source_row == 1


def test_extreme_trailing_formatting_uses_only_physical_rows(xlsx_bytes):
    import tallydiff.xlsx as module

    data = xlsx_bytes(
        {"Data": [["id", "amount"], ["A", 1]]},
        configure=lambda book: setattr(book["Data"]["XFD1048576"], "number_format", "0.00"),
    )
    with module._open(data, Source.B) as book:
        physical = module._iter_rows(book["Data"], Source.B, "Data")
        assert [index for index, _ in physical] == [1, 2, 1_048_576]
    assert [r.source_row for r in ingest(data)] == [2]
    assert discover_xlsx(data, source=Source.B, worksheet="Data").profile.row_count == 1


def test_sparse_data_gap_reports_first_missing_row(xlsx_bytes):
    data = xlsx_bytes({"Data": [["id", "amount"], ["A", 1]]})
    data = rewrite_xml(
        data,
        "xl/worksheets/sheet1.xml",
        lambda xml: xml.replace(
            b"</sheetData>", b'<row r="1048576"><c r="B1048576"><v>2</v></c></row></sheetData>'
        ),
    )
    with pytest.raises(IngestionError, match="blank interior") as error:
        ingest(data)
    assert error.value.source_row == 3


def test_implicit_coordinates_keep_real_row_numbers(xlsx_bytes):
    data = xlsx_bytes({"Data": [["id", "amount"], ["A", 1], ["B", 2]]})
    data = rewrite_xml(
        data,
        "xl/worksheets/sheet1.xml",
        lambda xml: xml.replace(b' r="3"', b"").replace(b' r="B3"', b""),
    )
    assert [(r.source_row, r.amount) for r in ingest(data)] == [(2, 1), (3, 2)]


def test_package_limit_is_inclusive_and_counts_unselected_sheets_before_reading(
    xlsx_bytes, monkeypatch
):
    import tallydiff.xlsx as module

    data = xlsx_bytes({"Data": [["id", "amount"], ["A", 1]], "Other": [["memo"], ["a" * 5000]]})
    with ZipFile(BytesIO(data)) as archive:
        size = sum(part.file_size for part in archive.infolist())
    assert size > len(data)
    monkeypatch.setattr(module, "_MAX_XLSX_UNPACKED_BYTES", size)
    assert ingest(data)[0].key == ("A",)

    monkeypatch.setattr(module, "_MAX_XLSX_UNPACKED_BYTES", size - 1)
    monkeypatch.setattr(ZipFile, "open", lambda *args, **kwargs: pytest.fail("read before limit"))
    with pytest.raises(IngestionError, match="uncompressed") as error:
        ingest(data)
    assert error.value.source is Source.B and error.value.worksheet == "Data"
    with pytest.raises(IngestionError, match="uncompressed"):
        inspect_xlsx_sheets(data, source=Source.A)


def test_duplicate_zip_part_is_rejected_before_header_inspection(xlsx_bytes):
    data = BytesIO(xlsx_bytes({"Data": [["id", "amount"], ["A", 1]]}))
    with ZipFile(data, "a") as archive, pytest.warns(UserWarning, match="Duplicate name"):
        archive.writestr("xl/worksheets/sheet1.xml", b"")
    with pytest.raises(IngestionError, match="duplicate XLSX package part"):
        inspect_xlsx_sheets(data.getvalue(), source=Source.A)


def test_sparse_sheet_budget_counts_missing_values_under_every_header(xlsx_bytes, monkeypatch):
    import tallydiff.xlsx as module

    data = xlsx_bytes(
        {"Data": [["id", "amount", "memo"], ["A", 1], ["B", 2], []]},
        configure=lambda book: setattr(book["Data"]["E500"], "number_format", "0.00"),
    )
    monkeypatch.setattr(module, "_MAX_XLSX_DATA_CELLS", 6)
    assert len(ingest(data)) == 2
    assert discover_xlsx(data, source=Source.B, worksheet="Data").profile.row_count == 2
    monkeypatch.setattr(module, "_MAX_XLSX_DATA_CELLS", 5)
    for read in (ingest, lambda data: discover_xlsx(data, source=Source.B, worksheet="Data")):
        with pytest.raises(IngestionError, match="including blanks") as error:
            read(data)
        assert error.value.source_row == 3 and error.value.worksheet == "Data"


def test_duplicate_worksheet_names_cannot_silently_select_the_first_sheet(xlsx_bytes):
    data = xlsx_bytes({"Data": [["id", "amount"], ["A", 1]], "Else": [["id", "amount"], ["A", 2]]})
    data = rewrite_xml(
        data, "xl/workbook.xml", lambda xml: xml.replace(b'name="Else"', b'name="Data"')
    )
    with pytest.raises(IngestionError, match="duplicate worksheet name"):
        inspect_xlsx_sheets(data, source=Source.B)
    with pytest.raises(IngestionError, match="duplicate worksheet name"):
        ingest(data)


def test_invalid_late_worksheet_attributes_are_contextual(xlsx_bytes):
    data = xlsx_bytes({"Data": [["id", "amount"], ["A", 1]]})
    broken = rewrite_xml(
        data,
        "xl/worksheets/sheet1.xml",
        lambda xml: xml.replace(b'<pageMargins left="0.75"', b'<pageMargins left="invalid"'),
    )
    with pytest.raises(IngestionError, match="could not read XLSX workbook") as error:
        ingest(broken)
    assert error.value.worksheet == "Data"


def test_shared_string_index_cannot_wrap_around_to_another_amount(xlsx_bytes):
    data = xlsx_bytes({"Data": [["id", "amount"], ["A", 1]]})
    data = rewrite_xml(
        data,
        "[Content_Types].xml",
        lambda xml: xml.replace(
            b"</Types>",
            b'<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.'
            b'openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>',
        ),
    )
    output = BytesIO(data)
    with ZipFile(output, "a") as archive:
        archive.writestr(
            "xl/sharedStrings.xml",
            b'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            b"<si><t>100</t></si><si><t>200</t></si></sst>",
        )

    def with_index(index):
        return rewrite_xml(
            output.getvalue(),
            "xl/worksheets/sheet1.xml",
            lambda xml: xml.replace(
                b'r="B2" t="n"><v>1</v>', b'r="B2" t="s"><v>' + str(index).encode() + b"</v>"
            ),
        )

    assert ingest(with_index(0))[0].amount == 100
    assert ingest(with_index(1))[0].amount == 200
    for index in (-1, 2):
        with pytest.raises(IngestionError, match="could not read XLSX workbook"):
            discover_xlsx(with_index(index), source=Source.B, worksheet="Data")
        with pytest.raises(IngestionError, match="could not read XLSX workbook"):
            ingest(with_index(index))


def test_interior_blank_row_rejected_but_no_partial_records_returned(xlsx_bytes):
    data = xlsx_bytes({"Data": [["id", "amount"], ["A", 1], [], ["B", 2]]})
    with pytest.raises(IngestionError, match="blank interior") as error:
        ingest(data)
    assert error.value.source_row == 3


def test_partial_row_and_extra_column_are_not_silently_dropped(xlsx_bytes):
    for row, reason in [(["A"], "blank/boolean"), (["A", 1, "extra"], "beyond the header")]:
        with pytest.raises(IngestionError, match=reason):
            ingest(xlsx_bytes({"Data": [["id", "amount"], row]}))


def test_incorrect_declared_dimensions_do_not_hide_records(xlsx_bytes):
    data = xlsx_bytes({"Data": [["id", "amount"], ["A", 1], ["B", 2]]})
    data = rewrite_xml(
        data,
        "xl/worksheets/sheet1.xml",
        lambda xml: xml.replace(b'ref="A1:B3"', b'ref="A1:A1"'),
    )
    assert [row.source_row for row in ingest(data)] == [2, 3]


@pytest.mark.parametrize("data", [b"not a workbook", b"PK\x03\x04broken"])
def test_corrupt_workbook_is_contextual(data):
    with pytest.raises(IngestionError, match="could not read XLSX workbook") as error:
        ingest(data)
    assert error.value.worksheet == "Data"


def test_corrupt_sheet_xml_and_missing_zip_part_are_contextual(xlsx_bytes):
    data = xlsx_bytes({"Data": [["id", "amount"], ["A", 1]]})
    broken = rewrite_xml(data, "xl/worksheets/sheet1.xml", lambda xml: b"<broken")
    with pytest.raises(IngestionError, match="could not read XLSX workbook"):
        ingest(broken)
    with BytesIO() as stream:
        with ZipFile(stream, "w") as archive:
            archive.writestr("dummy", "empty")
        with pytest.raises(IngestionError, match="could not read XLSX workbook"):
            inspect_xlsx_sheets(stream.getvalue(), source=Source.A)


def test_late_corrupt_sheet_is_contextual_and_closes_workbooks(xlsx_bytes, monkeypatch):
    import tallydiff.xlsx as module

    data = xlsx_bytes(
        {"Data": [["id", "amount"], *[[f"INV{index}", index] for index in range(1000)]]}
    )
    broken = rewrite_xml(
        data,
        "xl/worksheets/sheet1.xml",
        lambda xml: xml.replace(b"</sheetData>", b"</bad>"),
    )
    opened = []
    original = module.load_workbook

    def capture(*args, **kwargs):
        workbook = original(*args, **kwargs)
        opened.append(workbook)
        return workbook

    monkeypatch.setattr(module, "load_workbook", capture)
    # The workbook and header load successfully; corruption appears only when
    # the lazy worksheet parser reaches the end of the data region.
    assert inspect_xlsx_sheets(broken, source=Source.B) == ("Data",)
    assert inspect_xlsx_columns(broken, source=Source.B, worksheet="Data") == ("id", "amount")
    with pytest.raises(IngestionError, match="could not read XLSX workbook") as error:
        ingest(broken)
    assert error.value.source == Source.B
    assert error.value.worksheet == "Data"
    assert len(opened) == 3
    assert all(workbook._archive.fp is None for workbook in opened)


def test_resources_closed_on_success_and_validation_failure(xlsx_bytes, monkeypatch):
    import tallydiff.xlsx as module

    opened = []
    original = module.load_workbook

    def capture(*args, **kwargs):
        assert kwargs == {"read_only": True, "data_only": False, "keep_links": False}
        workbook = original(*args, **kwargs)
        opened.append(workbook)
        return workbook

    monkeypatch.setattr(module, "load_workbook", capture)
    ingest(xlsx_bytes({"Data": [["id", "amount"], ["A", 1]]}))
    with pytest.raises(IngestionError):
        ingest(xlsx_bytes({"Data": [["id", "amount"], ["A", "=1"]]}))
    assert all(workbook._archive.fp is None for workbook in opened)


@pytest.mark.parametrize("formats", [("xlsx", "xlsx"), ("csv", "xlsx"), ("xlsx", "csv")])
def test_245_acceptance_all_excel_combinations(acceptance_workbooks, formats):
    mapping = ColumnMapping(
        (("Vendor ID", "Supplier"), ("Invoice Number", "Invoice Ref")),
        "Invoice Amount",
        "Gross Amount",
    )
    profile = load_mapping_profile(export_mapping_profile(mapping))
    inputs = []
    for index, (kind, source, keys, amount, worksheet) in enumerate(
        [
            (formats[0], Source.A, mapping.keys_a, mapping.amount_a, "Ledger A"),
            (formats[1], Source.B, mapping.keys_b, mapping.amount_b, "Ledger B"),
        ]
    ):
        if kind == "xlsx":
            data = acceptance_workbooks[index]
            columns = inspect_xlsx_columns(data, source=source, worksheet=worksheet)
            assert set((*keys, amount)) <= set(columns)
            inputs.append(
                ingest_xlsx(
                    data, source=source, worksheet=worksheet, key_columns=keys, amount_column=amount
                )
            )
        else:
            text = (
                Path(__file__).resolve().parents[1]
                / "sample_data"
                / f"file_{source.value.lower()}.csv"
            ).read_text(encoding="utf-8-sig")
            inputs.append(ingest_csv(text, source=source, key_columns=keys, amount_column=amount))
    profile.validate_columns(tuple(inputs[0][0].raw_fields), tuple(inputs[1][0].raw_fields))
    result = reconcile(*inputs)
    assert (result.total_a, result.total_b, result.control_difference) == (2550, 2305, 245)
    assert result.finding_delta_sum == 245
    assert Counter(f.category for f in result.findings) == {
        FindingCategory.EXACT_MATCH: 1,
        FindingCategory.AMOUNT_MISMATCH: 1,
        FindingCategory.A_ONLY: 1,
        FindingCategory.B_ONLY: 1,
    }
    import csv

    exported = list(csv.DictReader(StringIO(export_exceptions_csv(result).decode("utf-8"))))
    assert [row["Delta (A - B)"] for row in exported] == ["+45", "+500", "-300"]
    assert [row.source_row for row in inputs[0]] == [2, 3, 4]


def test_tolerance_and_duplicates_use_unchanged_engine(xlsx_bytes):
    a = xlsx_bytes({"Data": [["id", "amount"], ["A", 100], ["DUP", 1], ["DUP", 2]]})
    b = xlsx_bytes({"Data": [["id", "amount"], ["A", 100.01], ["DUP", 3]]})
    records_a = ingest_xlsx(
        a, source=Source.A, worksheet="Data", key_columns=["id"], amount_column="amount"
    )
    result = reconcile(records_a, ingest(b), amount_tolerance=Decimal("0.01"))
    assert [f.category for f in result.findings] == [
        FindingCategory.WITHIN_TOLERANCE,
        FindingCategory.DUPLICATE_AMBIGUOUS,
    ]
    assert result.tolerated_delta_total == result.control_difference == Decimal("-0.01")
    assert len(result.exceptions[0].rows_a) == 2
    assert result.finding_delta_sum == result.control_difference


@pytest.mark.parametrize(
    "content_type",
    [
        b"application/vnd.ms-excel.sheet.macroEnabled.main+xml",
        b"application/vnd.openxmlformats-officedocument.spreadsheetml.template.main+xml",
    ],
)
def test_other_workbook_package_types_are_rejected_even_if_renamed(xlsx_bytes, content_type):
    data = xlsx_bytes({"Data": [["id", "amount"], ["A", 1]]})
    data = rewrite_xml(
        data,
        "[Content_Types].xml",
        lambda xml: xml.replace(
            b"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
            content_type,
        ),
    )
    with pytest.raises(IngestionError, match="only standard .xlsx"):
        ingest(data)


def test_unexpected_programming_failure_is_not_swallowed(xlsx_bytes, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("unexpected parser failure")

    monkeypatch.setattr("tallydiff.xlsx.load_workbook", fail)
    with pytest.raises(RuntimeError, match="unexpected parser failure"):
        ingest(xlsx_bytes({"Data": [["id", "amount"], ["A", 1]]}))


def test_invalid_typed_style_attribute_has_workbook_read_error(xlsx_bytes):
    data = xlsx_bytes({"Data": [["id", "amount"], ["A", 1]]})
    data = rewrite_xml(
        data, "xl/styles.xml", lambda xml: xml.replace(b'sz val="11"', b'sz val="invalid"')
    )
    with pytest.raises(IngestionError, match="could not read XLSX workbook"):
        inspect_xlsx_sheets(data, source=Source.A)


def test_downstream_value_error_propagates_unchanged_and_closes_workbook(xlsx_bytes):
    from tallydiff.xlsx import _open

    data = xlsx_bytes({"Data": [["id", "amount"], ["A", 1]]})
    unexpected = ValueError("unexpected downstream failure")
    with pytest.raises(ValueError) as error:
        with _open(data, Source.B, "Data") as workbook:
            assert workbook["Data"].title == "Data"
            raise unexpected
    assert error.value is unexpected
    assert workbook._archive.fp is None


def test_amount_column_can_also_supply_a_normalized_key(xlsx_bytes):
    data = xlsx_bytes({"Data": [["id", "amount"], [" 000123 ", 1.2]]})
    record = ingest_xlsx(
        data,
        source=Source.A,
        worksheet="Data",
        key_columns=["id", "amount"],
        amount_column="amount",
    )[0]
    assert record.key == ("000123", "1.2")
    assert record.amount == Decimal("1.2")
