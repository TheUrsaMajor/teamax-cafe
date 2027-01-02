# What the database does with things the counter tablet made without internet, when something changed meanwhile.
import json,subprocess,urllib.request,uuid,datetime,concurrent.futures as cf
errs=[]
def sql(q):
    r=subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True)
    if r.stderr: print('SQL',r.stderr[:300]);errs.append('sql')
    return r.stdout.strip()
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m)
    if not c:errs.append(m)
def rpc(f,**a):
    q=urllib.request.Request('http://localhost:8787/rest/v1/rpc/'+f,json.dumps(a).encode(),{'Content-Type':'application/json'})
    try: return json.load(urllib.request.urlopen(q))
    except urllib.error.HTTPError as e: return {'error':json.load(e).get('message')}
tok=rpc('first_setup',p_code='LOCAL-TEST',p_name='Owner',p_secret='test-pass-1')['token']
for n in('Raja','Sonam'): rpc('admin_save_staff',p_tok=tok,p_id=None,p_name=n,p_role='waiter',p_secret='waiter-1')
T=rpc('staff_login',p_name='Raja',p_secret='waiter-1')['token'];P=rpc('staff_login',p_name='Sonam',p_secret='waiter-1')['token'];DEV=str(uuid.uuid4())
ok(rpc('till_sync',p_tok=T,p_dev=DEV,p_ops=[{'key':'x'}])['error']=='not_till','a device nobody made the till cannot send')
ok(rpc('staff_till',p_tok=T,p_dev=DEV,p_on=True).get('ok'),'till turned on');ok(rpc('staff_till',p_tok=P,p_dev=str(uuid.uuid4()),p_on=True)['error']=='other_till','only one till')
b=rpc('till_beat',p_tok=T,p_dev=DEV);ok(b['till']['me'] is True and b['till']['bn']==100101 and 'cafe' in b['till'],'the till gets its numbers');o=rpc('staff_state',p_tok=P)['till'];ok(o['me'] is False and 'bl' not in o and 'cafe' not in o,'other devices do not get them')
item=int(sql("select id from items where name='Kadak Chai'"));tab=lambda l:int(sql(f"select id from tables where label='{l}'"));num=[700];seq=[0];bn=[100100]
def at(m=0): return (datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(minutes=m)).isoformat()
def op(k,ago=0,**x): seq[0]+=1;return {'key':str(uuid.uuid4()),'k':k,'at':at(ago),'by':'Raja',**x}
def line(q=1,p=12,**x): return {'i':item,'n':'Kadak Chai','v':'','a':[],'t':'','q':q,'p':p,**x}
def take(sid,l,q=1,m=5,req=None,**x): num[0]+=1;return op('take',m,sid=sid,table=tab(l),req=req or 'w'+uuid.uuid4().hex[:14],n=num[0],lines=[line(q)],note='',**x)
def close(sid,l,lines,orders,m='cash',mins=1,tot=None,**x):
    s=sum(i['q']*i['p'] for i in lines);tot=s if tot is None else tot;bn[0]+=1;return op('close',mins,sid=sid,table=tab(l),m=m,d=s-tot,tax=0,sub=s,tot=tot,pays=[] if m=='unpaid' else [{'m':m,'a':tot}],no=bn[0],orders=orders,lines=lines,**x)
