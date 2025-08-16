import re
import unicodedata
from collections import defaultdict
from copy import deepcopy
from typing import List, Dict, Any, Optional, Tuple, Callable

# --- External project imports ------------------------------------------------
from pktablerex.patterns import (
    MEASURE_PATTERNS,
    compiled_route_patterns,
    compiled_sample_type_patterns,
    TEXT_NUMS,
    compiled_sample_time_patterns,
    compiled_dose_patterns,
    compiled_weight_patterns,
    compiled_age_patterns, PAIRED_MAP, CENTRAL_ONLY, DEV_ONLY, compiled_header_exclusion_patterns,
)
from pktablerex.table_parsing import Table, TableCell

# --- Global stats ------------------------------------------------------------
exclusion_stats = defaultdict(int)

def log_exclusion(reason: str) -> None:
    exclusion_stats[reason] += 1

# --- Normalization -----------------------------------------------------------
def norm_label(span: Dict) -> str:
    """Lowercase, trimmed label for robust comparisons."""
    return (span.get("label") or "").strip().lower()

# --- Table utils -------------------------------------------------------------
def dict_to_table(table_dict: Dict[str, Any]) -> Table:
    """Rehydrate Table and TableCell objects from a dict structure."""
    table = Table(
        table_num=table_dict["table_num"],
        table_id=table_dict.get("table_id"),
        caption=table_dict.get("caption"),
        footer=table_dict.get("footer"),
        pmid=table_dict.get("pmid"),
        pmcid=table_dict.get("pmcid"),
        table_html=table_dict.get("table_html"),
    )

    # Attach caption NER spans (support a few possible keys)
    caption_keys = [
        "predicted_ner_spans_caption",
    ]
    for k in caption_keys:
        if k in table_dict and table_dict[k]:
            # attach as a plain attribute on Table (dynamic is fine in Python)
            table.predicted_ner_spans_caption = table_dict[k]
            break
    else:
        table.predicted_ner_spans_caption = []

    # Cells
    for cell_dict in table_dict["cells"]:
        cell = TableCell(
            row=cell_dict["row"],
            col=cell_dict["col"],
            text=cell_dict["text"],
            html=cell_dict.get("html", ""),
            footnotes=cell_dict.get("footnotes", []),
            rowspan=cell_dict.get("rowspan", 1),
            colspan=cell_dict.get("colspan", 1),
            cell_type=cell_dict.get("cell_type"),
            row_type=cell_dict.get("row_type"),
            is_numeric=cell_dict.get("is_numeric", None),
        )
        cell.pred_spans = cell_dict.get("pred_spans", [])
        table.add_cell(cell)

    return table

def get_cell_at(cells: List[TableCell], row: int, col: int) -> Optional[TableCell]:
    """Return the cell that spans (row, col), if any."""
    for cell in cells:
        if (row, col) in cell.spanned_cells:
            return cell
    return None

# --- Context gathering -------------------------------------------------------
def _collect_effective_parents(seed_cells: List[TableCell]) -> List[TableCell]:
    """
    Given seed cells, walk up effective_parent_cell chains and return all unique parents.
    """
    out = []
    seen = set()
    stack = list(seed_cells)

    while stack:
        c = stack.pop()
        if c in seen:
            continue
        seen.add(c)
        p = getattr(c, "effective_parent_cell", None)
        if p and p not in seen:
            out.append(p)
            stack.append(p)  # recurse up chain

    return out


def extract_context_cells_for_numeric(cell: TableCell, table: Table) -> List[TableCell]:
    """
    For a numeric cell, return relevant context cells:
    - Vertical (above) header rows
    - Horizontal (left) non-numeric cells (often row labels)
    - Any spanners covering this cell
    - Effective parents for the numeric cell *and for any context cell* (recursive)
    """
    context_cells = set()

    # Upwards (column-wise)
    for r in range(cell.row - 1, -1, -1):
        header_cell = get_cell_at(table.cells, r, cell.col)
        if header_cell and header_cell.row_type:
            context_cells.add(header_cell)

    # Leftwards (row-wise) — intentionally permissive to capture row labels
    for c in range(cell.col - 1, -1, -1):
        header_cell = get_cell_at(table.cells, cell.row, c)
        if header_cell and not header_cell.is_numeric:
            context_cells.add(header_cell)

    # Cells that span over this position
    for header_cell in table.cells:
        if not header_cell.is_numeric and (cell.row, cell.col) in header_cell.spanned_cells:
            if header_cell.row_type or header_cell.col_type:
                context_cells.add(header_cell)

    # Seed list = current context + the numeric cell itself
    seed = list(context_cells) + [cell]

    # Add effective parents recursively for all seeds
    parent_cells = _collect_effective_parents(seed)
    for p in parent_cells:
        context_cells.add(p)

    return sorted(list(context_cells), key=lambda c: (c.row, c.col))


# --- PK + units (co-occurrence) ---------------------------------------------

def is_description_like_header(text: str) -> bool:
    t = (text or "").strip().lower()
    return ("description" in t) or ("definition" in t)


