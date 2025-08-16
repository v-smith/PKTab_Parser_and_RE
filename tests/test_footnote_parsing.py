import pytest
from bs4 import BeautifulSoup

from pktablerex.table_parsing import extract_footnotes


@pytest.mark.parametrize("html, expected_text, expected_footnotes", [
    # Simple <sup> letter notes
    ('<td>641.8 ± 305.1 <sup>b,e</sup></td>', "641.8 +/- 305.1", ["b", "e"]),

    # Numeric exponent-like <sup> should be ignored
    ('<td>10<sup>-3</sup></td>', "10^-3", []),

    # Symbolic notes
    ('<td>22.5 <sup>*</sup></td>', "22.5", ["*"]),

    # Inline symbol notes
    ('<td>53.2*</td>', "53.2", ["*"]),

    # Letters plus symbols
    ('<td>18.3 ± 0.2 <sup>a,*</sup></td>', "18.3 +/- 0.2", ["a", "*"]),

    # Mixed context: should skip as unit
    ('<td>mL<sup>-1</sup></td>', "mL^-1", []),

    # Symbol and letter with weird spacing
    ('<td>45.1 <sup>b,c</sup></td>', "45.1", ["b", "c"]),

    # Footnote-like parenthetical (not <sup>)
    ('<td>6.4 (0.5)b,c</td>', "6.4 (0.5)b,c", []),  # This one is not handled by extract_footnotes, only by is_numeric_cell


    ('<td colspan="1" rowspan="1">    <italic>K<sub>a</sub></italic> (h<sup>−1</sup>)</td>', 'Ka (h^-1)', []),

    ('<th align="left">Abcb1a/1b<sup>−/−</sup></th>', 'Abcb1a/1b-/-', []),

    ('<td align="left">17.5<sup>a,d</sup></td>', '17.5', ['a', 'd']),

    ('<th align="left" colspan="1" rowspan="1">Estimate and 90% CI for mean differences<xref ref-type="table-fn" rid="tf2-4">§</xref> (glulisine/aspart)</th>',
     'Estimate and 90% CI for mean differences (glulisine/aspart)',  ['§']),

    # difficult cases
    ('<td align="left" colspan="11" rowspan="1">Acetaminophen<xref ref-type="bibr" rid="psp412662-bib-0020"><sup>20</sup></xref></td>',
     "Acetaminophen", ["20"]),

    # mixed alpha numeric sup
    ('<td align="left" colspan="11" rowspan="1" style="padding-left:10%">Calvaresi et al., 2016<xref ref-type="bibr" rid="psp412662-bib-0025"><sup>25</sup></xref>, <xref ref-type="table-fn" rid="psp412662-note-0003"><sup>a</sup></xref></td>',
     "Calvaresi et al., 2016", ["25", "a"]),

    ('<td colspan="1" rowspan="1">    Beta, CL<sub>CR</sub> on CL/F<xref ref-type="table-fn" rid="T4F3"><sup><italic>c</italic></sup></td>',
     'Beta, CLCR on CL/F', ['c']),

    ('<td align="left" colspan="1" rowspan="1" valign="top"><italic>Vd<sub>§</sub></italic>(<italic>l</italic>/kg)</td>',
    'Vd (l/kg)', ["§"]),
])


def test_extract_footnotes(html, expected_text, expected_footnotes):
    soup = BeautifulSoup(html, "html.parser")
    cell_tag = soup.find()
    cleaned_text, footnotes = extract_footnotes(cell_tag)

    assert sorted(footnotes) == sorted(expected_footnotes)
    assert cleaned_text == expected_text
