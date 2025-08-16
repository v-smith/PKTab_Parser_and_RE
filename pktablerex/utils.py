import json
import re
import string
from pathlib import Path

import ujson


def write_jsonl(file_path, lines):
    """Create a .jsonl file and dump contents.
    file_path (unicode / Path): The path to the output file.
    lines (list): The JSON-serializable contents of each line.
    """
    data = [ujson.dumps(line, escape_forward_slashes=False) for line in lines]
    Path(file_path).open('w', encoding='utf-8').write('\n'.join(data))


def read_jsonl(file_path):
    """Read a .jsonl file and yield its contents line by line.
    file_path (unicode / Path): The file path.
    YIELDS: The loaded JSON contents of each line.
    """
    with Path(file_path).open(encoding='utf-8') as f:
        for line in f:
            try:  # hack to handle broken jsonl
                yield ujson.loads(line.strip())
            except ValueError:
                continue


def append_result_to_jsonl(filepath, data):
    with open(filepath, "a") as f:
        f.write(json.dumps(data) + "\n")


def filter_dicts_not_in_other(source_list, exclusion_list, key_fn):
    exclusion_keys = {key_fn(d) for d in exclusion_list}
    return [d for d in source_list if key_fn(d) not in exclusion_keys]


def merge_adjacent_spans(spans, text, allowed_chars=r"\s" + re.escape(string.punctuation)):
    if not spans:
        return []

    spans = sorted(spans, key=lambda x: x["start"])
    merged = [spans[0]]

    for current in spans[1:]:
        last = merged[-1]
        if current["label"] == last["label"]:
            in_between = text[last["end"]:current["start"]]
            if re.fullmatch(f"[{allowed_chars}]*", in_between):
                merged[-1] = {
                    "label": last["label"],
                    "sub": last.get("sub", ""),
                    "start": last["start"],
                    "end": current["end"],
                    "text": text[last["start"]:current["end"]],
                }
                continue
        merged.append(current)

    return merged
