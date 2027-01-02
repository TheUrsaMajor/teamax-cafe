# Random waiter actions, with the connection cut at random moments and answers lost. After every reconnect the tablet and the database must agree to the rupee.
import asyncio,subprocess,random,sys,json,re
from playwright.async_api import async_playwright
U='http://localhost:8787';errs=[];R=random.Random(int(sys.argv[1]) if len(sys.argv)>1 else 7);ROUNDS=int(sys.argv[2]) if len(sys.argv)>2 else 25
def sql(q):
    r=subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True)
    if r.stderr: print('SQL',r.stderr[:300])
    return r.stdout.strip()
open('/tmp/fz.js','w').write("import{till}from '/home/claude/teamax-cafe/src/till.js';import{watchFaults,rpc}from '/home/claude/teamax-cafe/src/common.js';watchFaults('staff',()=>window.ME&&window.ME.token);window.mk=me=>{window.ME=me;window.log=[];window.T=till({me:()=>me,msg:r=>r.error,bye:()=>{},changed:()=>{},fresh:()=>{},signIn:()=>{}});return 1};window.rpc=rpc;")
subprocess.run(['node','-e',"require('/home/claude/teamax-cafe/node_modules/esbuild').buildSync({entryPoints:['/tmp/fz.js'],bundle:true,outfile:'/tmp/fzb.js',format:'iife',target:'es2018'})"],check=True)
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome');g=await (await b.new_context()).new_page();g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))));await g.goto(U+'/staff');await g.add_script_tag(path='/tmp/fzb.js')
    rpc=lambda f,**a:g.evaluate("([f,a])=>rpc(f,a)",[f,a]);tok=(await rpc('first_setup',p_code='LOCAL-TEST',p_name='Owner',p_secret='test-pass-1'))['token'];await rpc('admin_save_staff',p_tok=tok,p_id=None,p_name='Raja',p_role='waiter',p_secret='waiter-1');me=await rpc('staff_login',p_name='Raja',p_secret='waiter-1');await g.evaluate('m=>mk(m)',me)
    sql("update settings set data=data||'{\"tax_pct\":\"5\"}' where id=1")
    await g.evaluate("()=>T.acts.tillon({},{})");r=await g.evaluate("()=>T.pull()");assert r['till']['me']
    M=await g.evaluate("()=>T.R('get_menu')");items=[i for i in M['items'] if not i.get('off')];mode=['ok'];cnt={}
    async def net(route):
        m=mode[0]
        if m=='ok': return await route.continue_()
        if m=='lose' or (m=='flaky' and R.random()<.3): await route.fetch();return await route.abort()
        if m=='flaky' and R.random()<.5: return await route.continue_()
        await route.abort()
    await g.route('**/rest/v1/rpc/**',net);call=lambda f,**a:g.evaluate("([f,a])=>T.R(f,{p_tok:ME.token,...a},0)",[f,a])
    def line():
        i=R.choice(items);v=''
        if i.get('v'): v=R.choice(i['v'])['n']
        if i.get('ch'): v=', '.join(x for x in [v]+[R.choice(c['o']) for c in i['ch'] if not c.get('for') or v in c['for']] if x)
        cat=next(c for c in M['cats'] if c['id']==i['c']);ad=[] if i.get('na') else i.get('a') or cat.get('a') or [];return {'i':i['id'],'v':v,'a':sorted({R.choice(ad)['n']}) if ad and R.random()<.4 else [],'n':R.choice(['','No onion',"O'Brien <b>"]),'q':R.randint(1,5)}
    def norm(S):
        T={};[T.setdefault(re.sub(r'^(Pickup) \d+$',r'\1',t['label']),[]).append((float(t['s']['bill']['sub']),float(t['s']['bill']['discount']),float(t['s']['bill']['total']),float(t['s']['bill']['due']))) for t in S['tables']+S['pickups'] if t['s']];[v.sort() for v in T.values()]
        O=sorted((o['status'],re.sub(r'^(Pickup) \d+$',r'\1',o['table']),sorted((i['name'],i['v'] or '',tuple(i['a']),i['q'],float(i['p']),i['s']!='cancelled') for i in o['items'])) for o in S['orders']);return T,O
    async def step(S):
        ts=[t for t in S['tables']+S['pickups'] if t['s']];k=R.random();op=None
        if k<.33 or not ts:
            t=R.choice(S['tables']+S['pickups']);op=('staff_take',dict(p_table=t['id'],p_session=t['s']['id'] if t['s'] else None,p_req='w'+''.join(R.choice('abcdef0123456789') for _ in range(14)),p_lines=[line() for _ in range(R.randint(1,4))],p_note=R.choice(['','Fast']),p_accept=True))
        elif k<.62:
            o=[o for o in S['orders'] if o['status'] in('new','accepted','ready')]
            if o: o=R.choice(o);s=R.choice(['ready','served','served','served','cancelled']);op=('staff_order',dict(p_order=o['id'],p_status=s,**({'p_reason':'Busy'} if s=='cancelled' else {})))
        elif k<.67:
            o=[o for o in S['orders'] if o['status'] in('accepted','ready')]
            if o: op=('staff_item',dict(p_line=R.choice(R.choice(o)['items'])['id'],p_status=R.choice(['done','cancelled','open'])))
        else:
            t=R.choice(ts);s=t['s'];B=await call('staff_bill',p_session=s['id'])
            if B.get('error'): return B
            if k<.74 and B['lines']: l=R.choice(B['lines']);op=('staff_edit',dict(p_session=s['id'],p_lines=[{'id':l['id'],'q':R.choice([0,1,2,7])}]))
            elif k<.79 and B['bill']['sub']>0: op=('staff_bill_print',dict(p_session=s['id']))
            elif k<.83: op=('staff_bill',dict(p_session=s['id'],p_discount=R.choice([0,5,10.5])))
            else:
                if R.random()<.85:
                    for o in [o for o in S['orders'] if o['session']==s['id'] and o['status'] in('new','accepted','ready')]: await call('staff_order',p_order=o['id'],p_status='served')
                sub=float(s['bill']['sub']);d=R.choice([0,0,min(5,sub),float(s['bill']['discount'])]);m=R.choice(['cash','upi','card','split','unpaid']) if sub>0 else 'empty';a=dict(p_session=s['id'],p_method=m,p_discount=d)
                if m=='split':
                    from decimal import Decimal as D,ROUND_HALF_UP as H;tot=int(((D(str(sub))-D(str(d)))*D('1.05')).quantize(D(1),H))
                    if tot<2: return
                    x=R.randint(1,tot-1);a['p_pays']=[{'m':'cash','a':x},{'m':'upi','a':tot-x}]
                if m=='unpaid': a['p_why']={'reason':'Amit 98'}
                op=('staff_close',a)
        if op:
            r=await call(op[0],**op[1]);cnt[op[0]+(':'+r['error'] if r.get('error') else '')]=cnt.get(op[0]+(':'+r['error'] if r.get('error') else ''),0)+1;return r
    made=0
    for n in range(ROUNDS):
        for phase in ('ok',R.choice(['dead','lose','flaky'])):
            mode[0]=phase
            for _ in range(R.randint(6,22)):
                S=await g.evaluate("()=>T.pull()")
                if S.get('error'): continue
                await step(S);made+=1
        mode[0]='dead'
        for _ in range(3): L=await g.evaluate("()=>T.pull()")
        bills=await call('staff_bills');off=await g.evaluate("()=>T.off()")
        if off and R.random()<.5: # the page is closed and opened again, still without internet
            mode[0]='dead';await g.unroute('**/rest/v1/rpc/**');await g.reload();await g.add_script_tag(path='/tmp/fzb.js');await g.route('**/rest/v1/rpc/**',net);await g.evaluate('m=>mk(m)',me);L2=await g.evaluate("async()=>{for(let i=0;i<9;i++){const r=await T.pull();if(!r.error)return r}return {}}")
            if 'tables' not in L2 or norm(L2)!=norm(L): errs.append('reload');print('FAIL reload differs',n)
        mode[0]='ok'
        for _ in range(60):
            await g.evaluate("()=>T.pull()")
            if not await g.evaluate("()=>T.off()") and await g.evaluate("()=>T.unsent()")==0: break
            await g.wait_for_timeout(400)
        else: errs.append('stuck');print('FAIL stuck',n);break
        D=await g.evaluate("()=>rpc('staff_state',{p_tok:ME.token})");a,c=norm(L),norm(D)
        if a!=c:
            errs.append('differs');print('FAIL round',n,'tables',{k:(a[0].get(k),c[0].get(k)) for k in set(a[0])|set(c[0]) if a[0].get(k)!=c[0].get(k)},'orders',[x for x in a[1] if x not in c[1]][:2],[x for x in c[1] if x not in a[1]][:2]);break
        if off:
            for x in bills['bills']:
                q=sql(f"select total||' '||coalesce(pay_method,'')||' '||pays::text from sessions where id=app.till_ses('{x['id']}')")
                if not q.startswith(f"{float(x['total']):.2f} {x['method']}"): errs.append('bill');print('FAIL bill',x['no'],x['total'],x['method'],'|',q)
        if sql("select count(*) from app.till_ops where not ok")!='0' or sql("select count(*) from faults")!='0': errs.append('fault');print('FAIL faults',sql("select title||' | '||detail from faults limit 3"));break
    q=sql("select count(*)||' bills, '||sum(total)||' rupees, wrong: '||count(*) filter(where total<>greatest(0,round((app.sub(id)-discount)*1.05)) or (pay_method<>'unpaid' and app.pays_sum(pays)<>total)) from sessions where status='closed' and bill_no is not null");d=sql("select count(*)-count(distinct req_id) from orders")
    print('PASS' if not errs and q.endswith('wrong: 0') and d=='0' else 'FAIL',f'seed {sys.argv[1] if len(sys.argv)>1 else 7}: {made} actions, {ROUNDS} outages, {sql("select count(*) from app.till_ops")} sent later, {q}, doubled orders {d}',cnt);await b.close()
asyncio.run(main())
