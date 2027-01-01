# Attacks: what a stranger, a guest or a waiter could try. Run with TABLES=10.
import asyncio,json,subprocess,urllib.request,urllib.error,threading,time
from playwright.async_api import async_playwright
U='http://localhost:8787';errs=[]
def sql(q):
  r=subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True)
  if r.returncode: raise Exception(r.stderr)
  return '\n'.join(x for x in r.stdout.strip().split('\n') if not x.startswith(('UPDATE','INSERT','DELETE')))
def rpc(fn,**a):
  try: return json.load(urllib.request.urlopen(urllib.request.Request(U+'/rest/v1/rpc/'+fn,json.dumps(a).encode(),{'Content-Type':'application/json'})))
  except urllib.error.HTTPError as e:
    try: return {'error':json.load(e).get('message','?')}
    except Exception: return {'error':'http %d'%e.code}
def ok(c,t): print(('PASS ' if c else 'FAIL ')+t); c or errs.append(t)
HERE=dict(p_lat=23.5316,p_lng=87.3464,p_acc=10)
C=lambda l:sql(f"select code from tables where label='{l}'")
I=lambda n:int(sql(f"select id from items where name='{n}' limit 1"))
def main():
  sql("insert into staff(name,role,secret_hash) values('Boss','admin',extensions.crypt('owner-pass',extensions.gen_salt('bf',4))),('Raja','waiter',extensions.crypt('waiter-1',extensions.gen_salt('bf',4)))")
  A=rpc('staff_login',p_name='Boss',p_secret='owner-pass')['token'];W=rpc('staff_login',p_name='Raja',p_secret='waiter-1')['token']
  kid=I('Kadak Chai')
  # every staff and admin function without a login, and every admin function as a waiter
  fns=json.loads(sql("select json_agg(json_build_object('n',proname,'a',(select json_agg(json_build_object('n',x,'t',format_type(t,null))) from unnest(proargnames,proargtypes::oid[]) u(x,t) where x is not null))) from pg_proc where pronamespace='public'::regnamespace and (proname like 'staff%' or proname like 'admin%') and proname not in('staff_login','staff_logout') and has_function_privilege('anon',oid,'execute')"))
  V={'text':'x','bigint':1,'uuid':'00000000-0000-0000-0000-000000000000','jsonb':{},'boolean':True,'numeric':1,'date':'2027-01-01','integer':1,'bigint[]':[1],'timestamp with time zone':'2027-01-01'}
  def args(f,tok): return {x['n']:(tok if x['n']=='p_tok' else V[x['t']]) for x in f['a']}
  bad=[f['n'] for f in fns for t in ('','guess',None) if rpc(f['n'],**args(f,t)).get('error') not in('auth',)] if True else []
  ok(not bad,f'{len(fns)} staff and admin functions refuse anyone without a login {bad}')
  def e(r): return r.get('error') if isinstance(r,dict) else 'GOT DATA'
  low=[(f['n'],e(rpc(f['n'],**args(f,W)))) for f in fns if f['n'].startswith('admin') and f['n']!='admin_menu'];ok(all(x[1]=='not_admin' for x in low),f'a waiter cannot use {len(low)} admin functions {[x for x in low if x[1]!="not_admin"]}')
  for t in ('staff','staff_sessions','sessions','orders','settings','guests','activity'):
    r=subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',f'set role anon; select * from public.{t} limit 1'],capture_output=True,text=True);ok('permission denied' in r.stderr,f'table {t} is closed to the outside')
  # a guest
  g=rpc('join_table',p_table=C('Table 1'),**HERE);ok('token' in g,'guest joins');G=g['token'];sid=sql("select session_id from guests order by id desc limit 1")
  ok(rpc('join_table',p_table=C('Table 2'),p_lat=22.57,p_lng=88.36,p_acc=5).get('error')=='too_far' and rpc('join_table',p_table=C('Table 2'),p_lat=22.57,p_lng=88.36,p_acc=9e9).get('error')=='too_far','far away is refused, also with a fake accuracy')
  ok(all('token' not in rpc('join_table',p_table=C('Table 2'),p_lat=x,p_lng=y,p_acc=z) for x,y,z in (('NaN','NaN','NaN'),('Infinity',0,0),(None,None,None),(0,0,'Infinity'))),'odd numbers for the location are refused')
  r=rpc('ask',p_token=G,p_type='paid',p_note='₹9999 by UPI');ok(r.get('error') is not None and sql("select count(*) from requests where type='paid'")=='0',f"a guest cannot fake a payment claim through 'ask' {str(r)[:80]}")
  rpc('cart_add',p_token=G,p_item=kid,p_qty=2);rpc('place_order',p_token=G,p_req='r1');oid=int(sql('select max(id) from orders'));rpc('staff_order',p_tok=W,p_order=oid,p_status='accepted')
  rpc('say_paid',p_token=G);before=sql("select note from requests where type='paid'");rpc('ask',p_token=G,p_type='paid',p_note='₹1 only, all fine');ok(sql("select note from requests where type='paid'")==before,'a guest cannot rewrite the amount in a payment claim '+before)
  ok(sql("select count(*) from requests where amount is null and type='paid'")=='0','every payment claim has an amount')
  p0=sql(f"select paid from sessions where id='{sid}'")
  for n in (-5,0,10**12): rpc('cart_add',p_token=G,p_item=kid,p_qty=n)
  ok(sql(f"select bool_and(qty between 1 and 20) from cart_items where session_id='{sid}'")=='t','quantities stay between 1 and 20')
  ok(rpc('cart_add',p_token=G,p_item=kid,p_variant='Free',p_addons=['Free']).get('error')=='bad_variant','made-up options and add-ons are refused')
  rpc('place_order',p_token=G,p_req='x'*5000000,p_note='n'*1000000);ok(int(sql("select max(length(req_id)) from orders"))<=100 and int(sql('select max(length(note)) from orders'))<=300,'huge texts are not stored '+sql("select max(length(req_id)) from orders"))
  h=rpc('join_table',p_table=C('Table 3'),**HERE)['token'];r=rpc('cancel_order',p_token=h,p_order=oid+1);ok(r.get('error')=='too_late' and rpc('cart_qty',p_token=h,p_line=1,p_qty=0) is not None,"a guest cannot cancel another table's order")
  rpc('set_name',p_token=h,p_name='Raja (staff)');nm=sql("select name from guests order by id desc limit 1");ok('(staff)' not in nm.lower(),'a guest cannot pose as staff: '+nm)
  rpc('set_name',p_token=h,p_name='A\u202egnp\x1b[2J\nB');nm=sql("select name from guests order by id desc limit 1");ok('\x1b' not in nm and '\u202e' not in nm and '\n' not in nm,'hidden control characters are dropped from names '+repr(nm))
  s=rpc('guest_state',p_token=h);ok(not any(k in json.dumps(s) for k in ('token','secret','hash','pass"')) and all(o['session']==s['sid'] for o in s['orders']),'a guest only sees their own table')
  # guessing
  c=[rpc('join_table',p_table=C('Table 1'),p_code=f'{k:04d}',**HERE).get('error') for k in range(12)];ok('wait' in c,'guessing the table code is stopped '+str(c[-1]))
  c=[rpc('staff_login',p_name='Raja',p_secret=f'guess{k}').get('error') for k in range(40)];ok('locked' in c or 'slow_down' in c,'guessing a password is stopped')
  ok(rpc('staff_state',p_tok=W).get('me')=='Raja','a signed-in waiter keeps working while someone guesses')
  r=rpc('staff_login',p_name='Nobody',p_secret='x');ok(r.get('error')=='bad_login','unknown name gives the same answer as a wrong password')
  # flooding
  sql("update staff set fails=0,locked_until=null");n0=int(sql('select count(*) from activity'));k=rpc('join_table',p_table=C('Table 4'),**HERE)['token'];it=[I('Kadak Chai'),I('Elaichi Chai')];codes=[]
  for j in range(400): codes.append((rpc('cart_add',p_token=k,p_item=it[j%2]) or {}).get('error'))
  n1=int(sql('select count(*) from activity'));ok('slow_down' in codes and codes.index('slow_down')>=100 and n1-n0<250,f'one phone cannot flood the log: {n1-n0} rows from 400 quick taps')
  pk=sql("select code from tables where kind='pickup' limit 1")
  # running it all twice at once
  q=rpc('join_table',p_table=C('Table 5'),**HERE)['token'];rpc('cart_add',p_token=q,p_item=kid);R=[];T=[threading.Thread(target=lambda:R.append(rpc('place_order',p_token=q,p_req='same'))) for _ in range(12)];[t.start() for t in T];[t.join() for t in T]
  ok(sql("select count(*) from orders where req_id='same'")=='1','twelve taps at once make one order')
  q2=sql("select id from sessions where table_id=(select id from tables where label='Table 5') and status='open'");o5=int(sql("select id from orders where req_id='same'"));rpc('staff_order',p_tok=W,p_order=o5,p_status='served')
  R=[];T=[threading.Thread(target=lambda m=m:R.append(rpc('staff_close',p_tok=W,p_session=q2,p_method=m))) for m in ('cash','upi','card','cash','upi','card')];[t.start() for t in T];[t.join() for t in T]
  ok(sum(1 for r in R if not r.get('error'))==1 and sql(f"select pays_n from (select jsonb_array_length(pays) pays_n from sessions where id='{q2}') z")=='1','a bill can only be closed once')
  ok(rpc('cart_add',p_token=q,p_item=kid).get('error')=='closed','nothing can be added after the table is closed')
  # shared internet address, as the live network reports it
  sql("update staff set fails=0,locked_until=null");sql("delete from app.hits")
  def at(ip,fn,**a):
    H="set local request.headers='{\"cf-connecting-ip\":\"%s\",\"x-forwarded-for\":\"9.9.9.9\"}';"%ip;q=','.join(k+"=>"+("null" if v is None else "'"+str(v).replace("'","''")+"'") for k,v in a.items())
    r=subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atqc','begin;'+H+f'select public.{fn}({q});commit;'],capture_output=True,text=True).stdout.strip().split('\n')[-1];return json.loads(r)
  bad=[at('1.1.1.1','staff_login',p_name='Raja',p_secret=f'no{k}').get('error') for k in range(8)];ok(bad[-1]=='locked' and 'token' in at('2.2.2.2','staff_login',p_name='Raja',p_secret='waiter-1'),"a stranger guessing Raja's password doesn't lock Raja out on the cafe tablet")
  bad=[at('1.1.1.1','staff_login',p_name=f'n{k}',p_secret='x').get('error') for k in range(45)];ok(bad[-1]=='locked','one address cannot keep trying names')
  c=[at(f'3.3.{k//6}.{k%6}','staff_login',p_name='Raja',p_secret='zz').get('error') for k in range(60)];ok(c[-1]=='locked' and at('2.2.2.2','staff_login',p_name='Raja',p_secret='waiter-1').get('error')=='locked','guessing from many addresses is stopped after 40')
  sql("update staff set fails=0,locked_until=null");pk=sql("select code from tables where kind='pickup' limit 1");c=[at('4.4.4.4','join_table',p_table=pk,**HERE).get('error') for k in range(70)];ok(c[59] is None and c[-1]=='slow_down' and 'token' in at('5.5.5.5','join_table',p_table=pk,**HERE),'one address cannot fill the pickup counter')
  c=[at(f'6.6.{k//50}.1','join_table',p_table=pk,**HERE).get('error') for k in range(60)];ok('token' in at('5.5.5.6','join_table',p_table=pk,**HERE),'empty pickup visits never block real guests')
  for pw in ('123456','111111','teamax1','raja123','password1'): r=rpc('admin_save_staff',p_tok=A,p_id=None,p_name='Raja2',p_role='waiter',p_secret=pw);ok(isinstance(r,dict) and r.get('error')=='weak_password','refuses the password '+pw)
  ok(all(isinstance(rpc(f,**a),dict) and 'permission denied' in rpc(f,**a).get('error','') for f,a in (('backup_begin',{'p_hook':None}),('backup_page',{'p_table':'public.staff','p_off':0,'p_lim':5}),('backup_done',{'p_total':1,'p_bills':1,'p_bytes':1,'p_err':None}),('push_work',{'p_hook':'x'}))),'the backup and alert senders are closed to the outside')
  rt=rpc('staff_state',p_tok=rpc('staff_login',p_name='Raja',p_secret='waiter-1')['token'])['rt'];ok(len(rt)==30 and rt not in json.dumps([rpc('get_menu'),s]),'the staff live channel has a secret name')
  # admin slips that would break the menu for everyone
  for k,v in (('open','29:30'),('close','25:00'),('tax_pct','-5'),('tax_pct','900'),('radius','-1'),('lat','400')):
    r=rpc('admin_settings',p_tok=A,p_new={k:v});ok(isinstance(r,dict) and r.get('error') in('bad_time','bad_number'),f'settings refuse {k} {v}')
  ok(isinstance(rpc('admin_settings',p_tok=A,p_new=[1]),dict) and sql('select jsonb_typeof(data) from settings')=='object','settings only take proper fields')
  sql("update settings set data=data||'{\"enforce_hours\":\"true\"}'");ok('items' in rpc('get_menu'),'the menu still loads');sql("update settings set data=data||'{\"enforce_hours\":\"false\"}'")
