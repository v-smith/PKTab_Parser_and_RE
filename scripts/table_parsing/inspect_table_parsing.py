import webbrowser

from tqdm import tqdm

from pktablerex.table_parsing import parse_html_table, normalize_table_number
from pktablerex.utils import read_jsonl

my_examples = list(read_jsonl("/tests/parsing_test_tables.jsonl"))
pmids = []
correct_new = ["31061152", "33753329","14735174", "35266811"]
my_examples_incorrect = [x for x in my_examples if x["pmid"] in pmids]
print(f"Incorrect examples: {len(my_examples_incorrect)}")

for row in tqdm(my_examples_incorrect):
    table_html = row['html']
    raw_table_id = row['table_id']
    print(row["pmid"])

    parent_id = normalize_table_number(raw_table_id)
    subtable_id = "A"
    subtable = parse_html_table(table_html, table_id=subtable_id)
    with open("../temp_table.html", "w") as f:
        f.write(subtable.table_html)
    webbrowser.open("../temp_table.html")

    # inspect cells
    print("\n")
    current_row = 0
    for c in subtable.cells:
        if c.row > current_row:
            print("\n")
        print(f"Row {c.row}, Col {c.col} | Text: '{c.text}' | Type: {c.cell_type} | Numeric: {c.is_numeric} | Footnote: {c.footnotes}"
              f"| Col_type: {c.col_type} | Spanned cells: {c.spanned_cells}| Parent: {c.effective_parent_cell.text if c.effective_parent_cell else 'None'}")
        print(f"Html: {c.html}")
        current_row = c.row
    a = 1