def cell_in_description_column(cell: TableCell, table: Table) -> bool:
    """
    Return True if any top-of-column header covering this cell's column(s)
    contains 'description' or 'definition'.
    """
    # For each column the cell occupies, scan upwards to find header rows
    cols = {c for (_r, c) in cell.spanned_cells}
    for col in cols:
        # look upwards
        for r in range(cell.row - 1, -1, -1):
            header_cell = get_cell_at(table.cells, r, col)
            if not header_cell:
                continue
            if header_cell.row_type:  # column header rows in your schema
                if is_description_like_header(header_cell.text):
                    return True
            # stop at the first non-empty header layer if you prefer; otherwise continue
    # Also consider any spanning header that covers this position
    for header_cell in table.cells:
        if (cell.row, list(cols)[0]) in header_cell.spanned_cells:
            if header_cell.row_type and is_description_like_header(header_cell.text):
                return True
    return False

def get_pk_spans_and_mark_matches(
    context_cells: List[TableCell],
    matched_pk_spans: set,
    table: Table,
) -> Tuple[List[Dict], Dict[int, str]]:
    """
    Return exactly ONE PK span selected from context, plus any co-occurring unit
    detected in the same cell for that PK.
    Preference: exclude PKs that live under 'description/definition' columns.
    Fallback: if exclusion removes all, pick the first PK seen.
    """
    # First pass: collect all PK candidates with their source cell and co-units.
    candidates: List[Tuple[Dict, TableCell, Optional[str]]] = []  # (pk_span, source_cell, co_unit)

    for ctx_cell in context_cells:
        spans = getattr(ctx_cell, 'pred_spans', [])
        pk_in_this_cell: List[int] = []

        # collect PKs
        for span in spans:
            if norm_label(span) == "pk":
                span_key = (span["text"], span["start"], span["end"])
                matched_pk_spans.add(span_key)
                pk_index = len(candidates)
                pk_in_this_cell.append(pk_index)
                # unit will be filled below if co-occurring
                candidates.append((span, ctx_cell, None))

        # attach co-occurring unit (same cell)
        if pk_in_this_cell:
            for unit_span in spans:
                if norm_label(unit_span) != "units":
                    continue
                for idx in pk_in_this_cell:
                    pk_span, source_cell, _ = candidates[idx]
                    if (unit_span["start"] >= pk_span["end"]) or (
                        unit_span["start"] >= pk_span["start"] and unit_span["end"] <= pk_span["end"]
                    ):
                        # Only set if empty
                        if candidates[idx][2] is None:
                            candidates[idx] = (pk_span, source_cell, unit_span.get("text"))

    if not candidates:
        return [], {}  # no PK found at all

    # Filter out candidates that are under description/definition columns
    filtered = [
        (pk_span, src_cell, co_unit)
        for (pk_span, src_cell, co_unit) in candidates
        if not cell_in_description_column(src_cell, table)
    ]

    # Choose final PK: first filtered if available, else the very first candidate
    chosen_pk, chosen_unit = None, None
    if filtered:
        chosen_pk, _src, chosen_unit = filtered[0]
    else:
        chosen_pk, _src, chosen_unit = candidates[0]

    # Conform to the original return signature: a list of PK spans and a map of units by index
    pk_spans: List[Dict] = [chosen_pk]
    co_units: Dict[int, str] = {}
    if chosen_unit:
        co_units[0] = chosen_unit

    return pk_spans, co_units


# --- Measure typing ----------------------------------------------------------

def classify_measure_type(text: str) -> Optional[str]:
    """Classify a measure_type span text against the configured patterns."""
    for label, pattern in MEASURE_PATTERNS.items():
        patterns = pattern if isinstance(pattern, (list, tuple)) else [pattern]
        for pat in patterns:
            if re.search(pat, text, flags=re.IGNORECASE):
                return label
    return None

def collect_measure_type_labels(cells: List[TableCell]) -> List[str]:
    labels = []
    for cell in cells:
        for span in getattr(cell, "pred_spans", []):
            if norm_label(span) in {"measure", "measure_type"}:
                cls = classify_measure_type(span["text"])
                if cls:
                    labels.append(cls)
    return labels


def assign_types_from_span_labels(measure_type_labels: List[str]) -> Tuple[Optional[str], Optional[str]]:
    central_type: Optional[str] = None
    dev_type: Optional[str] = None

    # 1) paired wins
    for lab in measure_type_labels:
        if lab in PAIRED_MAP:
            c, d = PAIRED_MAP[lab]
            return c, d

    # 2) central-only
    for lab in measure_type_labels:
        if lab in CENTRAL_ONLY:
            central_type = lab
            break

    # 3) deviation-only
    for lab in measure_type_labels:
        if lab in DEV_ONLY:
            dev_type = lab  # last one wins if multiple; fine for now

    return central_type, dev_type