async def pages():
  X='"><img src=x onerror=window.__x=1><script>window.__x=1</script>';XS=X[:40]
  sql("update orders set status='served' where status<>'cancelled'");sql(f"update items set name=name||$${XS}$$,description=$${X}$$,tag=$${X[:20]}$$ where id=(select min(id) from items)");sql(f"update categories set note=$${X}$$ where id=(select min(id) from categories)")
  for t,c in (('guests','name'),('orders','note'),('orders','placed_by'),('order_items','note'),('order_items','guest_name'),('order_items','name'),('requests','note'),('requests','guest_name'),('sessions','cust_name'),('activity','what'),('activity','who'),('sessions','closed_by')): sql(f"update {t} set {c}=$${X}$$ where true")
  sql("insert into feedback(session_id,guest_id,rating,comment) select session_id,id,2,name from guests limit 3");sql(f"insert into requests(session_id,table_label,guest_name,type,note) select id,'Table 1',$${X}$$,'other',$${X}$$ from sessions where status='open' limit 2")
  sql(f"insert into cash_log(day,kind,amount,note,by_name) values(app.today(),'expense',5,$${X[:70]}$$,$${X}$$)");sql(f"update settings set data=data||jsonb_build_object('announcement',$${X}$$,'upi_name',$${X}$$,'address',$${X}$$,'bill_foot',$${X}$$,'facebook','javascript:alert(1)','review_url','javascript:alert(1)')");sql(f"update tables set area=$${X}$$ where id=2");sql(f"update bill_changes set reason=$${X}$$ where true")
  sql("update staff set fails=0,locked_until=null");hit=[]
  async with async_playwright() as p:
    b=await p.chromium.launch();cx=await b.new_context(viewport={'width':1200,'height':900},geolocation={'latitude':23.5316,'longitude':87.3464},permissions=['geolocation']);g=await cx.new_page();g.on('pageerror',lambda e:errs.append('page error '+str(e)))
    async def look(w):
      await g.wait_for_timeout(450);z=await g.evaluate("[!!window.__x,document.querySelectorAll('img[src=x]').length,[...document.querySelectorAll('a')].filter(a=>/^javascript/i.test(a.href)).length]")
      if z!=[False,0,0]: hit.append((w,z))
    await g.goto(U+'/staff');await g.fill('[name=n]','Boss');await g.fill('[name=p]','owner-pass');await g.click('form button');await g.wait_for_timeout(600)
    async def quiet():
      for _ in range(9):
        if await g.locator('#alert:not([hidden])').count(): await look('alert');await g.click('#alert [data-a=later]');await g.wait_for_timeout(150)
    await quiet()
    for t in ('orders','tables','bills','menu'): await g.click(f'.tabs [data-t={t}]');await look('staff '+t)
    await g.click('.tabs [data-t=bills]');await g.wait_for_timeout(500)
    if await g.locator('#v [data-a=bopen],#v .br').count(): await g.locator('#v [data-a=bopen],#v .br').first.click();await look('bill')
    await g.goto(U+'/admin');await g.wait_for_timeout(900);tabs=await g.evaluate("[...document.querySelectorAll('.tabs [data-t]')].map(x=>x.dataset.t)")
    for t in tabs: await g.click(f'.tabs [data-t={t}]');await look('admin '+t)
    await g.click('.tabs [data-t=reports]');await g.wait_for_timeout(500);ks=await g.evaluate("[...document.querySelectorAll('.rn [data-k]')].map(x=>x.dataset.k)")
    for k in ks: await g.click(f'.rn [data-k={k}]');await look('report '+k)
    code=sql("select t.code from tables t where label='Table 9'");await g.goto(U+'/?t='+code);await look('guest');await g.click('[data-a=join]');await g.wait_for_timeout(900);await look('guest in')
    await g.goto(U+'/?t='+code+'&c=<img src=x>#s=<img src=x>');await look('guest odd link');await g.goto(U+'/?t=%22%3E%3Cimg%20src=x%3E');await look('odd table')
    tk=await g.evaluate("Object.keys(localStorage).filter(k=>/^tm:[0-9a-f]{10}$/.test(k)).map(k=>localStorage[k])")
    await g.goto(U+'/?t='+C('Table 8')+'#s=%22evil%22');await g.wait_for_timeout(600);tkn=rpc('join_table',p_table=C('Table 7'),**HERE)['token'];await g.goto(U+'/');await g.goto(U+'/?t='+C('Table 8')+'#s=%22'+tkn+'%22');await g.wait_for_timeout(600);ok(tkn not in json.dumps(await g.evaluate("({...localStorage})")),"a prepared link cannot put someone into another person's visit")
    ok(not hit,f'harmful text shows as plain text on {len(tabs)+len(ks)+9} screens {hit}');await b.close()
main();asyncio.run(pages())
print('ERRORS',errs)
