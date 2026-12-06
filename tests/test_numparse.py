from decimal import Decimal as D

import pytest

from paperaudit.extract.numparse import find_numbers, parse_number


@pytest.mark.parametrize(
    "token, expected",
    [
        ("-105.214", D("-105.214")),
        ("−105.214", D("-105.214")),          # Unicode minus
        ("4.2817E + 03", D("4281.7")),             # spaced exponent
        ("2.71828E-31", D("2.71828E-31")),
        ("1.2×10⁻⁵", D("1.2E-5")),                 # superscript exponent
        ("1.2 × 10−5", D("1.2E-5")),          # Unicode minus in exponent
        ("1.2x10^-5", D("1.2E-5")),
        ("10³", D("1000")),
        ("1,234.5", D("1234.5")),
        (".5", D("0.5")),
        ("0", D("0")),
    ],
)
def test_parse_values(token, expected):
    pn = parse_number(token)
    assert pn.status == "ok"
    assert pn.value == expected


def test_attached_unit():
    pn = parse_number("18.42ms")
    assert pn.value == D("18.42") and pn.unit == "ms"


def test_percent_with_space():
    pn = parse_number("81 %")
    assert pn.value == D("81") and pn.unit == "%"


def test_plus_minus_and_qualifier():
    pn = parse_number("≈1.85 ± 0.02")
    assert pn.value == D("1.85")
    assert pn.uncertainty == D("0.02")
    assert pn.qualifier == "approx"


def test_failure_is_reported_not_zero():
    pn = parse_number("n/a")
    assert pn.status == "failed" and pn.value is None


def test_precision_and_interval():
    pn = parse_number("0.0200")
    assert pn.decimals == 4 and pn.sig_figs == 3
    assert parse_number("1.4").interval() == (D("1.35"), D("1.45"))
    lo, hi = parse_number("4.2817E+03").interval()
    assert lo == D("4281.65") and hi == D("4281.75")


def test_ambiguous_trailing_zeros_flagged():
    assert "ambiguous_trailing_zeros" in parse_number("1500").notes


def test_range_dash_is_not_minus():
    vals = [n.value for n in find_numbers("QP 20–40 were used")]
    assert vals == [D("20"), D("40")]


def test_negative_range():
    vals = [n.value for n in find_numbers("from −50 to −30 dB")]
    assert vals == [D("-50"), D("-30")]


def test_identifiers_are_skipped():
    vals = [n.value for n in find_numbers("SDK12.4 and Fig.10 and x2")]
    assert vals == []


def test_table_row_tokens():
    row = "Ours −72.15 2.104 Baseline −39.47 1.52"
    vals = [n.value for n in find_numbers(row)]
    assert vals == [D("-72.15"), D("2.104"), D("-39.47"), D("1.52")]


def test_offsets_point_into_source():
    text = "latency 18.42ms vs 512.30 ms"
    nums = find_numbers(text)
    assert [text[n.start:n.end] for n in nums] == ["18.42ms", "512.30"]
    assert nums[0].unit == "ms"


def test_minus_char_noted():
    pn = parse_number("−0.4187")
    assert any(n.startswith("minus_char_U+2212") for n in pn.notes)