def infer_measure_types(parsed_values: Dict[str, Optional[str]],
                        measure_type_labels: List[str]) -> Tuple[Optional[str], Optional[str]]:
    central_type, dev_type = assign_types_from_span_labels(measure_type_labels)
    fmt = parsed_values.get("format_hint")

    if fmt == "±":
        central_type = central_type or "mean"
        dev_type     = dev_type     or "standard_deviation"

    elif fmt == "paren_range":
        central_type = central_type or "median"
        dev_type     = dev_type     or "range"

    elif fmt == "paren_single":
        # DEFAULT: treat X (y) as mean (SD) if no explicit labels contradict
        if not central_type:
            central_type = "mean"
        if not dev_type and _looks_numeric(parsed_values.get("dev_value")):
            dev_type = "standard_deviation"

    elif fmt == "paren_single_pct":
        # X (y%) → mean with CV%
        if not central_type:
            central_type = "mean"
        if not dev_type:
            dev_type = "cv%"

    elif fmt == "range_only":
        if not dev_type:
            dev_type = "range"

    elif fmt == "single_value" and not central_type:
        for lab in measure_type_labels:
            if lab in {"mean", "geometric_mean", "typical_value", "median", "estimate"}:
                central_type = lab
                break

    # Explicit overrides from labels (keep your originals)
    if "standard_deviation" in measure_type_labels:
        dev_type = "standard_deviation"
    if "standard_error" in measure_type_labels or "standard_error%" in measure_type_labels:
        dev_type = "standard_error" if "standard_error" in measure_type_labels else "standard_error%"
    if "%coefficient_of_variation" in measure_type_labels:
        dev_type = "cv%"   # normalize label to your canonical dev type
    if "coefficient_of_variation" in measure_type_labels or "cv" in measure_type_labels:
        dev_type = "cv%"
    if "interquartile_range" in measure_type_labels:
        dev_type = "interquartile_range"
    if "range" in measure_type_labels:
        dev_type = "range"
    if "rse" in measure_type_labels or "estimate_rse" in measure_type_labels:
        dev_type = "rse"

    return central_type, dev_type




# --- Numeric parsing --------------------------------
PM_TOKEN = r"(?:±|\+/?[-−])"  # ± or +/- or +/−

def _normalize_numeric_text(text: str) -> str:
    """
    Normalize common typography so regexes are simple and robust.
    - NFKC normalize
    - unify dashes (–, −) to '-'
    - collapse spaces
    - normalize '+/-' variants to '±'
    - remove thousands separators between digits
    """
    s = unicodedata.normalize("NFKC", text or "")

    # unify dashes (en dash, unicode minus) to hyphen
    s = s.replace("\u2013", "-").replace("\u2212", "-").replace("\u2014", "-")

    # normalize plus/minus variants to '±'
    s = s.replace("+/-", "±").replace("+ / -", "±").replace("+/−", "±").replace("+ / −", "±").replace("~", "-")

    # remove thousands separators ONLY when between digits
    s = re.sub(r"(?<=\d),(?=\d)", "", s)

    # collapse whitespace
    s = re.sub(r"\s+", " ", s).strip()
    return s

def _normalize_range_delimiters(s: str) -> str:
    """
    Convert various range delimiters to a standard ASCII hyphen "-".
    Handles commas, en dash, em dash, " to " etc.
    """
    s = re.sub(r"\s*(?:–|—|,|to|–|—|~|;)\s*", "-", s, flags=re.IGNORECASE)
    return s

def _normalize_na(val: Optional[str]) -> Optional[str]:
    """Return None if val is a textual NA/null indicator."""
    if val is None:
        return None
    if str(val).strip().lower() in {"na", "n/a", "nan", "null"}:
        return None
    return val

def _looks_numeric(s: Optional[str]) -> bool:
    if s is None:
        return False
    return re.fullmatch(r"[<>~]?\s*\d+(?:\.\d+)?\s*", str(s).strip()) is not None


