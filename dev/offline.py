# The counter tablet with the connection cut for real: the server is stopped while it works, reloads and bills.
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
    # a guest table with one served order from before the drop
    g=(await rpc('join_table',p_table=C('Table 1'),p_lat=23.5316,p_lng=87.3464,p_acc=10))['token'];await rpc('cart_add',p_token=g,p_item=I('Masala Chai'),p_variant='',p_qty=2,p_addons=[]);await rpc('place_order',p_token=g,p_req='g1',p_note='');oid=int(sql('select max(id) from orders'))
    for s in('accepted','ready','served'): await rpc('staff_order',p_tok=tok,p_order=oid,p_status=s)
    await expect(t.locator('#alert')).to_be_hidden();await t.click('.tabs [data-t=bills]');await t.screenshot(path=S+'o0.png',full_page=True);await t.click('[data-a=tillon]');await expect(t.locator('#tcard')).to_contain_text('This tablet is ready',timeout=40000);ok(True,'one tap makes it the counter till, and it says when it is ready');await t.screenshot(path=S+'o1.png',full_page=True)
    t2=await tc.new_page();await t2.goto(U+'/staff');await t2.click('#go');await expect(t2.locator('#strip')).to_contain_text('already open in another tab');ok(True,'a second tab on the tablet stays out of it');await t2.close()
    await t.wait_for_timeout(600);ok(sql("select count(*) from app.tills where active and not away")=='1','still marked as open')
    tab=lambda l:t.locator(f'.tb:has(h3:text-is("{l}"))').first;tx=lambda s='#strip':t.inner_text(s)
    async def take(l,*items,send=True):
        await t.click('.tabs [data-t=tables]');await tab(l).click()
        if await t.locator('#sheet.on .tbl [data-a=take]').count(): await t.click('#sheet.on .tbl [data-a=take]')
        await t.wait_for_selector('.opx')
        for n,q in items:
            await t.fill('#opq',n);r=t.locator(f'.opx:has(.nm:text-matches("{n}$"))').first;await r.locator('.add').click()
            for _ in range(q-1): await r.locator('[data-a=opplus]').click()
        if send: await t.click('[data-a=opsend]');await expect(t.locator('#toast')).to_contain_text('sent for')
    async def serve(l):
        await t.click('.tabs [data-t=orders]')
        for _ in range(6):
            x=t.locator(f'.tick:has(h3:text-is("{l}")) .ft [data-a=to]:not([data-u])').first
            if not await x.count(): break
            await x.click();await t.wait_for_timeout(200)
    # ---- the plug is pulled
    await t.click('.tabs [data-t=tables]');down();t0=time.time();await take('Table 2',('Kadak Chai',3));ok('Working without internet' in await tx(),f'the order taken at the moment of the drop goes through on the tablet ({time.time()-t0:.0f}s)');await t.screenshot(path=S+'o2.png')
    n0=await t.evaluate("JSON.parse(localStorage.getItem('tm:draft')||'{}')");ok(n0=={},'its draft is cleared')
    await serve('Table 2');await t.click('.tabs [data-t=tables]');ok('₹36' in await tab('Table 2').inner_text() and '₹40' in await tab('Table 1').inner_text(),'tables from before and after the drop are both there')
    # ---- the tablet restarts with no server at all
    await t.close();t=await page(tc);await t.goto(U+'/staff');await t.click('#go');await expect(t.locator('#strip')).to_contain_text('Working without internet');await t.click('.tabs [data-t=tables]');ok('₹36' in await tab('Table 2').inner_text(),'closed and opened again without internet: page opens, nothing lost');ok(await t.evaluate("document.fonts.check('16px Outfit')"),'with its fonts');await t.screenshot(path=S+'o3.png')
    # bill, QR, payment
    await tab('Table 2').click();await t.click('[data-a=payqr]');await expect(t.locator('.pq svg.qr')).to_be_visible();ok(True,'UPI QR works');await t.click('[data-a=back]');await t.click('[data-a=tbill]');await t.click('[data-a=bprint]');await expect(t.locator('.bil h2').first).to_contain_text('T-101');ok('11111111111111' in await t.inner_text('.pv') and '36.00' in await t.inner_text('.pv'),'the bill prints complete, with its own number');await t.screenshot(path=S+'o4.png');await t.click('[data-a=back]');await t.click('.pay [data-m=cash]');await expect(t.locator('#toast')).to_contain_text('Table closed');ok('Free' in await tab('Table 2').inner_text(),'closed with cash')
    # the table from before: add to it, change a quantity, split the payment with a discount
    await take('Table 1',('Kadak Chai',5),('Elaichi Chai',1));await serve('Table 1');await t.click('.tabs [data-t=tables]');await tab('Table 1').click();await t.click('[data-a=tbill]');await t.click('[data-a=bedit]');await t.locator('.bl:has-text("Kadak Chai") [data-d="-1"]').click();await t.click('#bs');await expect(t.locator('.bil')).to_contain_text('103');await t.click('[data-a=back]')
    await t.click('[data-v="₹"]') if await t.locator('[data-v="₹"]:not(.on)').count() else None;await t.fill('#disc','3');ok(await t.inner_text('#tt')=='₹100','discount');await t.click('#askp [data-a=split]');await t.fill('#py-cash','40');await t.click('[data-a=rest][data-m=upi]');await t.click('#bs');await expect(t.locator('#toast')).to_contain_text('Table closed')
    # a pickup, an order with options, a cancelled one, a table left open, one to pay later
    await take('Pickup' if await t.locator('.tb.pk h3').count()==0 else await t.locator('.tb.pk h3').first.inner_text(),('Lemon Tea',1));await t.click('.tabs [data-t=orders]');lb=(await t.locator('.tick h3').first.inner_text());ok('70' in lb,f'a pickup gets a number ({lb})');await t.locator('.tick .ft [data-a=to]').first.click();await t.wait_for_timeout(300);await t.locator('.tick .ft [data-a=table]').first.click();await t.click('.pay [data-m=upi]');await expect(t.locator('#toast')).to_contain_text('handed over')
    await t.click('.tabs [data-t=tables]');await tab('Table 3').click();await t.fill('#opq','classic burger');await t.locator('.opx .add').first.click();await t.check('#opf input[value=Chicken]');await t.check('#opf input[value="Extra cheese"]');await t.fill('#opnote','No onion');await t.click('#oppa');await t.click('[data-a=opsend]');await expect(t.locator('#toast')).to_contain_text('sent for Table 3')
    await take('Table 4',('Green Tea',1));await t.click('.tabs [data-t=orders]');await t.locator('.tick:has(h3:text-is("Table 4")) [data-a=reject]').click();await t.click('[data-a=rej]');await t.wait_for_timeout(300);await t.click('.tabs [data-t=tables]');await tab('Table 4').click();await t.click('[data-a=pay][data-m=empty]');await expect(t.locator('#toast')).to_contain_text('Table closed')
    await take('Table 5',('Rose Chai',2));await serve('Table 5');await t.click('.tabs [data-t=tables]');await tab('Table 5').click();await t.click('[data-a=nopay]');await t.click('[data-k=""]');await t.fill('#nr','Amit 98300');await t.click('#bs');await expect(t.locator('#toast')).to_contain_text('Table closed')
    # what must wait says so
    await t.click('.tabs [data-t=menu]');await expect(t.locator('#sl')).to_contain_text('needs the internet');await t.click('.tabs [data-t=tables]');await tab('Table 3').click();await t.click('[data-a=mv]');ok('needs the internet' in await t.inner_text('#toast'),'things that must wait say so');await t.click('#sheet [data-a=close]');await t.click('[data-a=out]');ok('Stay signed in' in await t.inner_text('#toast'),'no signing out with unsent work')
    await t.click('.tabs [data-t=bills]');await t.wait_for_timeout(500);v=await t.inner_text('#v');ok(all(x in v for x in('Bill T-101','Bill T-102','Bill T-103','Bill T-104','Amit 98300')),'bills made offline are listed');await t.screenshot(path=S+'o5.png',full_page=True);await t.locator('.bi:has-text("Bill T-102")').click();ok('Made without internet' in await t.inner_text('.bil') and await t.locator('[data-a=bprint]').count()==1,'and can be printed again');await t.click('#sheet [data-a=close]')
    await t.click('[data-a=tillsee]');await t.wait_for_timeout(300);await t.screenshot(path=S+'o6.png');ok('Order 701, Table 2: 3 Kadak Chai' in await t.inner_text('.toff'),'details list what is saved');await t.click('#sheet [data-a=close]')
    unsent=await t.evaluate("""()=>new Promise(ok=>{const q=indexedDB.open('teamax-till',1);q.onsuccess=()=>{const r=q.result.transaction('ops').objectStore('ops').count();r.onsuccess=()=>{ok(r.result);q.result.close()}}})""");ok(unsent>=15,f'{unsent} actions on the tablet')
    # ---- it comes back, badly: answers get lost twice while sending
    lost=[0]
    async def lose(route):
        if lost[0]<2: lost[0]+=1;await route.fetch();await route.abort()
        else: await route.continue_()
    await t.route('**/rpc/till_sync',lose);up();await expect(t.locator('#strip')).not_to_contain_text('Working without internet',timeout=60000);await expect(t.locator('#strip')).not_to_contain_text('Internet is back',timeout=60000);ok(lost[0]==2,'the connection broke twice while sending');await t.unroute('**/rpc/till_sync')
    await t.wait_for_timeout(1500);B=json.loads(sql("select jsonb_agg(jsonb_build_object('no',bill_no,'m',pay_method,'t',total,'p',app.pays_text(pays),'d',discount,'sub',app.sub(id)) order by bill_no) from sessions where bill_no>100000"));print(B)
    ok([(x['no'],x['m'],float(x['t'])) for x in B]==[(100101,'cash',36),(100102,'split',100),(100103,'upi',20),(100104,'unpaid',50)] and all(float(x['sub'])-float(x['d'])==float(x['t']) for x in B),'all four bills arrived once, to the rupee')
    ok(sql("select string_agg(number||':'||status,' ' order by number) from orders where number>700")=='701:served 702:served 703:served 704:accepted 705:cancelled 706:served','every order once, with its state');ok(sql("select name||variant||addons::text||i.note||price from order_items i join orders o on o.id=i.order_id where number=704").startswith('Classic BurgerChicken{"Extra cheese"}No onion'),'options and notes too')
    ok(sql("select count(*) from faults")=='0' and sql("select count(*) from app.till_ops where not ok")=='0','nothing was refused and nothing needs a look')
    await t.click('.tabs [data-t=tables]');await expect(tab('Table 3')).to_contain_text('₹');ok('Free' in await tab('Table 1').inner_text(),'the tablet shows the same as the database');await expect(t.locator('#strip')).to_contain_text('Cafe code');left=await t.evaluate("""()=>new Promise(ok=>{const q=indexedDB.open('teamax-till',1);q.onsuccess=()=>{const r=q.result.transaction('ops').objectStore('ops').count();r.onsuccess=()=>{ok(r.result);q.result.close()}}})""");ok(left==0,'nothing left to send')
    # ---- answers lost exactly at Send and at Close
    kill=[]
    async def eat(route): kill.append(1);await route.fetch();await route.abort()
    async def dead(route): await route.abort()
    k=sql('select count(*) from orders');await t.route('**/rpc/staff_take',eat);await t.route('**/rpc/till_*',dead);await take('Table 2',('Kadak Chai',2));ok(len(kill)==1 and int(sql('select count(*) from orders'))==int(k)+1,'the order arrived, only the answer was lost');await serve('Table 2');await t.unroute('**/rpc/till_*');await t.unroute('**/rpc/staff_take');await expect(t.locator('#strip')).to_contain_text('Cafe code',timeout=30000);await t.wait_for_timeout(500);ok(int(sql('select count(*) from orders'))==int(k)+1 and sql("select status from orders order by id desc limit 1")=='served','not doubled after syncing')
    await t.route('**/rpc/staff_close',eat);await t.route('**/rpc/till_*',dead);await t.click('.tabs [data-t=tables]');await tab('Table 2').click();await t.click('.pay [data-m=upi]');await expect(t.locator('#toast')).to_contain_text('Table closed');n=sql("select count(*) from sessions where status='closed'");await t.unroute('**/rpc/till_*');await t.unroute('**/rpc/staff_close');await expect(t.locator('#strip')).to_contain_text('Cafe code',timeout=30000);await t.wait_for_timeout(500);ok(sql("select count(*) from sessions where status='closed'")==n and sql("select total||pay_method from sessions where status='closed' order by closed_at desc limit 1")=='24.00upi' and sql('select count(*) from faults')=='0','the same with a payment: counted once')
    # working on while it is sending
    down();await take('Table 6',('Kadak Chai',1));await serve('Table 6')
    async def slow(route): await asyncio.sleep(1.5);await route.continue_()
    await t.route('**/rpc/till_*',slow);up();await expect(t.locator('#strip')).to_contain_text('Internet is back',timeout=30000);await take('Table 6',('Lemon Tea',1));await serve('Table 6');await expect(t.locator('#strip')).to_contain_text('Cafe code',timeout=40000);await t.unroute('**/rpc/till_*');await t.wait_for_timeout(600);ok(sql(f"select count(*)||' '||sum(subtotal)||' '||min(status) from orders where session_id=(select id from sessions where status='open' and table_id=(select id from tables where label='Table 6'))")=='2 32.00 served','orders taken while it was sending arrive too')
    # signed out by the admin meanwhile
    down();await take('Table 5',('Kadak Chai',1));sql("delete from staff_sessions where staff_id=(select id from staff where name='Raja')");up();await expect(t.locator('#strip')).to_contain_text('Sign in again',timeout=30000);await t.screenshot(path=S+'o7.png');await take('Table 5',('Kadak Chai',1));await t.click('[data-a=tillin]');await t.fill('[name=n]','Raja');await t.fill('[name=p]','waiter-1');await t.click('form button');await expect(t.locator('#strip')).to_contain_text('Cafe code',timeout=40000);await t.wait_for_timeout(500);ok(sql("select count(*) from orders where session_id=(select id from sessions where status='open' and table_id=(select id from tables where label='Table 5'))")=='2','signed out meanwhile: after signing in everything is sent')
    # ---- the others
    down();up();sql("update app.tills set seen=now()-interval '90 sec' where active");await t.evaluate('0');await t.route('**/rpc/till_*',dead);sql("update app.tills set seen=now()-interval '90 sec' where active");sql('select app.escalate()');await ph.bring_to_front();await ph.reload();await ph.click('#go');await expect(ph.locator('#strip')).to_contain_text('has had no internet since');await ph.wait_for_timeout(300);await ph.screenshot(path=S+'o8.png')
    q=await page(await ctx(360,740,has_touch=True));await q.goto(U+'/?t='+C('Table 2'));await expect(q.locator('#note')).to_contain_text('order with our staff');await q.click('[data-a=join]');await q.wait_for_timeout(900);await q.locator('.it:has(h3:text-is("Kadak Chai")) .add').click();await q.click('#cartbar button');ok(await q.is_disabled('[data-a=place]') and 'order with our staff' in await q.inner_text('[data-a=place]'),'a guest is asked to order with staff, the cart is kept');await q.screenshot(path=S+'o9.png')
    await ph.click('[data-a=tillfree]');await ph.click('[data-a=tillfree]');await expect(q.locator('[data-a=place]')).to_be_enabled(timeout=15000);ok(True,'"switched off" lets guests order again, without a reload');await t.unroute('**/rpc/till_*')
    # ---- a screen that breaks tells the admin
    await ph.evaluate("()=>{const s=document.createElement('script');s.src='/staff.js?boom';setTimeout(()=>{const e=new Error('Test fault 123');e.stack='Error: Test fault 123 at x ('+location.origin+'/staff.js:1:1)';window.dispatchEvent(new ErrorEvent('error',{message:'Test fault 123',filename:location.origin+'/staff.js',error:e}))},10)}");await expect(ph.locator('#brk')).to_be_visible();await expect(ad.locator('#late')).to_contain_text('needs a look',timeout=25000);await ad.click('[data-a=probs]');await expect(ad.locator('.probs')).to_contain_text('Sonam');await ad.screenshot(path=S+'o10.png');await ad.click('[data-a=pseen]');await expect(ad.locator('.probs')).to_contain_text('Nothing right now');ok(True,'a broken screen shows up in Admin and can be ticked off')
    await t.bring_to_front();await expect(t.locator('#strip')).to_contain_text('Cafe code',timeout=30000);await t.click('.tabs [data-t=bills]');await t.click('[data-a=tilloff]');await t.click('[data-a=tilloff]');await expect(t.locator('#tcard')).to_contain_text('Make this the counter till');ok(sql('select count(*) from app.tills where active')=='0','turned off')
    ok(sql("select bool_and(total=sub-discount) from (select total,discount,app.sub(id) sub from sessions where status='closed' and closed_by<>'auto') x")=='t','every closed bill adds up')
    await b.close()
  print('ERRORS',errs);down()
asyncio.run(main())
