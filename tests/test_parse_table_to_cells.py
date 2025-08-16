import json

import pytest

from pktablerex.table_parsing import parse_html_table, TableCell


# Utility: build expected TableCell from dict
def build_expected_cell(d):
    cell = TableCell(row=d["row"], col=d["col"], text=d["text"], cell_type=d.get("cell_type", "data_cell"))
    if "parent" in d:
        cell.effective_parent_cell = TableCell(row=0, col=0, text=d["parent"])  # dummy parent for comparison
    return cell

def compare_cells(actual: TableCell, expected: TableCell):
    assert actual.row == expected.row
    assert actual.col == expected.col
    assert actual.text.strip() == expected.text.strip()
    assert actual.cell_type == expected.cell_type
    if expected.effective_parent_cell:
        assert actual.effective_parent_cell is not None
        assert actual.effective_parent_cell.text.strip() == expected.effective_parent_cell.text.strip()

# Read all JSONL test cases
def load_test_cases(jsonl_path):
    test_cases = []
    with open(jsonl_path, encoding='utf-8') as f:
        for line in f:
            case = json.loads(line)
            test_cases.append((
                case["pmid"],
                case['html'],
                [build_expected_cell(c) for c in case['expected_cells']]
            ))
    return test_cases

# Parametrize tests with loaded cases
@pytest.mark.parametrize("table_num, table_html, expected_cells", load_test_cases("../tests/parsing_test_tables.jsonl"))
def test_table_parsing_from_jsonl(table_num, table_html, expected_cells):
    table = parse_html_table(table_html, table_num=table_num)

    for expected in expected_cells:
        match = [c for c in table.cells if c.row == expected.row and c.col == expected.col]
        assert match, f"Expected cell at ({expected.row}, {expected.col}) not found"
        compare_cells(match[0], expected)
