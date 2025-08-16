import webbrowser

import pandas as pd
from tqdm import tqdm

from pktablerex.table_parsing import parse_html_table, normalize_table_number

# read in data
pk_tables = pd.read_parquet("../../data/all_pk_tables/PKtableclassified_Oct2024_PKlabelonly.parquet")
print(f"Total tables: {len(pk_tables)}")
parsed_tables = []

# row split tables
pmcids = ['6319427', '4467252', '3540956', '6263297', '6263297', '6263297', '6263297', '2360017', '3762314', '3489052', '9337276', '3299547', '3033031', '4689245', '1831548', '6207247', '6207247', '6207247', '4229966', '6039205', '4029757', '4029757', '4029757', '4029757', '7611291', '3317729', '4279609', '4279609', '4279609', '5298005', '3132447', '6187918', '2361703', '2360653', '4930290', '4930290', '4836242', '5315214', '7132603', '4241252', '3522110', '3522110', '6225915', '6225915', '2361774', '2359662', '3861362', '7927850', '2850153', '3346155', '4539086', '6305520', '5584518', '5590800', '6444836', '3509570', '3509570', '8316023', '7229567', '7058714', '5776115', '3140810', '8246815', '3378442', '3378442', '3322481', '3403372', '3439798', '3439798', '5828556', '5828556', '6567057', '3881071', '3787887', '6123365', '3973039', '3973039', '3545186', '3545186', '3290802', '4783652', '3666986', '5868634', '3275936', '3614744', '3614744', '7993274', '7993274', '4837805', '3394467', '4303958', '2361071', '7449161', '2409552', '6761531', '3825860', '4312629', '4312629', '6203112', '6203112', '6203112', '2579691', '5460445', '7038275', '7038275', '7038275', '7038275', '3356170', '4285808', '6625456', '4055422', '6925819', '5761005', '4829506', '4829506', '4418331', '3666196', '3666196', '3666196', '5298036', '3405895', '5683780', '4831541', '6387601', '3791939', '3791939', '3791939', '3384238', '3384238', '4887780', '6434233', '3335337', '2747353', '2361661', '4354323', '3303559', '3644400', '3500922', '7861022', '2391129', '3383212', '3383212', '5511020', '3121587', '2361488', '4598228', '7322758', '5554537', '5071638', '6304249', '6304249', '6875038', '5761467', '4629263', '6861867', '8370236', '6355558', '5469903', '4786809', '3818912', '6435118', '2584942', '4959996', '2361514', '2361514', '2409716', '2409716', '2409716', '4807435', '6280896', '3430287', '7127355', '5685435', '6413363', '3540961', '5773000', '5773000', '2760239', '2361534', '2361705', '2409516', '2394492', '3318205', '7485652', '2441954', '7284432', '2410053', '5094430', '5238647', '2792512', '8048692', '4186453', '5406721', '4166693', '3059997', '5772927', '7038309', '7038309', '7038309', '7038309', '3876094', '5686869', '5890687', '3834081', '5471477', '5471477', '2836387', '2394256', '6377964', '9298631', '2376334', '3595976', '3595976', '3595976', '3878000', '4705248', '3383289', '3165084', '3165084', '8116206', '6658777', '6658769', '6658769', '6658769', '3311015', '6402439', '6454998', '2990782', '7837785', '7837785', '5814316', '3614714', '2885086', '4220649', '3659617', '3629870', '2361405', '6676194', '6235005', '2391111', '4215585', '6440450', '8167032', '3773390', '6223329', '6591615', '6853277', '9332635', '5071622', '3984826', '3546736', '3546736', '3546736', '3546736', '3546736', '3534360', '3559838', '3975351', '8355837', '9351769', '3414211', '3665005', '5030211', '5378222', '8015396', '2570505', '3505375', '2394494', '3615930', '3615930', '5615155', '5926202', '6377041', '3348450', '3180444', '3180444', '3180444', '3180444', '3180444', '3180444', '3180444', '5817390', '4224839', '2661788', '2376779', '2376779', '7269464', '3384366', '2361620', '6353801', '6353801', '4709620', '5615838', '5615838', '4530474', '5762240', '4079925', '6349757', '6349757', '3671720', '5028085', '3321579', '2361345', '2360545', '7927832', '7927832', '7927832', '7927832', '5438837', '6207397', '4213400', '2360691', '6448538', '6448538', '3055678', '5735248', '3948203', '7244958', '7244958', '6657354', '7085374', '5177663', '3912631', '3912631', '3912631', '5605887', '5598389', '5598389', '5598389', '5598389', '3142667', '8553450', '8674005', '8846319', '8846319', '8707786', '8683663', '8731286', '11046972', '8803428', '9045325', '8933053', '8970883', '8970962', '9112936', '9071858', '9075024', '9121235', '9211420', '9193593', '9193593', '9198545', '9252753', '9309697', '9391108', '9398717', '9715618', '9736746', '9736746', '9905725', '9879086', '10045483', '10334346', '10415223', '10496854', '10555494', '10614995', '10626117', '10806359', '10899043', '10923622', '11176914', '11188143', '11196052', '11196052', '11342882', '11531824', '11469166']
table_ids = ['Table 2', 'Table 1', 'Table 2', 'Table 2', 'Table 3', 'Table 4', 'Table 5', 'Table 3', 'Table 1.', 'Table 1', 'Table 1', 'Table 2', 'Table 3', 'Table III', 'Table 1', 'Table 2', 'Table 3', 'Table 4', 'Table 2', 'Table 3', 'Table 2', 'Table 3', 'Table 4', 'Table 5', 'TABLE 2', 'Table 2', 'Table 2', 'Table 3', 'Table 4', 'Table 4', 'Table 2', 'Table 2', 'Table 2', 'Table 4', 'Table 2.', 'Table 3.', 'Table 2', 'Table 4', 'Table 3', 'Table 2', 'Table 2', 'Table 3', 'Table 2', 'Table 3', 'Table 4', 'Table 5', 'Table 2', 'TABLE 5', 'Table 1', 'Table 4', 'Table 2', 'Table 3.', 'Table 2', 'Table 2.', 'Table 2', 'Table 1', 'Table 2', 'TABLE 2', 'Table 5', 'Table 3', 'Table 1', 'Table 2', 'Table 4', 'Table 1', 'Table 2', 'Table 2', 'Table 5', 'Table 2', 'Table 3', 'Table 2', 'Table 3', 'Table 4.', 'Table I', 'Table I', 'Table 1', 'Table 2', 'Table 4', 'Table 2', 'Table 3', 'Table 2', 'Table 1.', 'Table 3', 'Table 3', 'Table 2', 'Table 2', 'Table 3', 'Table 3', 'Table 4', 'Table 2', 'Table 2', 'Table 3', 'Table 3', 'TABLE 2', 'Table 3', 'TABLE 1', 'Table 2.', 'Table 2', 'Table 3', 'Table 2', 'Table 3', 'Table 4', 'Table 3', 'Table 4', 'TABLE 1', 'TABLE 2', 'TABLE 3', 'TABLE 4', 'Table 1', 'Table 2', 'Table IV.', 'Table 6', 'Table 6', 'Table 3', 'Table 1.', 'Table 2.', 'Table 1', 'Table 3', 'Table 4', 'Table 5', 'Table 1', 'Table 3', 'Table 4', 'Table 2', 'Table 6', 'Tab. 2', 'Tab. 3', 'Tab. 4', 'Table 2', 'Table 3', 'Table II.', 'Table III.', 'Table 2', 'Table 1', 'Table 5', 'Table 2.', 'Table 1', 'Table 5', 'Table 2', 'TABLE 4', 'Table 4', 'Tab. 1.', 'Tab. 3.', 'Table 4', 'Table 1', 'Table 5', 'Table 3', 'Table\xa04', 'Table 2', 'Table 7', 'Table 6', 'Table 7', 'Table 6', 'Table 5', 'Table 3', 'Table III.', 'TABLE 2', 'TABLE 2', 'Table 6', 'Table 2', 'Table 2', 'Table 1', 'Table 3', 'Table 3', 'Table 4a', 'Table 4b', 'Table 4', 'Table 5', 'Table 6', 'Table 2', 'Table 2', 'Table 4', 'Table\xa03', 'Table 1.', 'Table 5', 'Table 3', 'Table 1', 'Table 2', 'Table 1', 'Table 3', 'Table 4', 'Table 5', 'Table 1', 'Table 4', 'Table 1', 'Table 3', 'Table 4', 'Table 4', 'Table 2', 'Table 1', 'TABLE 5', 'Table 2', 'Table 2', 'Table 3', 'Table 1', 'Table 1', 'Table III.', 'TABLE 7', 'TABLE 8', 'TABLE 9', 'TABLE 10', 'Table 1.', 'Table 3', 'Table 3.', 'TABLE 1', 'Table 1', 'Table 2', 'Table 3', 'Table 1', 'Table 2', 'Table 3', 'Table 1', 'Table 1', 'Table 2', 'Table 3', 'Table 4.', 'Table 6', 'Table 4', 'Table 4', 'Table 5', 'Table\xa02', 'TABLE 3', 'TABLE 4', 'TABLE 6', 'TABLE 10', 'Table\xa02.', 'Table 5', 'Table 2', 'Table 2', 'Table 4', 'Table 5', 'Table 5.', 'Table 6', 'Table 2', 'Table 4', 'Table 3.', 'Table 1', 'Table 3', 'Table III.', 'Table 1', 'Table 5', 'Table III', 'Table 3', 'TABLE 1', 'Table 1', 'Table 4', 'TABLE 4', 'Table 4', 'Table 4', 'Table 3', 'Table 3', 'Table 1', 'Table 2', 'Table 3', 'Table 4', 'Table 5', 'Table 2', 'Table 1', 'Table 2.', 'Table 3', 'Table 2', 'Table 2', 'Table 2', 'Table 2', 'Table 3', 'Table 5', 'Table 2', 'Table 2', 'Table 2', 'Table 2', 'Table 3', 'Table 1', 'Table 1', 'Table 2', 'Table\xa04', 'Table 1', 'Table 2', 'Table 3', 'Table 4', 'Table 7', 'Table 9', 'Table 10', 'Table 3', 'Table 1', 'Table 2', 'Table 3', 'Table 4', 'TABLE 4', 'Table 2', 'Table 1', 'Table 2', 'Table 3', 'Table 7', 'Table 2', 'Table 5', 'Table 2', 'Table 6', 'Table 2', 'Table 2', 'Table 3', 'Table 6', 'Table 1', 'Table 1', 'Table 4', 'Table 4', 'TABLE 2', 'TABLE 3', 'TABLE 4', 'TABLE 5', 'Table 2', 'Table 2', 'Table 1', 'Table 5', 'Table 4', 'Table 5', 'Table 5', 'Table 2', 'Table 1', 'Table 3', 'Table 4', 'Table 2', 'Table 6', 'Table 1', 'Table 2', 'Table 3', 'Table 4', 'Table 2', 'Table 3', 'Table 4', 'Table 5', 'Table 9', 'Table 1', 'Table 5', 'TABLE 2', 'TABLE 2', 'TABLE 3', 'Table 2', 'Table 3', 'Table 5', 'TABLE 5', 'Table 3', 'TABLE\xa03', 'Table 1', 'Table 6', 'Table 3', 'TABLE 2', 'Table 6', 'Table 3', 'Table 2', 'TABLE 2', 'TABLE 2', 'TABLE 3', 'Table 3', 'Table 6', 'Table 4', 'Table 3', 'Table 5', 'TABLE 1', 'Table 2', 'Table 3', 'Table 2', 'Table 2', 'Table 7', 'Table\xa05', 'Table 3', 'Table 2', 'Table 3', 'Table 2.', 'Table-II', 'Table 1.', 'Table\xa01', 'Table 2', 'Table 4.', 'Table 4:', 'Table 2', 'Table 3', 'Table\xa02', 'Table 2.', 'Table 2.']