def parse_numeric_cell_text(text: str) -> Dict[str, Optional[str]]:
    """
    Extract central/dev values plus a format hint.
    Hints: '±', 'paren_range', 'paren_single', 'range_only', 'single_value'
    """
    t = _normalize_numeric_text(text)
    result = {"central_value": None, "dev_value": None, "format_hint": None}

    # 1) mean ± SD/SE — allow .81 without leading 0
    m = re.search(r"(?P<c>\d+(?:\.\d+)?)\s*±\s*(?P<d>\d*(?:\.\d+)?)", t)
    if m:
        d_val = m.group("d")
        if d_val.startswith("."):  # normalize .81 -> 0.81
            d_val = "0" + d_val
        result["central_value"] = m.group("c")
        result["dev_value"] = _normalize_na(d_val)  # <-- use d_val here
        result["format_hint"] = "±"
        return result

    # 2) X ( ... ) or X[ ... ] → inspect inside
    m = re.search(r"(?P<c>\d+(?:\.\d+)?)\s*[\(\[]\s*(?P<inside>[^)\]]+)\s*[\)\]]", t)
    if m:
        result["central_value"] = m.group("c")
        inside = m.group("inside").strip()

        # Single percentage in parentheses means coefficient of variation
        pct = re.fullmatch(r"\s*([<>~]?\s*\d+(?:\.\d+)?)\s*%\s*", inside)
        if pct:
            val = pct.group(1).replace(" ", "")
            result["central_value"] = m.group("c")
            result["dev_value"] = val.lstrip("<>~")  # remove symbols if desired
            result["central_value_measure_type"] = "mean"
            result["deviation_value_measure_type"] = "%coefficient_of_variation"
            result["format_hint"] = "paren_single_pct"
            return result

        # allow '-', 'to', or ',' as range delimiters
        has_numeric_range = re.search(
            r"\d(?:\.\d+)?\s*(?:-|to|,|~|;)\s*\d",
            inside,
            flags=re.IGNORECASE
        )
        mentions_minmax = re.search(r"\b(min|max|minimum|maximum)\b", inside, flags=re.IGNORECASE)
        two_or_more_nums = len(re.findall(r"\d+(?:\.\d+)?", inside)) >= 2

        if has_numeric_range or mentions_minmax or two_or_more_nums:
            result["dev_value"] = _normalize_range_delimiters(inside)
            result["format_hint"] = "paren_range"
        else:
            result["dev_value"] = _normalize_na(inside)
            result["format_hint"] = "paren_single"
        return result

    # 3) STAND-ALONE RANGE: "0.707-0.937" / "0.707 to 0.937" / "0.707, 0.937"
    m = re.search(
        r"^\s*(\d+(?:\.\d+)?)\s*(?:-|to|,|~|;)\s*(\d+(?:\.\d+)?)\s*$",
        t,
        flags=re.IGNORECASE)
    if m:
        result["central_value"] = None
        result["dev_value"] = _normalize_range_delimiters(t.strip())
        result["format_hint"] = "range_only"
        return result

    # 4) Single number
    m = re.search(r"(\d+(?:\.\d+)?)", t)
    if m:
        result["central_value"] = m.group(1)
        result["format_hint"] = "single_value"
        return result

    return result


RANGE_LIKE_PATTERN = re.compile(
    r"\d+(?:\.\d+)?\s*[\(\[]\s*\d+(?:\.\d+)?\s*~\s*\d+(?:\.\d+)?\s*[\)\]]"
)

def fix_tilde_numeric_flags(table):
    """
    Mark cells containing numeric content with '~' ranges as numeric.
    Example matched: '8.5 (5~12)' or '(5~12)'.
    """
    for cell in table.cells:
        if not cell.is_numeric:
            if RANGE_LIKE_PATTERN.search(cell.text):
                cell.is_numeric = True

# --- Unit fallback -----------------------------------------------------------
def fallback_find_unit(cell: TableCell, table: Table, context_cells: List[TableCell]) -> Optional[str]:
    """
    Fallback strategy:
    1) Columns with 'unit' in header -> take 'units' span in same row.
    2) Otherwise, first 'units' span in context cells.
    """
    candidate_unit_columns = set()

    # Step 1: columns whose header mentions 'unit'
    for header_cell in table.cells:
        if header_cell.row_type and "unit" in header_cell.text.lower():
            candidate_unit_columns.update([col for (_, col) in header_cell.spanned_cells])

    # Step 1b: look in same row for those columns
    for unit_col in candidate_unit_columns:
        unit_cell = get_cell_at(table.cells, cell.row, unit_col)
        if unit_cell:
            for span in getattr(unit_cell, 'pred_spans', []):
                if norm_label(span) == "units":
                    return span.get("text")

    # Step 2: context scan
    for ctx_cell in context_cells:
        for span in getattr(ctx_cell, 'pred_spans', []):
            if norm_label(span) == "units":
                return span.get("text")

    return None

# --- Entity extractors: drug / disease / species (with caption fallback) ----
def extract_entity_from_context(label: str, context_cells: List[TableCell]) -> Tuple[Optional[str], Optional[str]]:
    """Return (text, cui_id) for the first span with the given label in context cells."""
    for cell in context_cells:
        for span in getattr(cell, "pred_spans", []):
            if norm_label(span) == label:
                return span.get("text"), span.get("cui_id")
    return None, None


def extract_value_with_caption_fallback(label: str,
                                        context_cells: List[TableCell],
                                        table: Table,
                                        value_extractor: Callable[[str], Any] = lambda x: x) -> Any:
    """
    Generic extractor:
      1) Search for label in context cells and return first match (processed by value_extractor)
      2) If not found, look in predicted_ner_spans_caption
    """
    # Context cells first
    for cell in context_cells:
        for span in getattr(cell, "pred_spans", []):
            if norm_label(span) == label:
                return value_extractor(span.get("text"))

    # Caption fallback
    caption_spans = getattr(table, "predicted_ner_spans_caption", []) or []
    for span in caption_spans:
        if norm_label(span) == label:
            return value_extractor(span.get("text"))

    return None


