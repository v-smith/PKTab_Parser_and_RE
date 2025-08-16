from pktablerex.utils import read_jsonl

parsed_tables = list(read_jsonl("/home/vsmith/PycharmProjects/E2E_PK_Table_IE_Draft/data/parsed_pk_tables/parsed_pk_tables_updated.jsonl"))
print(f"Total Parsed Tables: {len(parsed_tables)}")

tables_with_footers = len([x for x in parsed_tables if x.get("footer", "")])
tables_with_captions = len([x for x in parsed_tables if x.get("caption", "")])
print(f"Tables with footers: {tables_with_footers}")
print(f"Tables with captions: {tables_with_captions}")

# 1. Total number of cells parsed
total_cells = sum(len(table.get("cells", [])) for table in parsed_tables)

# 2. Total number of numeric cells
total_numeric_cells = sum(
    1 for table in parsed_tables
    for cell in table.get("cells", [])
    if cell.get("is_numeric")
)

print(f"Total cells parsed: {total_cells:,}")
print(f"Total numeric cells: {total_numeric_cells:,}")




a = 1