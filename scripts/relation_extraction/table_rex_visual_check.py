import json
import random
import webbrowser
from html import escape
from pathlib import Path

from pktablerex.tab_relation_extraction import dict_to_table, extract_all_pk_relations, \
    merge_adjacent_central_dev_relations, cleanup_relations, fix_tilde_numeric_flags
from pktablerex.utils import read_jsonl

# ---- Config -----------------------------------------------------------------
SEED = 42          # fixed seed for reproducibility
DATA_PATH = "/home/vsmith/PycharmProjects/E2E_PK_Table_IE_Draft/data/parsed_pk_tables/parsed_pk_tables_updated_allinference_integrated_doublecleaned_pkcaptioncontext.jsonl"
N_SAMPLE = 50
OUT_DIR = Path("./_pk_review_reports")

# ---- Load and sample ---------------------------------------------------------
annotated_tables = list(read_jsonl(DATA_PATH))
print(f"Number of annotated tables: {len(annotated_tables)}\n")

# Create fixed random sample
random.seed(SEED)
idxs = list(range(len(annotated_tables)))
random.shuffle(idxs)
idxs = idxs[:min(N_SAMPLE, len(idxs))]

print(f"Loaded {len(annotated_tables)} tables. Sampling {len(idxs)} for review.")

OUT_DIR.mkdir(parents=True, exist_ok=True)


def safe_name(s):
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in str(s))

def render_html_report(table_dict, relations):
    table = dict_to_table(table_dict)
    pmcid = table.pmcid or "NA"
    table_num = table.table_num or "NA"
    caption = table.caption or ""
    footer = table.footer or ""
    table_html = table.table_html or "<p><em>No table_html available.</em></p>"
    caption_spans = table_dict.get("predicted_ner_spans_caption", [])

    rel_json = json.dumps(relations, indent=2, ensure_ascii=False)
    cap_json = json.dumps(caption_spans, indent=2, ensure_ascii=False)

    css = """
    :root { --gutter: 10px; }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif; }
    header { padding: 10px 14px; border-bottom: 1px solid #eee; position: sticky; top: 0; background: #fff; z-index: 2; }
    header .meta { color: #555; font-size: 13px; }
    header h1 { margin: 4px 0 0 0; font-size: 18px; }
    .layout { display: grid; grid-template-columns: minmax(320px, 1fr) minmax(340px, 1fr); height: calc(100vh - 61px); }
    .pane { overflow: auto; padding: 14px; }
    .left { border-right: 1px solid #eee; resize: horizontal; min-width: 300px; max-width: 75vw; }
    .right { }
    .box { background: #fafafa; border: 1px solid #eee; padding: 12px; border-radius: 8px; }
    .stack > * + * { margin-top: 12px; }
    pre { margin: 0; white-space: pre-wrap; word-wrap: break-word; }
    details { margin-top: 8px; }
    summary { cursor: pointer; font-weight: 600; }
    .toolbar { display: flex; gap: 8px; align-items: center; }
    .small { font-size: 13px; color: #444; }
    """

    js = """
    // optional future hooks
    """

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <title>PK Table Review — {escape(str(pmcid))} / {escape(str(table_num))}</title>
  <style>{css}</style>
</head>
<body>
  <header>
    <div class="meta">PMCID: <b>{escape(str(pmcid))}</b> &nbsp; | &nbsp; Table: <b>{escape(str(table_num))}</b></div>
    <h1>PK Table Review</h1>
    <div class="small">Caption: {escape(caption)}</div>
    {"<div class='small'>Footer: " + escape(footer) + "</div>" if footer else ""}
  </header>

  <div class="layout">
    <!-- LEFT: TABLE -->
    <div class="pane left stack">
      <div class="box" id="table-html">
        {table_html}
      </div>
    </div>

    <!-- RIGHT: RESULTS -->
    <div class="pane right stack">
      <div class="box">
        <div class="toolbar">
          <div><b>Extracted Relations</b></div>
        </div>
        <details open>
          <summary>Show JSON</summary>
          <pre>{escape(rel_json)}</pre>
        </details>
      </div>

      <div class="box">
        <b>Caption NER Spans</b>
        <details>
          <summary>Show caption spans JSON</summary>
          <pre>{escape(cap_json)}</pre>
        </details>
      </div>
    </div>
  </div>

  <script>{js}</script>
</body>
</html>"""





# ---- Iterate sampled tables, open per-table report --------------------------
all_extracted_relations = []
for i, idx in enumerate(idxs, 1):
    table_dict = annotated_tables[idx]
    table = dict_to_table(table_dict)
    fix_tilde_numeric_flags(table)
    relations = extract_all_pk_relations(table)
    print(f"After rex, total output values: {len(relations)}")
    relations = merge_adjacent_central_dev_relations(relations, max_col_gap=2, max_row_gap=1)
    print(f"After merge, total output values: {len(relations)}")
    #relations = cleanup_relations(relations)
    #print(f"After clean, total output values: {len(relations)}")

    # keep everything for downstream stats
    all_extracted_relations.extend(relations)

    # sample up to 10 for the HTML report
    """k = min(len(relations), 50)
    relations_for_report = random.sample(relations, k) if k < len(relations) else relations
    print(f"Rendering {len(relations_for_report)} (sampled) relations in the report")"""

    pmcid = table.pmcid or "NA"
    tnum = table.table_num or idx
    fname = OUT_DIR / f"{safe_name(pmcid)}__table_{safe_name(tnum)}.html"

    html = render_html_report(table_dict, relations)
    fname.write_text(html, encoding="utf-8")

    print(f"[{i}/{len(idxs)}] Wrote report → {fname}")
    webbrowser.open_new_tab(fname.resolve().as_uri())

    # Pause so you can review each in the browser before proceeding
    input("Press Enter to open the next report...")

print("\nDone. All reports saved in:", OUT_DIR.resolve())


a = 1