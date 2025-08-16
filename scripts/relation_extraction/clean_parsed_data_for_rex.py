from collections import Counter

from pktablerex.utils import read_jsonl, write_jsonl

annotated_tables = list(read_jsonl("/home/vsmith/PycharmProjects/E2E_PK_Table_IE_Draft/data/parsed_pk_tables/parsed_pk_tables_updated_allinference_integrated_cleaned.jsonl"))

print(annotated_tables[0]["cells"][0].keys())

# 1. find out if cell is row or col header type - counts of these, do we need to consolidate info. Check "cell_type", "col_type", "row_type", maybe under one key?
# Create counters for each key
cell_type_counter = Counter()
col_type_counter = Counter()
row_type_counter = Counter()

# Iterate through the tables and cells
for table in annotated_tables:
    for cell in table.get("cells", []):
        if "cell_type" in cell:
            cell_type_counter[cell["cell_type"]] += 1
        if "col_type" in cell:
            col_type_counter[cell["col_type"]] += 1
        if "row_type" in cell:
            row_type_counter[cell["row_type"]] += 1

# Print the results
print("Cell Types:", cell_type_counter)
print("Col Types:", col_type_counter)
print("Row Types:", row_type_counter)

valid_row_types = {
    "row_header_1",
    "row_header_2",
    "row_header_3",
    #"row_header_4",
    "section_header"
}
row_type_counter = Counter()

for table in annotated_tables:
    for cell in table.get("cells", []):
        # remove cell type
        cell.pop("cell_type")
        # consolidatie col and row types into one key? or leave as is ?
        # remove "labels" and "entities" keys.
        cell.pop("labels")
        cell.pop("entities")
        # consider renaming cell "predicted_ner_spans" or "pred_label"
        cell["pred_spans"] = cell.pop("predicted_ner_spans")
        # also remove row header below level 3 or 4? as likely these are not row headers? - or check these?
        if "row_type" in cell and cell["row_type"] not in valid_row_types:
            cell["row_type"] = None
        row_type_counter[cell.get("row_type")] += 1


print("Cleaned Row Types:", row_type_counter)

print(len(annotated_tables))
write_jsonl("/home/vsmith/PycharmProjects/E2E_PK_Table_IE_Draft/data/parsed_pk_tables/parsed_pk_tables_updated_allinference_integrated_doublecleaned.jsonl", annotated_tables)