# Build a DataFrame from the two lists
criteria_df = pd.DataFrame({'pmc': pmcids, 'table_number': table_ids})
# Merge with pk_tables on both columns to find matches
matched_rows = pk_tables.merge(criteria_df, on=['pmc', 'table_number'])
print(len(matched_rows))

def serialize_expected_cell(cell):
    d = {
        "row": cell.row,
        "col": cell.col,
        "text": cell.text.strip()
    }
    if cell.cell_type != "data_cell":
        d["cell_type"] = cell.cell_type
    if cell.effective_parent_cell:
        d["parent"] = cell.effective_parent_cell.text.strip()
    return d


sampled_df = matched_rows.sample(n=50, random_state=42)
sampled_df = sampled_df[13:21]  # 43:50, 0:13, 13:21

#sampled_df = pk_tables[pk_tables["pmid"].isin(["23235327"])] # "32939459", 'AUCtau , h  ng/mL' ,'AUCtau , h  ng/mL' ,'Cp0 \n(μ g/ml )',

for index, row in tqdm(sampled_df.iterrows(), total=len(pk_tables), desc="Splitting and parsing"):
    table_html = row['html']
    caption = row.get('caption')
    footer = row.get('footer', '')
    raw_table_id = row.get('table_number', '')
    pmid = row.get('pmid')
    pmcid = row.get('pmc')

    parent_id = normalize_table_number(raw_table_id)
    subtable_id = "A"
    subtable = parse_html_table(table_html, table_num=parent_id)
    subtable.caption = caption
    subtable.footer = footer
    subtable.pmid = pmid
    subtable.pmcid = pmcid
    parsed_tables.append(subtable)

    with open("../temp_table.html", "w") as f:
        f.write(subtable.table_html)
    webbrowser.open("../temp_table.html")

    # inspect cells
    print("\n")
    current_row = 0
    for c in subtable.cells:
        if c.row > current_row:
            print("\n")
        print(f"Row {c.row}, Col {c.col} | Text: '{c.text}' | Type: {c.cell_type} | Numeric: {c.is_numeric} | Footnote: {c.footnotes}"
              f"| Col_type: {c.col_type} | Spanned cells: {c.spanned_cells}| Parent: {c.effective_parent_cell if c.effective_parent_cell else 'None'}, {c.semantic_children}")
        print(f"Html: {c.html}")
        current_row = c.row

    expected_cells = [
        serialize_expected_cell(cell)
        for cell in subtable.cells
        if cell.col == 0 and cell.text.strip()  # only track main structural cells
    ]

    output_row = {
        "pmid": pmid,
        "pmc": pmcid,
        "table_id": raw_table_id,
        "html": table_html,
        "expected_cells": expected_cells
    }

    """with open("../tests/parsing_test_tables.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(output_row, ensure_ascii=False) + "\n")"""
    a = 1


a = 1

