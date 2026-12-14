import sys
from itertools import groupby
rows = (line.rstrip('\n').split('\t') for line in sys.stdin)
for product, group in groupby(rows, key=lambda row: row[0]):
    quantity = revenue = 0
    for _, q, cents in group:
        quantity += int(q)
        revenue += int(cents)
    print(f'{product}\t{quantity}\t{revenue}')
