"""Puente HTTP a un trabajo real MapReduce sobre YARN, sin ejecucion shell."""
import json
import os
import re
import subprocess
import tempfile
import threading
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

jobs = {}
lock = threading.Lock()
capacity = threading.Semaphore(1)


def command(args, **kwargs):
    return subprocess.run(args, check=True, text=True, capture_output=True, timeout=90, **kwargs).stdout


def run_report(job_id):
    job = jobs[job_id]
    try:
        command(['hdfs', 'dfsadmin', '-safemode', 'wait'])
        with urllib.request.urlopen(os.environ['ORDERS_URL'] + '/orders', timeout=10) as response:
            orders = json.load(response)
        if not orders:
            raise ValueError('Crear al menos un pedido antes del informe')
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'orders.jsonl'
            source.write_text(''.join(json.dumps(order) + '\n' for order in orders), encoding='utf-8')
            base = '/reports/' + job_id
            command(['hdfs', 'dfs', '-mkdir', '-p', base + '/input'])
            command(['hdfs', 'dfs', '-put', str(source), base + '/input/orders.jsonl'])
            job['status'] = 'RUNNING'
            args = ['hadoop', 'jar', '/opt/hadoop/share/hadoop/tools/lib/hadoop-streaming-3.4.2.jar',
                    '-D', 'mapreduce.job.name=ventas-' + job_id,
                    '-D', 'mapreduce.job.reduces=1',
                    '-files', '/app/mapper.py,/app/reducer.py',
                    '-input', base + '/input', '-output', base + '/output',
                    '-mapper', 'python3 mapper.py', '-reducer', 'python3 reducer.py']
            logpath = Path('/tmp') / (job_id + '.log')
            job['log_path'] = str(logpath)
            with logpath.open('w') as log:
                process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, text=True)
                try:
                    result = process.wait(timeout=300)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise TimeoutError('Trabajo excedio 300 s; revisar/cancelar la aplicacion YARN si sigue activa')
            if result:
                raise RuntimeError(logpath.read_text()[-6000:])
            raw = command(['hdfs', 'dfs', '-cat', base + '/output/part-*'])
            job['result'] = [dict(zip(('product_id', 'quantity', 'revenue_cents'), (p, int(q), int(c)))) for p, q, c in (line.split('\t') for line in raw.splitlines())]
            job['hdfs_output'] = base + '/output'
            job['status'] = 'SUCCEEDED'
    except Exception as error:
        job.update(status='FAILED', error=str(error))
    finally:
        capacity.release()


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, value):
        body = json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ('/health', '/ready'):
            if self.path == '/ready':
                try:
                    with urllib.request.urlopen('http://resourcemanager:8088/ws/v1/cluster/nodes', timeout=3) as response:
                        nodes = json.load(response).get('nodes') or {}
                    if not any(n.get('state') == 'RUNNING' for n in nodes.get('node', [])):
                        raise ValueError('Ningun NodeManager RUNNING')
                    command(['hdfs', 'dfs', '-test', '-d', '/'])
                except Exception as error:
                    return self.reply(503, {'ready': False, 'error': str(error)[:200]})
            return self.reply(200, {'service': 'analytics', 'status': 'ok'})
        if self.path.startswith('/reports/'):
            job = jobs.get(self.path.split('/')[-1])
            if job is None:
                return self.reply(404, {'error': 'Informe desconocido'})
            result = {k: v for k, v in job.items() if k != 'log_path'}
            logpath = job.get('log_path')
            if logpath and Path(logpath).exists():
                log = Path(logpath).read_text()
                ids = re.findall(r'application_\d+_\d+', log)
                result['application_id'] = ids[-1] if ids else None
                result['log_tail'] = log[-1500:]
            return self.reply(200, result)
        return self.reply(404, {'error': 'Ruta desconocida'})

    def do_POST(self):
        if self.path != '/reports':
            return self.reply(404, {'error': 'Ruta desconocida'})
        if not capacity.acquire(blocking=False):
            return self.reply(429, {'error': 'Un informe ya esta en ejecucion'})
        job_id = uuid.uuid4().hex
        jobs[job_id] = {'id': job_id, 'status': 'QUEUED'}
        threading.Thread(target=run_report, args=(job_id,), daemon=True).start()
        return self.reply(202, {'id': job_id, 'status_url': '/reports/' + job_id})


if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', 8080), Handler).serve_forever()
