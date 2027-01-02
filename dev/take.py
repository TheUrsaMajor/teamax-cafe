# Waiter takes an order on the waiter screen itself.
import asyncio,subprocess,json
from playwright.async_api import async_playwright,expect
S='/home/claude/teamax/build/';U='http://localhost:8787';errs=[]
exec(open('dev/bt.py').read().split('FAKE="""')[0].split('def sql')[0].split('errs=[]')[1]) if False else None
FAKE=open('dev/bt.py').read().split('FAKE="""')[1].split('"""')[0]
def sql(q): return subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True).stdout.strip()
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m)
    if not c:errs.append(m)
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome')
    async def page(w,h,fake=False,**k):
        c=await b.new_context(viewport={'width':w,'height':h},**k)
        if fake: await c.add_init_script(FAKE)
        g=await c.new_page();g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))));return g
    ad=await page(1200,900);await ad.goto(U+'/admin');await ad.fill('[name=c]','LOCAL-TEST');await ad.fill('[name=n]','Owner');await ad.fill('[name=p]','test-pass-1');await ad.click('form button');await ad.wait_for_selector('.kp')
    rpc=lambda f,**a:ad.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a]);tok=await ad.evaluate("JSON.parse(localStorage.getItem('tm:staff')).token")
    for n,r in(('TeaMax POS Tablet','waiter'),('Raja','waiter')): await rpc('admin_save_staff',p_tok=tok,p_id=None,p_name=n,p_role=r,p_secret='waiter-1')
    async def signin(g,n): await g.goto(U+'/staff');await g.fill('[name=n]',n);await g.fill('[name=p]','waiter-1');await g.click('form button');await g.wait_for_timeout(600);await g.click('.tabs [data-t=tables]')
    async def toast(g,t): await expect(g.locator('#toast')).to_contain_text(t,timeout=9000)
    tb=lambda g,l:g.locator(f'.tb:has(h3:text-is("{l}"))').click();item=lambda g,n:g.locator(f'.opx:has(.nm:text-matches("^\\\\s*{n}\\\\s*$"))').first
    async def find(g,q): await g.fill('#opq',q);await g.wait_for_timeout(80)
    I=lambda n:int(sql(f"select id from items where name='{n}' limit 1"));C=lambda l:sql(f"select code from tables where label='{l}'");last=lambda c:sql(f'select {c} from orders order by id desc limit 1')
    w=await page(1180,820);await signin(w,'Raja')
    # open and leave: nothing happens to the table
    await tb(w,'Table 1');await w.wait_for_selector('.opx');ok(len(w.context.pages)==1 and w.url.endswith('/staff') and await w.is_visible('.tabs [data-t=tables].on'),'opens inside the waiter screen, no new page');await w.screenshot(path=S+'t1.png');await w.click('[data-a=opback]');ok(sql('select count(*) from sessions')=='0' and await w.locator('.tb').count()>6,'leaving without ordering does not open the table')
    # build an order
    await tb(w,'Table 1');await find(w,'kadak');await w.click('.opx .nm');await w.click('.opx .nm');ok(await w.inner_text('.opx .step b')=='2' and '₹24' in await w.inner_text('#opo'),'one tap adds, again makes it two')
    await find(w,'max crunch');await w.click('.opx .nm');await w.wait_for_selector('#opf');ok('₹129' in await w.inner_text('#oppa'),'options sheet starts with the first choice');await w.check('#opf input[value=Chicken]');await w.check('#opf input[value=Chips]');await w.check('#opf input[value=Cheese]');await w.check('#opf input[value=Mocktail]');await w.click('[data-a=opchip]:has-text("Extra spicy")');await w.click('[data-a=oppq][data-d="1"]');ok('₹408' in await w.inner_text('#oppa'),'price follows options, add-ons and quantity');await w.screenshot(path=S+'t2.png');await w.click('#oppa');ok('₹432' in await w.inner_text('#opo .ln.t'),'total is right')
    await find(w,'');await w.click('.opc button:has-text("Burgers")');await w.locator('.opx .nm').first.click()
    if await w.locator('#opf').is_visible(): await w.click('#oppa')
    await w.locator('.opr').last.locator('[data-a=opedit]').click();await w.wait_for_selector('#opf');await w.check('#opf input[value="Extra cheese"]');await w.fill('#opnote','No onion <b>"x"</b>');await w.click('#oppa');t=await w.inner_text('#opo');ok('Extra cheese' in t and 'No onion <b>"x"</b>' in t and await w.locator('.opr').count()==3,'add-ons and a note can be added afterwards');await w.locator('.opr').nth(0).locator('[data-d="-1"]').click();ok(await w.locator('.opr b').nth(1).inner_text()=='1','quantity can be lowered')
    await w.fill('#opt','Chai first');tot=await w.inner_text('#opo .ln.t span:last-child');await w.screenshot(path=S+'t3.png')
    # survives a reload and another tab
    await w.click('.tabs [data-t=orders]');await w.click('.tabs [data-t=tables]');ok(await w.locator('.opr').count()==3,'another tab and back: still there');await w.reload();await w.click('#go');await w.click('.tabs [data-t=tables]');ok('Order not sent yet' in await w.locator('.tb:has(h3:text-is("Table 1"))').inner_text(),'after a reload the table shows an unsent order');await tb(w,'Table 1');await w.wait_for_selector('.opr');ok(await w.locator('.opr').count()==3 and await w.input_value('#opt')=='Chai first' and await w.inner_text('#opo .ln.t span:last-child')==tot,'and it is all kept')
    # another waiter's tablet must ring, the sender must not
    k=await page(820,1180);await signin(k,'TeaMax POS Tablet');ok(not await w.is_checked('#ops') and 'ring until someone accepts' in await w.inner_text('#opo'),'without a printer, orders ring the other screens');await w.click('[data-a=opsend]');await toast(w,'sent for Table 1');ok(await w.locator('.tb').count()>6 and await w.is_hidden('#alert'),'back to the tables, no alarm for the sender');await expect(k.locator('#alert .big')).to_have_text('Table 1',timeout=6000);ok('Chai first' in await k.inner_text('#alert'),'the counter tablet rings with the full order')
    ok('₹'+sql("select subtotal::int from orders")==tot and last('status||placed_by||note')=='newRaja (staff)Chai first','database total matches the screen');ok(sql("select string_agg(qty||name||variant||array_to_string(addons,'+')||note,'/' order by id) from order_items").startswith('1Kadak Chai/2Max Crunch ComboChicken, ChipsCheese+MocktailExtra spicy/1'),'items, options, add-ons and notes are right');await k.click('#alert [data-a=to]');await k.wait_for_timeout(300)
    # guests have their own cart: left alone
    j=await rpc('join_table',p_table=C('Table 1'),p_code=sql("select join_code from sessions"),p_lat=23.5316,p_lng=87.3464,p_acc=10);await rpc('cart_add',p_token=j['token'],p_item=I('Masala Chai'),p_qty=3);await w.wait_for_timeout(700);await tb(w,'Table 1');await w.click('[data-a=take]');await w.wait_for_selector('.opx');await expect(w.locator('#opn')).to_contain_text('Guests have 3 items');await find(w,'kadak');await w.click('.opx .nm');await w.click('[data-a=opsend]');await toast(w,'sent for Table 1');ok(sql('select sum(qty) from cart_items')=='3' and sql("select count(*) from order_items i join orders o on o.id=i.order_id where o.number=2")=='1' and sql('select count(*) from sessions')=='1',"the guests' cart is not sent with the waiter's order")
    await w.click('.tabs [data-t=orders]');await w.click('.tick.new [data-a=to]');await w.click('.tabs [data-t=tables]')
    # start right away
    await tb(w,'Table 2');await w.check('#ops');await find(w,'kadak');await w.click('.opx .nm');await w.click('[data-a=opsend]');await toast(w,'sent for Table 2');await w.wait_for_timeout(500);ok(last('status||handled_by||kots')=='acceptedRaja0' and await k.is_hidden('#alert'),'start right away: goes to Being made, nobody is rung');ok(sql("select string_agg(what,'|' order by id) from (select * from activity where who='Raja' order by id desc limit 3) x").count('order')>=2,'log: '+sql("select string_agg(what,'|' order by id) from (select * from activity order by id desc limit 3) x"))
    # sold out while choosing
    await tb(w,'Table 3');await find(w,'masala chai');await item(w,'Masala Chai').locator('.nm').click();await find(w,'kadak');await w.click('.opx .nm');await rpc('staff_stock',p_tok=tok,p_ids=[I('Masala Chai')],p_on=False);await w.wait_for_timeout(900);ok('No longer available' in await w.inner_text('#opo'),'an item switched off meanwhile is marked at once');await w.click('[data-a=opsend]');await toast(w,'no longer available');ok(sql("select count(*) from orders where table_label='Table 3'")=='0','nothing goes half way');r=await rpc('staff_take',p_tok=tok,p_table=3,p_session=None,p_req='test-sold-1',p_lines=[{'i':I('Kadak Chai'),'q':1},{'i':I('Masala Chai'),'q':1}]);ok(r.get('items')==['Masala Chai'] and sql("select count(*) from sessions where table_id=3")=='0','database refuses too, and opens nothing')
    await w.locator('.opr.gone [data-d="-1"]').click();await rpc('staff_stock',p_tok=tok,p_ids=[I('Masala Chai')],p_on=True)
    # connection lost, then back
    n=int(sql('select count(*) from orders'));await w.context.set_offline(True);await w.click('[data-a=opsend]');await expect(w.locator('#opn')).to_contain_text('kept here',timeout=12000);await w.context.set_offline(False);await w.click('[data-a=opsend]');await toast(w,'sent for Table 3');ok(int(sql('select count(*) from orders'))==n+1,'connection lost: kept, then sent once')
    # the answer gets lost but the order had arrived
    async def eat(route): await route.fetch();await route.abort()
    await tb(w,'Table 4');await find(w,'kadak');await w.click('.opx .nm');n=int(sql('select count(*) from orders'));await w.route('**/rpc/staff_take',eat);await w.click('[data-a=opsend]');await expect(w.locator('#opn')).to_contain_text('kept here',timeout=12000);await w.unroute('**/rpc/staff_take');await w.click('[data-a=opsend]');await toast(w,'sent for Table 4');ok(int(sql('select count(*) from orders'))==n+1,'answer lost: sending again does not double it')
    await tb(w,'Table 5');await find(w,'kadak');await w.click('.opx .nm');await w.route('**/rpc/staff_take',eat);await w.click('[data-a=opsend]');await expect(w.locator('#opn')).to_contain_text('kept here',timeout=12000);await w.unroute('**/rpc/staff_take');await find(w,'masala chai');await item(w,'Masala Chai').locator('.nm').click();await w.click('[data-a=opsend]');await expect(w.locator('#opn')).to_contain_text('already gone through');ok(int(sql('select count(*) from orders'))==n+2 and await w.locator('.opr').count()==2,'changed after a lost answer: the waiter is told, nothing vanishes');await w.locator('.opr').first.locator('[data-d="-1"]').click();await w.click('[data-a=opsend]');await toast(w,'sent for Table 5');ok(sql("select count(*) from orders where table_label='Table 5'")=='2' and sql("select count(distinct session_id) from orders where table_label='Table 5'")=='1','and the missing item goes as a second order')
    # table closed or moved while taking the order
    await tb(w,'Table 2');await w.click('[data-a=take]');await find(w,'kadak');await w.click('.opx .nm');s2=sql("select session_id from orders where table_label='Table 2' limit 1");await rpc('staff_move',p_tok=tok,p_session=s2,p_table=6);await w.wait_for_timeout(600);await w.click('[data-a=opsend]');await toast(w,'sent for Table 6');ok(last('session_id')==s2,'guests moved to another table: the order follows them')
    await tb(w,'Table 6');await w.click('[data-a=take]');await find(w,'kadak');await w.click('.opx .nm');sql("update orders set status='served',served_at=now() where session_id='%s'"%s2);await rpc('staff_close',p_tok=tok,p_session=s2,p_method='cash');await w.wait_for_timeout(800);ok('closed or changed' in await w.inner_text('#opn'),'warns when the table is closed meanwhile');n=int(sql('select count(*) from orders'));await w.click('[data-a=opsend]');await toast(w,'was not sent');ok(int(sql('select count(*) from orders'))==n and await w.locator('.opr').count()==1,'not put on a closed bill, and kept');await w.click('[data-a=opsend]');await toast(w,'sent for Table 6');ok(last('session_id')!=s2,'sending again opens the table afresh')
    # guest scans while the waiter is choosing
    sql("update orders set status='served' where table_label in('Table 4')");await rpc('staff_close',p_tok=tok,p_session=sql("select id from sessions where table_id=4 and status='open'"),p_method='cash');await w.wait_for_timeout(700);await tb(w,'Table 4');await find(w,'kadak');await w.click('.opx .nm');await rpc('join_table',p_table=C('Table 4'),p_lat=23.5316,p_lng=87.3464,p_acc=10);await w.wait_for_timeout(500);await w.click('[data-a=opsend]');await toast(w,'sent for Table 4');ok(sql("select count(*) from sessions where table_id=4 and status='open'")=='1','a guest who scans meanwhile shares the same bill')
    # two taps, two waiters at once
    r=await ad.evaluate("async([t,i])=>Promise.all([1,2,3,4].map(n=>fetch('/rest/v1/rpc/staff_take',{method:'POST',body:JSON.stringify({p_tok:t,p_table:8,p_session:null,p_req:'same-request-'+(n>2?'b':'a'),p_lines:[{i:i,q:1}]})}).then(x=>x.json())))",[tok,I('Kadak Chai')]);ok(sql("select count(*)||'/'||count(distinct session_id) from orders where req_id like 'same-request-%'")=='2/1' and sum(x['dup'] for x in r)==2,'same order sent twice counts once, two at the same moment share one bill')
    # pickup
    async def quiet(g):
        await g.wait_for_timeout(500)
        while await g.locator('#alert:not([hidden])').count(): await g.click('#alert [data-a=later]');await g.wait_for_timeout(150)
    await quiet(w)
    async def pick(): await w.click('.tb.pk');await w.wait_for_selector('.opx');await find(w,'kadak');await w.click('.opx .nm');await w.click('[data-a=opsend]');await toast(w,'sent for Pickup');await w.wait_for_timeout(400)
    await pick();await pick();ok(sql("select count(*) from sessions where solo and label like 'Pickup %'")=='2','each pickup order gets its own number')
    # rules
    g=(await rpc('join_table',p_table=C('Table 7'),p_lat=23.5316,p_lng=87.3464,p_acc=10))['token'];L=[{'i':I('Kadak Chai'),'q':1}];A=dict(p_table=int(sql("select id from tables where label='Table 7'")),p_session=None,p_req='rules-123')
    bad=[await rpc('staff_take',p_tok=t,**{**A,'p_lines':l,**x}) for t,l,x in[(g,L,{}),(tok,[],{}),(tok,[{'i':I('Kadak Chai'),'q':0}],{}),(tok,[{'i':I('Kadak Chai'),'q':21}],{}),(tok,[{'i':999999,'q':1}],{}),(tok,[{'i':I('Kadak Chai'),'q':1,'a':['Gold']}],{}),(tok,[{'i':I('Max Crunch Combo'),'v':'Veg','q':1}],{}),(tok,L,{'p_req':'x'}),(tok,L,{'p_table':9999}),(tok,{'a':1},{})]];ok(all(x.get('error') or 'auth' in str(x) for x in bad) and sql("select count(*) from orders where table_label='Table 7'")=='0','guests and wrong orders are refused')
    await rpc('staff_pause',p_tok=tok,p_on=True);ok((await rpc('staff_take',p_tok=tok,**{**A,'p_req':'paused-ok-1'},p_lines=L)).get('ok') is True,'staff can still order while guests are paused');await rpc('staff_pause',p_tok=tok,p_on=False)
    # report: one row per person
    T=sql('select app.today()');rt=await rpc('staff_take',p_tok=await k.evaluate("JSON.parse(localStorage.getItem('tm:staff')).token"),p_table=8,p_session=None,p_req='by-tablet-1',p_lines=L);r=await rpc('admin_report',p_tok=tok,p_kind='staff',p_from=T,p_to=T);N=[x['n'] for x in r['rows']];ok(rt.get('ok') is True and 'TeaMax POS Tablet' in N and not any('(staff)' in n for n in N) and next(x for x in r['rows'] if x['n']=='Raja')['k']>=8,f'staff report counts orders taken under the real name {N}')
    sql("update orders set status='accepted' where status='new'")
    # printer: slip prints on the sending device only, once
    sql("update settings set data=data||'{\"paper_mm\":\"58\"}' where id=1");x=await page(1180,820,True);await signin(x,'Raja');y=await page(1180,820,True);await signin(y,'TeaMax POS Tablet')
    for g,a in((x,0),(y,1)):
        await g.evaluate("localStorage.setItem('granted','1');localStorage.setItem('tm:printer',JSON.stringify({auto:%s,kind:'bt'}))"%('true' if a else 'false'));await g.reload();await g.click('#go');await g.click('.tabs [data-t=tables]')
        while await g.locator('#alert:not([hidden])').count(): await g.click('#alert [data-a=later]');await g.wait_for_timeout(150)
    await tb(x,'Table 9');await x.wait_for_selector('.opx');ok(await x.is_checked('#ops') and 'slip prints here' in await x.inner_text('#opo'),'with a printer, starting right away is the default');await find(x,'kadak');await x.click('.opx .nm');await x.click('[data-a=opsend]');await toast(x,'sent for Table 9');await x.wait_for_timeout(2500);ok(await x.evaluate('__p.data.length')>3000 and await y.evaluate('__p.data.length')==0 and last('kots')=='1','kitchen slip prints once, on the device that sent it')
    await x.evaluate("__p.mode='die';__p.data=[]");await tb(x,'Table 10');await find(x,'kadak');await x.click('.opx .nm');await x.click('[data-a=opsend]');await expect(x.locator('#toast')).to_contain_text('did not print',timeout=12000);await y.wait_for_timeout(3000);ok(last('kots||status')=='1accepted' and 3000<await y.evaluate('__p.data.length')<45000,'printer fails here: said clearly, and the other printing device prints it once')
    await y.close();await x.evaluate("__p.mode='die';__p.data=[]");sql("update orders set status='served',served_at=now() where table_label='Table 10'");await rpc('staff_close',p_tok=tok,p_session=sql("select session_id from orders where table_label='Table 10' order by id desc limit 1"),p_method='cash');await x.wait_for_timeout(800);await tb(x,'Table 10');await find(x,'kadak');await x.click('.opx .nm');await x.click('[data-a=opsend]');await expect(x.locator('#toast')).to_contain_text('did not print',timeout=12000);await x.wait_for_timeout(500);ok(last('kots||status')=='0accepted','no other printer: order still in Being made, and the next slip is not marked as a copy')
    # phone
    sql("update orders set status='accepted' where status='new'")
    m=await page(360,720,has_touch=True);await signin(m,'Raja')
    while await m.locator('#alert:not([hidden])').count(): await m.click('#alert [data-a=later]');await m.wait_for_timeout(150)
    await tb(m,'TSL 3');await m.wait_for_selector('.opx');ok(await m.locator('[data-a=opsee]').count()==0 and await m.is_visible('.opb [data-a=browse]'),'phone: no bar until something is picked');await m.click('.opc button:has-text("Chai")');await m.locator('.opx .nm').nth(0).tap();await m.locator('.opx .nm').nth(1).tap();await m.screenshot(path=S+'t4.png');await m.click('[data-a=opsee]');await m.wait_for_timeout(350);await m.screenshot(path=S+'t5.png');await m.locator('.opr [data-a=opedit]').first.click();await m.fill('#opnote','Less hot');await m.click('#oppa');await m.wait_for_timeout(200);ok('Less hot' in await m.inner_text('#sheet') and await m.evaluate('document.documentElement.scrollWidth')<=360,'phone: check, change and come back to the order');await m.click('#sheet [data-a=opsend]');await toast(m,'sent for TSL 3');ok(await m.evaluate("!document.querySelector('#sheet').classList.contains('on')"),'phone: sent, sheet closes')
    sql("update orders set status='accepted' where status='new'")
    h=await page(820,1180);await signin(h,'Raja')
    while await h.locator('#alert:not([hidden])').count(): await h.click('#alert [data-a=later]');await h.wait_for_timeout(150)
    await tb(h,'TSL 4');await h.wait_for_selector('.opx');await h.click('.opc button:has-text("Chai")');await h.locator('.opx .nm').nth(2).click();await h.screenshot(path=S+'t6.png');ok(await h.evaluate('document.documentElement.scrollWidth')<=820,'upright tablet fits');await h.set_viewport_size({'width':1180,'height':820});await h.wait_for_timeout(300);ok(await h.is_visible('#opo [data-a=opsend]') and await h.locator('[data-a=opsend]').count()==1,'turning the tablet keeps the order')
    sql("update orders set status='accepted' where status='new'")
    # an alert in the middle of an order
    await h.evaluate('1');j=await rpc('join_table',p_table=C('Table 3'),p_code=sql("select join_code from sessions where table_id=3 and status='open'"),p_lat=23.5316,p_lng=87.3464,p_acc=10);await rpc('cart_add',p_token=j['token'],p_item=I('Kadak Chai'));await rpc('place_order',p_token=j['token'],p_req='alert1');await expect(h.locator('#alert')).to_be_visible(timeout=6000);await h.locator('#alert [data-a=to]').first.click();await h.wait_for_timeout(500);ok(await h.locator('.opr').count()==1,'a guest order can be accepted in the middle, the draft stays')
    # names longer than 12 letters, like the cafe's own tablet
    for nm,tbl in (('TeaMax POS Tablet','TSL 2'),('Ujan Roy Sarkar','Table 7'),('Maximiliana Fernandes','TSL 1')):
      sql("update orders set status='accepted' where status='new'");sql(f"insert into staff(name,secret_hash,role) select '{nm}',secret_hash,'waiter' from staff where name='Raja'")
      was=int(sql(f"select count(*) from orders where table_label='{tbl}' and placed_by like '{nm[:12]}%'"));z=await page(1180,820);await signin(z,nm)
      for k in (1,2):
        if k==2: await z.click('.tabs [data-t=tables]');await z.wait_for_timeout(300)
        await tb(z,tbl);await z.wait_for_timeout(400)
        if await z.locator('[data-a=take]:visible').count(): await z.click('[data-a=take]:visible')
        await z.wait_for_selector('.opx');await find(z,'kadak');await z.click('.opx .nm');await z.click('[data-a=opsend]');await toast(z,'sent for '+tbl);await z.wait_for_timeout(900)
      sid=sql("select session_id from orders order by id desc limit 1")
      n12=nm[:12];got=(last('placed_by'),sql(f"select count(*) from guests where session_id='{sid}' and name like '{n12}%'"),sql(f"select count(*) from orders where session_id='{sid}' and placed_by like '{n12}%'"),sql("select who from activity where area='order' and what like 'placed%' order by id desc limit 1"))
      ok(got==(nm[:14]+' (staff)','1',str(was+2),nm),'long name: '+nm+' sends two orders, one guest row, right name in the log '+str(got))
      await z.close()
    await b.close()
  print('ERRORS',errs)
asyncio.run(main())
