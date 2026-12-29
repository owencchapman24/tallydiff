"""Mapping profile admission protects both ends of the portable JSON format."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

import tallydiff.profiles as profiles
from tallydiff import (
    ColumnMapping,
    ComparisonFieldMapping,
    ProfileError,
    export_mapping_profile,
    load_mapping_profile,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "upgrade"
MAPPING = ColumnMapping(
    (('Invoice "[[[[[[[[[["\\', "编号"),),
    "Total",
    "Paid",
    comparison_fields=(ComparisonFieldMapping("Department", "Team 🧾"),),
)


def _forbidden(*args, **kwargs):
    pytest.fail("An oversized or deeply nested profile reached the JSON parser")


@pytest.mark.parametrize("tag", ["0.2.0", "0.3.0", "0.4.0", "0.5.0", "0.9.0"])
def test_released_profiles_accept_one_optional_bom_in_bytes_or_text(tag):
    original = (FIXTURES / f"profile-v{tag}.json").read_bytes()
    expected = load_mapping_profile(original)
    incoming = b"\xef\xbb\xbf" + original
    assert load_mapping_profile(incoming) == load_mapping_profile(incoming.decode()) == expected
    with pytest.raises(ProfileError, match="valid UTF-8 JSON"):
        load_mapping_profile(b"\xef\xbb\xbf" + incoming)


def test_oversized_bytes_are_rejected_before_decode_or_parse(monkeypatch):
    class Unreadable(bytes):
        def decode(self, *args, **kwargs):
            pytest.fail("An oversized byte input reached the decoder")

    assert profiles._MAX_PROFILE_BYTES == 8 * 1024 * 1024
    monkeypatch.setattr(profiles, "_MAX_PROFILE_BYTES", 4)
    monkeypatch.setattr(profiles.json, "loads", _forbidden)
    with pytest.raises(ProfileError, match="input exceeds"):
        load_mapping_profile(Unreadable(b"\xff" * 5))


@pytest.mark.parametrize("as_text", [False, True])
@pytest.mark.parametrize("bom", ["", "\ufeff"])
def test_utf8_budget_counts_raw_multibyte_characters_whitespace_and_bom(monkeypatch, as_text, bom):
    document = json.loads(export_mapping_profile(MAPPING))
    text = bom + json.dumps(document, ensure_ascii=False) + "\n"
    size = len(text.encode())
    assert size > len(text)
    data = text if as_text else text.encode()
    monkeypatch.setattr(profiles, "_MAX_PROFILE_BYTES", size)
    assert load_mapping_profile(data).mapping == MAPPING
    monkeypatch.setattr(profiles, "_MAX_PROFILE_BYTES", size - 1)
    monkeypatch.setattr(profiles.json, "loads", _forbidden)
    with pytest.raises(ProfileError, match="input exceeds"):
        load_mapping_profile(data)


@pytest.mark.parametrize("data", ["[" * 1000 + "]" * 1000, '{"x":' * 9 + "0" + "}" * 9])
def test_rejects_extreme_nesting_before_parsing(monkeypatch, data):
    monkeypatch.setattr(profiles.json, "loads", _forbidden)
    with pytest.raises(ProfileError, match="nesting"):
        load_mapping_profile(data)


def test_safe_depth_still_requires_a_profile_object():
    with pytest.raises(ProfileError, match="must be an object"):
        load_mapping_profile("[" * 8 + "]" * 8)


@pytest.mark.parametrize("bad", ["\ud800", "\udfff"])
def test_lone_surrogates_are_rejected_as_text_and_as_json_escapes(bad):
    data = export_mapping_profile(MAPPING).decode()
    with pytest.raises(ProfileError, match="UTF-8"):
        load_mapping_profile(data.replace("Paid", bad))
    with pytest.raises(ProfileError, match="UTF-8"):
        load_mapping_profile(data.replace('"Paid"', json.dumps(bad)).encode())
    with pytest.raises(ProfileError, match="UTF-8"):
        export_mapping_profile(ColumnMapping((("id", "ref"),), bad, "Paid"))


@pytest.mark.parametrize("number", ["9" * 5000, "1e" + "9" * 5000])
def test_numeric_tokens_are_bounded_independently_of_decimal_text(number):
    tolerance = Decimal("0." + "7" * 5000)
    data = export_mapping_profile(MAPPING, amount_tolerance=tolerance)
    assert load_mapping_profile(data).amount_tolerance.as_tuple() == tolerance.as_tuple()
    with pytest.raises(ProfileError, match="oversized number"):
        load_mapping_profile(data.decode().replace('"version": 5', f'"version": {number}'))


def test_writer_counts_ascii_escapes_and_final_line_feed(monkeypatch):
    data = export_mapping_profile(MAPPING)
    assert data.endswith(b"\n") and data.isascii()
    monkeypatch.setattr(profiles, "_MAX_PROFILE_BYTES", len(data))
    assert export_mapping_profile(MAPPING) == data
    assert load_mapping_profile(data).mapping == MAPPING
    monkeypatch.setattr(profiles, "_MAX_PROFILE_BYTES", len(data) - 1)
    with pytest.raises(ProfileError, match="export exceeds"):
        export_mapping_profile(MAPPING)


def test_compact_import_can_still_be_used_when_canonical_export_would_be_larger(monkeypatch):
    compact = json.dumps(
        json.loads(export_mapping_profile(MAPPING)), ensure_ascii=False, separators=(",", ":")
    ).encode()
    monkeypatch.setattr(profiles, "_MAX_PROFILE_BYTES", len(compact))
    profile = load_mapping_profile(compact)
    with pytest.raises(ProfileError, match="export exceeds"):
        export_mapping_profile(profile.mapping)
    assert profile.mapping == MAPPING


@pytest.mark.parametrize("amount", ["1e1000", "1e-1000", "-0e-1000", "1" * 500 + "." + "2" * 500])
def test_writer_rejects_excessive_fixed_point_expansion_before_formatting(monkeypatch, amount):
    class Unformattable(Decimal):
        def __format__(self, spec):
            pytest.fail("An oversized tolerance reached fixed-point formatting")

    monkeypatch.setattr(profiles, "_MAX_PROFILE_BYTES", 999)
    with pytest.raises(ProfileError, match="export exceeds"):
        export_mapping_profile(MAPPING, amount_tolerance=Unformattable(amount))


def test_wide_multilingual_profile_remains_portable():
    columns = tuple(
        ComparisonFieldMapping(f"A{'目' * 26}{index:05}", f"B{'目' * 26}{index:05}")
        for index in range(1021)
    )
    mapping = ColumnMapping(
        (("Office", "Branch"), ("Invoice", "Ref")), "Gross", "Paid", comparison_fields=columns
    )
    assert load_mapping_profile(export_mapping_profile(mapping)).mapping == mapping
