"""Servicios HTTP del laboratorio. Solo biblioteca estandar de Python."""
import json
import os
import socket
import sqlite3
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROLE = os.getenv('ROLE', 'gateway')
PRODUCTS = [{'id': 'tea', 'name': 'Te', 'price_cents': 350},
            {'id': 'coffee', 'name': 'Cafe', 'price_cents': 500}]


def request_json(url, method='GET', value=None, timeout=10):
    body = None if value is None else json.dumps(value).encode()
    req = urllib.request.Request(url, data=body, method=method,
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)


def database():
    target = Path(os.getenv('DB_PATH', '/data/orders.sqlite'))
    target.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(target, timeout=10)
    db.execute('CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, product_id TEXT, quantity INTEGER, unit_price_cents INTEGER)')
    return db


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, value):
        body = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Instance', socket.gethostname())
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.handle_request('GET')

    def do_POST(self):
        self.handle_request('POST')

    def handle_request(self, method):
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length < 0 or length > 65536:
                return self.reply(413, {'error': 'Maximo 64 KiB'})
            value = json.loads(self.rfile.read(length)) if length else {}
            if self.path in ('/health', '/ready'):
                if ROLE == 'orders':
                    with database() as db:
                        db.execute('SELECT 1')
                return self.reply(200, {'service': ROLE, 'status': 'ok', 'instance': socket.gethostname(), 'version': os.getenv('APP_VERSION', 'v1')})
            if ROLE == 'gateway':
                if self.path == '/':
                    return self.reply(200, {'project': 'Tienda YARN + Kubernetes', 'routes': ['/products', '/orders', '/reports', '/health']})
                route = self.path.split('/')[1]
                endpoint = {'products': 'CATALOG_URL', 'orders': 'ORDERS_URL', 'reports': 'ANALYTICS_URL'}.get(route)
                if not endpoint:
                    return self.reply(404, {'error': 'Ruta desconocida'})
                result = request_json(os.environ[endpoint] + self.path, method, value if method == 'POST' else None)
                return self.reply(202 if method == 'POST' and route == 'reports' else 201 if method == 'POST' else 200, result)
            if ROLE == 'catalog' and method == 'GET' and self.path == '/products':
                return self.reply(200, PRODUCTS)
            if ROLE == 'orders' and self.path == '/orders':
                if method == 'POST':
                    quantity = value.get('quantity')
                    if type(quantity) is not int or not 1 <= quantity <= 100:
                        return self.reply(400, {'error': 'quantity debe ser entero entre 1 y 100'})
                    products = request_json(os.environ['CATALOG_URL'] + '/products')
                    product = next((p for p in products if p['id'] == value.get('product_id')), None)
                    if product is None:
                        return self.reply(400, {'error': 'Producto desconocido'})
                    order = {'id': str(uuid.uuid4()), 'product_id': product['id'], 'quantity': quantity, 'unit_price_cents': product['price_cents']}
                    with database() as db:
                        db.execute('INSERT INTO orders VALUES (?,?,?,?)', tuple(order.values()))
                    return self.reply(201, order)
                with database() as db:
                    rows = db.execute('SELECT id,product_id,quantity,unit_price_cents FROM orders ORDER BY id').fetchall()
                return self.reply(200, [dict(zip(('id', 'product_id', 'quantity', 'unit_price_cents'), row)) for row in rows])
            return self.reply(404, {'error': 'Ruta desconocida'})
        except urllib.error.HTTPError as error:
            return self.reply(error.code, {'error': 'Servicio remoto rechazo la solicitud', 'detail': error.read().decode()[:2000]})
        except (json.JSONDecodeError, ValueError, TypeError):
            return self.reply(400, {'error': 'Solicitud JSON invalida'})
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            return self.reply(503, {'error': 'Dependencia no disponible', 'detail': str(error)[:200]})
        except Exception as error:
            self.log_error('%s', error)
            return self.reply(500, {'error': 'Error interno'})


if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', int(os.getenv('PORT', '8080'))), Handler).serve_forever()
