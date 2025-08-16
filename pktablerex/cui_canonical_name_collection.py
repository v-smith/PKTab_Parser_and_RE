import ast
import functools
import re
import time
from typing import List, Optional
from urllib.parse import quote

import pandas as pd
import requests
from collections import Counter
from tqdm.auto import tqdm

# track how many times we hit the backoff path per resolver
BACKOFF_RETRIES = Counter()


# ---------- parsing utils (robust to weird list-ish strings) ----------
def to_list(cell) -> List[str]:
    """Turn things like "['mesh:C080260']" or NaN into a list.
       Also tolerates numpy-like repr: "['a' 'b']" by inserting commas."""
    if cell is None or (isinstance(cell, float) and pd.isna(cell)):
        return []
    if isinstance(cell, (list, tuple)):
        return list(cell)
    s = str(cell).strip()
    if s.lower() == 'nan' or s == '' or s == '[]':
        return []
    # try safe eval first
    try:
        return list(ast.literal_eval(s))
    except Exception:
        # fallback: pull out quoted tokens "['x' 'y']" -> ['x','y']
        return re.findall(r"""['"]([^'"]+)['"]""", s)

def parse_curie(curie: str):
    """Return (prefix_lower, local_id) e.g., ('mesh','C080260') or ('ncbitaxon','9913')."""
    if not curie or ':' not in curie:
        return (None, None)
    pfx, local = curie.split(':', 1)
    pfx = pfx.lower()
    # clean taxon IDs like '9913', drop any suffix cruft
    if pfx in ('ncbitaxon','taxonomy','taxon'):
        local = ''.join(ch for ch in local if ch.isdigit())
    return pfx, local

# ---------- HTTP helpers (cache + backoff) ----------
session = requests.Session()
session.headers.update({'User-Agent': 'pk-enricher/1.0 (+your_email@example.org)'})

class RateLimit(Exception): pass

def backoff(retries=3, base=0.5):
    def deco(f):
        @functools.wraps(f)
        def wrap(*a, **k):
            delay = base
            for i in range(retries):
                try:
                    return f(*a, **k)
                except (requests.HTTPError, requests.ConnectionError, RateLimit, requests.Timeout):
                    BACKOFF_RETRIES[f.__name__] += 1
                    if i == retries - 1:
                        return None
                    time.sleep(delay)
                    delay *= 2
        return wrap
    return deco


# ---------- resolvers ----------
@functools.lru_cache(maxsize=10_000)
@backoff()
def mesh_label(mesh_id: str) -> Optional[str]:
    """
    Returns the human-readable preferred label for a MeSH ID (D* or C*).
    Works with compact JSON-LD, JSON-LD arrays, and RDF/JSON fallback.
    """
    subj_iri = f"http://id.nlm.nih.gov/mesh/{mesh_id}"
    url = f"https://id.nlm.nih.gov/mesh/{mesh_id}.json"
    r = session.get(url, timeout=10)
    if r.status_code == 429:
        raise RateLimit()
    r.raise_for_status()
    j = r.json()

    def extract_label(val):
        # val can be "marbofloxacin", {"@language":"en","@value":"marbofloxacin"},
        # [{"@value":"...","@language":"en"}, ...], or None
        if isinstance(val, str):
            return val
        if isinstance(val, dict):
            return val.get("@value") or val.get("value")
        if isinstance(val, list):
            # pick English (or untagged) first
            for v in val:
                if isinstance(v, str):
                    return v
                if isinstance(v, dict):
                    lang = v.get("@language") or v.get("lang")
                    if not lang or lang == "en":
                        return v.get("@value") or v.get("value")
        return None

    # Case 1: compact JSON-LD object (like the example you pasted)
    if isinstance(j, dict):
        # First try compact keys
        lab = extract_label(j.get("label"))
        if lab:
            return lab
        # Some responses use full IRI for rdfs:label
        lab = extract_label(j.get("http://www.w3.org/2000/01/rdf-schema#label"))
        if lab:
            return lab

        # Optional: if this is an SCR with a mapped Descriptor, follow it to get the canonical heading
        mapped = j.get("preferredMappedTo")
        if isinstance(mapped, str) and mapped.startswith("http://id.nlm.nih.gov/mesh/D"):
            d_id = mapped.rsplit("/", 1)[-1]
            return mesh_label(d_id)

    # Case 2: JSON-LD array/@graph style
    if isinstance(j, list):
        for node in j:
            if isinstance(node, dict) and node.get("@id") == subj_iri:
                lab = extract_label(node.get("label") or node.get("http://www.w3.org/2000/01/rdf-schema#label"))
                if lab:
                    return lab

    # Case 3: RDF/JSON fallback (subject->predicate->[{value,lang,...}])
    if isinstance(j, dict) and subj_iri in j:
        vals = j[subj_iri].get("http://www.w3.org/2000/01/rdf-schema#label", [])
        return extract_label(vals)

    return None