def normalize_cui(cui_value):
    """
    Collapse a CUI list to a single value, with special handling for OMIM IDs.
    - Remove OMIM IDs (case-insensitive)
    - Only return 'CUI-less' if that was the original value OR the only item(s) were OMIM IDs.
    - If multiple non-OMIM remain:
        * Prefer mesh:Dxxxx over mesh:Cxxxx
        * If no mesh:D and still multiple, raise an error
    """
    def is_omim(item: str) -> bool:
        return str(item).strip().lower().startswith("omim:")

    # Case 0: Already 'CUI-less'
    if cui_value == "CUI-less":
        return "CUI-less"

    # Case 1: Not a list
    if not isinstance(cui_value, list):
        if not cui_value:  # None or ""
            return None
        return cui_value if not is_omim(cui_value) else "CUI-less"

    # Case 2: List — remove OMIM CUIs
    filtered = [c for c in cui_value if c and not is_omim(c)]

    if not filtered:
        # All were OMIM → return CUI-less
        return "CUI-less"

    if len(filtered) == 1:
        return filtered[0]

    # Prefer mesh:Dxxxx
    mesh_d = [c for c in filtered if str(c).strip().lower().startswith("mesh:d")]
    if mesh_d:
        return mesh_d[0]

    raise ValueError(f"Multiple CUIs remain after OMIM filter with no mesh:D preference: {filtered}")



def extract_entity_with_caption_fallback(label: str,
                                         context_cells: List[TableCell],
                                         table: Table) -> Tuple[Optional[str], Optional[str]]:
    """
    1) Try to find entity in context cells.
    2) If not found, look in table.predicted_ner_spans_caption for the same label.
    """
    # 1) context first
    text, cui = extract_entity_from_context(label, context_cells)
    if text and cui:
        return text, cui

    # 2) caption fallback
    caption_spans = getattr(table, "predicted_ner_spans_caption", []) or []
    for span in caption_spans:
        if norm_label(span) == label:
            return span.get("text"), span.get("cui_id")

    return None, None

def extract_drug_with_fallback(context_cells: List[TableCell], table: Table) -> Tuple[Optional[str], Optional[str]]:
    return extract_entity_with_caption_fallback("drug", context_cells, table)

def extract_disease_with_fallback(context_cells: List[TableCell], table: Table) -> Tuple[Optional[str], Optional[str]]:
    return extract_entity_with_caption_fallback("disease", context_cells, table)

def extract_species_with_fallback(context_cells: List[TableCell], table: Table) -> Tuple[Optional[str], Optional[str]]:
    return extract_entity_with_caption_fallback("species", context_cells, table)

def extract_age_with_fallback(context_cells: List[TableCell], table: Table) -> Optional[str]:
    return extract_value_with_caption_fallback(
        "age",
        context_cells,
        table,
        lambda text: text.strip() if any(p.search(text.lower()) for p in compiled_age_patterns.values()) else None
    )

def extract_weight_with_fallback(context_cells: List[TableCell], table: Table) -> Optional[str]:
    return extract_value_with_caption_fallback(
        "weight",
        context_cells,
        table,
        lambda text: text.strip() if any(p.search(text.lower()) for p in compiled_weight_patterns.values()) else None
    )

def extract_dose_with_fallback(context_cells: List[TableCell], table: Table) -> Tuple[Optional[str], Optional[str]]:
    """
    Return (dose_value, dose_units) from context cells or caption.
    Dose should be in the form 'num units', e.g. '8 mg/kg'.
    """
    dose_text = extract_value_with_caption_fallback(
        "dose",
        context_cells,
        table,
        lambda text: text.strip() if any(p.search(text.lower()) for p in compiled_dose_patterns.values()) else None
    )

    if not dose_text:
        return None, None

    # Match "number + space(optional) + unit" patterns
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*([^\d\s].*)$", dose_text.strip())
    if not m:
        # No clean split — return as value with None units
        return dose_text.strip(), None

    value, units = m.groups()
    return value.strip(), units.strip()


def extract_sample_time_with_fallback(context_cells: List[TableCell], table: Table) -> Tuple[Optional[str], Optional[str]]:
    # 1) Search context cells first
    for cell in context_cells:
        for span in getattr(cell, "pred_spans", []):
            if norm_label(span) != "sample_time":
                continue
            span_text = span["text"].lower()
            for unit_label, pattern in compiled_sample_time_patterns.items():
                if re.search(pattern, span_text):
                    return span["text"], unit_label

    # 2) Fallback to caption spans
    caption_spans = getattr(table, "predicted_ner_spans_caption", []) or []
    for span in caption_spans:
        if norm_label(span) != "sample_time":
            continue
        span_text = span["text"].lower()
        for unit_label, pattern in compiled_sample_time_patterns.items():
            if re.search(pattern, span_text):
                return span["text"], unit_label

    return None, None

