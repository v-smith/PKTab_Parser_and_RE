import re
from collections import defaultdict
from typing import List, Optional, Dict, Tuple

from bs4 import BeautifulSoup, Tag, NavigableString

from pktablerex.patterns import normalise_text, DASH_RE


def normalise_table_number(raw: str) -> str:
    if not raw:
        return "unknown"

    original_raw = raw
    raw = str(raw).replace('\xa0', ' ').strip()

    # Remove "Table" prefix (allowing for optional dash or colon)
    raw = re.sub(r"^table\s*[-:]?\s*", "", raw, flags=re.IGNORECASE)

    # Strip remaining leading/trailing punctuation or whitespace
    raw = raw.strip(' .-:').strip()

    roman_map = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100, 'D': 500, 'M': 1000}

    def _roman_to_int(roman_str: str) -> int | None:
        roman_str = roman_str.upper()
        num = 0
        prev_value = 0
        for char in reversed(roman_str):
            value = roman_map.get(char)
            if value is None:
                return None
            if value < prev_value:
                num -= value
            else:
                num += value
            prev_value = value
        return num if num > 0 else None  # Must be > 0 to be valid

    # --- Try Roman numeral (must match only roman letters) ---
    if re.fullmatch(r"[MDCLXVI]+", raw, re.IGNORECASE):
        converted = _roman_to_int(raw)
        if converted is not None:
            return str(converted)

    # --- Try digit patterns with optional dots or letter suffixes ---
    if re.fullmatch(r"\d+(?:\.\d+)*[a-zA-Z]?", raw):
        match = re.match(r"(\d+(?:\.\d+)*)([a-zA-Z]?)", raw)
        if match:
            main = match.group(1)
            suffix = match.group(2).lower() if match.group(2) else ""
            return main + suffix

    # --- Fallback: extract digits only ---
    digits_only = re.sub(r"[^\d]", "", raw)
    if digits_only:
        return digits_only

    # --- Final fallback: return original input ---
    return original_raw.strip()




class TableCell:
    def __init__(self, row: int, col: int, text: str,
                 html: Optional[str] = None, footnotes: Optional[str] = None,
                 rowspan: int = 1, colspan: int = 1,
                 cell_type: Optional[str] = None,
                 row_type: Optional[str] = None,
                 is_numeric: Optional[bool] = None):
        self.pred_spans = None
        self.row = row
        self.col = col
        self.rowspan = rowspan
        self.colspan = colspan
        self.text = text
        self.html = html or ""
        self.footnotes: List[str] = footnotes if isinstance(footnotes, list) else ([footnotes] if footnotes else [])
        self.cell_type = cell_type
        self.row_type = row_type
        self.col_type = None
        self.is_empty = self.text.strip() == ""
        self.inferred_indent_level = 0
        self.effective_parent_cell = None
        self.semantic_children: List[Tuple[int, int]] = []
        self.labels: List[Dict] = []
        self.entities: List[Dict] = []
        self.is_numeric = is_numeric if is_numeric is not None else is_numeric_cell(text)

        # Track which (row, col) cells this one spans
        self.spanned_cells: List[Tuple[int, int]] = [(row + dr, col + dc)
                                                     for dr in range(rowspan)
                                                     for dc in range(colspan)]

    def to_dict(self):
        return {
            "row": self.row,
            "col": self.col,
            "rowspan": self.rowspan,
            "colspan": self.colspan,
            "text": self.text,
            "html": self.html,
            "footnotes": self.footnotes,
            "is_numeric": self.is_numeric,
            "is_empty": self.is_empty,
            "cell_type": self.cell_type,
            "row_type": self.row_type,
            "col_type": self.col_type,
            "spanned_cells": self.spanned_cells,
            "effective_parent": self.effective_parent_cell.text if self.effective_parent_cell else None,
            "labels": self.labels,
            "entities": self.entities,

        }


class Table:
    def __init__(self, table_num: str, table_id = None, table_html=None, caption: Optional[str] = None,
                 footer: Optional[str] = None,
                 pmid: Optional[str] = None, pmcid: Optional[str] = None):
        self.table_id = table_id
        self.pmid = pmid
        self.pmcid = pmcid
        self.table_num = table_num
        self.caption = caption or ""
        self.footer = footer or ""
        self.table_html = table_html
        self.cells: List[TableCell] = []

    def add_cell(self, cell: TableCell):
        self.cells.append(cell)

    def to_dict(self):
        return {
            "table_id": self.table_id,
            "table_num": self.table_num,
            "pmid": self.pmid,
            "pmcid": self.pmcid,
            "caption": self.caption,
            "table_html": self.table_html,
            "footer": self.footer,
            "cells": [cell.to_dict() for cell in self.cells]
        }