@backoff()
def mesh_label_rdfjson(mesh_id: str) -> dict | None:
    subj = f"http://id.nlm.nih.gov/mesh/{mesh_id}"
    url  = f"https://id.nlm.nih.gov/mesh/{mesh_id}.json"  # RDF/JSON
    r = session.get(url, timeout=10)
    if r.status_code == 429:
        raise RateLimit()
    r.raise_for_status()
    data = r.json()              # dict: {subject_uri: {predicate_uri: [values...]}}
    pred = "http://www.w3.org/2000/01/rdf-schema#label"
    vals = data.get(subj, {}).get(pred, [])
    for v in vals:
        # values look like {"value": "...", "type": "literal", "lang": "en"}
        if isinstance(v, dict) and v.get("type") == "literal":
            if v.get("lang") in (None, "en"):
                return {"label": v.get("value"), "synonyms": []}
    return None

@functools.lru_cache(maxsize=10_000)
@backoff()
def taxon_names(taxid: str) -> Optional[str]:
    """Return 'Scientific (common)' if common exists, else 'Scientific'."""
    # Try Ensembl taxonomy (JSON)
    url = f"https://rest.ensembl.org/taxonomy/id/{taxid}?content-type=application/json"
    r = session.get(url, timeout=10)
    if r.status_code == 429:
        raise RateLimit()
    if r.ok:
        j = r.json()
        sci = j.get("scientific_name") or j.get("name")
        com = j.get("common_name")
        if sci and com:
            return f"{sci} ({com})"
        return sci
    # Fallback: NCBI E-utilities (XML minimal parse)
    r = session.get(
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
        params={"db": "taxonomy", "id": taxid, "retmode": "xml", "tool": "pk-enricher"},
        timeout=10,
    )
    r.raise_for_status()
    xml = r.text
    def _grab(tag):
        s = xml.find(f"<{tag}>")
        if s == -1: return None
        e = xml.find(f"</{tag}>", s)
        return xml[s+len(tag)+2:e].strip() if e != -1 else None
    sci, com = _grab("ScientificName"), _grab("CommonName")
    return f"{sci} ({com})" if sci and com else sci



@functools.lru_cache(maxsize=10_000)
@backoff()
def chebi_label(chebi_id: str) -> str | None:
    """
    Return the canonical ChEBI label for CHEBI:NNNNN (or 'NNNNN').
    Tries OLS first (JSON), then falls back to ChEBI WS if needed.
    """
    if not chebi_id:
        return None
    # normalize "CHEBI:74855" / "chebi:74855" / "74855"
    chebi_id = str(chebi_id)
    if ":" in chebi_id:
        _, local = chebi_id.split(":", 1)
    else:
        local = chebi_id
    obo = f"CHEBI:{local}"

    # 1) OLS by obo_id
    url = "https://www.ebi.ac.uk/ols4/api/ontologies/chebi/terms"
    r = session.get(url, params={"obo_id": obo}, timeout=10)
    if r.status_code == 429:
        raise RateLimit()
    if r.ok:
        j = r.json()
        terms = j.get("_embedded", {}).get("terms", [])
        if terms:
            return terms[0].get("label")

    # 2) OLS by encoded IRI
    iri = f"http://purl.obolibrary.org/obo/CHEBI_{local}"
    url2 = f"https://www.ebi.ac.uk/ols4/api/ontologies/chebi/terms/{quote(iri, safe='')}"
    r2 = session.get(url2, timeout=10)
    if r2.ok:
        j2 = r2.json()
        # single-term response
        if isinstance(j2, dict) and j2.get("label"):
            return j2["label"]

    # 3) Fallback: ChEBI SOAP/WS 'complete entity' (name field)
    #   Lightweight JSON proxy isn't available; many clients still call the SOAP endpoint.
    #   We'll skip SOAP here to avoid extra deps—only use if you really need it.
    return None


