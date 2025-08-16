import pytest
from pktablerex.units_normalisation import standardise_unit_string

def _normalise(u: str) -> str:
    """Call standardise_unit_string, preferring denom_joiner='/' if supported."""
    try:
        return standardise_unit_string(u, denom_joiner="/")
    except TypeError:
        # Older signature without denom_joiner
        return standardise_unit_string(u)

CASES = [
    ("mg/kg/day", "[mg] / [[d] · [kg]]"),
    ("mg.h/L", "[[h] · [mg]] / [l]"),
    ("mg L^-1", "[mg] / [l]"),
    ("µg/ml", "[µg] / [ml]"),
    ("micro g per l",  "[µg] / [l]"),
    ("mug  /  L", "[µg] / [l]"),
    ("μl·h^-1", "[µl] / [h]"),
    ("(mg.h/L)",  "[[h] · [mg]] / [l]"),
    ("nmol/L", "[nM] / [l]"),
    ("mmol", "[mM]"),
    ("min^-1", "[1] / [min]"),
    ("IU.kg^-1", "[IU] / [kg]"),
    ("day.kg ml^-1", "[[d] · [kg]] / [ml]"),
    ("h ng ml-1", "[[h] · [ng]] / [ml]"),
    ("h ng ml^-1", "[[h] · [ng]] / [ml]"),
    ("h nmol/ml", "[[h] · [nM]] / [ml]"),
    ("h ug/ml", "[[h] · [ug]] / [ml]"),
    ("h.kg/ml", "[[h] · [kg]] / [ml]"),
    ("h.ng.ml^-1.kg^-1", "[[h] · [ng]] / [[kg] · [ml]]"),
    ("l); (l/kg ", "[l] / [kg]"),
    ("l.min.kg^-1", "[[min] · [l]] / [kg]"),
    ("l/hr/kg^0", "[l] / [[h] · [kg]]"),
    ("l/kg-h", "[l] / [[h] · [kg]]"),
    ("liters/h/kg", "[l] / [[h] · [kg]]"),
    ("ng/ml)/(ng/g", "[g] / [ml]"),
    ("ml 68 kg^-1", "[ml] / [68kg]"),
    ("kg/m^2", "[kg] / [m]^2"),
    ("l kg^-1 h^-1", "[l] / [[h] · [kg]]"),
    ("mg m^-2" , "[mg] / [m]^2"),
    ("μgml^-1", "[µg] / [ml]"),
    ("hng/ml",  "[[h] · [ng]] / [ml]"),
    ("ng ml^-1 h", "[[h] · [ng]] / [ml]"),
    ("ml min^-1 kg^-1 " , "[ml] / [[min] · [kg]]"),
    ("l/0.927 m", "[l] / [0.927m]"),
    ("mg/kg)/(μg/ml", "[[mg] · [ml]] / [[µg] · [kg]]"),
    ("nmol ml^-1 min","[[min] · [nM]] / [ml]"),
    ("ml/min/1.73 m^2", "[ml] / [[min] · [1.73m]^2]")
]

@pytest.mark.parametrize("raw,expected", CASES, ids=[c[0] for c in CASES])
def test_standardise_unit_string_matches_expected(raw, expected):
    got = _normalise(raw)
    assert got == expected, f"{raw!r} → expected {expected!r}, got {got!r}"

def test_standardise_unit_string_idempotent():
    """Normalising twice should be a no-op."""
    for raw, _ in CASES:
        once = _normalise(raw)
        twice = _normalise(once)
        assert twice == once, f"Idempotency failed for {raw!r}: once={once!r}, twice={twice!r}"
