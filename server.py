"""Reference HTTP API; Python 3 standard library."""
import argparse, json, sqlite3, time, uuid, re
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

def make_server(path, port=0, clock=time.time):
    path = str(path)
    with closing(sqlite3.connect(path)) as db:
        db.executescript(Path(__file__).with_name('schema.sql').read_text())
    class Handler(BaseHTTPRequestHandler):
        def send_json(self, status, data):
            blob = json.dumps(data).encode()
            self.send_response(status)
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(blob)))
            self.end_headers()
            self.wfile.write(blob)
        def do_GET(self): self.run_request()
        def do_POST(self): self.run_request()
        def do_DELETE(self): self.run_request()
        def run_request(self):
            try:
                with closing(sqlite3.connect(path, timeout=2)) as db, db:
                    db.row_factory = sqlite3.Row
                    db.execute('PRAGMA foreign_keys=ON')
                    db.execute('BEGIN IMMEDIATE')
                    now = int(clock())
                    db.execute("UPDATE reservations SET status='EXPIRED' WHERE status='HELD' AND expires_at<=?", (now,))
                    status, payload = self.action(db, now)
            except sqlite3.OperationalError as ex:
                if getattr(ex,'sqlite_errorcode',0) not in (5,6) and 'locked' not in str(ex): raise
                status,payload = 503,{'code':'STORE_BUSY'}
            self.send_json(status,payload)
        def action(self, db, now):
            def err(status,code): return status,{'code':code}
            path = urlsplit(self.path).path
            if self.command == 'POST' and path == '/reservations':
                key = self.headers.get('Idempotency-Key','')
                if not re.fullmatch(r'[A-Za-z0-9._-]{1,64}',key): return err(400,'INVALID_REQUEST')
                try:
                    n = int(self.headers.get('Content-Length','0'))
                    if not 0 < n <= 2048: raise ValueError()
                    if self.headers.get_content_type()!='application/json': raise ValueError()
                    data = json.loads(self.rfile.read(n))
                    if not isinstance(data,dict) or set(data)!={'cell_id','order_id'} or any(not isinstance(s,str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,64}',s) for s in data.values()): raise ValueError()
                except (ValueError,TypeError):
                    return err(400,'INVALID_REQUEST')
                fingerprint = json.dumps(data,sort_keys=True)
                previous = db.execute('SELECT * FROM requests WHERE key=?',(key,)).fetchone()
                if previous:
                    if previous['fingerprint']!=fingerprint: return err(409,'KEY_REUSED')
                    return 201,json.loads(previous['response'])
                cell,order = data['cell_id'],data['order_id']
                if not db.execute('SELECT 1 FROM cells WHERE id=?',(cell,)).fetchone(): return err(404,'CELL_NOT_FOUND')
                if db.execute("SELECT 1 FROM reservations WHERE order_id=? AND status='HELD'",(order,)).fetchone(): return err(409,'ORDER_ALREADY_HELD')
                if db.execute("SELECT 1 FROM reservations WHERE cell_id=? AND status='HELD'",(cell,)).fetchone(): return err(409,'CELL_BUSY')
                result = dict(id=str(uuid.uuid4()),cell_id=cell,order_id=order,expires_at=now+900,status='HELD')
                db.execute('INSERT INTO reservations VALUES (:id,:cell_id,:order_id,:expires_at,:status)',result)
                db.execute('INSERT INTO requests VALUES (?,?,?,?)',(key,fingerprint,result['id'],json.dumps(result)))
                return 201,result
            match = re.fullmatch(r'/reservations/([A-Za-z0-9-]+)',path)
            if match and self.command in ('GET','DELETE'):
                rid=match[1]
                row=db.execute('SELECT * FROM reservations WHERE id=?',(rid,)).fetchone()
                if not row: return err(404,'RESERVATION_NOT_FOUND')
                payload=dict(row)
                if self.command=='DELETE' and row['status']=='HELD':
                    db.execute("UPDATE reservations SET status='CANCELLED' WHERE id=?",(rid,))
                    payload['status']='CANCELLED'
                return 200,payload
            return err(404,'ROUTE_NOT_FOUND')
    return ThreadingHTTPServer(('127.0.0.1',port), Handler)

if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--port',type=int,default=8000)
    p.add_argument('--db',default='locker.db')
    a=p.parse_args()
    with make_server(a.db,a.port) as httpd:
        print(f'http://127.0.0.1:{httpd.server_port}', flush=True)
        httpd.serve_forever()
