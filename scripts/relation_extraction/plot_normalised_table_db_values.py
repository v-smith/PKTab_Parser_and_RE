import pandas as pd

from pktablerex.data_visualisation import plot_dose_vs_value_for_top_parameter, plot_value_boxplots_by_parameter

df = pd.read_parquet("/home/vsmith/PycharmProjects/E2E_PK_Table_IE_Draft/data/extracted_relations/extracted_pk_table_db_with_cuinames_unitnorm.parquet")

# ---- NORMALISE DATA ----

a = 1



# ---- PLOTS ----
# scatter dose vs value for most common numeric parameter
plot_dose_vs_value_for_top_parameter(df, min_count=10)

# box-plots of numeric values for top parameter names
plot_value_boxplots_by_parameter(df, top_k=6, min_count=10)