import json
import sys
for line in sys.stdin:
    order = json.loads(line)
    print(f"{order['product_id']}\t{order['quantity']}\t{order['quantity'] * order['unit_price_cents']}")
