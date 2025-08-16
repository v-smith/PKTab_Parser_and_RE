# PK Table Parser and Relation Extractor

[![License](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE) ![version](https://img.shields.io/badge/version-0.1.0-blue) [![Python v3.10](https://img.shields.io/badge/python-v3.10-blue.svg)](https://www.python.org/downloads/release/python-3100/)

---

[**About the Project**](#about-the-project) | [**Project Structure**](#project-structure) | [**Getting Started**](#getting-started) | [**Usage**](#usage) | [**License**](#license) | [**Citation**](#citation)

---

## About the Project

This project provides scripts to **parse and extract pharmacokinetic (PK) tables** from the PubMed Open Access subset of XML papers. It supports table parsing, entity linking, and relation extraction to build structured pharmacokinetic datasets.

---

## Project Structure



- The main code is found in the root of the repository (see Usage below for more information).

```
├── pktablerex # Code for table parsing and relation extraction
├── scripts # Scripts for parsing, extraction, and preprocessing
├── tests # Unit tests
├── .gitignore
├── LICENSE
├── README.md
├── requirements.txt
└── setup.py
```

## Getting Started

### Installation

Clone the repository:

```bash
git clone https://github.com/PKPDAI/PK_Parameter_Entity_Linking
cd PK_Parameter_Entity_Linking
conda create --name PKTab_Parser_and_RE python=3.10
conda activate PKTab_Parser_and_RE
pip install -e .
```


## Usage 

### Table IE steps

**PK Table Information Extraction Pipeline**

1. **Download PubMed XML files**  
   Get the [PubMed Open Access subset](https://www.ncbi.nlm.nih.gov/pmc/tools/openftlist/) and extract (`.tar.gz`) files.

2. **Apply PK document classification** — [PKDocClassifier](https://github.com/PKPDAI/PKDocClassifier)

3. **Extract HTML tables and metadata**
```bash
python scripts/table_parsing/extract_tables_from_xmls.py
```

4. **Parse tables into `Table` and `TableCell` objects**
```bash
python scripts/table_parsing/parse_table_to_cells.py
```

5. **Apply PK Table Classification**  
👉 [PKTabClassifier](https://github.com/PKPDAI/PKTabClassifier)

6. **Apply NER on table cells**  
👉 [PKTabNER](https://github.com/v-smith/PKTabNER)  
👉 [BERN2](https://github.com/dmis-lab/BERN2)

7. **Apply PK Entity Linking**  
👉 [PK_Parameter_Entity_Linking](https://github.com/v-smith/PK_Parameter_Entity_Linking)


Extract PK estimates and metadata into structured format
```angular2html
python scripts/relation_extraction/extract_relations_tables.py
```


## License

The codebase is released under [the MIT Licence][mit].
This covers both the codebase and any sample code in the documentation.

_See [LICENSE](./LICENSE) for more information._

[mit]: LICENCE

## Citation

```bibtex
tbc 
```


