# imports
import os
import pickle
import random
from io import StringIO
from typing import List, Tuple, Dict, Union, Any
import re

import jsonlines
from bs4 import BeautifulSoup
from lxml import etree
from tqdm import tqdm
from typing_extensions import LiteralString


def stringify_children(node):
    """
    Filters and removes possible Nones in texts and tails
    """
    return ''.join(node.itertext())


def contains_number_or_roman(text):
    # Regular expression to match Arabic numerals or Roman numerals
    pattern = r'\b(\d+|[IVXLCDM]+)\b'

    # Search for a match
    return bool(re.search(pattern, text))


def tables_to_dict(path_to_file) -> Tuple[Union[
    Dict[str, Union[Union[str, List[Dict[str, Union[Union[LiteralString, str, List[Any]], Any]]]], Any]], Dict[
        str, List[Dict[str, Union[Union[LiteralString, str, List[Any]], Any]]]]], int]:
    """
    Converts tables in XML papers to dictionary using BeautifulSoup.
    """
    with open(path_to_file, 'r', encoding='utf-8') as file:
        content = file.read()

    soup = BeautifulSoup(content, 'xml')
    total_count_info = 0
    article_dict = {}

    results_section = soup.find("sec", {"sec-type": "results"})
    if not results_section:
        results_section = soup.find(
            lambda tag: tag.name == "sec" and tag.find("title", string=re.compile(r"\bResults\b", re.IGNORECASE)))

    try:
        info = soup.find_all('article-meta')[0]
        pmc = info.find('article-id', {'pub-id-type':'pmc'}).text
        pmid = info.find('article-id', {'pub-id-type': 'pmid'}).text
        title = info.find("article-title").text
        article_dict = {"pmc_link": f"https://www.ncbi.nlm.nih.gov/pmc/articles/PMC{pmc}",
                        "pmid": pmid,
                        "pmc": pmc,
                        "article_title": title}

        tables = []
        if results_section:
            # Find all table referenced in results section
            table_references = results_section.find_all("xref", {"ref-type": "table"})

            unique_tables = set()
            # Locate the actual tables
            for ref in table_references:
                rid = ref.get("rid")
                if rid:
                    referenced_table = soup.find(id=rid)
                    if referenced_table:
                        # Add table if its HTML is unique
                        table_html = str(referenced_table)
                        if table_html not in unique_tables:
                            unique_tables.add(table_html)
                            tables.append(referenced_table)

            # Find tables that are directly embedded in results section
            direct_tables = results_section.find_all('table-wrap')
            for table in direct_tables:
                table_html = str(table)
                if table_html not in unique_tables:
                    unique_tables.add(table_html)
                    tables.append(table)
        else:
            # Find all tables in the document if no results section found
            tables = list(
                {str(table): table for table in soup.find_all('table-wrap')}.values())

        processed_tables_list = []
        if tables:
            for table in tables:
                if table.find('label'):
                    label = table.find('label').text
                    label = label.replace("Â", "")
                    caption_tag = table.find('caption')
                    caption = ' '.join(caption_tag.stripped_strings) if caption_tag else []
                    footer_tag = table.find('table-wrap-foot')
                    footer = ' '.join(footer_tag.stripped_strings) if footer_tag else []

                    if table.find('table'):
                        table_xml = table.find('table')
                        html_template = "<!DOCTYPE html><html><body><head><style> table, th, td {{border: 1px solid black;}}</style></head><body>{0}</body></html>"
                        html = html_template.format(str(table_xml))
                    else:
                        # IMAGE
                        html = ""

                    table_dict = {
                        "table_id": f"{pmc} | {label}",
                        "table_number": label,
                        "html_table": html,
                        "caption": caption,
                        "footer": footer
                    }

                    processed_tables_list.append(table_dict)

        article_dict["tables"] = processed_tables_list

    except Exception:
        total_count_info += 1
        print(f"Cannot find article info in {path_to_file}")

    return article_dict, total_count_info


