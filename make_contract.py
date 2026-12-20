import json
from pathlib import Path
KEY={'type':'string','pattern':'^[A-Za-z0-9._-]{1,64}$'}
fields={'cell_id':KEY,'order_id':KEY}
error={'type':'object','required':['code'],'properties':{'code':{'type':'string'}}}
reserve={'type':'object','required':list(fields),'properties':fields,'additionalProperties':False}
reservation={'type':'object','required':['id','expires_at','status',*fields],'properties':dict(fields,id={'type':'string','format':'uuid'},expires_at={'type':'integer','description':'Unix seconds UTC'},status={'type':'string','enum':['HELD','CANCELLED','EXPIRED']})}
def content(schema):
    return {'application/json':{'schema':schema}}
def op(name,status,errors):
    responses={str(status):{'description':'Резервирование','content':content(reservation)}}
    for code, names in errors.items():
        responses[str(code)]={'description':names,'content':content({'type':'object','required':['code'],'properties':{'code':{'type':'string','enum':names.split(', ')}}})}
    return {'operationId':name,'responses':responses}
post=op('createReservation',201,{400:'INVALID_REQUEST',404:'CELL_NOT_FOUND',409:'KEY_REUSED, ORDER_ALREADY_HELD, CELL_BUSY',503:'STORE_BUSY'})
post.update(parameters=[{'name':'Idempotency-Key','in':'header','required':True,'schema':KEY}],requestBody={'required':True,'content':content(reserve)})
other={404:'RESERVATION_NOT_FOUND',503:'STORE_BUSY'}
api={'openapi':'3.0.3','info':{'title':'LockHold','version':'1.0.0'},'servers':[{'url':'http://127.0.0.1:8000'}],'paths':{'/reservations':{'post':post},'/reservations/{id}':{'parameters':[{'name':'id','in':'path','required':True,'schema':{'type':'string','pattern':'^[A-Za-z0-9-]+$'}}],'get':op('getReservation',200,other),'delete':op('cancelReservation',200,other)}}}
def item(name,method,path,code,body=None,script=None):
    request={'method':method,'url':'{{base_url}}'+path,'header':[]}
    if body:
        request['header']=[{'key':'Content-Type','value':'application/json'},{'key':'Idempotency-Key','value':'{{key}}'}]
        request['body']={'mode':'raw','raw':json.dumps(body)}
    return {'name':name,'request':request,'event':[{'listen':'test','script':{'type':'text/javascript','exec':[f"pm.test('HTTP {code}', () => pm.response.to.have.status({code}));",*(script or [])]}}]}
payload={'cell_id':'A-01','order_id':'ORDER-{{key}}'}
c={'info':{'name':'LockHold | REST demo','schema':'https://schema.getpostman.com/json/collection/v2.1.0/collection.json'},'variable':[{'key':'base_url','value':'http://127.0.0.1:8000'},{'key':'key','value':'demo-1'},{'key':'reservation_id','value':''}],'item':[item('01 Create','POST','/reservations',201,payload,['pm.collectionVariables.set("reservation_id",pm.response.json().id);']),item('02 Replay','POST','/reservations',201,payload,['pm.expect(pm.response.json().id).to.eql(pm.collectionVariables.get("reservation_id"));']),item('03 Read','GET','/reservations/{{reservation_id}}',200),item('04 Cancel','DELETE','/reservations/{{reservation_id}}',200,None,['pm.expect(pm.response.json().status).to.eql("CANCELLED");'])]}
for name,data in [('openapi.json',api),('LockHold.postman_collection.json',c)]:
    Path(__file__).with_name(name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
