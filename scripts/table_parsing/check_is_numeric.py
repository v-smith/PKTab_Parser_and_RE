from pktablerex.table_parsing import is_numeric_cell, DASH_RE

non_numerics = ['⩽0.001', '0.46+/-0.07△']

for x in non_numerics:
    x = DASH_RE.sub("-", x)
    answer = is_numeric_cell(x)
    print(f"{x}: {answer}")

a = 1