def apply_to_all(file_list: List[str], json_path: str, batch_size: int = 500, checkpoint_path: str = 'checkpoint.pkl'):
    """Applies tables_to_dict to all files in file_list with batching and checkpointing."""

    # Load previous progress if exists
    if os.path.exists(checkpoint_path):
        with open(checkpoint_path, 'rb') as f:
            start_index, processed_files = pickle.load(f)
    else:
        start_index = 0
        processed_files = []

    table_list = []
    total_count = 0
    total_count_info_all = 0
    total_tables = 0

    for i, file in enumerate(tqdm(file_list[start_index:], initial=start_index, total=len(file_list))):
        try:
            table_dict, total_count_info = tables_to_dict(file)
            total_count_info_all += total_count_info
            if table_dict:
                table_list.append(table_dict)
                total_tables += len(table_dict["tables"])
            processed_files.append(file)

            # Save progress and data in batches
            if (i + 1) % batch_size == 0 or i == len(file_list) - 1:
                # Deduplicate and save to JSONLines
                deduped_table_list = deduplicate_list_of_dicts(table_list, key="pmid")
                with jsonlines.open(json_path, mode='a') as writer:
                    writer.write_all(deduped_table_list)
                table_list.clear()  # Clear the list for the next batch

                # Save checkpoint
                start_index += batch_size
                with open(checkpoint_path, 'wb') as f:
                    pickle.dump((start_index, processed_files), f)

        except Exception as err:
            total_count += 1
            print(f"Error processing {file}: {err}")

    # Final deduplication and save, if any remaining data
    if table_list:
        deduped_table_list = deduplicate_list_of_dicts(table_list, key="pmid")
        with jsonlines.open(json_path, mode='a') as writer:
            writer.write_all(deduped_table_list)

    print(f"Total Count of Article Exceptions = {total_count}")
    print(f"Total Count of Info Exceptions = {total_count_info_all}")
    print(f"Total Paper Info Extracted = {len(processed_files)}")
    print(f"Total Tables Extracted = {total_tables}")

    # Clean up checkpoint after successful completion
    if os.path.exists(checkpoint_path):
        os.remove(checkpoint_path)

    return processed_files



def write_html(table_dicts, path):
    """Function to convert the table from XML to HTML for visualization during labelling"""
    for i in table_dicts:
        add_front = "<!DOCTYPE html><html><head><style> table, th, td {border: 1px solid black;}</style></head><body>"
        add_end = "</body></html>"
        xx = str(table_dicts[i]["table"])
        xx = add_front + xx[2:]
        xx = xx[:-1] + add_end
        parser = etree.HTMLParser()
        tree_parsed = etree.parse(StringIO(xx), parser)
        tree_parsed.write(path)


def get_file_list(my_dir):
    """return list of all files from my directory"""
    file_list = []
    for filename in os.listdir(my_dir):
        if filename.endswith(".nxml"):
            file = [os.path.join(my_dir, filename).replace("\\", "/")]
            file_list += file
        else:
            continue

    return file_list


def file_list_folders(rootdir, fileend):
    file_list = []
    for subdir, dirs, files in os.walk(rootdir):
        for file in files:
            if file.endswith(fileend):
                filename = [os.path.join(subdir, file).replace("\\", "/")]
                file_list += filename
    return file_list


def deduplicate_list_of_dicts(lst, key):
    """
    Removes duplicate dictionaries from a list based on a specified key.
    """
    seen = set()
    deduplicated_list = []

    for d in lst:
        # Get the value of the key in the current dictionary
        value = d.get(key)
        # If the value is not in the seen set, add it to the set and list
        if value not in seen:
            seen.add(value)
            deduplicated_list.append(d)

    return deduplicated_list


def split_data(path_to_json, path_to_write):
    """Function to read in json master file and split into trial, train, validation and test sets for labelling"""

    with jsonlines.open(path_to_json) as reader:
        json_list = []
        for obj in reader:
            json_list.append(obj)

    random.Random(4).shuffle(json_list)
    trial = json_list[:50]
    remaining1 = json_list[50:]
    with jsonlines.open(path_to_write + "trial_tableclass.jsonl", mode='w') as writer:
        writer.write_all(trial)

    train = remaining1[:2000]
    remaining2 = remaining1[2000:]
    with jsonlines.open(path_to_write + "train_tableclass.jsonl", mode='w') as writer:
        writer.write_all(train)

    val = remaining2[:500]
    remaining3 = remaining2[500:]
    with jsonlines.open(path_to_write + "val_tableclass.jsonl", mode='w') as writer:
        writer.write_all(val)

    test_tables = remaining3[:1000]
    unused = remaining3[1000:]
    with jsonlines.open(path_to_write + "test_tableclass.jsonl", mode='w') as writer:
        writer.write_all(test_tables)
    with jsonlines.open(path_to_write + "unused_tableclass.jsonl", mode='w') as writer:
        writer.write_all(unused)


def concat_jsonl(in_file_dir: str, out_file_name: str):
    """Concatenate jsonl files, removing duplicates"""
    all_files_list = []
    for filename in os.listdir(in_file_dir):
        with jsonlines.open(os.path.join(in_file_dir, filename)) as reader:
            json_list = []
            for obj1 in reader:
                json_list.append(obj1)
                all_files_list.extend(json_list)

    json_uniques = list({x['text']: x for x in all_files_list}.values())

    print(len(json_uniques))

    with jsonlines.open("../data/json/all_pmcs_ner_dec2021/" + out_file_name, mode='w') as writer:
        writer.write_all(json_uniques)