def label_header_column(table: Table, threshold: float = 0.75, col_index: int = 0):
    """
    Detect if the leftmost column is a header column based on mostly non-numeric *data* cells.
    Excludes phantom and header cells from the check.
    """
    col_cells = [
        cell for cell in table.cells
        if cell.col == col_index and cell.cell_type == "data_cell"
    ]
    if not col_cells:
        return

    non_numeric_count = sum(1 for cell in col_cells if not cell.is_numeric)
    if non_numeric_count / len(col_cells) >= threshold:
        for cell in col_cells:
            cell.col_type = "header_column"


def infer_indent_level(cell_tag) -> int:
    """
    Binary indent detection: 0 if not indented, 1 if starts with any known indent character.
    """
    indent_chars = {'\u00A0', '\u2002', '\u2003', '\u2009', '\u202F', '\u205F'}  # space-like chars
    visible_text = cell_tag.get_text().lstrip()

    # Look at original text before lstrip
    raw_text = cell_tag.get_text()

    if raw_text and raw_text[0] in indent_chars:
        return 1
    return 0


def assign_effective_parents(table: Table):
    """
    Assign section headers as parents to indented items (binary logic).
    """
    col_cells = sorted([c for c in table.cells if c.col == 0], key=lambda c: c.row)

    current_parent = None
    for cell in col_cells:
        level = cell.inferred_indent_level

        if level == 0:
            current_parent = cell  # Top-level section header
            continue

        if level == 1 and current_parent:
            cell.effective_parent_cell = current_parent
            current_parent.semantic_children.append((cell.row, cell.col))



def extract_clean_text(cell_tag: Tag) -> str:
    """
    Extracts clean, readable text from a table cell.
    Joins inline tags like <i>C</i><sub>max</sub> into 'Cmax',
    separates block elements with spaces,
    linearizes MathML, and normalizes whitespace.
    """
    tag = cell_tag.__copy__()

    _unwrap_mathml(tag)
    _unwrap_inline_formulas(tag)

    text = _walk_html_text(tag).strip()
    text = _strip_latex(text)
    text = normalise_text(text)

    return text


def _walk_html_text(tag: Tag) -> str:
    inline_tags = {"sub", "sup", "i", "italic", "em", "b", "strong", "bold"}
    parts = []
    prev_tag = None  # Track previous inline tag type

    for child in tag.children:
        if isinstance(child, NavigableString):
            text = str(child)
            if text.strip():
                if prev_tag in inline_tags:
                    if text[0] in "([/" and not text.startswith(" "):
                        parts.append(' ')
                    elif not text.startswith(" ") and not prev_tag in {"i", "italic", "em"}:
                        parts.append(' ')
                parts.append(text)
                prev_tag = None

        elif isinstance(child, Tag):
            if child.name == "break":
                parts.append(" ")
                prev_tag = None

            elif child.name == "sup":
                inner = _walk_html_text(child).strip()
                if is_numeric_like(inner):
                    parts.append(f"^{inner}")
                else:
                    parts.append(inner)
                prev_tag = "sup"

            elif child.name in inline_tags:
                inner = _walk_html_text(child)
                if inner:
                    parts.append(inner)
                    prev_tag = child.name  # Remember the tag type

            else:
                # For block-level tags
                inner = _walk_html_text(child).strip()
                if inner:
                    parts.append(' ' + inner)
                    prev_tag = None

    return ''.join(parts)

def _unwrap_mathml(tag: Tag):
    for math_tag in tag.find_all(["mml:math", "math"]):
        math_text = _extract_mathml_text(math_tag)
        math_tag.replace_with(math_text)

def _unwrap_inline_formulas(tag: Tag):
    for inline_formula in tag.find_all("inline-formula"):
        inline_formula.unwrap()


def _extract_mathml_text(math_tag: Tag) -> str:
    """
    Linearizes MathML content into readable text.
    e.g., <msup><mi>AUC</mi><mn>0–24</mn></msup> → "AUC^0–24"
    """
    parts = []

    def recurse(tag):
        if isinstance(tag, NavigableString):
            parts.append(str(tag))
        elif isinstance(tag, Tag):
            name = tag.name
            children = tag.find_all(recursive=False)

            if name == "msup" and len(children) == 2:
                recurse(children[0])
                parts.append("^")
                recurse(children[1])
            elif name == "msub" and len(children) == 2:
                recurse(children[0])
                parts.append("_")
                recurse(children[1])
            elif name == "msubsup" and len(children) == 3:
                recurse(children[0])
                parts.append("_")
                recurse(children[1])
                parts.append("^")
                recurse(children[2])
            else:
                for child in tag.children:
                    recurse(child)

    recurse(math_tag)
    return ''.join(parts)


