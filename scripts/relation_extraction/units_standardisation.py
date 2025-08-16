import pandas as pd

from pktablerex.units_normalisation import sample_units_global, sample_units_by_cui, \
    normalise_unit_with_split

df = pd.read_parquet("/home/vsmith/PycharmProjects/E2E_PK_Table_IE_Draft/data/extracted_relations/extracted_pk_relations_with_cui_names.parquet")

def _norm_cell(txt: str) -> str:
    return normalise_unit_with_split(txt, chooser="with_slash", denom_joiner="/")

def standardize_series(s: pd.Series) -> pd.Series:
    # robust: handle NaN, ensure strings, trim
    return (
        s.fillna("")
         .astype(str)
         .map(lambda x: _norm_cell(x.strip()))
    )


# overwrite originals (make a backup)
df = df.rename(columns={"parameter_units": "parameter_units_raw",
                         "dose_units": "dose_units_raw",
                         "sample_time_units": "sample_time_units_raw"})
for col in ["parameter_units_raw", "dose_units_raw", "sample_time_units_raw"]:
    df[col.replace("_raw", "")] = standardize_series(df[col])

df.to_parquet("/home/vsmith/PycharmProjects/E2E_PK_Table_IE_Draft/data/extracted_relations/extracted_pk_relations_with_cuinames_unitnorm.parquet")

# Ensure we have a "raw" column name to group on (optional helper)
df['sample_time_units_raw'] = df['sample_time_units'].fillna('')

# Count (raw, normalized) pairs and show the top N
topn_pairs = (
    df.groupby(['sample_time_units_raw', 'sample_time_units_std'], dropna=False)
      .size()
      .reset_index(name='count')
      .sort_values('count', ascending=False)
      .head(20)
)

print("\n--- Top N (raw → normalized) by frequency ---")
print(topn_pairs.to_string(index=False))

# 1) Global spot-check (50 unique raw units)
spot_global = sample_units_global(df, n=50, only_changed=False, random_state=42)

# 2) Global spot-check but only where normalisation changed the string
spot_global_changed = sample_units_global(df, n=50, only_changed=True, random_state=42)

# 3) Stratified: parameter_cui, up to 5 unique units per cui
spot_strat = sample_units_by_cui(df, per_cui=5, n_cuis=100, only_changed=False, random_state=42)

# 4) Stratified (changed-only) and save to CSV for manual review
spot_strat_changed = sample_units_by_cui(df, per_cui=5, n_cuis=12, only_changed=True, random_state=42)

# (Optional) If you have human-friendly CUI names in a column, include them:
# e.g., if df has 'parameter_cui_name' -> merge it in for readability:
cols_to_show = ["parameter_cui", "parameter_units_raw", "parameter_units_std"]
if "parameter_cui_name" in df.columns:
    # Rebuild samples including the name column
    spot_global = spot_global.merge(df[["parameter_cui", "parameter_cui_name"]].drop_duplicates(),
                                    on="parameter_cui", how="left")
    spot_strat = spot_strat.merge(df[["parameter_cui", "parameter_cui_name"]].drop_duplicates(),
                                  on="parameter_cui", how="left")
    cols_to_show = ["parameter_cui", "parameter_cui_name", "parameter_units_raw", "parameter_units_std"]


print("\n--- Stratified sample ---")
print(spot_strat[cols_to_show].to_string(index=False))


a = 1