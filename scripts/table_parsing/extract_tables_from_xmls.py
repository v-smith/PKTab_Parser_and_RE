from pktablerex.extract_tables_from_xml_docs import file_list_folders, apply_to_all

file_list = file_list_folders("/media/vsmith/Extreme SSD/Pubmed_OA/pk_xmls/",
                              fileend=".nxml")
print(len(file_list))

table_list = apply_to_all(file_list,
                          json_path= "/media/vsmith/Extreme SSD/Pubmed_OA/extracted_tables/allPK_tableswithfooters_Oct24.jsonl",
                          batch_size=500,
                          checkpoint_path="/media/vsmith/Extreme SSD/Pubmed_OA/extracted_tables/checkpoint.pkl")


print("DONE")