send=lambda *o,t=T:rpc('till_sync',p_tok=t,p_dev=DEV,p_ops=list(o));R=lambda t:{'req':t['req']};L=lambda t,i=0:{**t['lines'][i],'l':{'req':t['req'],'i':i}}
ses=lambda s:sql(f"select status||' '||coalesce(pay_method,'-')||' '||coalesce(total,-1)||' '||coalesce(bill_no,0)||' '||app.sub(id) from sessions where id='{s}'");faults=lambda:int(sql("select count(*) from faults where seen_at is null"))
def clean(): sql("update sessions set status='closed',closed_at=now(),closed_by='auto',total=0 where status='open'");sql("update faults set seen_at=now() where true")
def guest(l): return rpc('join_table',p_table=sql(f"select code from tables where label='{l}'"),p_lat=23.5316,p_lng=87.3464,p_acc=10)['token']
def gorder(g,q=1): rpc('cart_add',p_token=g,p_item=item,p_variant='',p_qty=q,p_addons=[]);return rpc('place_order',p_token=g,p_req='g'+uuid.uuid4().hex[:10],p_note='')
gs=lambda g:sql(f"select session_id from guests where token='{g}'")
# plain visit, sent twice, four at once
A=str(uuid.uuid4());t=take(A,'Table 1',3);o=op('order',3,o=R(t),s='served');e=op('edit',2,sid=A,lines=[{'l':{'req':t['req'],'i':0},'q':4}]);p=op('bprint',2,sid=A,no=100101);c=close(A,'Table 1',[{**L(t),'q':4}],[R(t)]);c['no']=100101
with cf.ThreadPoolExecutor(4) as ex: rs=list(ex.map(lambda _:send(t,o,e,p,c),range(4)))
ok(all(len(r.get('done',[]))==5 for r in rs) and ses(A)=='closed cash 48.00 100101 48.00' and sql('select count(*) from orders')=='1' and faults()==0,f'a whole visit, sent four times at once, counts once: {ses(A)}')
ok(sql(f"select number||' '||placed_by||' '||handled_by||' '||(created_at<now()-interval '4 min') from orders where session_id='{A}'").startswith('701 Raja (staff) Raja t'),'number, name and real time are kept');ok('(without internet)' in sql("select what from activity where what like '%bill T-101%' order by id desc limit 1"),'the log says it was made without internet')
ok(sql(f"select (closed_at<now()-interval '50 sec')||' '||prints from sessions where id='{A}'")=='true 1','closing time and print count are kept')
clean()
# order had arrived just before the drop (answer lost), then the table was closed offline
r=rpc('staff_take',p_tok=T,p_table=tab('Table 2'),p_session=None,p_req='wsamereq12345',p_lines=[{'i':item,'v':'','a':[],'n':'','q':2}],p_accept=True);A=str(uuid.uuid4());t=take(A,'Table 2',2,req='wsamereq12345');c=close(A,'Table 2',[L(t)],[R(t)]);real=sql("select session_id from orders where req_id='wsamereq12345'")
send(t,c);ok(sql("select count(*) from orders where req_id='wsamereq12345'")=='1' and ses(real).startswith('closed cash 24.00') and sql(f"select count(*) from sessions where id='{A}'")=='0' and faults()==0,'an order whose answer got lost is not doubled, and its bill closes');clean()
# the closing had arrived, answer lost, closed again offline
g=rpc('staff_take',p_tok=T,p_table=tab('Table 2'),p_session=None,p_req='wreq00000002',p_lines=[{'i':item,'v':'','a':[],'n':'','q':2}],p_accept=True);s=sql("select session_id from orders where req_id='wreq00000002'");oid=g['order'];rpc('staff_order',p_tok=T,p_order=oid,p_status='served');rpc('staff_close',p_tok=T,p_session=s,p_method='upi');was=ses(s);lid=int(sql(f'select id from order_items where order_id={oid}'))
c=close(s,'Table 2',[line(2,l={'id':lid})],[{'id':oid}],m='upi',mins=0);send(c);ok(ses(s)==was and faults()==0,'a closing whose answer got lost is not doubled')
# someone else closed it with another payment
g=rpc('staff_take',p_tok=T,p_table=tab('Table 2'),p_session=None,p_req='wreq00000003',p_lines=[{'i':item,'v':'','a':[],'n':'','q':2}],p_accept=True);s=sql("select session_id from orders where req_id='wreq00000003'");oid=g['order'];lid=int(sql(f'select id from order_items where order_id={oid}'));rpc('staff_order',p_tok=P,p_order=oid,p_status='served');rpc('staff_close',p_tok=P,p_session=s,p_method='upi');was=ses(s)
t=take(s,'Table 2',5);c=close(s,'Table 2',[line(2,l={'id':lid}),L(t)],[{'id':oid},R(t)]);send(t,c);n=sql("select total||' '||pay_method from sessions where status='closed' order by closed_at desc,opened_at desc limit 1")
ok(ses(s)==was and sql("select sum(total) from sessions where bill_no is not null and id<>'%s' and closed_by='Raja' and total=60"%s)=='60.00' and faults()==1 and 'closed twice' in sql('select title from faults where seen_at is null'),f'closed on two devices: first bill kept, only the later order added, admin told');clean()
# guests ordered more from their phones after the drop
g=guest('Table 3');gorder(g,2);s=gs(g);oid=int(sql(f"select id from orders where session_id='{s}'"));lid=int(sql(f'select id from order_items where order_id={oid}'));rpc('staff_order',p_tok=T,p_order=oid,p_status='accepted');gorder(g,3)
send(op('order',2,o={'id':oid},s='served'),close(s,'Table 3',[line(2,l={'id':lid})],[{'id':oid}]));N=sql(f"select id from sessions where table_id={tab('Table 3')} and status='open'")
ok(ses(s).startswith('closed cash 24.00') and ses(N).startswith('open - -1 0 36') and sql(f"select solo from sessions where id='{N}'")=='f' and faults()==1,'guests ordered more meanwhile: the paid bill stays 24, their new order is open on the same table');ok(any(x['session']==N and x['status']=='new' for x in rpc('staff_state',p_tok=P)['orders']),'and it still rings on the waiter screens');clean()
# an item was taken off on another phone, the tablet's printed bill wins
g=guest('Table 3');gorder(g,2);s=gs(g);oid=int(sql(f"select id from orders where session_id='{s}'"));lid=int(sql(f'select id from order_items where order_id={oid}'));rpc('staff_item',p_tok=P,p_line=lid,p_status='cancelled');send(close(s,'Table 3',[line(2,l={'id':lid})],[{'id':oid}]));ok(ses(s).startswith('closed cash 24.00') and ses(s).endswith(' 24.00') and faults()==1,'item removed elsewhere: the bill as paid is kept, admin told');clean()
# offline visit on a table that guests opened by phone: no orders there, same people
g=guest('Table 4');A=str(uuid.uuid4());t=take(A,'Table 4',2);send(t);ok(sql("select session_id from orders order by id desc limit 1")==gs(g) and faults()==0,'guests only scanned the code: the order joins their table');c=close(A,'Table 4',[L(t)],[R(t)]);send(c);ok(ses(gs(g)).startswith('closed cash 24.00'),'and the bill closes it');clean()
# guests there have ordered: two open bills, then put together
g=guest('Table 4');gorder(g,1);A=str(uuid.uuid4());t=take(A,'Table 4',2);send(t);ok(ses(A).startswith('open') and sql(f"select label from sessions where id='{A}'")=='Table 4 (offline)' and faults()==1,'guests had ordered: kept apart, both visible');ok(any(x['label']=='Table 4 (offline)' for x in rpc('staff_state',p_tok=P)['pickups']),'shown on the waiter screen')
send(op('order',0,o=R(t),s='served'));r=rpc('staff_join',p_tok=P,p_session=A);ok(not r.get('error') and ses(gs(g)).endswith(' 36.00') and ses(A).startswith('closed empty') and faults()==0,'put together by a waiter');ok(rpc('staff_join',p_tok=P,p_session=A)['error']=='gone','only once')
clean();g=guest('Table 4');gorder(g,1);A=str(uuid.uuid4());t=take(A,'Table 4',2);c=close(A,'Table 4',[L(t)],[R(t)]);t['done']=c['at'];send(t,c);ok(ses(A).startswith('closed cash 24.00') and sql(f"select solo||coalesce(label,'') from sessions where id='{A}'")=='false' and ses(gs(g)).startswith('open') and faults()==0,'an offline visit that is finished becomes a normal closed bill beside the guests now there');clean()
# the order itself could not be added: the bill rebuilds it
A=str(uuid.uuid4());t=take(A,'Table 5',2);bad={**t,'lines':[{**t['lines'][0],'q':999}]};c=close(A,'Table 5',[L(t)],[R(t)]);r=send(bad,c);ok(len(r['done'])==2 and ses(A).startswith('closed cash 24.00') and ses(A).endswith(' 24.00'),'a broken order does not block what follows, and the bill rebuilds it');ok(sql("select count(*) from app.till_ops where not ok")=='1' and 'could not be added' in sql("select title from faults where seen_at is null and kind='till'"),'it is kept in full and the admin is told');clean()
r=send({'key':'junk1','k':'nonsense'},{'key':'junk2'},{'key':'junk3','k':'close','at':at(),'sid':str(uuid.uuid4())});ok(len(r['done'])==3,'nonsense never blocks the queue');sql("update faults set seen_at=now() where true")
# pickup, late payment, discount, price
A=str(uuid.uuid4());pk=sql("select label from tables where kind='pickup' limit 1")
if pk: t=take(A,pk,1);c=close(A,pk,[L(t)],[R(t)]);send(t,c);ok(sql(f"select label||solo from sessions where id='{A}'")==f"{pk} {t['n']}true" and ses(A).startswith('closed cash 12.00'),'a pickup keeps its number')
A=str(uuid.uuid4());t=take(A,'Table 5',5);send(t,close(A,'Table 5',[L(t)],[R(t)],m='unpaid',why={'reason':'Amit tomorrow'}));ok(ses(A).startswith('closed unpaid 60.00') and sql(f"select due_note from sessions where id='{A}'")=='Amit tomorrow','pay later')
A=str(uuid.uuid4());t=take(A,'Table 5',5);send(t,close(A,'Table 5',[L(t)],[R(t)],m='unpaid',why={'reason':'Ran away','kind':'lost'}));ok(sql(f"select kind||status from bill_asks where session_id='{A}'")=='lostopen','left without paying still needs an admin')
sql("""update settings set data=data||'{"disc_max":"10"}' where id=1""");A=str(uuid.uuid4());t=take(A,'Table 5',5);send(t,close(A,'Table 5',[L(t)],[R(t)],tot=30));ok(ses(A).startswith('closed cash 30.00') and 'above the limit' in sql("select string_agg(title,'|') from faults where seen_at is null"),'a discount over the limit is kept but reported');sql("""update settings set data=data-'disc_max' where id=1""")
A=str(uuid.uuid4());t=take(A,'Table 5',1);t['lines'][0]['p']=5;send(t);ok('was sold at' in sql("select string_agg(title,'|') from faults where seen_at is null"),'an older, lower price is reported');clean()
# yesterday's sale on a closed day
A=str(uuid.uuid4());t=take(A,'Table 5',5,m=60*30);c=close(A,'Table 5',[L(t)],[R(t)],mins=60*29);send(t,c);ok(sql(f"select app.bday(closed_at)<app.today() from sessions where id='{A}'")=='t','a bill from yesterday counts for yesterday')
ok(int(sql("select coalesce(max(bill_no),0) from sessions where bill_no<100000"))<100000 and sql("select count(*)=count(distinct bill_no) from sessions where bill_no is not null")=='t','no bill number twice')
# sent by someone else after a new sign-in, and after the till moved
t=take(str(uuid.uuid4()),'Table 6',1);send(t,t=P);ok(sql("select handled_by from orders order by id desc limit 1")=='Raja','sent under another login, the name stays');D2=str(uuid.uuid4());ok(rpc('staff_till',p_tok=P,p_dev=D2,p_on=True,p_force=True).get('ok') and rpc('till_beat',p_tok=T,p_dev=DEV)['error']=='not_till','another device takes over');t=take(str(uuid.uuid4()),'Table 1',1);ok(len(send(t)['done'])==1,'the old tablet can still send what it had');ok(rpc('till_beat',p_tok=P,p_dev=D2)['till']['bn']>=bn[0]+50,'the new till starts at other bill numbers');clean()
# guests are stopped only when the tablet is really lost
g=guest('Table 2');ok(not gorder(g).get('error'),'guests order while the till is there');sql("update app.tills set seen=now()-interval '80 sec' where active");ok(gorder(g).get('error')=='till' and rpc('get_menu')['till'] is True and rpc('guest_state',p_token=g)['till'] is True and rpc('say_paid',p_token=g)['error']=='not_accepted','till silent for over a minute: guests are asked to order with staff');st=rpc('staff_state',p_tok=T)['till'];ok(st['silent'] and not st['free'],'waiters see it')
sql('select app.escalate()');sql('select app.escalate()');ok(sql("select count(*) from activity where what like 'stopped hearing%'")=='1','logged once');rpc('staff_till_free',p_tok=T);ok(not rpc('place_order',p_token=g,p_req='gfree12345').get('error'),'"switched off": guests can order again')
rpc('till_beat',p_tok=P,p_dev=D2);rpc('till_away',p_tok=P,p_dev=D2);sql("update app.tills set seen=now()-interval '20 min' where active");ok(rpc('get_menu')['till'] is False,'a tablet closed on purpose stops nobody')
# problem reports
for _ in range(30): rpc('report_fault',p_screen='guest',p_msg='<b>x is not defined</b>',p_src='/app.js?v=1')
ok(sql("select count(*)||' '||max(n) from faults where kind='guest'")=='1 20','the same problem is one line, and floods stop');rpc('report_fault',p_screen='staff',p_msg='fake',p_tok='nope');ok(sql("select count(*) from faults where kind='staff'")=='0','strangers cannot pose as staff')
ok('error' in rpc('admin_faults',p_tok=T),'waiters cannot open the list');f=rpc('admin_faults',p_tok=tok);r=rpc('admin_faults',p_tok=tok,p_seen=[x['id'] for x in f['open']]);ok(len(f['open'])>0 and not r['open'] and len(r['done'])>0,'admin marks them done')
sql("update app.backup set url='http://x',at=now()-interval '30 hours' where id=1");sql("delete from app.hits");sql('select app.escalate()');ok(rpc('staff_late',p_tok=tok)['faults']==1,'a backup that stopped working is reported')
for f in('app.tills','app.till_ops','public.faults'): ok(sql(f"select has_table_privilege('anon','{f}','select')")=='f',f'{f} is closed to the public')
ok(all(rpc(f,**a).get('error')=='auth' for f,a in(('till_sync',dict(p_tok='x',p_dev=DEV,p_ops=[t])),('till_beat',dict(p_tok='x',p_dev=DEV)),('staff_till',dict(p_tok='x',p_dev=DEV,p_on=True)),('till_away',dict(p_tok='x',p_dev=DEV)),('staff_till_free',dict(p_tok='x')),('staff_join',dict(p_tok='x',p_session=A)))),'nothing works without a sign-in')
print('ERRORS',errs)
