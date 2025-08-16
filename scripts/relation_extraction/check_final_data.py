from pktablerex.utils import read_jsonl

DATA_PATH = "/home/vsmith/PycharmProjects/E2E_PK_Table_IE_Draft/data/parsed_pk_tables/parsed_pk_tables_updated_allinference_integrated_doublecleaned.jsonl"

annotated_tables = list(read_jsonl(DATA_PATH))

count = 0
tables_with_drug_spans = 0

for tbl in annotated_tables:
    has_drug = False
    for cell in tbl.get("cells", []):
        for span in cell.get("pred_spans", []):
            if span.get("label", "").lower() == "drug":
                count += 1
                has_drug = True
    if has_drug:
        tables_with_drug_spans += 1

print(f"Total 'drug' spans in cell pred_spans: {count}")
print(f"Tables containing at least one 'drug' span: {tables_with_drug_spans} / {len(annotated_tables)}")

a = 1