def extract_num_subjects_with_fallback(context_cells: List[TableCell], table: Table) -> Optional[int]:
    def parse_num_subjects(text: str) -> Optional[int]:
        text = text.lower()
        m = re.search(r"\bn\s*=\s*(\d+)", text)
        if m: return int(m.group(1))
        m = re.search(r"\b(\d+)\s+(patients?|subjects?|volunteers?|participants?|animals?)\b", text)
        if m: return int(m.group(1))
        m = re.search(rf"\b({'|'.join(TEXT_NUMS.keys())})\s+(patients?|subjects?|volunteers?|participants?|animals?)\b", text)
        if m: return TEXT_NUMS.get(m.group(1))
        return None

    return extract_value_with_caption_fallback("n_sub", context_cells, table, parse_num_subjects)

def find_sample_type_with_fallback(context_cells: List[TableCell], table: Table) -> Optional[str]:
    return extract_value_with_caption_fallback(
        "sample",
        context_cells,
        table,
        lambda text: next((label for label, pattern in compiled_sample_type_patterns.items() if pattern.search(text.lower())), None)
    )

def find_route_with_fallback(context_cells: List[TableCell], table: Table) -> Optional[str]:
    return extract_value_with_caption_fallback(
        "route",
        context_cells,
        table,
        lambda text: next((label for label, pattern in compiled_route_patterns.items() if pattern.search(text.lower())), None)
    )

# --- Exclusion helpers -------------------------------------------------------
def contains_exclusion_pattern(text: str) -> bool:
    for pattern in compiled_header_exclusion_patterns.values():
        if pattern.search(text):
            return True
    return False

# --- Main orchestrator -------------------------------------------------------

