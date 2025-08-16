import pandas as pd

from pktablerex.data_visualisation import nonempty_str, plot_categorical_context_distribution, \
    plot_categorical_context_distribution_disease, \
    plot_parameter_cui_distribution

df = pd.read_parquet("/home/vsmith/PycharmProjects/E2E_PK_Table_IE_Draft/data/extracted_relations/extracted_pk_relations_with_cui_names.parquet")

total_rows = len(df)

# ---- Core boolean masks ----
has_name_value = nonempty_str(df['parameter_name']) & df['value'].notna()
has_linked     = df['parameter_cui'].notna() & (df['parameter_cui'] != 'Q100:NIL')
has_measure    = nonempty_str(df['central_value_measure_type'])
has_units      = nonempty_str(df['parameter_units'])
has_deviation  = df['dev_value'].notna()

def pct(n, d=total_rows):
    return f"{(n / d * 100):.1f}%" if d else "n/a"

# ---- 1) Overall counts (denominator = total_rows) ----
overall = {
    "Total rows": total_rows,
    "Have parameter_name & value": has_name_value.sum(),
    "Linked parameter (CUI != Q100:NIL)": has_linked.sum(),
    "Central measure type present": has_measure.sum(),
    "Units present": has_units.sum(),
    "Deviation value present": has_deviation.sum(),
    "All four present (linked+measure+units+deviation)": (has_linked & has_measure & has_units & has_deviation).sum(),
}

overall_df = pd.DataFrame(
    [(k, v, pct(v)) for k, v in overall.items()],
    columns=["Metric", "Count", "Percent of total"]
)

# ---- 2) Conditioned on having name & value (denominator = rows with name+value) ----
den = has_name_value.sum()
def pct_nv(n):
    return f"{(n / den * 100):.1f}%" if den else "n/a"

cond = {
    "Rows with name & value (denominator)": den,
    "…and linked parameter": (has_name_value & has_linked).sum(),
    "…and central measure type": (has_name_value & has_measure).sum(),
    "…and units": (has_name_value & has_units).sum(),
    "…and deviation value": (has_name_value & has_deviation).sum(),
    "…and all four (linked+measure+units+deviation)": (has_name_value & has_linked & has_measure & has_units & has_deviation).sum(),
}

cond_df = pd.DataFrame(
    [(k, v, pct_nv(v)) for k, v in cond.items()],
    columns=["Metric (conditioned on name & value)", "Count", "Percent of name+value"]
)

# ---- 4) Extra context counts (unchanged from your code) ----
extra_cols = [
    'route', 'sample', 'num_subjects', 'dose', 'weight', 'age',
    'sample_time', 'drug', 'disease', 'species'
]
extra_counts = {col: df[col].notna().sum() for col in extra_cols}
extra_df = pd.DataFrame(
    [(c, extra_counts[c], pct(extra_counts[c])) for c in extra_cols],
    columns=["Context field", "Count", "Percent of total"]
)

# ---- Pretty print to console ----
print("\n== Overall (denominator = all rows) ==")
for _, row in overall_df.iterrows():
    print(f"{row['Metric']}: {row['Count']} ({row['Percent of total']})")

print("\n== Conditioned on having parameter_name & value ==")
for _, row in cond_df.iterrows():
    print(f"{row['Metric (conditioned on name & value)']}: {row['Count']} ({row['Percent of name+value']})")

print("\n== Extra context fields ==")
for _, row in extra_df.iterrows():
    print(f"{row['Context field']}: {row['Count']} ({row['Percent of total']})")

# ---- PLOT BARS ----
# bar of parameter names
plot_parameter_cui_distribution(df, exclude=("Q100:NIL",), flip_axes=False, plot_top_k=30)

# pk context bars
plot_categorical_context_distribution(df, col_name="route", top_n=10)
plot_categorical_context_distribution(df, col_name="sample", top_n=10)

# bern2 context bars
plot_categorical_context_distribution(df, col_name="drug_cui_name", top_n=15)
plot_categorical_context_distribution(df, col_name="species_cui_name", top_n=10)
plot_categorical_context_distribution_disease(df, col_name="disease_cui_name", top_n=10)


a = 1