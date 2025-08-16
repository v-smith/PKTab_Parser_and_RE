import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter


# ---- helpers ----
def nonempty_str(s: pd.Series) -> pd.Series:
    return s.notna() & s.astype(str).str.strip().ne('')

def counts_top_n_with_other(series: pd.Series, n=10) -> pd.Series:
    ser = series[nonempty_str(series)].astype(str)
    if ser.empty:
        return pd.Series(dtype=int)
    counts = ser.value_counts()
    if len(counts) <= n:
        return counts
    top = counts.iloc[:n]
    other = pd.Series({'Other': counts.iloc[n:].sum()})
    return pd.concat([top, other])

def coerce_numeric(s: pd.Series) -> pd.Series:
    # handles strings like "1,234" or "  3.2 ± 0.4"; keeps only leading numeric token
    cleaned = (
        s.astype(str)
         .str.replace(',', '', regex=False)
         .str.extract(r'([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)')[0]
    )
    return pd.to_numeric(cleaned, errors='coerce')

def top_numeric_parameter_names(df: pd.DataFrame, top_k=6, min_count=10):
    """Find parameter_names with enough numeric 'value' entries."""
    if 'parameter_name' not in df or 'value' not in df:
        return []
    tmp = df.copy()
    tmp['value_num'] = coerce_numeric(tmp['value'])
    mask = nonempty_str(tmp['parameter_name']) & tmp['value_num'].notna()
    grp = tmp[mask].groupby('parameter_name')['value_num'].count().sort_values(ascending=False)
    # prefer parameters with at least min_count numeric values; fall back to top_k if needed
    eligible = grp[grp >= min_count]
    if eligible.empty:
        eligible = grp
    return list(eligible.head(top_k).index)

# ---- 1) Pie: parameter_cui frequency (top 10 + Other) ----

def plot_parameter_cui_pie(df, top_n=10, exclude_nil=True, min_pct_to_label=1.0):
    # prep counts
    ser = df.get('parameter_cui')
    if ser is None:
        print("No 'parameter_cui' column.")
        return
    if exclude_nil:
        ser = ser[ser != 'Q100:NIL']
    counts = counts_top_n_with_other(ser, n=top_n)
    if counts.empty:
        print("No data to plot for parameter_cui.")
        return

    # move 'Other' to the end (if present)
    if 'Other' in counts.index:
        other_val = counts['Other']
        counts = counts.drop('Other')
        counts = pd.concat([counts, pd.Series({'Other': other_val})])

    values = counts.values
    labels = counts.index.astype(str)
    total = values.sum()
    fracs = values / total * 100

    # colors (distinct) + make 'Other' light gray if present
    colors = plt.cm.tab20(np.linspace(0, 1, len(values)))
    if labels[-1] == 'Other':
        colors[-1] = (0.8, 0.8, 0.8, 1.0)  # light gray

    fig, ax = plt.subplots()
    wedges, _texts = ax.pie(
        values,
        startangle=90,
        labels=None,             # we’ll annotate manually
        colors=colors,
        wedgeprops=dict(edgecolor='white', linewidth=1),
    )
    ax.axis('equal')

    # annotate each wedge outside with a leader line
    for i, w in enumerate(wedges):
        pct = fracs[i]
        if pct < min_pct_to_label:
            continue  # skip tiny slices to reduce clutter

        # angle for the current wedge (in radians)
        ang = (w.theta2 + w.theta1) / 2.0
        ang_rad = np.deg2rad(ang)
        # point ON the wedge (slightly out from center)
        x = np.cos(ang_rad)
        y = np.sin(ang_rad)
        # label position OUTSIDE
        x_text = 1.2 * np.sign(x)
        y_text = 1.2 * y

        ha = 'left' if x >= 0 else 'right'
        text = f"{labels[i]}: {pct:.1f}% ({values[i]})"

        ax.annotate(
            text,
            xy=(0.9 * x, 0.9 * y),         # where the arrow points (edge of wedge)
            xytext=(x_text, y_text),       # label position
            ha=ha, va='center',
            arrowprops=dict(arrowstyle='-', connectionstyle='arc3', lw=0.8),
            fontsize=9,
        )

    #ax.set_title("Parameter CUI frequency" + (" (excl. Q100:NIL)" if exclude_nil else ""))

    plt.tight_layout()
    plt.show()


# ---- 2) Bar: top parameter_name frequency ----