# ---------- cell mappers ----------
def map_mesh_cell(cell) -> Optional[str]:
    # Fast path for a single CURIE string
    if isinstance(cell, str) and ':' in cell and cell != 'CUI-less':
        p, local = parse_curie(cell)
        if p == 'mesh' and local:
            return mesh_label(local)
        return None

    # Backward-compatible path for list-ish cells
    vals = []
    for c in to_list(cell):
        p, local = parse_curie(c)
        if p == 'mesh' and local and local.lower() != 'cui-less':
            name = mesh_label(local)
            if name: vals.append(name)
    return " | ".join(sorted(set(vals))) if vals else None

def map_taxon_cell(cell) -> Optional[str]:
    if isinstance(cell, str) and ':' in cell and cell != 'CUI-less':
        p, local = parse_curie(cell)
        if p in ('ncbitaxon','taxonomy','taxon') and local:
            return taxon_names(local)
        return None
    vals = []
    for c in to_list(cell):
        p, local = parse_curie(c)
        if p in ('ncbitaxon','taxonomy','taxon') and local:
            name = taxon_names(local)
            if name: vals.append(name)
    return " | ".join(sorted(set(vals))) if vals else None


def map_chebi_cell(cell) -> Optional[str]:
    if isinstance(cell, str) and ':' in cell and cell != 'CUI-less':
        p, local = parse_curie(cell)
        if p == 'chebi' and local:
            return chebi_label(local)
        return None
    names = []
    for c in to_list(cell):
        p, local = parse_curie(c)
        if p == 'chebi' and local:
            nm = chebi_label(local)
            if nm: names.append(nm)
    return " | ".join(sorted(set(names))) if names else None

# ---------- apply to your dataframe ----------
def apply_with_tqdm(s: pd.Series, func, desc: str) -> pd.Series:
    # iterate once with a progress bar, keep original index
    return pd.Series((func(v) for v in tqdm(s, total=len(s), desc=desc)),
                     index=s.index, dtype="object")

def enrich_with_canonical_names(df: pd.DataFrame,
                                drug_col='drug_cui',
                                species_col='species_cui',
                                disease_col='disease_cui',
                                show_progress: bool = True,
                                progress_prefix: str = ""):
    """
    If show_progress=True, show per-column tqdm bars.
    progress_prefix lets you label runs (useful when chunking large files).
    """
    out = df.copy()

    def p(label: str) -> str:
        return f"{progress_prefix}{label}" if progress_prefix else label

    if drug_col in out:
        if show_progress:
            out['drug_name_mesh']  = apply_with_tqdm(out[drug_col], map_mesh_cell,  p("Drugs: MeSH"))
            out['drug_name_chebi'] = apply_with_tqdm(out[drug_col], map_chebi_cell, p("Drugs: ChEBI"))
        else:
            out['drug_name_mesh']  = out[drug_col].apply(map_mesh_cell)
            out['drug_name_chebi'] = out[drug_col].apply(map_chebi_cell)
        out['drug_cui_name'] = out['drug_name_mesh'].fillna(out['drug_name_chebi'])

    if disease_col in out:
        if show_progress:
            out['disease_cui_name'] = apply_with_tqdm(out[disease_col], map_mesh_cell, p("Diseases: MeSH"))
        else:
            out['disease_cui_name'] = out[disease_col].apply(map_mesh_cell)

    if species_col in out:
        if show_progress:
            out['species_cui_name'] = apply_with_tqdm(out[species_col], map_taxon_cell, p("Species: Taxon"))
        else:
            out['species_cui_name'] = out[species_col].apply(map_taxon_cell)

    return out


