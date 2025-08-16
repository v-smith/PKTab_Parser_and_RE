from bs4 import BeautifulSoup

from pktablerex.table_parsing import extract_footnotes

test_footnotes = [('<td align="left" colspan="1" rowspan="1" valign="top"><italic>AUC<sub>0-∞</sub></italic>\n(<italic>µ</italic>g*hr/m<italic>l</italic>)</td>',
'AUC0-∞ (μ g.hr/ml )', []),]



for html, expected_text, expected_footnotes in test_footnotes:
    soup = BeautifulSoup(html, "html.parser")
    cell_tag = soup.find()
    print(cell_tag)
    cleaned_text, footnotes = extract_footnotes(cell_tag)
    a = 1