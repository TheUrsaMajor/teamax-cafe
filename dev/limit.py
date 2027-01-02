# The biggest discount a waiter can give: online, after items are taken off, with an admin's help, and on the counter tablet without internet.
import asyncio,subprocess,os,signal,json,time
from playwright.async_api import async_playwright,expect
S='/home/claude/teamax/build/';U='http://localhost:8787';errs=[]
def sql(q):
    r=subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True)
    if r.stderr: print('SQL',r.stderr[:300])
    return r.stdout.strip()
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m)
    if not c:errs.append(m)
proc=[None]
def down():
    if proc[0]: proc[0].kill();proc[0].wait();proc[0]=None
    else:
        try: os.kill(int(open('/tmp/srv.pid').read()),signal.SIGKILL)
        except ProcessLookupError: pass
    time.sleep(.3)
def up(): proc[0]=subprocess.Popen(['node','server.js'],cwd='/home/claude/teamax-cafe/dev',stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);time.sleep(1.2)
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome')
    async def ctx(w,h,**k):
        c=await b.new_context(viewport={'width':w,'height':h},geolocation={'latitude':23.5316,'longitude':87.3464},permissions=['geolocation'],**k);await c.add_init_script("window.print=()=>{window._p=(window._p||0)+1}");return c
    async def page(c):
        g=await c.new_page();g.set_default_timeout(15000);g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))));return g
    ad=await page(await ctx(1200,900));await ad.goto(U+'/admin');await ad.fill('[name=c]','LOCAL-TEST');await ad.fill('[name=n]','Owner');await ad.fill('[name=p]','test-pass-1');await ad.click('form button');await ad.wait_for_selector('.kp')
    rpc=lambda f,**a:ad.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a]);tok=await ad.evaluate("JSON.parse(localStorage.getItem('tm:staff')).token")
    for n in('Raja','Sonam'): await rpc('admin_save_staff',p_tok=tok,p_id=None,p_name=n,p_role='waiter',p_secret='waiter-1')
    sql("update settings set data=data||'{\"upi_id\":\"cafe@testbank\",\"fssai\":\"11111111111111\"}' where id=1")
    I=lambda n:int(sql(f"select id from items where name='{n}'"));C=lambda l:sql(f"select code from tables where label='{l}'")
    async def login(g,n='Raja'):
        await g.goto(U+'/staff');await g.fill('[name=n]',n);await g.fill('[name=p]','waiter-1');await g.click('form button');await g.wait_for_selector('.tabs [data-t=tables]')
    async def quiet(g):
        while await g.locator('#alert:not([hidden])').count(): await g.click('#alert [data-a=later]');await g.wait_for_timeout(150)
    tc=await ctx(1180,820,has_touch=True);t=await page(tc);await login(t);ph=await page(await ctx(390,844,has_touch=True));await login(ph,'Sonam')
    K=I('Kadak Chai');sql(f"update items set price=50 where id={K}");k=[0]
    wt=(await rpc('staff_login',p_name='Raja',p_secret='waiter-1'))['token']
    async def table(l,lines=((10,),)):
        r=None;ses=None
        k[0]+=1;r=await rpc('staff_take',p_tok=wt,p_table=int(sql(f"select id from tables where label='{l}'")),p_session=None,p_req=f'limitreq{k[0]:04d}',p_lines=[{'i':K,'v':'','a':[],'n':f'n{n}','q':q[0]} for n,q in enumerate(lines)],p_accept=True);o=r['order'];await rpc('staff_order',p_tok=wt,p_order=o,p_status='served')
        return sql(f'select session_id from orders where id={o}'),[int(x) for x in sql(f'select id from order_items where order_id={o} order by id').split()]
    close=lambda s,d,t=None:rpc('staff_close',p_tok=t or wt,p_session=s,p_method='cash',p_discount=d)
    bill=lambda s,d=None,t=None:rpc('staff_bill',p_tok=t or wt,p_session=s,p_discount=d)
    edit=lambda s,i,q,t=None:rpc('staff_edit',p_tok=t or wt,p_session=s,p_lines=[{'id':i,'q':q}])
    disc=lambda s:float(sql(f"select discount from sessions where id='{s}'"))
    D='disc_max'
    # nothing set: 10%
    ok(sql("select coalesce(data->>'disc_max','none') from settings")=='none' and (await rpc('staff_state',p_tok=wt))[D]=='10' and (await rpc('staff_state',p_tok=tok))[D]=='','with nothing set the limit is 10% for waiters and none for admins')
    s,L=await table('Table 1');ok((await close(s,51)).get('error')==D and (await bill(s,51)).get('error')==D,'₹51 off ₹500 is refused for a waiter');ok(not (await close(s,50)).get('error') and disc(s)==50,'₹50 off ₹500 is allowed')
    # the way around it: small discount, then items off
    s,L=await table('Table 1',((9,),(1,)));await bill(s,50);await edit(s,L[0],0);ok(disc(s)==5 and (await close(s,50)).get('error')==D,f'items taken off after the discount: it drops to 10% of what is left ({disc(s)})');ok(not (await close(s,5)).get('error'),'and closes with that')
    s,L=await table('Table 1',((9,),(1,)));await bill(s,50);o=int(sql(f"select order_id from order_items where id={L[0]}"));sql(f"update orders set status='ready' where id={o}");await rpc('staff_item',p_tok=wt,p_line=L[0],p_status='cancelled');await rpc('staff_order',p_tok=wt,p_order=o,p_status='served');ok((await close(s,50)).get('error')==D,'the same with an item marked not available');ok((await bill(s,50)).get('error')==D,'and its bill cannot be printed with the old discount');await close(s,5)
    # admin gives more
    s,L=await table('Table 1',((9,),(1,)));await bill(s,200,tok);ok(disc(s)==200 and not (await bill(s,200)).get('error') and (await bill(s,300)).get('error')==D,'an admin gives 40%: the waiter can use it, not go above it');await edit(s,L[1],0);ok(disc(s)==180,f'after an item comes off it stays 40% ({disc(s)})');ok(not (await close(s,180)).get('error'),'and the waiter closes the table with it')
    s,L=await table('Table 1');ok(not (await close(s,500,tok)).get('error'),'an admin has no limit')
    # the guest says they paid, on a bill whose discount got too big
    s,L=await table('Table 1',((9,),(1,)));await bill(s,50);sql(f"update order_items set status='cancelled' where id={L[0]}");sql(f"select app.recalc((select order_id from order_items where id={L[0]}))");rq=sql(f"insert into requests(session_id,table_label,guest_name,type,note,amount,pm) values('{s}','Table 1','X','paid','',1,'upi') returning id").split()[0];r=await rpc('staff_paid',p_tok=wt,p_id=int(rq),p_ok=True);ok(not r.get('error'),'a payment is still recorded when the discount is over the limit');await rpc('staff_close',p_tok=tok,p_session=s,p_method='cash',p_discount=0)
    # settings
    for v,a,c in(('0',1,0),('100',500,None),('12.5',64,63)):
        ok(not (await rpc('admin_settings',p_tok=tok,p_new={D:v})).get('error'),f'admin sets {v}%');s,L=await table('Table 1');r=await close(s,a);ok(bool(r.get('error'))==(c is not None),f'{v}%: ₹{a} off ₹500 is '+('refused' if c is not None else 'allowed'))
        if c is not None: ok(not (await close(s,c)).get('error'),f'{v}%: ₹{c} is allowed')
    for v in('150','-5','abc','10.555'):
        r=await rpc('admin_settings',p_tok=tok,p_new={D:v});ok(0<=float(sql('select app.disc_lim()'))<=100,f'{v} can never remove the limit ('+(r.get('error') or r.get('message') or 'saved, limit '+sql('select app.disc_lim()'))[:40]+')')
    ok('auth' in json.dumps(await rpc('admin_settings',p_tok='x',p_new={D:'100'})) and 'not_admin' in json.dumps(await rpc('admin_settings',p_tok=wt,p_new={D:'100'})),'a waiter cannot change the limit')
    # admin panel
    await ad.reload();await ad.click('[data-t=settings]');await ad.wait_for_selector('[name=disc_max]');await ad.fill('[name=disc_max]','');await ad.click('#save');await ad.wait_for_timeout(900);await ad.reload();await ad.click('[data-t=settings]');ok(await ad.input_value('[name=disc_max]')=='10','left empty it goes back to 10');await ad.fill('[name=disc_max]','10');await ad.click('#save');await ad.wait_for_timeout(900);ok(sql("select data->>'disc_max' from settings")=='10','admin saves 10% in Settings')
    await ad.locator('.box:has([name=disc_max])').screenshot(path=S+'lim_admin.png')
    # waiter screen
    s,L=await table('Table 2');await quiet(ph);await ph.click('.tabs [data-t=tables]');await ph.click('[data-a=table]:has-text("Table 2")');await ph.wait_for_selector('#disc');ok(await ph.input_value('#disc')=='' and await ph.locator('#dn').is_hidden(),'nothing shown until a discount is typed')
    if 'on' not in (await ph.get_attribute('[data-a=dm][data-v="%"]','class') or ''): await ph.click('[data-a=dm][data-v="%"]')
    await ph.fill('#disc','10');ok('Your limit is 10%, ₹50' in await ph.inner_text('#dn') ,'the waiter sees the limit');await ph.fill('#disc','20');ok('You can give up to 10%, which is ₹50' in await ph.inner_text('#dn') and 'err' in await ph.get_attribute('#dn','class'),'and a red note above it');ok(await ph.locator('#sq').is_hidden(),'and no payment QR for that amount');await ph.screenshot(path=S+'lim_staff.png');await ph.click('[data-a=pay][data-m=cash]');await ph.wait_for_timeout(900);ok(sql(f"select status from sessions where id='{s}'")=='open' and '20' in await ph.input_value('#disc'),'20% does not close the table');await ph.fill('#disc','10');await ph.click('[data-a=pay][data-m=cash]');await ph.wait_for_timeout(1200);ok(sql(f"select status||' '||total from sessions where id='{s}'")=='closed 450.00','10% does')
    # the counter tablet without internet
    s,L=await table('Table 3',((9,),(1,)));s4,_=await table('Table 4');await bill(s4,200,tok);await t.bring_to_front();await quiet(t);await t.click('.tabs [data-t=bills]');await t.click('[data-a=tillon]');await expect(t.locator('#tcard')).to_contain_text('This tablet is ready',timeout=40000);await t.wait_for_timeout(5500);down();await t.click('.tabs [data-t=tables]');await expect(t.locator('body')).to_contain_text('Working without internet',timeout=40000)
    async def op(l): await t.click(f'[data-a=table]:has-text("{l}")');await t.wait_for_selector('#disc')
    async def rs():
        if 'on' not in (await t.get_attribute('[data-a=dm][data-v="₹"]','class') or ''): await t.click('[data-a=dm][data-v="₹"]')
    await op('Table 3');await rs();await t.fill('#disc','60');await t.click('[data-a=pay][data-m=cash]');await expect(t.locator('#toast, .toast').first).to_contain_text('above the limit');ok(True,'offline: ₹60 off ₹500 is refused');await t.fill('#disc','50');await t.click('[data-a=tbill]');await t.click('[data-a=bedit]');await t.screenshot(path=S+'lim_off.png')
    b0=t.locator('.bl').first.locator('[data-d="-1"]')
    for _ in range(9): await b0.click()
    await t.click('#bs');await t.wait_for_timeout(700);await t.click('[data-a=back]');await t.wait_for_selector('#disc');ok(await t.input_value('#disc')=='5',f"offline: after taking items off the discount drops to ₹5 ({await t.input_value('#disc')})");await t.click('[data-a=pay][data-m=cash]');await t.wait_for_timeout(700)
    await op('Table 4');ok(await t.input_value('#disc')=='200',"offline: the admin's 40% is still there");await t.fill('#disc','250');await t.click('[data-a=pay][data-m=cash]');await t.wait_for_timeout(700);ok(await t.locator('#disc').count()==1,'offline: more than that is refused');await t.fill('#disc','200');await t.click('[data-a=pay][data-m=cash]');await t.wait_for_timeout(700)
    up();await expect(t.locator('body')).not_to_contain_text('Working without internet',timeout=60000);await t.wait_for_timeout(2500)
    ok(sql(f"select string_agg(status||' '||discount||' '||total,', ' order by discount) from sessions where id in('{s}','{s4}')")=='closed 5.00 45.00, closed 200.00 300.00','both bills arrive exactly as closed: '+sql(f"select string_agg(status||' '||discount||' '||total,', ' order by discount) from sessions where id in('{s}','{s4}')"));ok(sql('select count(*) from faults')=='0' and sql('select count(*) from app.till_ops where not ok')=='0','and no alarm: '+sql("select string_agg(title||detail,'|') from faults"))
    await b.close()
asyncio.run(main());print('FAILED' if errs else 'ALL OK',errs)