def print_enrichment_summary(df: pd.DataFrame, cui_col: str, name_col: str, entity_title: str):
    """
    Calculates and prints a refined enrichment summary for a given entity.

    It measures success against only the rows that had a valid CUI to fetch.

    Args:
        df: The DataFrame containing the data.
        cui_col: The name of the column with the CUI values (e.g., 'drug_cui').
        name_col: The name of the column with the fetched names (e.g., 'drug_name_mesh').
        entity_title: A descriptive title for the report (e.g., 'Drug').
    """
    # --- Error Check ---
    if cui_col not in df.columns or name_col not in df.columns:
        print(f"\n❌ Error: Column '{cui_col}' or '{name_col}' not found. Cannot generate '{entity_title}' summary.")
        return

    # --- Calculations ---
    total_rows = len(df)
    num_cuiless = (df[cui_col] == 'CUI-less').sum()
    num_fetch_attempts = total_rows - num_cuiless
    num_fetched = df[name_col].notna().sum()

    # --- Print the refined summary ---
    print(f"\n📊 {entity_title} Enrichment Summary:")
    print(f"  - Total rows processed: {total_rows}")
    print(f"  - 'CUI-less' entries (ignored): {num_cuiless}")
    print(f"  - Actual fetch attempts: {num_fetch_attempts}")
    print(f"  - Successfully fetched '{name_col}' values: {num_fetched}")

    # --- Calculate and print the success rate ---
    if num_fetch_attempts > 0:
        success_rate = (num_fetched / num_fetch_attempts) * 100
        print(f"  - Refined Fetch Success Rate: {success_rate:.2f}%")
    else:
        print("  - No valid fetch attempts were made.")


def print_failed_fetches(
    df: pd.DataFrame,
    cui_col: str,
    name_col: str,
    entity_title: str,
    prefixes: list[str] | None = None,   # e.g., ['mesh','chebi'] or ['ncbitaxon','taxonomy','taxon']
    top_n: int = 10,
    return_df: bool = False
):
    """
    Report rows where we *attempted* a fetch (CUI looks like a CURIE, not 'CUI-less')
    but the enriched name column is still null.

    Args:
        df: DataFrame to analyze.
        cui_col: Column with CURIEs (e.g., 'drug_cui').
        name_col: Column with fetched names (e.g., 'drug_name').
        entity_title: Label for printing (e.g., 'Drug').
        prefixes: Optional list of prefixes to count as attempts (e.g., ['mesh','chebi']).
        top_n: Show top N failing CUIs by frequency.
        return_df: If True, return the failed rows DataFrame.
    """
    # --- Column checks ---
    if cui_col not in df.columns or name_col not in df.columns:
        print(f"\n❌ Error: '{cui_col}' or '{name_col}' not found. Cannot analyze '{entity_title}'.")
        return None

    # Locator columns are helpful but optional
    locator_cols_all = ['pmcid', 'cell_row_idx', 'cell_col_idx', 'table_num']
    locator_cols = [c for c in locator_cols_all if c in df.columns]
    if not locator_cols:
        locator_cols = [df.index.name or 'index']  # fallback to index display

    # --- Build masks ---
    s = df[cui_col].astype('string')

    has_value = s.notna() & (s.str.strip() != '') & (s.str.lower() != 'cui-less')
    looks_like_curie = s.str.contains(':', regex=False)

    if prefixes:
        # Normalize to lowercase; anchor to start: e.g., ^(?:mesh|chebi):
        pref = [p.lower() for p in prefixes]
        pat = r'^(?:' + '|'.join(re.escape(p) for p in pref) + r'):'
        looks_like_curie = s.str.lower().str.contains(pat, regex=True)

    attempted_mask = has_value & looks_like_curie
    failed_mask = attempted_mask & df[name_col].isna()

    num_total = len(df)
    num_attempts = int(attempted_mask.sum())
    num_failed = int(failed_mask.sum())
    num_fetched = num_attempts - num_failed

    # --- Print summary ---
    print(f"\n❌ Failures for {entity_title} Enrichment:")
    print(f"  - Total rows: {num_total}")
    print(f"  - Attempts (looked like CURIE{', prefixes='+','.join(prefixes) if prefixes else ''}): {num_attempts}")
    print(f"  - Fetched successfully: {num_fetched}")
    print(f"  - Failed fetches: {num_failed}")

    if num_failed == 0:
        print("  - ✅ No failed fetches found.")
        return df.loc[failed_mask] if return_df else None

    # --- Detail: top failing CUIs ---
    failed_df = df.loc[failed_mask, locator_cols + [cui_col]].copy()
    counts = failed_df.groupby(cui_col, dropna=False).size().sort_values(ascending=False)

    print(f"\n  Top {min(top_n, len(counts))} failing CUIs (by frequency):")
    print(counts.head(top_n).to_string())

    # --- Show rows (locations + CUI) ---
    print(f"\n  Example failed rows (locations + CUI):")
    # Use .to_string() to avoid truncation in terminals
    print(failed_df.to_string(index=False))

    return failed_df if return_df else None
