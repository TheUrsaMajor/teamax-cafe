# Reports against an independent calculation: 70 days of invented sales are added up here in Python and compared with the database's answers.
import asyncio,subprocess,json,random,datetime as dt,collections,sys
from decimal import Decimal as X,ROUND_HALF_UP
from playwright.async_api import async_playwright,expect
S='/home/claude/teamax/build/';U='http://localhost:8787';errs=[];random.seed(7);IST=dt.timezone(dt.timedelta(hours=5,minutes=30))
def sql(q):
    r=subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atq'],input=q,capture_output=True,text=True)
    if r.stderr: print('SQL',r.stderr[:300]);errs.append('sql')
    return r.stdout.strip()
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m)
    if not c:errs.append(m)
near=lambda a,b,t=.011:abs(float(a)-float(b))<=t
rnd=lambda v,p='1':X(v).quantize(X(p),ROUND_HALF_UP)
bday=lambda t:(t-dt.timedelta(hours=4)).date()
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome')
    async def page(w,h):
        c=await b.new_context(viewport={'width':w,'height':h},accept_downloads=True);await c.add_init_script("window._p=[];window.print=()=>window._p.push(document.body.className);window._o=[];window.open=u=>{window._o.push(u)}");g=await c.new_page();g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))));return g
    ad=await page(1280,900);await ad.goto(U+'/admin');await ad.fill('[name=c]','LOCAL-TEST');await ad.fill('[name=n]','Owner');await ad.fill('[name=p]','test-pass-1');await ad.click('form button');await ad.wait_for_selector('.kp')
    rpc=lambda f,**a:ad.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a]);tok=await ad.evaluate("JSON.parse(localStorage.getItem('tm:staff')).token")
    today=dt.date.fromisoformat(sql('select app.today()'));items=[r.split('|') for r in sql("select i.id,i.name,c.name,i.price,coalesce((select string_agg((e->>'n')||'='||(e->>'p'),';') from jsonb_array_elements(i.variants) e),'') from items i join categories c on c.id=i.category_id where not i.deleted order by i.id").split('\n')];tabs=[r.split('|') for r in sql("select id,label,kind from tables where active order by id").split('\n')]
    B=[];out=['begin;'];num=collections.Counter();bn=0;oid=10000;lid=100000
    for back in range(70,-1,-1):
        d=today-dt.timedelta(days=back)
        for _ in range(random.randint(0,9) if back else 4):
            h=random.choice([11,12,13,14,17,18,19,19,20,20,21,22,23,24,25] if back else [0]);op=dt.datetime.combine(d,dt.time(0),IST)+dt.timedelta(hours=h,minutes=random.randint(0,59)) if back else dt.datetime.now(IST)-dt.timedelta(minutes=random.randint(50,60))
            if back==0 and bday(op)!=today: op=dt.datetime.now(IST)-dt.timedelta(minutes=1)
            tb=random.choice(tabs);solo=tb[2]=='pickup';mins=random.randint(15,45) if back else 1;cl=op+dt.timedelta(minutes=mins);orders=[]
            for _o in range(1 if solo else random.randint(1,3)):
                ls=[]
                for _l in range(random.randint(1,4)):
                    it=random.choice(items[:40]);v=random.choice(it[4].split(';')) if it[4] else '';vn,vp=(v.split('=') if v else ('',it[3]));add=['Extra cheese'] if random.random()<.15 else []
                    ls.append(dict(id=int(it[0]),n=it[1],c=it[2],v=vn,a=add,p=X(vp)+15*len(add),q=random.randint(1,4),x=random.random()<.06))
                st='cancelled' if random.random()<.07 else 'served'
                if all(l['x'] for l in ls): ls[0]['x']=False
                at=op+dt.timedelta(minutes=1);orders.append(dict(ls=ls,st=st,at=at,acc=st!='cancelled' or random.random()<.5,d=bday(at)))
            sub=sum(l['p']*l['q'] for o in orders if o['st']!='cancelled' for l in o['ls'] if not l['x']);tax=X(5) if back>40 else X(0);disc=X(0)
            if sub and random.random()<.25: disc=rnd(sub*random.choice([5,10,15,100] if random.random()<.1 else [5,10,15])/100)
            net=sub-disc;tot=max(X(0),rnd(net*(1+tax/100)));k=random.choice(['cash','upi','upi','card','split','unpaid']) if sub else 'empty'
            if sub and random.random()<.04:k='void'
            pays={'cash':X(0),'upi':X(0),'card':X(0)}
            if k=='split' and tot>10: pays['cash']=X(random.randint(1,int(tot)-1));pays['upi']=tot-pays['cash']
            elif k=='split': k='cash'
            if k in pays: pays[k]=tot
            by=random.choice(['Owner','Raja','Mita']);bn+=1 if sub else 0;sid=sql('select gen_random_uuid()') if False else '%08x-0000-4000-8000-%012x'%(len(B)+1,len(B)+1)
            pj=json.dumps([{'m':m,'a':float(a)} for m,a in pays.items() if a>0])
            out.append(f"insert into sessions(id,table_id,join_code,status,opened_at,closed_at,closed_by,pay_method,discount,tax_pct,total,pays,bill_no,solo,label) values('{sid}',{tb[0]},'0000','closed','{op.isoformat()}','{cl.isoformat()}','{by}','{k}',{0 if k=='void' else disc},{tax},{0 if k=='void' else tot},'{pj}'::jsonb,{bn if sub else 'null'},{str(solo).lower()},{repr('Pickup '+str(len(B))) if solo else 'null'});")
            for o in orders:
                num[o['d']]+=1;oid+=1;o['n']=num[o['d']];o['id']=oid;stt='cancelled' if k=='void' else o['st'];osub=sum(l['p']*l['q'] for l in o['ls'] if not l['x'])
                o['acc_m']=random.randint(1,5);o['mk']=random.randint(4,20);o['sv']=random.randint(1,4)
                T=lambda m:"'"+(o['at']+dt.timedelta(minutes=m)).isoformat()+"'"
                out.append(f"insert into orders(id,session_id,table_id,table_label,day,number,status,req_id,subtotal,placed_by,cancel_reason,created_at,accepted_at,ready_at,served_at,cancelled_at,handled_by) overriding system value values({oid},'{sid}',{tb[0]},'{tb[1]}','{o['d']}',{o['n']},'{stt}','r{oid}',{osub},'Guest 1',{repr('Bill cancelled: test') if k=='void' and o['st']!='cancelled' else repr('Changed mind') if stt=='cancelled' else 'null'},{T(0)},{T(o['acc_m']) if o['acc'] else 'null'},{T(o['acc_m']+o['mk']) if stt=='served' else 'null'},{T(o['acc_m']+o['mk']+o['sv']) if stt=='served' else 'null'},{T(3) if stt=='cancelled' else 'null'},'{by}');")
                for l in o['ls']:
                    lid+=1;out.append(f"insert into order_items(id,order_id,item_id,guest_name,name,variant,price,qty,status,addons) overriding system value values({lid},{oid},{l['id']},'Guest 1',$q${l['n']}$q$,$q${l['v']}$q$,{l['p']},{l['q']},'{'cancelled' if l['x'] else 'done'}','{{{','.join('\"'+a+'\"' for a in l['a'])}}}');")
                    if l['x']: out.append(f"insert into order_events(order_id,what,by_name,at) values({oid},$q$removed {l['n']}$q$,'{by}',{T(2)});")
                if o['acc']: out.append(f"insert into order_events(order_id,what,by_name) values({oid},'accepted','{by}');")
            if k=='void': out.append(f"insert into bill_changes(session_id,at,by_name,kind,reason,before,after) values('{sid}','{cl.isoformat()}','{by}','void','test','{{\"total\":{tot}}}','{{\"total\":0}}');")
            B.append(dict(d=bday(cl),op=op,cl=cl,solo=solo,l='Pickup' if solo else tb[1],orders=orders,sub=sub,disc=disc,net=net,taxp=tax,tax=rnd(net*tax/100,'.01'),tot=tot,k=k,pays=pays,by=by,mins=mins,no=bn if sub else None))
    out.append("update app.bill_seq set n=%d where id=1;commit;"%bn);e=sql('\n'.join(out));print('bills',len(B),'skip' if not e else e[:200])
    good=lambda f,t:[x for x in B if f<=x['d']<=t and x['k'] not in('void','empty')]
    lines=lambda bs:[(x,o,l) for x in bs for o in x['orders'] if o['st']!='cancelled' for l in o['ls'] if not l['x']]
    ln=lambda x,l:l['p']*l['q']*x['net']/x['sub']
    R=lambda k,f,t,a='':rpc('admin_report',p_tok=tok,p_kind=k,p_from=str(f),p_to=str(t),p_arg=a)
    bad=0;rng=[(today-dt.timedelta(days=70),today),(today-dt.timedelta(days=29),today),(today-dt.timedelta(days=1),today-dt.timedelta(days=1)),(today,today),(today-dt.timedelta(days=45),today-dt.timedelta(days=35))]
    C=collections.Counter
    res={m:True for m in ['sum','prev','items','opt','cats','days','hours','tables','pay','staff','disc','lost','tax','top','addons','pairs','speed','never']}
    def chk(m,c,why=''):
        if not c and res[m]: print('  first mismatch',m,why)
        res[m]=res[m] and bool(c)
    def sums(bs):
        s=lambda k:sum((x[k] for x in bs),X(0));pay=lambda m:sum((x['pays'][m] for x in bs),X(0));return dict(bills=len(bs),gross=s('sub'),disc=s('disc'),net=s('net'),tax=s('tax'),total=s('tot'),ro=s('tot')-s('net')-s('tax'),cash=pay('cash'),upi=pay('upi'),card=pay('card'),due=s('tot')-pay('cash')-pay('upi')-pay('card'),items=sum(l['q'] for _,_,l in lines(bs)),orders=len({o['id'] for _,o,_ in lines(bs)}),discn=sum(x['disc']>0 for x in bs),duen=sum(x['k']=='unpaid' and x['tot']>0 for x in bs),split=sum(x['k']=='split' for x in bs),pickup=sum(x['solo'] for x in bs))
    for f,t in rng:
        bs=good(f,t);L=lines(bs);n=(t-f).days+1;pb=good(f-dt.timedelta(days=n),f-dt.timedelta(days=1))
        r=await R('summary',f,t);w=sums(bs);chk('sum',all(near(r['now'][k],v) for k,v in w.items()),str([(k,r['now'][k],v) for k,v in w.items() if not near(r['now'][k],v)]));w=sums(pb);chk('prev',all(near(r['prev'][k],v) for k,v in w.items()))
        q=C();v=C()
        for x,o,l in L:q[l['n']]+=l['q'];v[l['n']]+=ln(x,l)
        chk('top',[a['q'] for a in r['top']]==[c for _,c in q.most_common(5)])
        for m,a in(('items',''),('opt','opt')):
            key=lambda l:(l['id'],l['v'] if a else '');g=collections.defaultdict(lambda:[0,X(0),X(0),set()])
            for x,o,l in L:z=g[key(l)];z[0]+=l['q'];z[1]+=l['p']*l['q'];z[2]+=ln(x,l);z[3].add(id(x))
            pq=C()
            for x,o,l in lines(pb):pq[key(l)]+=l['q']
            r=await R('items',f,t,a);chk(m,len(r['rows'])==len(g) and all(near(y['q'],g[(y['id'],y['v'])][0]) and near(y['g'],g[(y['id'],y['v'])][1]) and near(y['s'],g[(y['id'],y['v'])][2]) and near(float(y['g'])-float(y['d']),y['s'],.02) and y['b']==len(g[(y['id'],y['v'])][3]) and y['p']==pq[(y['id'],y['v'])] for y in r['rows']),f'{f} {t}')
            chk(m,near(sum(y['s'] for y in r['rows']),sums(bs)['net'],.5))
            if not a: chk('never',len(r['never'])==int(sql("select count(*) from items i join categories c on c.id=i.category_id where i.active and not i.deleted and c.active"))-len({l['id'] for _,_,l in L}))
        g=C();gq=C()
        for x,o,l in L:g[l['c']]+=ln(x,l);gq[l['c']]+=l['q']
        r=await R('cats',f,t);chk('cats',len(r['rows'])==len(g) and all(near(y['s'],g[y['n']]) and y['q']==gq[y['n']] for y in r['rows']))
        r=await R('days',f,t);by=collections.defaultdict(list)
        for x in bs:by[str(x['d'])].append(x)
        chk('days',len(r['rows'])==len(by) and all(near(y['s'],sums(by[y['d']])['net']) and near(y['t'],sums(by[y['d']])['total']) and near(y['cash'],sums(by[y['d']])['cash']) and near(y['tx'],sums(by[y['d']])['tax']) and near(y['due'],sums(by[y['d']])['due']) and y['n']==len(by[y['d']]) for y in r['rows']))
        r=await R('hours',f,t);g=C();go=collections.defaultdict(set)
        for x,o,l in L:z=(bday(o['at']).isoweekday(),o['at'].hour);g[z]+=ln(x,l);go[z].add(o['id'])
        chk('hours',len(r['rows'])==len(g) and all(near(y['v'],g[(y['w'],y['h'])]) and y['n']==len(go[(y['w'],y['h'])]) for y in r['rows']))
        r=await R('tables',f,t);g=collections.defaultdict(list)
        for x in bs:g[x['l']].append(x)
        chk('tables',len(r['rows'])==len(g) and all(near(y['s'],sums(g[y['l']])['net']) and y['n']==len(g[y['l']]) and near(y['m'],sum(x['mins'] for x in g[y['l']])/len(g[y['l']]),.51) for y in r['rows']))
        r=await R('pay',f,t);chk('pay',r['n']=={m:sum(x['pays'][m]>0 for x in bs) for m in('cash','upi','card')} and len(r['due'])==sums(bs)['duen'] and len(r['split'])==sums(bs)['split'])
        r=await R('staff',f,t);g=collections.defaultdict(list)
        for x in bs:g[x['by']].append(x)
        R3={y['n']:y for y in r['rows']};acc=C();xo=C()
        for x in B:
            for o in x['orders']:
                if f<=o['d']<=t:
                    acc[x['by']]+=o['acc'];xo[x['by']]+=o['st']=='cancelled'
        chk('staff',all(R3[k]['b']==len(z) and near(R3[k]['s'],sums(z)['net']) and near(R3[k]['d'],sums(z)['disc']) and R3[k]['a']==acc[k] and R3[k]['xo']==xo[k] for k,z in g.items()))
        r=await R('disc',f,t);chk('disc',near(sum(y['d'] for y in r['rows']),sums(bs)['disc']) and len(r['rows'])==sums(bs)['discn'])
        r=await R('lost',f,t);co=[o for x in B for o in x['orders'] if o['st']=='cancelled' and f<=o['d']<=t];ci=[l for x in B for o in x['orders'] if o['st']!='cancelled' and f<=o['d']<=t for l in o['ls'] if l['x']];vo=[x for x in B if x['k']=='void' and f<=x['d']<=t];K=lambda z:[y for y in r['rows'] if y['k']==z]
        chk('lost',len(K('order'))==len(co) and near(sum(y['v'] for y in K('order')),sum(l['p']*l['q'] for o in co for l in o['ls'])) and len(K('item'))==len(ci) and near(sum(y['v'] for y in K('item')),sum(l['p']*l['q'] for l in ci)) and len(K('bill'))==len(vo) and near(sum(y['v'] for y in K('bill')),sum(x['tot'] for x in vo)) and sum(y['late'] for y in K('order'))==sum(o['acc'] for o in co),f"{len(K('order'))}/{len(co)} {len(K('item'))}/{len(ci)} {len(K('bill'))}/{len(vo)}")
        r=await R('tax',f,t);chk('tax',near(sum(y['tx'] for y in r['rows']),sums(bs)['tax']) and near(sum(y['s'] for y in r['rows']),sums(bs)['net']) and len(r['rows'])==len({x['taxp'] for x in bs}))
        r=await R('addons',f,t);chk('addons',(r['rows'][0]['q'] if r['rows'] else 0)==sum(l['q'] for _,_,l in L if l['a']))
        g=C()
        for x in bs:
            z=sorted({l['n'] for _,_,l in lines([x])});g.update((a,c) for i,a in enumerate(z) for c in z[i+1:])
        r=await R('pairs',f,t);chk('pairs',all(g[tuple(sorted((y['a'],y['b'])))]==y['n'] for y in r['rows']) and len(r['rows'])==min(50,sum(c>1 for c in g.values())))
        r=await R('speed',f,t);so=[o for x in B if x['k']!='void' for o in x['orders'] if o['st']=='served' and f<=o['d']<=t];med=lambda a:(lambda a:(a[(len(a)-1)//2]+a[len(a)//2])/2)(sorted(a)) if a else None;chk('speed',r['n']==len(so) and (not so or near(r['m'],med([o['mk'] for o in so]),.06) and near(r['w'],med([o['acc_m']+o['mk']+o['sv'] for o in so]),.06)))
    N={'sum':'sales summary adds up','prev':'comparison with the time before','items':'item wise','opt':'item wise by option','cats':'section wise','days':'day wise','hours':'busy hours','tables':'table wise','pay':'payments','staff':'staff wise','disc':'discounts','lost':'cancelled and corrected','tax':'tax','top':'best sellers','addons':'add-ons','pairs':'ordered together','speed':'kitchen speed','never':'items not sold'}
    for k,v in res.items(): ok(v,f'{N[k]}: matches the separate calculation over 5 date ranges')
    # forecast
    r=await R('ahead',today,today);h=collections.defaultdict(list)
    for d,z in collections.Counter().items():pass
    dd=C()
    for x in good(today-dt.timedelta(days=56),today-dt.timedelta(days=1)):dd[x['d']]+=x['net']
    for d,v in dd.items():h[d.isoweekday()].append(float(v))
    md=lambda a:(lambda a:(a[(len(a)-1)//2]+a[len(a)//2])/2)(sorted(a));ok(all(near(y['v'],md(h[dt.date.fromisoformat(y['d']).isoweekday()]),.51) and y['k']==len(h[dt.date.fromisoformat(y['d']).isoweekday()]) for y in r['rows']) and len(r['rows'])==7,'next 7 days uses the middle value of the same weekday')
    # real corrections through the app: nothing counted twice
    y0=await R('summary',today,today);l0=await R('lost',today,today);sid=sql(f"select s.id from sessions s where s.closed_at>now()-interval '3 hours' and pay_method not in('void','empty','unpaid') and discount=0 and (select count(*) from orders o join order_items i on i.order_id=o.id where o.session_id=s.id and o.status<>'cancelled' and i.status<>'cancelled')>1 order by total desc limit 1")
    if sid:
        li=json.loads(sql(f"select json_agg(json_build_object('id',i.id,'v',i.price*i.qty) order by i.id) from order_items i join orders o on o.id=i.order_id where o.session_id='{sid}' and o.status<>'cancelled' and i.status<>'cancelled'"));t0=float(sql(f"select total from sessions where id='{sid}'"));x=await rpc('staff_fix',p_tok=tok,p_session=sid,p={'lines':[{'id':li[0]['id'],'q':0}],'pays':[{'m':'cash','a':t0-li[0]['v']}],'reason':'Wrong item'});y1=await R('summary',today,today);l1=await R('lost',today,today)
        ok(not x.get('error') and near(y0['now']['net']-y1['now']['net'],li[0]['v']) and len(l1['rows'])==len(l0['rows'])+1 and l1['rows'][0]['k']=='fix' and near(l1['rows'][0]['v'],li[0]['v']),'a corrected bill: sales drop once, listed once')
        x=await rpc('staff_fix',p_tok=tok,p_session=sid,p={'void':True,'reason':'Entered twice'});y2=await R('summary',today,today);l2=await R('lost',today,today);ok(y2['now']['bills']==y0['now']['bills']-1 and len(l2['rows'])==len(l1['rows'])+1 and near(l2['rows'][0]['v'],t0-li[0]['v']),'a cancelled bill leaves the sales and is listed once')
    else: ok(False,'no bill to correct')
    # costs and item profit
    r=await R('profit',today-dt.timedelta(days=70),today);ok(near(sum(y['q'] for y in r['rows']),sums(good(today-dt.timedelta(days=70),today))['items'],60),'item profit lists every sold option');P={}
    bs=[x for x in good(today-dt.timedelta(days=70),today-dt.timedelta(days=1))];r=await R('profit',today-dt.timedelta(days=70),today-dt.timedelta(days=1));q=C();v=C()
    for x,o,l in lines(bs):q[(l['id'],l['v'])]+=l['q'];v[(l['id'],l['v'])]+=ln(x,l)
    got={(y['id'],y['v']):y for y in r['rows']};ok(all(k in got and got[k]['q']==q[k] and near(got[k]['s'],v[k]) for k in q),'item profit: quantities and sales match')
    # ---------- screens ----------
    await ad.click('.tabs [data-t=reports]');await ad.wait_for_selector('#rv .empty,#rv .kp');await ad.click('.pill:has-text("30 days")');await ad.wait_for_selector('.rk');await ad.wait_for_timeout(500);await ad.screenshot(path=S+'r1.png',full_page=True)
    allk=await ad.evaluate("[...document.querySelectorAll('#rk option')].map(o=>o.value)");wide=[]
    for i,k in enumerate(allk):
        await ad.click(f'.rn [data-k={k}]');await ad.wait_for_function("!document.querySelector('#rv').innerText.startsWith('Loading')");await ad.wait_for_timeout(250);t=await ad.inner_text('#rv')
        if any(z in t for z in('NaN','undefined','null','Infinity','[object')): wide.append(k+' bad text')
        if await ad.evaluate('document.documentElement.scrollWidth')>1280: wide.append(k+' wide')
        await ad.screenshot(path=S+f'rr-{k}.png')
    ok(not wide,f'all {len(allk)} reports draw cleanly on a computer {wide}')
    await ad.click('.rn [data-k=items]');await ad.wait_for_selector('.rt table');await ad.click('.rt th button:has-text("Net sales")');v=await ad.evaluate("[...document.querySelectorAll('.rt tbody tr')].map(t=>+t.children[5].innerText.replace(/[^\\d.]/g,''))");ok(v==sorted(v,reverse=True) and len(v)>5,'tap a heading to sort');await ad.fill('#rq','maggi');await ad.wait_for_timeout(500);ok(all('maggi' in x.lower() for x in await ad.locator('.rt tbody td:first-child').all_inner_texts()) and await ad.evaluate("document.activeElement.id")=='rq','search an item');await ad.fill('#rq','');await ad.wait_for_timeout(400);await ad.click('.rt tbody tr.tap');await ad.wait_for_selector('#sheet.on');await ad.wait_for_timeout(300);await ad.screenshot(path=S+'r2.png');await ad.click('#sheet [data-a=close]')
    async with ad.expect_download() as dl: await ad.click('[data-a=rcsv]')
    c=open(await (await dl.value).path(),encoding='utf-8-sig',newline='').read().split('\r\n');ok(c[0].startswith('"Item","Section","Sold"') and c[-1].startswith('"Total"') and len(c)>20,f'spreadsheet with totals {c[0][:60]} {c[-1][:60]} {len(c)}');await ad.click('[data-a=rprint]');ok('pr' in (await ad.evaluate('_p'))[-1].split(),'print or PDF');await ad.emulate_media(media='print');await ad.screenshot(path=S+'r3.png');ok(await ad.is_hidden('#app') and await ad.is_visible('#prt table'),'only the report goes on paper');await ad.emulate_media(media='screen')
    # costs on screen
    await ad.click('.rn [data-k=profit]');await ad.wait_for_selector('.kc');n=await ad.locator('.kc').count();await ad.evaluate("[...document.querySelectorAll('.kc')].forEach((i,n)=>{const p=+i.closest('tr').children[2].innerText.replace(/[^\\d.]/g,'');i.value=Math.round(p*(.25+.1*(n%5)));i.dispatchEvent(new Event('input',{bubbles:true}))})");await ad.click('.rn [data-k=items]');ok('Save the costs' in await ad.inner_text('#toast'),'typed costs are not lost by accident');await ad.click('#cf .fa .btn');await expect(ad.locator('#toast')).to_contain_text('Costs saved');ok(int(sql('select count(*) from item_costs'))==n,'costs saved')
    d=await ad.evaluate("[...document.querySelectorAll('.rk b')].map(b=>+b.innerText.replace(/[^\\d.-]/g,''))");f=today-dt.timedelta(days=29);co={tuple(z.split('|')[:2]):X(z.split('|')[2]) for z in sql('select item_id,variant,cost from item_costs').split('\n')};r=await R('profit',f,today);cs=sum(X(str(y['k']))*y['q'] for y in r['rows'] if y['k'] is not None);sa=sum(X(str(y['s'])) for y in r['rows'] if y['k'] is not None);ok(near(d[0],sa,.02) and near(d[1],cs,.02) and near(d[2],sa-cs,.02),f'profit tiles {d}')
    # star and dog rule, checked by hand for each section
    g=collections.defaultdict(list)
    for y in r['rows']:g[y['c']].append(y)
    want={}
    for c0,l in g.items():
        Q=sum(y['q'] for y in l)
        if not Q:continue
        av=sum(float(y['s'])-float(y['k'])*y['q'] for y in l)/Q
        for y in l:
            cm=(float(y['s'])/y['q'] if y['q'] else float(y['p']))-float(y['k']);want[(y['n'],y['v'])]={(1,1):'Star',(1,0):'Popular, low profit',(0,1):'Profitable, slow',(0,0):'Slow, low profit'}[(int(y['q']/Q>=.7/len(l)-1e-9),int(cm>=av-1e-9))]
    mm=await ad.evaluate("[...document.querySelectorAll('#cf tbody tr')].map(t=>[t.querySelector('.kc').dataset.id,t.querySelector('.kc').dataset.v,t.lastElementChild.innerText])");nm={str(y['id']):y['n'] for y in r['rows']};ok(all(want.get((nm[a],v),'')==z for a,v,z in mm),'item types follow the 70% and average-profit rule');await ad.screenshot(path=S+'r4.png');await ad.click('.pill:has-text("Star")');await ad.wait_for_timeout(200)
    # day end
    yd=today-dt.timedelta(days=1);await ad.click('.rn [data-k=dayend]');await ad.wait_for_selector('#zf');await ad.click('.rzd [data-a=rday]');await expect(ad.locator('#zd')).to_have_value(str(yd));await ad.fill('[name=opening]','2000');await ad.fill('[name=keep]','1500')
    await ad.fill('#cfm [name=a]','450');await ad.click('#cfm button');ok('what the money was for' in await ad.inner_text('#toast'),'an expense needs a reason');await ad.fill('#cfm [name=n]','Milk');await ad.click('#cfm button');await expect(ad.locator('.rce')).to_contain_text('Milk');ok(await ad.input_value('[name=opening]')=='2000' and await ad.input_value('[name=keep]')=='1500','what you typed stays when adding an expense')
    cash=sums(good(yd,yd))['cash'];exp=X(2000)+cash-450;ok(near((await ad.inner_text('#ze')).replace('₹','').replace(',',''),exp),f'expected cash 2000 + {cash} - 450 = {exp}');cnt=int(exp)-200;left=cnt
    for n in(500,200,100,50,20,10,5,2,1):
        q=left//n if n in(500,100,10,1) else 0;left-=q*n
        if q: await ad.fill(f'.nts [data-n="{n}"]',str(q))
    ok(int(await ad.input_value('[name=counted]'))==cnt and 'Short by ₹200' in await ad.inner_text('#zx'),'notes add up and the shortage shows');await ad.screenshot(path=S+'r5.png',full_page=True);await ad.click('.rzb .btn');await expect(ad.locator('#toast')).to_contain_text('Day closed');ok(sql(f"select counted-expected from day_close where day='{yd}'")=='-200.00','closing saved by the database with its own expected figure')
    await ad.click('.rzd [data-a=rday]:last-of-type');await expect(ad.locator('#zd')).to_have_value(str(today));ok(await ad.input_value('[name=opening]')=='1500','next day starts with what was left');await ad.click('.rzd [data-a=rday]');await ad.wait_for_timeout(400);await rpc('admin_cash',p_tok=tok,p_day=str(yd),p_kind='out',p_amount=100,p_note='');await ad.click('.rn [data-k=dayend]');await ad.wait_for_timeout(500);ok('changed after this day was closed' in await ad.inner_text('#rv'),'warns when something changed after closing')
    await ad.click('[data-a=zshare]');u=await ad.evaluate('_o[0]');ok(u.startswith('https://wa.me/?text=') and 'Short%20by' in u,'day-end summary for WhatsApp');await ad.click('[data-a=zprint]');await ad.wait_for_timeout(500);ok('pk' in (await ad.evaluate('_p'))[-1].split() and 'pr' not in (await ad.evaluate('_p'))[-1].split() and 'Day-end report' in await ad.evaluate("document.querySelector('#kot').textContent"),'day-end slip prints on bill paper');z=await rpc('admin_day',p_tok=tok,p_day=str(yd));ok(near(z['expected'],exp-100) and near(sum(y['s'] for y in z['cats']),z['sum']['net'],.05) and f"{float(exp)-100:,.2f}" in await ad.evaluate("document.querySelector('#kot').textContent"),'day-end slip still adds up after a late entry');await ad.emulate_media(media='print');await ad.locator('#kot .pp1').screenshot(path=S+'r6.png');await ad.emulate_media(media='screen')
    await ad.click('.rn [data-k=cash]');await ad.click('.pill:has-text("7 days")');await ad.wait_for_timeout(600);ok('Milk' in await ad.inner_text('#rv') and 'Day-end closings' in await ad.inner_text('#rv'),'expenses report')
    # rules
    await rpc('admin_save_staff',p_tok=tok,p_id=None,p_name='Raja',p_role='waiter',p_secret='waiter-1');wt=(await rpc('staff_login',p_name='Raja',p_secret='waiter-1'))['token'];T=str(today)
    ans=[await rpc(f,**a) for f,a in [('admin_report',dict(p_tok=wt,p_kind='summary',p_from=T,p_to=T)),('admin_day',dict(p_tok=wt,p_day=T)),('admin_cash',dict(p_tok=wt,p_day=T,p_kind='out',p_amount=5)),('admin_cash_del',dict(p_tok=wt,p_id=1)),('admin_day_close',dict(p_tok=wt,p_day=T,p={'opening':0,'counted':0})),('admin_costs',dict(p_tok=wt,p_rows=[{'id':1,'v':'','k':1}])),('admin_report',dict(p_tok='x',p_kind='guests',p_from=T,p_to=T))]];ok(all('not_admin' in str(a) for a in ans[:6]) and 'auth' in str(ans[6]),'waiters and guests are kept out')
    ans=[(await R('summary',today-dt.timedelta(days=500),today)),(await R('summary',today,yd)),(await rpc('admin_day',p_tok=tok,p_day=str(today+dt.timedelta(days=1)))),(await rpc('admin_cash',p_tok=tok,p_day=T,p_kind='out',p_amount=-5)),(await rpc('admin_day_close',p_tok=tok,p_day=T,p={'opening':0,'counted':10,'keep':20}))];ok(all(a.get('error') for a in ans),'wrong dates and amounts refused')
    # phone and tablet
    for w_ in(360,820):
        m=await page(w_,780);await m.goto(U+'/admin');await m.evaluate("t=>localStorage.setItem('tm:staff',t)",await ad.evaluate("localStorage.getItem('tm:staff')"));await m.reload();await m.click('.tabs [data-t=reports]');await m.wait_for_selector('#rk');w2=[]
        await m.click('.pill:has-text("30 days")')
        for k in allk:
            await m.select_option('#rk',k);await m.wait_for_function("!document.querySelector('#rv').innerText.startsWith('Loading')");await m.wait_for_timeout(200)
            if await m.evaluate('document.documentElement.scrollWidth')>w_: w2.append(k)
            await m.screenshot(path=S+f'rm{w_}-{k}.png')
        ok(not w2,f'every report fits at {w_} px {w2}')
    await b.close()
  print('ERRORS',errs)
asyncio.run(main())