def plot_parameter_cui_distribution(
    df: pd.DataFrame,
    col: str = "parameter_cui",
    exclude=("Q100:NIL",),
    all_cuis=None,                 # optional iterable to include zero-count labels
    flip_axes=True,                # horizontal bars by default
    per_bar_height=0.32,           # inches per bar (horizontal)
    min_height=8,
    width=15,
    left_margin=0.10,
    dpi=150,
    plot_top_k=None,               # <-- NEW: plot only the top K bars (None = all)
    cut_to_top_k=False,            # <-- if True and plot_top_k is None, use annotate_top_k
    annotate_top_k=100,            # annotate only the top K among plotted bars
    annotate_fontsize=8,
    xlabel_fontsize=12,
    ylabel_fontsize=12,
    save_path=None
):
    if col not in df:
        print(f"No '{col}' column.")
        return

    ser = df[col]
    mask = ser.astype(str).str.len().gt(0) & ser.notna()
    if exclude:
        mask &= ~ser.isin(exclude)

    counts = ser[mask].astype(str).value_counts()

    # Optionally include zero-count labels from a master list
    if all_cuis is not None:
        counts = counts.reindex(list(all_cuis), fill_value=0)

    if counts.empty:
        print(f"No data to plot for {col}.")
        return

    counts = counts.sort_values(ascending=False)

    # --- CUT the data to top K if requested ---
    if plot_top_k is None and cut_to_top_k and annotate_top_k and annotate_top_k > 0:
        plot_top_k = annotate_top_k
    if plot_top_k is not None and plot_top_k > 0:
        counts = counts.head(plot_top_k)

    n = len(counts)

    # Which bars to annotate (within the plotted subset only)
    if annotate_top_k and annotate_top_k > 0:
        to_annotate = counts.rank(method="first", ascending=False) <= annotate_top_k
    else:
        to_annotate = pd.Series(False, index=counts.index)

    fmt_int = lambda v: f"{int(v):,}"

    if flip_axes:
        # Horizontal bars
        fig_height = max(min_height, n * per_bar_height)
        fig, ax = plt.subplots(figsize=(width, fig_height), dpi=dpi)

        y = np.arange(n)
        ax.barh(y, counts.values)

        ax.set_yticks(y)
        ax.set_yticklabels(counts.index, fontsize=9)
        ax.set_xlabel("Count", fontsize=xlabel_fontsize)
        ax.set_ylabel("PK parameter cui:name", fontsize=ylabel_fontsize)
        ax.invert_yaxis()

        ax.set_xlim(0, counts.max() * 1.1)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, pos: fmt_int(x)))
        plt.subplots_adjust(left=left_margin, right=0.98, top=0.98, bottom=0.1)

        if to_annotate.any():
            xpad = counts.max() * 0.01
            for i, (label, val) in enumerate(counts.items()):
                if not to_annotate.loc[label]:
                    continue
                ax.text(val + xpad, i, fmt_int(val), va="center",
                        fontsize=annotate_fontsize, clip_on=False)
    else:
        # Vertical bars
        fig, ax = plt.subplots(figsize=(width, min_height), dpi=dpi)
        x = np.arange(n)
        ax.bar(x, counts.values)

        ax.set_xticks(x)
        ax.set_xticklabels(counts.index, rotation=45, ha="right", fontsize=9)
        ax.set_xlabel("PK parameter cui:name", fontsize=xlabel_fontsize)
        ax.set_ylabel("Count", fontsize=ylabel_fontsize)

        ax.set_xlim(-0.5, n - 0.5)  # x-axis now ends at the plotted subset
        ax.yaxis.set_major_formatter(FuncFormatter(lambda y, pos: fmt_int(y)))
        plt.subplots_adjust(bottom=0.2, right=0.98, top=0.95)

        if to_annotate.any():
            ypad = counts.max() * 0.01
            for i, (label, val) in enumerate(counts.items()):
                if not to_annotate.loc[label]:
                    continue
                ax.text(i, val + ypad, fmt_int(val), rotation=45,
                        ha="left", va="bottom", fontsize=annotate_fontsize, clip_on=False)

    if save_path:
        fig.savefig(save_path, bbox_inches="tight")
    plt.show()

def plot_top_parameter_names(df: pd.DataFrame, top_n=15,
                             width=10, height=6, dpi=150,
                             exclude=("Q100:NIL",), save_path=None):
    if 'parameter_cui' not in df:
        print("No 'parameter_cui' column.")
        return

    ser = df['parameter_cui']
    mask = nonempty_str(ser) & (~ser.isin(exclude))
    counts = ser[mask].value_counts().head(top_n)

    if counts.empty:
        print("No data to plot for parameter_cui.")
        return

    fig, ax = plt.subplots(figsize=(width, height), dpi=dpi)
    counts.sort_values().plot(kind='barh', ax=ax)

    ax.set_xlabel("Count")
    ax.set_ylabel("PK parameter cui:name")

    # More breathing room for long y-labels; tweak as needed
    plt.subplots_adjust(left=0.2, right=0.98, top=0.98, bottom=0.12)

    # A little padding on the x-axis helps readability
    ax.set_xlim(0, counts.max() * 1.1)

    if save_path:
        fig.savefig(save_path, bbox_inches="tight")
    plt.show()