def _strip_latex(text: str) -> str:
    return re.sub(r'\\documentclass.*?\\end{document}', '', text, flags=re.DOTALL)


def parse_html_table(html: str, table_num: str = "Table1") -> Table:
    table = Table(table_num=table_num, table_html=html)
    soup = BeautifulSoup(html, 'html.parser')
    table_tag = soup.find("table")

    current_row = 0
    header_row_count = 0

    for row_tag in table_tag.find_all("tr"):
        cells = row_tag.find_all(["td", "th"])
        if not cells:
            continue  # Skip completely empty rows

        th_count = sum(1 for cell in cells if cell.name == "th")
        is_first_row = current_row == 0
        has_th_cells = th_count / len(cells) > 0.5
        bold_count = sum(1 for cell in cells if cell.find(["b", "strong"]))
        has_mostly_bold_cells = bold_count / len(cells) > 0.5

        is_header_row = is_first_row or has_th_cells or has_mostly_bold_cells
        is_section_header = is_section_header_row(cells)

        row_type = "section_header" if is_section_header else (
            f"row_header_{header_row_count + 1}" if is_header_row else None
        )
        if is_header_row:
            header_row_count += 1

        place_table_cells_with_tracking(
            table,
            row_index=current_row,
            row_tag=row_tag,
            row_type=row_type,
            is_section_header=is_section_header,
            is_header_row=is_header_row
        )
        current_row += 1

    label_header_column(table, col_index=0)
    expand_section_headers_with_dependents(table)
    assign_effective_parents(table)
    identify_lone_section_headers(table)
    remove_redundant_empty_cells(table)

    return table


def is_numeric_cell(text: str) -> bool:
    """
    Determines if a string represents a numeric value or expression,
    handling formats like ±, scientific notation, ranges, brackets,
    comparisons, and footnote suffixes.
    """

    # Normalize Unicode characters and whitespace
    text = text.strip().lower()
    # Remove obvious trailing footnote letters after numbers: e.g. 6.4 (0.5)b,c
    text = re.sub(r"(?<=\d)[\s*\)\]]?[a-g],[a-g]$", "", text)

    replacements = ["fixed", "fix", "r^2=", "p=", "sd=", "range:", "(na)", "n.c.",
                    "e-", "+/-", "-", " ", " ", "to",
                    ",", ".",  "+", "(", ")", "[", "]", ";", ":",
                    "±", "×", "x", "%", "^", "=", "^", "/", "∼", "〜", "∆", "△",
                    "⩽", "⩾", "≤", "≥", ">", "<",
                    ]
    for x in replacements:
        text = text.replace(x, "")

    text = text.replace(" ", "")

    return text.isdigit()


def is_numeric_like(s: str) -> bool:
    """Check if string looks like a number (e.g. '−1', '3', '2.5', '0.01', '-4e3')"""
    s = DASH_RE.sub("-", s)
    try:
        float(s)
        return True
    except ValueError:
        return False


