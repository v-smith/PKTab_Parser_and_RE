import pytest

from pktablerex.table_parsing import is_numeric_cell, DASH_RE


@pytest.mark.parametrize("text,expected", [
    # Should be recognised as numeric
    ("0.46+/-0.07△", True),
    ("0.58+/-0.14 ∆", True),
    ("0.658 (FIXED)", True),
    ("0.455 [FIX]", True),
    ("0.75 FIX", True),
    ("− 0.0230", True),
    (">99.99", True),
    ("⩽0.001", True),
    ("<130 (<130–<130)", True),
    ("< 2.2 × 10−16", True),
    ("≤15, ± 0.23", True),
    ("× 0.524", True),
    ("[2,688‐70,300]", True),
    ("[148‐14,200]", True),
    ("(−0.0623 to 0.262)", True),
    ("6.59a,c", True),
    ("673.7 ± 224.1 c,f", True),
    ("6.4 (0.5)b,c", True),
    ("-15", True),
    ("0.001", True),
    ("3.14 ± 0.15", True),
    ("10e-5", True),
    ("4 x 10^6", True),
    (".0019", True),

    # Should NOT be recognised
    ("6 (n=3)", False),
    ("n=3", False),
    ("m5", False),
    ("Approximately 5", False),
    ("20mg", False),
    ("N/A", False),
    ("abc123", False),
    ("mean (sd)", False),
    ("value", False),
])
def test_is_numeric_cell(text, expected):
    text = DASH_RE.sub("-", text)
    assert is_numeric_cell(text) == expected
