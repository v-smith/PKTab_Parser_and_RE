import json
import os

import pandas as pd
from tqdm import tqdm

from pktablerex.table_parsing import parse_html_table, normalise_table_number
from pktablerex.utils import read_jsonl

input_path = "../../data/all_pk_tables/PKtableclassified_Oct2024_PKlabelonly.parquet"
footer_path = "/media/vsmith/Extreme SSD/Pubmed_OA/extracted_tables/allPK_tableswithfooters_Oct24.jsonl"
output_path = "../../data/parsed_pk_tables/parsed_pk_tables_updated.jsonl"

# Read input data
pk_tables = pd.read_parquet(input_path)
all_tables_with_footers = list(read_jsonl(footer_path))
print(f"Total tables: {len(pk_tables)}")

# Resume support
done_table_ids = set()
if os.path.exists(output_path):
    with open(output_path, "r") as f:
        for line in f:
            try:
                obj = json.loads(line)
                done_table_ids.add(obj.get("table_id"))
            except Exception:
                continue

# Stats counters
tables_with_numeric = 0
tables_with_footers = 0
total_parsed = 0
errors = 0
unknown_table_ids = 0

# Append mode for incremental writing
with open(output_path, "a") as out_f:
    for index, row in tqdm(pk_tables.iterrows(), total=len(pk_tables), desc="Parsing tables"):
        table_html = row['html']
        caption = row.get('caption')
        raw_table_id = row.get('table_number', '')
        pmid = row.get('pmid')
        pmcid = row.get('pmc')
        parent_id = normalise_table_number(raw_table_id)
        if parent_id == raw_table_id.strip():
            print("unresolvable table_id:", raw_table_id)
            unknown_table_ids += 1

        match_table_id = f"{pmcid} | {raw_table_id}"
        table_id = f"{pmid} | {parent_id}"
        if table_id in done_table_ids:
            continue

        # Extract footer
        footer = ""
        for paper in all_tables_with_footers:
            for tbl in paper.get("tables", []):
                if tbl.get("table_id") == match_table_id:
                    footer = tbl.get("footer", "")
                    break
            if footer:
                break

        # Normalise footer to string
        if isinstance(footer, list):
            footer = " ".join(str(x) for x in footer if x)
        footer = footer or ""

        try:
            table = parse_html_table(table_html, table_num=parent_id)
            table.pmid = pmid
            table.pmcid = pmcid
            table.caption = caption
            table.footer = footer
            table.table_id = table_id

            # Track stats
            if footer.strip():
                tables_with_footers += 1
            if any(cell.is_numeric for cell in table.cells):
                tables_with_numeric += 1
            else:
                continue  # skip tables with no numeric content

            out_f.write(json.dumps(table.to_dict()) + "\n")
            out_f.flush()
            total_parsed += 1

        except Exception as e:
            print(f"Error parsing table {match_table_id}: {e}")
            errors += 1

print(f"\n Parsing complete.")
print(f"Total tables parsed and saved: {total_parsed}")
print(f"Tables with footers: {tables_with_footers}")
print(f"Tables with numeric content: {tables_with_numeric}")
print(f"Errors encountered: {errors}")
print(f"Unknown tables ID errors: {unknown_table_ids}")

a = 1