def extract_footnotes(html_element: Tag) -> Tuple[str, List[str]]:
    allowed_symbols = set("‡§†*#¶")
    symbol_normalization = {
        "∗": "*", "†": "†", "‡": "‡", "§": "§", "¶": "¶", "#": "#",
    }
    collected_notes = []

    # --- Extract nested footnote content ---
    for tag in html_element.find_all(["xref", "sup"]):
        # Flatten inner tag content (e.g., <sup><italic>c</italic></sup>)
        note_text = tag.get_text(strip=True)
        a = 1

        if not note_text:
            continue

        parts = [p.strip() for p in note_text.split(",") if p.strip()]
        valid_notes = []

        for part in parts:
            normalized = ''.join(symbol_normalization.get(c, c) for c in part)
            if not is_valid_footnote(normalized, tag, note_text, allowed_symbols):
                continue
            valid_notes.append(normalized)

        if valid_notes:
            tag.extract()
            collected_notes.extend(valid_notes)

    text = extract_clean_text(html_element)

    symbolic_pattern = re.compile(r"[‡§†#¶]")
    # This finds symbols like "Cl§", not already extracted
    for match in symbolic_pattern.finditer(text):
        symbol = match.group(0)
        # Only add if not already included
        if symbol not in collected_notes:
            collected_notes.append(symbol)
            # Optionally: remove it from the text too
            text = text.replace(symbol, '')


    inline_patterns = [(r"(\*+)(?=\s|$)", "*"), (r"(#+)(?=\s|$)", "#"),
                       (r"(§+)(?=\s|$)", "§"), (r"(‡+)(?=\s|$)", "‡"),
                       (r"(¶+)(?=\s|$)", "¶"), (r"(†+)(?=\s|$)", "†"),
                       ]
    for pattern, _ in inline_patterns:
        found = re.findall(pattern, text)
        collected_notes.extend(f for f in found if not is_numeric_like(f))
        text = re.sub(pattern, '', text)
    text = text.replace("*", ".")

    if html_element.contents:
        last = html_element.contents[-1]
        if isinstance(last, str):
            match = re.search(r"\s([a-f])$", last)
            if match:
                letter = match.group(1)
                if letter.lower() not in {"h", "d", "g", "l", "s", "m"}:
                    collected_notes.append(letter)
                    text = re.sub(r"\s[a-f]$", "", text)

    seen = set()
    unique_footnotes = []
    for note in collected_notes:
        for part in note.split(","):
            clean = part.strip()
            if clean and clean not in seen:
                seen.add(clean)
                unique_footnotes.append(clean)

    return text.strip().rstrip(','), unique_footnotes



def is_valid_footnote(note: str, tag: Tag, full_note: str, allowed_symbols: set) -> bool:
    # Allow numeric footnotes if from <xref>
    if is_numeric_like(note):
        return tag.name == "xref"

    # Don't reject short letters too aggressively — they are common table notes
    if len(note) == 1 and note.isalpha():
        return True

    # More conservative unit context check
    parent = tag.parent.get_text() if tag.parent else ""
    index = parent.find(full_note)
    if index != -1:
        before = parent[max(0, index - 4):index]
        after = parent[index + len(full_note):index + len(full_note) + 4]
        context = before + full_note + after
        # Only reject if it really looks like a numeric unit (like mL-1 or ng/mL)
        if re.search(r"[a-zA-Z]/?[mMgGlLsS]?L?-?\d", context):
            return False

    return len(note) <= 10 and (
        note.isalnum() or all(c in allowed_symbols for c in note)
    )



def normalize_empty_cell(text: str) -> str:
    """
    Normalize text to an empty string if it matches common null/empty indicators.
    """
    EMPTY_VALUES = {
        "", "-", "–", "—", ".", "n.a.", "n/a", "na", "not applicable", "/",
        "nd", "n.d.", "nc", "n.c.", "blq", "b.l.q.", "bloq"
    }
    raw_stripped = text.strip()
    lowered = raw_stripped.lower()

    return "" if raw_stripped in EMPTY_VALUES or lowered in EMPTY_VALUES else raw_stripped


def place_table_cells_with_tracking(
        table: Table,
        row_index: int,
        row_tag: Tag,
        row_type: Optional[str],
        is_section_header: bool = False,
        is_header_row: bool = False,
) -> None:
    """
    Places all cells in the given row using occupancy tracking to correctly handle rowspan/colspan.
    No phantom cells are created. Instead, anchor cells store all spanned coordinates.
    """
    if not hasattr(table, "_cell_occupancy"):
        table._cell_occupancy = defaultdict(lambda: defaultdict(bool))
    if not hasattr(table, "spanning_index"):
        table.spanning_index = {}

    static_occupied = table._cell_occupancy
    spanning_index = table.spanning_index

    cells = row_tag.find_all(["td", "th"])
    current_col = 0
    cell_index = 0

    while cell_index < len(cells):
        while static_occupied[row_index].get(current_col, False):
            current_col += 1

        cell_tag = cells[cell_index]
        rowspan = int(cell_tag.get("rowspan", 1))
        colspan = int(cell_tag.get("colspan", 1))

        raw_html = str(cell_tag)
        indent_level = infer_indent_level(cell_tag)
        clean_text, footnotes = extract_footnotes(cell_tag)
        clean_text = normalize_empty_cell(clean_text)

        cell_type = "header_cell" if is_header_row or is_section_header else "data_cell"
        #print(f"{clean_text} | cell_type: {cell_type}| Is sec header: {is_section_header} | Is head row: {is_header_row} ")
        is_numeric = is_numeric_cell(clean_text)

        base_cell = TableCell(
            row=row_index,
            col=current_col,
            rowspan=rowspan,
            colspan=colspan,
            text=clean_text,
            footnotes=footnotes,
            html=raw_html,
            cell_type=cell_type,
            row_type=row_type,
            is_numeric=is_numeric
        )
        base_cell.inferred_indent_level = indent_level

        # Track all cells spanned by this one
        spanned = []
        for dr in range(rowspan):
            for dc in range(colspan):
                r, c = row_index + dr, current_col + dc
                static_occupied[r][c] = True
                spanning_index[(r, c)] = base_cell
                spanned.append((r, c))
        base_cell.spanned_cells = spanned  # ✅ assign spanned cells

        table.add_cell(base_cell)

        current_col += colspan
        cell_index += 1


