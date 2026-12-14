import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

ROOT=Path(__file__).resolve().parents[1]


class ServicesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.processes=[]
        cls.urls={}
        for role in ('catalog','orders','gateway'):
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0))
                port=sock.getsockname()[1]
            cls.urls[role]=f'http://127.0.0.1:{port}'
            env=dict(os.environ,ROLE=role,PORT=str(port),DB_PATH=cls.temp.name+'/orders.sqlite',PYTHONDONTWRITEBYTECODE='1')
            env.update(CATALOG_URL=cls.urls['catalog'],ORDERS_URL=cls.urls.get('orders',''),ANALYTICS_URL='http://127.0.0.1:1')
            p=subprocess.Popen([sys.executable,str(ROOT/'services/app.py')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            cls.processes.append(p)
            for attempt in range(50):
                try:
                    with urllib.request.urlopen(cls.urls[role]+'/health',timeout=1):break
                except OSError:time.sleep(.1)
            else:raise RuntimeError('No inicia '+role)

    @classmethod
    def tearDownClass(cls):
        for p in cls.processes:
            p.terminate();p.wait(timeout=10)
        cls.temp.cleanup()

    def call(self,path,value=None):
        req=urllib.request.Request(self.urls['gateway']+path,data=None if value is None else json.dumps(value).encode(),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=5) as r:return r.status,json.load(r)

    def test_orders_use_catalog_price_and_persist(self):
        code,order=self.call('/orders',{'product_id':'tea','quantity':2,'unit_price_cents':1})
        self.assertEqual(code,201)
        self.assertEqual(order['unit_price_cents'],350)
        _,orders=self.call('/orders')
        self.assertIn(order,orders)

    def test_bad_quantity_and_product(self):
        for value in ({'product_id':'tea','quantity':0},{'product_id':'tea','quantity':True},{'product_id':'missing','quantity':1}):
            with self.assertRaises(urllib.error.HTTPError) as error:self.call('/orders',value)
            self.assertEqual(error.exception.code,400)

    def test_upstream_failure_is_503(self):
        with self.assertRaises(urllib.error.HTTPError) as error:self.call('/reports',{})
        self.assertEqual(error.exception.code,503)

    def test_unknown_route(self):
        with self.assertRaises(urllib.error.HTTPError) as error:self.call('/unknown')
        self.assertEqual(error.exception.code,404)

    def test_mapper_reducer(self):
        orders=[{'product_id':'tea','quantity':2,'unit_price_cents':350},{'product_id':'coffee','quantity':1,'unit_price_cents':500},{'product_id':'tea','quantity':1,'unit_price_cents':350}]
        source=''.join(json.dumps(order)+'\n' for order in orders)
        mapped=subprocess.run([sys.executable,str(ROOT/'analytics/mapper.py')],input=source,text=True,capture_output=True,check=True).stdout
        shuffled='\n'.join(sorted(mapped.splitlines()))+'\n'
        result=subprocess.run([sys.executable,str(ROOT/'analytics/reducer.py')],input=shuffled,text=True,capture_output=True,check=True).stdout
        self.assertEqual(result,'coffee\t1\t500\ntea\t3\t1050\n')


if __name__=='__main__':unittest.main(verbosity=2)