def serialize_span(span: Dict, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    d = {
        "label": norm_label(span),
        "text": span.get("text"),
    }
    if extra:
        d.update(extra)
    return d

def _normalize_text_basic(s: Optional[str]) -> Optional[str]:
    if s is None:
        return None
    s = re.sub(r"\s+", " ", s).strip()
    s = s.lower()
    return s

TEXT_NORMALIZE_KEYS = [
        "parameter_name", "parameter_units",
        "route", "sample", "num_subjects",
        "dose", "weight", "age",
        "sample_time", "sample_time_units",
        "drug", "disease", "species",
    ]

def pmc_link(pmc_id: str) -> str:
    """
    Given a PMC ID (with or without 'PMC' prefix),
    return the full PubMed Central article URL.
    """
    # Ensure prefix
    pmc_id_str = str(pmc_id)
    if not pmc_id_str.upper().startswith("PMC"):
        pmc_id_str = f"PMC{pmc_id_str}"
    return f"https://pmc.ncbi.nlm.nih.gov/articles/{pmc_id_str}/"

def extract_pk_relation(
    cell: TableCell,
    table: Table,
    matched_pk_spans: set,
    include_debug_spans: bool = True
) -> Optional[Dict[str, Any]]:
    context_cells = extract_context_cells_for_numeric(cell, table)

    # Exclusions (e.g., ratios in context)
    for ctx_cell in context_cells:
        if contains_exclusion_pattern(ctx_cell.text):
            log_exclusion("ratio_excluded")
            #print(f" Skipping cell '{cell.text}' due to exclusion pattern in context: '{ctx_cell.text}'")
            return None

    # PK parameter + co-occurring unit (stricter version that returns one PK)
    pk_spans, co_units = get_pk_spans_and_mark_matches(context_cells, matched_pk_spans, table)
    if not pk_spans:
        return None

    # Units (prefer co-occurring with first PK, else fallback)
    unit_text = co_units.get(0) or fallback_find_unit(cell, table, context_cells)

    # Numeric parsing + measure typing
    parsed_values = parse_numeric_cell_text(cell.text)
    measure_type_labels = collect_measure_type_labels([cell] + context_cells)
    central_type, dev_type = infer_measure_types(parsed_values, measure_type_labels)

    # If parentheses contained a % value, treat it as coefficient of variation
    if parsed_values.get("format_hint") == "paren_single_pct":
        central_type = "mean"
        dev_type = dev_type or "%coefficient_of_variation"
    # If it’s a single number and spans indicate only a deviation type (e.g., CV%), move it to dev_value
    if (parsed_values.get("format_hint") in {"single_value", "paren_single"}
            and parsed_values.get("central_value") is not None
            and (central_type is None)
            and (dev_type is not None)):
        # move the numeric into deviation
        parsed_values["dev_value"] = parsed_values["central_value"]
        parsed_values["central_value"] = None

    # Assemble core result
    result: Dict[str, Any] = {
        # core pk value
        "value": cell.text,
        "parameter_name": pk_spans[0].get("text"),
        "parameter_cui": f"{pk_spans[0].get('cui_id')}:{pk_spans[0].get('cui_name')}",
        "parameter_units": unit_text,
        "central_value": parsed_values.get("central_value"),
        "central_value_measure_type": central_type,
        "dev_value": parsed_values.get("dev_value"),
        "deviation_value_measure_type": dev_type,
        # table & cell metadata
        "pmid": table.pmid,
        "pmcid": table.pmcid,
        "pmc_link": pmc_link(table.pmcid),
        "table_num": table.table_num,
        "cell_row_idx": cell.row,
        "cell_col_idx": cell.col,
        "table_caption": table.caption,
        "table_footnote": table.footer,
        "cell_footnote_marker": cell.footnotes,
    }

    # context values
    result["route"] = find_route_with_fallback(context_cells, table)
    result["sample"] = find_sample_type_with_fallback(context_cells, table)
    result["num_subjects"] = extract_num_subjects_with_fallback(context_cells, table)
    result["weight"] = extract_weight_with_fallback(context_cells, table)
    result["age"] = extract_age_with_fallback(context_cells, table)

    dose_val, dose_units = extract_dose_with_fallback(context_cells, table)
    result["dose"] = dose_val
    result["dose_units"] = dose_units

    sample_time, sample_time_units = extract_sample_time_with_fallback(context_cells, table)
    result["sample_time"] = sample_time
    result["sample_time_units"] = sample_time_units

    drug_text, drug_cui = extract_drug_with_fallback(context_cells, table)
    disease_text, disease_cui = extract_disease_with_fallback(context_cells, table)
    species_text, species_cui = extract_species_with_fallback(context_cells, table)

    result["drug"] = drug_text
    result["drug_cui"] = normalize_cui(drug_cui)

    result["disease"] = disease_text
    result["disease_cui"] = normalize_cui(disease_cui)

    result["species"] = species_text
    result["species_cui"] = normalize_cui(species_cui)

    # --- DEBUG SPANS ATTACHMENT ------------------------------------------------
    result["context_cells"]  = [c.text for c in context_cells]
    if include_debug_spans:
        # all spans from each context cell, annotated with source row/col
        ctx_spans = []
        for ctx in context_cells:
            for s in getattr(ctx, "pred_spans", []):
                ctx_spans.append(serialize_span(s, extra={"source_row": ctx.row, "source_col": ctx.col}))
        result["spans_context"] = ctx_spans

        # caption spans (if present on table)
        caption_spans = getattr(table, "predicted_ner_spans_caption", []) or []
        result["spans_caption"] = [serialize_span(s) for s in caption_spans]

    for k in TEXT_NORMALIZE_KEYS:
        if isinstance(result.get(k), str):
            result[k] = _normalize_text_basic(result[k])

    return result

# --- Batch per-table ---------------------------------------------------------

def extract_all_pk_relations(table: Table) -> List[Dict[str, Any]]:
    # per-table stats reset (optional; remove if you want cumulative)
    exclusion_stats.clear()

    # count PK spans (for validation)
    total_pk_spans = set()
    for cell in table.cells:
        for span in cell.pred_spans:
            if norm_label(span) == "pk":
                total_pk_spans.add((span["text"], span["start"], span["end"]))

    matched_pk_spans = set()
    results: List[Dict[str, Any]] = []

    for cell in table.cells:
        if not cell.is_numeric:
            continue
        result = extract_pk_relation(cell, table, matched_pk_spans)
        if result:
            results.append(result)

    """print(f"\n\nTable {table.pmcid}, id {table.table_num} — PK spans total: {len(total_pk_spans)}, matched: {len(matched_pk_spans)}, total output values: {len(results)}")
    if exclusion_stats.items():
        print("\n--- Exclusion Summary ---")
        for reason, count in exclusion_stats.items():
            print(f"{reason}: {count}")"""
    return results

# --- Merge disparate central and dev values ----------------------------------------

META_KEYS = [
    "route", "sample", "num_subjects", "dose", "weight", "age",
    "sample_time", "sample_time_units", "drug", "drug_cui",
    "disease", "disease_cui", "species", "species_cui",
    "parameter_units"
]

def _row(rec):  # prefer explicit row, else cell_row_idx
    return rec.get("row", rec.get("cell_row_idx"))

def _col(rec):  # prefer explicit col, else cell_col_idx
    return rec.get("col", rec.get("cell_col_idx"))

def _unit(rec):  # your relations have parameter_units; keep unit fallback
    return rec.get("unit", rec.get("parameter_units"))

def _is_central_only_strict(r: Dict[str, Any]) -> bool:
    """Has central value, NO dev value."""
    return (r.get("central_value") not in (None, "")) and (r.get("dev_value") in (None, ""))

def _is_deviation_only_strict(r: Dict[str, Any]) -> bool:
    """Has dev value, NO central value."""
    return (r.get("central_value") in (None, "")) and (r.get("dev_value") not in (None, ""))

def _rid(rec):
    return (_row(rec), _col(rec), rec.get("parameter_cui") or rec.get("parameter_name"))

def _param_key_by_row(rec):
    return (_row(rec), rec.get("parameter_cui") or rec.get("parameter_name"), _unit(rec))

def _param_key_by_col(rec):
    return (_col(rec), rec.get("parameter_cui") or rec.get("parameter_name"), _unit(rec))

def _distance(a: int | None, b: int | None) -> int:
    return abs((a if a is not None else 0) - (b if b is not None else 0))

def _merge_axis_strict(groups: Dict[Tuple, List[Dict[str, Any]]],
                       axis: str,
                       max_gap: int) -> Tuple[List[Dict[str, Any]], bool]:
    """
    Strict merge: central-only + deviation-only, enforcing direction:
      - axis='col': deviation must be to the RIGHT (d.col > c.col)
      - axis='row': deviation must be BELOW  (d.row > c.row)
    """
    used = set()
    out: List[Dict[str, Any]] = []
    merged_any = False

    for _, recs in groups.items():
        centrals = [r for r in recs if _is_central_only_strict(r)]
        deviations = [r for r in recs if _is_deviation_only_strict(r)]
        others = [r for r in recs if r not in centrals and r not in deviations]

        # try to pair each central with nearest valid deviation in the required direction
        for c in centrals:
            cid = _rid(c)
            if cid in used:
                continue

            if axis == "col":
                anchor = _col(c)

                def ok_dir(d):
                    dc = _col(d)
                    return (anchor is not None) and (dc is not None) and (dc > anchor)

                def dist(d):
                    return _distance(_col(d), anchor)
            else:
                anchor = _row(c)

                def ok_dir(d):
                    dr = _row(d)
                    return (anchor is not None) and (dr is not None) and (dr > anchor)

                def dist(d):
                    return _distance(_row(d), anchor)

            # sort deviations by distance; filter by direction and gap
            dev_cands = sorted(
                [d for d in deviations if ok_dir(d) and dist(d) <= max_gap and _rid(d) not in used],
                key=dist
            )

            if not dev_cands:
                out.append(c); used.add(cid)
                continue

            d = dev_cands[0]
            did = _rid(d)

            # merge (copy central; fill dev fields; prefer central metadata)
            m = deepcopy(c)
            if not m.get("dev_value"):
                m["dev_value"] = d.get("dev_value") or d.get("value")
            if not m.get("deviation_value_measure_type"):
                m["deviation_value_measure_type"] = d.get("deviation_value_measure_type")

            # merge META_KEYS as before
            for k in META_KEYS:
                if m.get(k) in (None, [], "") and d.get(k) not in (None, [], ""):
                    m[k] = d[k]

            # NEW: merge context lists
            m["context_cells"] = list({*m.get("context_cells", []), *d.get("context_cells", [])})
            m["spans_context"] = m.get("spans_context", []) + [
                span for span in d.get("spans_context", [])
                if span not in m.get("spans_context", [])
            ]

            m["merged_from_cols"] = [_col(c), _col(d)]
            m["merged_from_rows"] = [_row(c), _row(d)]
            m["merged_note"] = ("central+deviation merged across columns"
                                if axis == "col" else
                                "central+deviation merged across rows")

            out.append(m)
            used.add(cid); used.add(did)
            merged_any = True

        # pass through deviations that weren't consumed and all 'others'
        for r in deviations + others:
            rid = _rid(r)
            if rid not in used:
                out.append(r); used.add(rid)

    out.sort(key=lambda r: (_row(r) or 0, _col(r) or 0))
    return out, merged_any

def merge_adjacent_central_dev_relations(relations: List[Dict[str, Any]],
                                         max_col_gap: int = 2,
                                         max_row_gap: int = 1) -> List[Dict[str, Any]]:
    """
    Phase 1: try column-wise merges (same row, deviation to the RIGHT).
    Phase 2: only if nothing merged, try row-wise merges (same column, deviation BELOW).
    Never merge if either record already has both central & deviation.
    Never drop records unless they are part of a successful merge pair.
    """
    if not relations:
        return relations

    # column-wise
    groups_col: Dict[Tuple, List[Dict[str, Any]]] = {}
    for r in relations:
        groups_col.setdefault(_param_key_by_row(r), []).append(r)
    col_merged, did_col_merge = _merge_axis_strict(groups_col, axis="col", max_gap=max_col_gap)
    if did_col_merge:
        return col_merged

    # row-wise
    groups_row: Dict[Tuple, List[Dict[str, Any]]] = {}
    for r in relations:
        groups_row.setdefault(_param_key_by_col(r), []).append(r)
    row_merged, _ = _merge_axis_strict(groups_row, axis="row", max_gap=max_row_gap)
    return row_merged

# --- Clean up ----------------------------------------
def cleanup_relations(relations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Remove duplicates and filter out unwanted entries:
      1) Drop duplicates by (row, col)
      2) Remove entries with no central value measure type
      3) Remove entries that have only a deviation value (no central value)
    """
    seen_cells = set()
    cleaned = []

    for r in relations:
        # 1) Check duplicates
        coord = (r.get("cell_row_idx"), r.get("cell_col_idx"))
        if coord in seen_cells:
            continue
        seen_cells.add(coord)

        # 2) Require a central value measure type
        if not r.get("central_value_measure_type") and not r.get("dev_value"):
            continue

        # 3) Remove deviation-only entries
        if not r.get("central_value") and r.get("dev_value"):
            continue

        cleaned.append(r)

    return cleaned
