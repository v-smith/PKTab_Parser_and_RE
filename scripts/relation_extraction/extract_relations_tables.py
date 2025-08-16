"""
Important cell keys:
1. row (int)
2. col (int)
3. text (string -cell text)
4. is_numeric (bool)
5. row_type (string - none or row_header_1, row_header_2, row_header_3, section_header)
6. col_type (string - none or col_header)
7. spanned_cells (list of cell co-ords e.g. [[0, 0]])
8. pred_spans (list of ner span dicts for different entity types in format {label, start, end, text})
"""

import pandas as pd
from tqdm import tqdm

from pktablerex.tab_relation_extraction import dict_to_table, extract_all_pk_relations, \
    merge_adjacent_central_dev_relations, cleanup_relations, fix_tilde_numeric_flags
from pktablerex.utils import read_jsonl, write_jsonl

annotated_tables = list(read_jsonl("/home/vsmith/PycharmProjects/E2E_PK_Table_IE_Draft/data/parsed_pk_tables/parsed_pk_tables_updated_allinference_integrated_doublecleaned_pkcaptioncontext.jsonl"))

all_extracted_relations = []

for table_dict in tqdm(annotated_tables):
    table = dict_to_table(table_dict)
    fix_tilde_numeric_flags(table)
    relations = extract_all_pk_relations(table)
    relations = merge_adjacent_central_dev_relations(relations, max_col_gap=2, max_row_gap=1)
    relations = cleanup_relations(relations)
    all_extracted_relations.extend(relations)

write_jsonl("/home/vsmith/PycharmProjects/E2E_PK_Table_IE_Draft/data/extracted_relations/extracted_pk_relations.jsonl", all_extracted_relations)

df = pd.DataFrame(all_extracted_relations)
print(df.head())
df.to_parquet("/home/vsmith/PycharmProjects/E2E_PK_Table_IE_Draft/data/extracted_relations/extracted_pk_relations.parquet", index=False)


a = 1


