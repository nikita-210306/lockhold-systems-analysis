import http.client,json,tempfile,threading,unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from server import make_server

class API(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.now=2000000000
        self.http=make_server(Path(self.temp.name)/'test.db',clock=lambda:self.now)
        self.thread=threading.Thread(target=self.http.serve_forever)
        self.thread.start()
        self.contract=json.loads(Path(__file__).with_name('openapi.json').read_text())
    def tearDown(self):
        self.http.shutdown()
        self.thread.join()
        self.http.server_close()
        self.temp.cleanup()
    def call(self,method,path='/reservations',key='k1',body=None):
        c=http.client.HTTPConnection(*self.http.server_address)
        try:
            c.request(method,path,json.dumps(body) if body is not None else None,{'Content-Type':'application/json','Idempotency-Key':key})
            r=c.getresponse()
            result=json.loads(r.read())
            self.assertEqual(r.getheader('Content-Type'),'application/json')
            template='/reservations/{id}' if path.count('/')==2 else path
            scheme=self.contract['paths'][template][method.lower()]['responses'][str(r.status)]['content']['application/json']['schema']
            self.assertEqual(set(result),set(scheme['required']))
            for k, rule in scheme['properties'].items():
                if 'enum' in rule: self.assertIn(result[k],rule['enum'])
                if 'pattern' in rule: self.assertRegex(result[k],rule['pattern'])
                self.assertIsInstance(result[k],str if rule['type']=='string' else int)
            return r.status,result
        finally: c.close()
    def create(self,key='k1',order='O1',cell='A-01'):
        return self.call('POST',key=key,body={'order_id':order,'cell_id':cell})
    def test_create_replay_cancel(self):
        status, hold=self.create()
        self.assertEqual(status,201)
        route='/reservations/'+hold['id']
        self.assertEqual(self.call('GET',route),(200,hold))
        self.assertEqual(self.create(),(201,hold))
        status,cancel=self.call('DELETE',route)
        self.assertEqual((status,cancel['status']),(200,'CANCELLED'))
        self.assertEqual(self.call('DELETE',route),(200,cancel))
        self.assertEqual(self.create(),(201,hold))
        self.assertEqual(self.create('k2')[0],201)
    def test_conflicts(self):
        self.create()
        for key,order,cell,code in [('k1','O2','A-01','KEY_REUSED'),('k2','O2','A-01','CELL_BUSY'),('k3','O1','A-02','ORDER_ALREADY_HELD')]:
            self.assertEqual(self.create(key,order,cell),(409,{'code':code}))
    def test_expiry_boundary(self):
        _,hold=self.create()
        self.now=hold['expires_at']-1
        self.assertEqual(self.create('k2','O2')[0],409)
        self.now+=1
        self.assertEqual(self.create('k2','O2')[0],201)
        self.assertEqual(self.call('GET','/reservations/'+hold['id'])[1]['status'],'EXPIRED')
    def test_bad_requests(self):
        self.assertEqual(self.create(' !')[0],400)
        self.assertEqual(self.call('POST',body={'cell_id':None})[0],400)
        self.assertEqual(self.create(cell='A-03'),(404,{'code':'CELL_NOT_FOUND'}))
        self.assertEqual(self.call('GET','/reservations/unknown'),(404,{'code':'RESERVATION_NOT_FOUND'}))
    def test_parallel(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(lambda i:self.create('k'+str(i),'O'+str(i)), range(2)))
        self.assertEqual(sorted(s for s,_ in result),[201,409])
        self.assertIn((409,{'code':'CELL_BUSY'}),result)

if __name__=='__main__': unittest.main()
