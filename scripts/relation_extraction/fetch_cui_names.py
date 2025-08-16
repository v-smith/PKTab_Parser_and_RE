# --- Load your dataframe ---
import pandas as pd

from pktablerex.cui_canonical_name_collection import enrich_with_canonical_names, print_enrichment_summary, \
    print_failed_fetches

df = pd.read_parquet(
    "/home/vsmith/PycharmProjects/E2E_PK_Table_IE_Draft/data/extracted_relations/extracted_pk_relations.parquet"
)

"""chebi_mask = df['drug_cui'].astype('string').str.contains(
    r'^\s*chebi(?=[:/])', case=False, na=False
)
chebi_df = df.loc[chebi_mask].copy()[:100]"""

df2 = enrich_with_canonical_names(df, show_progress=True, progress_prefix="[batch-1] ")

print_enrichment_summary(df=df2, cui_col='drug_cui', name_col='drug_cui_name', entity_title='Drug')
print_enrichment_summary(df=df2, cui_col='disease_cui', name_col='disease_cui_name', entity_title='Disease')
print_enrichment_summary(df=df2, cui_col='species_cui', name_col='species_cui_name', entity_title='Species')

print_failed_fetches(df2, 'drug_cui', 'drug_cui_name', 'Drug', prefixes=['mesh','chebi'])
print_failed_fetches(df2, 'disease_cui', 'disease_cui_name', 'Disease', prefixes=['mesh'])
print_failed_fetches(df2, 'species_cui', 'species_cui_name', 'Species', prefixes=['ncbitaxon','taxonomy','taxon'])

# NORMALISE NEW TEXT COLUMNS TO LOWER CASE
name_cols = [
    'species_cui_name', 'drug_cui_name', 'disease_cui_name'
]

for col in name_cols:
    if col in df2.columns:
        df2[col] = df2[col].astype('string').str.strip().str.lower()
        df2[col] = df2[col].str.replace(r'\s+', ' ', regex=True)


df2.to_parquet("/home/vsmith/PycharmProjects/E2E_PK_Table_IE_Draft/data/extracted_relations/extracted_pk_relations_with_cui_names.parquet", index=False)

a = 1