# ---- 3) Boxplot: numeric value by parameter_name (top K) ----
def plot_value_boxplots_by_parameter(df: pd.DataFrame, top_k=6, min_count=10):
    if not {'parameter_name','value'}.issubset(df.columns):
        print("Missing required columns for boxplot.")
        return
    names = top_numeric_parameter_names(df, top_k=top_k, min_count=min_count)
    if not names:
        print("No parameter_name groups with numeric values to boxplot.")
        return
    tmp = df[df['parameter_name'].isin(names)].copy()
    tmp['value_num'] = coerce_numeric(tmp['value'])
    data = [tmp.loc[tmp['parameter_name'] == name, 'value_num'].dropna().values for name in names]
    # Guard: need at least one numeric value per group
    data = [arr for arr in data if len(arr) > 0]
    if not data:
        print("No numeric values to plot.")
        return
    plt.figure()
    plt.boxplot(data, labels=[n for n in names if len(tmp.loc[tmp['parameter_name']==n, 'value_num'].dropna())>0], vert=True, showmeans=True)
    plt.title("Distribution of parameter values (numeric) by parameter name")
    plt.ylabel("Value")
    plt.tight_layout()
    plt.show()

# ---- 4) Scatter: dose vs value for most common numeric parameter ----
def plot_dose_vs_value_for_top_parameter(df: pd.DataFrame, min_count=20):
    needed = {'parameter_name','value','dose'}
    if not needed.issubset(df.columns):
        print("Missing required columns for dose vs value scatter.")
        return
    names = top_numeric_parameter_names(df, top_k=1, min_count=min_count)
    if not names:
        print("No parameter with enough numeric values found for scatter.")
        return
    pname = names[0]
    tmp = df[df['parameter_name'] == pname].copy()
    tmp['value_num'] = coerce_numeric(tmp['value'])
    tmp['dose_num']  = coerce_numeric(tmp['dose'])
    sub = tmp[tmp['value_num'].notna() & tmp['dose_num'].notna()]
    if sub.empty:
        print(f"No paired numeric dose/value for parameter '{pname}'.")
        return
    plt.figure()
    plt.scatter(sub['dose_num'], sub['value_num'])
    xlab = "Dose"
    if 'parameter_units' in df.columns and nonempty_str(df['parameter_units']).any():
        # Use the most common units for value if available
        # (this is a heuristic—units may differ; tailor as needed)
        val_units = (df.loc[nonempty_str(df['parameter_units']), 'parameter_units']
                       .astype(str).value_counts().idxmax())
        xlab = "Dose"
        ylab = f"Value ({val_units})"
    else:
        ylab = "Value"
    plt.xlabel(xlab)
    plt.ylabel(ylab)
    plt.title(f"Dose vs Value for '{pname}'")
    plt.xscale('log')  # PK doses often span orders of magnitude
    plt.yscale('log')  # idem for values
    plt.tight_layout()
    plt.show()

# ---- 5) Context bars ----

def plot_categorical_context_distribution(df: pd.DataFrame, col_name: str, top_n=10,
                                          width=10, height=6,
                                          save_path=None):
    if col_name not in df:
        print(f"No {col_name} column.")
        return

    counts = df.loc[nonempty_str(df[col_name]), col_name].astype(str).value_counts().head(top_n)
    if counts.empty:
        print(f"No {col_name} data to plot.")
        return

    fig, ax = plt.subplots(figsize=(width, height))
    counts.sort_values().plot(kind='barh', ax=ax)

    ax.set_xlabel("Count")
    ax.set_ylabel(col_name)

    # Give y-labels room; tweak `left_margin` (0–1) if needed
    plt.subplots_adjust(left=0.2, right=0.98, top=0.98, bottom=0.12)

    # Optional: a little breathing space on the right
    ax.set_xlim(0, counts.max() * 1.1)

    if save_path:
        fig.savefig(save_path, bbox_inches="tight")
    plt.show()

def plot_categorical_context_distribution_disease(df: pd.DataFrame, col_name: str, top_n=10,
                                          width=12, height=5, left_margin=0.32, dpi=150,
                                          save_path=None):
    if col_name not in df:
        print(f"No {col_name} column.")
        return

    counts = df.loc[nonempty_str(df[col_name]), col_name].astype(str).value_counts().head(top_n)
    if counts.empty:
        print(f"No {col_name} data to plot.")
        return

    fig, ax = plt.subplots(figsize=(width, height), dpi=dpi)
    counts.sort_values().plot(kind='barh', ax=ax)

    ax.set_xlabel("Count")
    ax.set_ylabel(col_name)

    # Give y-labels room; tweak `left_margin` (0–1) if needed
    plt.subplots_adjust(left=left_margin, right=0.98, top=0.98, bottom=0.12)

    # Optional: a little breathing space on the right
    ax.set_xlim(0, counts.max() * 1.1)

    if save_path:
        fig.savefig(save_path, bbox_inches="tight")
    plt.show()