def get_cell(table: Table, row: int, col: int) -> Optional[TableCell]:
    return getattr(table, "spanning_index", {}).get((row, col))


def is_section_header_row(cells: List[Tag], min_colspan: int = 3) -> bool:
    """
    Heuristically determine if a row is acting as a section header.
    Triggers if:
      - Row uses <td> elements (not just <th>)
      - At least one cell spans many columns (wide)
      - At least one cell looks bold (via <b>, <strong>, or inline style)
    """
    for cell in cells:
        tag_name = cell.name
        colspan = int(cell.get("colspan", 1))

        # Heuristic 1: it's wide (section header)
        if tag_name == "td" and colspan >= min_colspan:
            return True

        # Heuristic 2: explicitly bold content
        if cell.find("b") or cell.find("strong"):
            return True

        # Heuristic 3: inline style indicates bolding
        style = cell.get("style", "").lower()
        if "font-weight" in style and "bold" in style:
            return True

    return False


def identify_lone_section_headers(table: Table):
    """
    Identifies rows that act as standalone section headers, even if not marked with <th>.
    Criteria:
    - Only one cell in the row
    - In the first column (col == 0)
    - Non-numeric, non-empty
    - Follows a fully empty row (or start of table)
    - Followed by a non-empty row (optional confidence boost)
    """

    # Organize cells by row index
    rows = defaultdict(list)
    for cell in table.cells:
        rows[cell.row].append(cell)

    all_rows = sorted(rows.keys())
    max_col = max((c.col for row in rows.values() for c in row), default=0)

    #print(f"All row indices: {all_rows}")

    for i, row_idx in enumerate(all_rows):
        current_cells = rows[row_idx]
        #visible = [c for c in current_cells if c.text.strip()]
        #print(f"[Row {row_idx}] visible cells: {[repr(c.text) for c in visible]}")

        # 1. Must be a single cell in the row
        visible_cells = [c for c in current_cells if c.text.strip()]

        if len(visible_cells) != 1:
            continue
        cell = visible_cells[0]
        #print(f"Checking row {row_idx}: '{cell.text}' | col={cell.col} | numeric={cell.is_numeric}")

        # 2. Must be in column 0
        if cell.col != 0:
            continue

        # 3. Must be non-empty and non-numeric
        #print(f"Text : {cell.text.strip()} : Numeric {cell.is_numeric}")
        if not cell.text.strip() or cell.is_numeric:
            continue

        # 4. Previous row must be empty or missing
        #prev_row_cells = rows.get(row_idx - 1, [])
        #if prev_row_cells and any(c.text.strip() for c in prev_row_cells):
        #continue  # previous row not empty

        # 5. Optional: future row has data
        #print(f"→ Checking row {row_idx} (index {i} of {len(all_rows)})")
        if i + 1 < len(all_rows):
            next_row = all_rows[i + 1]
            next_row_cells = rows.get(next_row, [])

            # Debug
            #print(f"Row {row_idx}: '{cell.text}' → next row {next_row} has {len(next_row_cells)} cells:")
            #for c in next_row_cells:
            #print(f"    Col {c.col} | Text: '{c.text}' | Empty: {not c.text.strip()}")

            if len(next_row_cells) <= 1:
                continue  # too sparse to be a subtable

        #print(f"✔ Marking '{cell.text}' as section header")
        # All criteria met — mark this as section header
        cell.cell_type = "header_cell"
        cell.row_type = "section_header"
        cell.spanned_cells = [(row_idx, col) for col in range(max_col + 1)]





def is_simple_number(text: str) -> bool:
    """
    Returns True only for plain integers.
    Rejects decimals, ranges, ±, scientific notation, parentheses, etc.
    """
    text = text.strip().replace(",", "")
    if not text:
        return False
    if re.fullmatch(r"\d+", text):
        return True
    return False


def expand_logical_section_headers(
        table: Table,
        col: int = 0,
        allow_numeric: bool = False,
        cadence: Optional[int] = None
):
    """
    Expands a non-numeric, non-empty cell in `col` to span over the following empty cells,
    until the next real value in that column — only if those rows are not entirely empty.
    """
    col_cells = sorted([cell for cell in table.cells if cell.col == col], key=lambda c: c.row)

    for i, cell in enumerate(col_cells):
        #print(f"Checking row {cell.row}: {cell.text!r} | numeric={cell.is_numeric} | empty={cell.is_empty}")
        if not cell.text.strip():
            continue
        if cell.is_numeric:
            if not allow_numeric:
                continue
            if not is_simple_number(cell.text):
                continue

        spanned = [(cell.row, col)]
        expected_next_rows = range(cell.row + 1, cell.row + (cadence or 999))

        for j in range(i + 1, len(col_cells)):
            next_cell = col_cells[j]
            row_num = next_cell.row
            if row_num not in expected_next_rows:
                break

            # Check if this row is fully empty except maybe the current column
            row_cells = [c for c in table.cells if c.row == row_num]
            row_has_data = any(c.text.strip() for c in row_cells if c.col != col)

            if not next_cell.text.strip() and row_has_data:
                spanned.append((row_num, col))
            else:
                break

        if len(spanned) > 1:
            cell.spanned_cells = spanned


def guess_cadence(col_cells: List[TableCell]) -> Optional[int]:
    rows = [cell.row for cell in col_cells if cell.text.strip()]
    if len(rows) < 2:
        return None
    gaps = [b - a for a, b in zip(rows, rows[1:])]
    common = max(set(gaps), key=gaps.count)
    return common if gaps.count(common) > 1 else None


def expand_section_headers_with_dependents(table: Table):
    max_col = max(cell.col for cell in table.cells)

    for col in range(max_col + 1):
        current_col_cells = [c for c in table.cells if c.col == col]
        if not current_col_cells:
            continue

        # Skip if values are mostly numeric and low diversity (e.g. measurement cols)
        texts = texts = [c.text.strip() for c in current_col_cells]
        if not texts:
            continue

        unique_texts = set(texts)
        num_numeric = sum(is_numeric_cell(t) for t in texts)

        mostly_numeric = num_numeric / len(texts) > 0.8
        low_diversity = len(unique_texts) < 10

        if mostly_numeric and low_diversity:
            continue  # likely measurement, not structure

        # Determine cadence (spacing between non-empty cells)
        cadence = guess_cadence(current_col_cells)

        # Expand logical headers — allow numeric only if they look like structural groupings
        allow_numeric = True if cadence else False

        expand_logical_section_headers(table, col, allow_numeric=allow_numeric, cadence=cadence)

        #print(f"Col {col}: cadence={cadence}, allow_numeric={allow_numeric}, unique={len(unique_texts)}, numeric_ratio={num_numeric / len(texts):.2f}")


def remove_redundant_empty_cells(table: Table):
    # Step 1: Remove individual empty cells that are covered by spans
    spanned_coords = {
        (r, c)
        for cell in table.cells
        for (r, c) in getattr(cell, "spanned_cells", [])
    }

    filtered = []
    for cell in table.cells:
        is_covered = (cell.row, cell.col) in spanned_coords
        text_is_empty = not cell.text.strip()
        should_remove = (
            (cell.is_empty or text_is_empty)
            and is_covered
            and not cell.footnotes
            and not cell.labels
            and not cell.entities
        )
        if not should_remove:
            filtered.append(cell)

    # Step 2: Remove completely empty row-spanning cells
    from collections import defaultdict
    row_cells = defaultdict(list)
    for cell in filtered:
        row_cells[cell.row].append(cell)

    max_col = max((cell.col for cell in filtered), default=0)
    final_cells = []
    for row, cells in row_cells.items():
        only_one = len(cells) == 1
        the_cell = cells[0]
        spans_full_row = set(the_cell.spanned_cells) == {(row, c) for c in range(max_col + 1)}
        text_is_empty = not the_cell.text.strip()

        should_skip = (
            only_one
            and (the_cell.is_empty or text_is_empty)
            and spans_full_row
            and not the_cell.footnotes
            and not the_cell.labels
            and not the_cell.entities
        )
        if should_skip:
            continue

        final_cells.extend(cells)

    table.cells = final_cells

