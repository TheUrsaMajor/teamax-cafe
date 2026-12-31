# Name and number for the bill: guest prompt, who can see it, staff copy, settings, clean-up.
import asyncio,subprocess
from playwright.async_api import async_playwright,expect
S='/home/claude/teamax/build/';U='http://localhost:8787';errs=[]
def sql(q): return subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True).stdout.strip()
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m)
    if not c:errs.append(m)
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome')
    async def page(w,h):
        c=await b.new_context(viewport={'width':w,'height':h},geolocation={'latitude':23.5316,'longitude':87.3464},permissions=['geolocation','clipboard-read','clipboard-write']);g=await c.new_page();g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))));return g
    ad=await page(1200,850);await ad.goto(U+'/admin');await ad.fill('[name=c]','LOCAL-TEST');await ad.fill('[name=n]','Owner');await ad.fill('[name=p]','test-pass-1');await ad.click('form button');await ad.wait_for_selector('.kp')
    rpc=lambda f,**a:ad.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a])
    tok=await ad.evaluate("JSON.parse(localStorage.getItem('tm:staff')).token")
    code=lambda l:sql(f"select code from tables where label='{l}'")
    ok(sql("select string_agg(coalesce(app.mobile(x),'NULL'),',' order by o) from unnest(array['98765 43210','+91 98765-43210','09876543210','00919876543210','9198765432','12345','','5876543210','919876543210']) with ordinality t(x,o)")=='9876543210,9876543210,9876543210,9876543210,9198765432,NULL,,NULL,9876543210','numbers read however they are typed')
    async def fill(g,l,item):
        await g.goto(f'{U}/?t={code(l)}');await g.click('[data-a=join]');await g.wait_for_timeout(700);await add(g,item)
    async def add(g,item): await g.locator(f'.it:has(h3:text-is("{item}")) .add').click();await g.wait_for_timeout(350)
    await ad.click('.tabs [data-t=settings]');await ad.select_option('[name=ask_details]','phone');await ad.click('#save');await expect(ad.locator('#dirty')).to_have_text('All changes saved')
    w=await page(1180,820);await w.goto(U+'/staff');await w.fill('[name=n]','Owner');await w.fill('[name=p]','test-pass-1');await w.click('form button');await expect(w.locator('#strip b')).to_be_visible()
    async def quiet():
        while await w.locator('#alert:not([hidden])').count(): await w.click('#alert [data-a=later]');await w.wait_for_timeout(150)
    # the prompt
    g=await page(360,740);await fill(g,'Table 1','Kadak Chai');await g.click('#cartbar button');await g.fill('#onote','Chai first please');await g.click('[data-a=place]')
    await expect(g.get_by_text('Who is this order for?')).to_be_visible();ok(sql('select count(*) from orders')=='0','nothing is sent before the name step');await g.wait_for_timeout(300);await g.screenshot(path=S+'d1.png')
    ok('to prepare a proper bill' in await g.inner_text('.why'),'says why the details are collected');ok(await g.evaluate("document.activeElement.name")=='n','cursor starts in the name box');await g.click('#df .go');ok('enter your name' in await g.inner_text('#de'),'name is needed')
    await g.fill('[name=n]','Rahul  Sen');await g.fill('[name=p]','12345');await g.click('#df .go');ok("doesn't look right" in await g.inner_text('#de') and sql('select count(*) from orders')=='0','a wrong number is caught');await g.screenshot(path=S+'d2.png')
    await g.click('#df [data-a=cart]');ok(await g.input_value('#onote')=='Chai first please','going back keeps the instructions');await g.click('[data-a=place]')
    await g.fill('[name=n]','Rahul Sen');await g.fill('[name=p]','+91 98765 43210');await g.press('[name=p]','Enter');await expect(g.locator('.ord')).to_have_count(1)
    ok(sql("select cust_name||'/'||cust_phone from sessions")=='Rahul Sen/9876543210' and sql("select placed_by||'/'||note from orders")=='Rahul Sen/Chai first please','one tap saves the details and sends the order')
    # waiter
    await expect(w.locator('#alert .cu')).to_contain_text('Rahul Sen');ok('98765 43210' in await w.inner_text('#alert .cu'),'name and number on the new order alert');await w.screenshot(path=S+'d3.png')
    await w.click('#alert .cu button');ok(await w.evaluate('navigator.clipboard.readText()')=='9876543210','one tap copies the number');await w.wait_for_timeout(500);await w.click('#alert [data-a=to]');await w.wait_for_timeout(500)
    ok('Rahul Sen' in await w.inner_text('.tick .cu'),'name on the order ticket');await w.screenshot(path=S+'d4.png')
    await w.click('.tabs [data-t=tables]');await w.locator('.tb:has(h3:text-is("Table 1"))').click();await w.wait_for_timeout(400);await w.screenshot(path=S+'d5.png')
    await w.locator('.cr [data-a=copy]').first.click();ok(await w.evaluate('navigator.clipboard.readText()')=='Rahul Sen','name copies from the table bill');ok(await w.locator('.cr a[href="tel:+919876543210"]').count()==1,'call button')
    # second order in the same visit, and a friend at the table
    await g.click('#sheet [data-a=close]');await g.wait_for_timeout(300);await add(g,'Kadak Chai');await g.click('#cartbar button');ok('Bill for Rahul Sen, mobile number added' in await g.inner_text('.cart'),'cart shows whose bill it is');await g.wait_for_timeout(250);await g.screenshot(path=S+'d6.png');await g.click('[data-a=place]');await expect(g.locator('.ord')).to_have_count(2);ok(True,'second order is not asked again');await w.wait_for_timeout(500);await quiet()
    f=await page(390,800);jc=sql("select join_code from sessions where status='open'");await f.goto(f"{U}/?t={code('Table 1')}&c={jc}");await f.wait_for_timeout(500)
    if await f.locator('[data-a=join]').count(): await f.click('[data-a=join]')
    await f.wait_for_timeout(900);ft=await f.evaluate("Object.values(localStorage).map(x=>{try{return JSON.parse(x)}catch(e){}}).find(x=>typeof x=='string'&&x.length>30)")
    st=str(await rpc('guest_state',p_token=ft));ok('Rahul Sen' in st and '98765' not in st,"friends at the table never receive the number");ok('98765' not in str(await rpc('get_menu')) and sql("select count(*) from activity where what like '%98765%'")=='0','number is not in the menu data or the log')
    ok(sql("select count(*) from activity where what like 'gave the name for the bill: Rahul Sen, with a mobile number'")=='1','log says a number was given, not what it is')
    r=await rpc('staff_details',p_tok=ft,p_session=sql("select id from sessions limit 1"),p_name='X');ok(r=={'error':'auth'} or 'auth' in str(r),'guests cannot use the staff function')
    # change from the cart: leaving the number empty keeps it
    await g.click('#sheet [data-a=close]');await g.wait_for_timeout(300);await add(g,'Kadak Chai');await g.click('#cartbar button');await g.click('[data-a=details]');ok(await g.get_attribute('[name=p]','placeholder')=='Already added' and await g.input_value('[name=p]')=='','the saved number is not shown back');await g.fill('[name=n]','R Sen');await g.click('#df .go');await g.wait_for_timeout(500);ok(sql("select cust_name||cust_phone from sessions")=='R Sen9876543210' and sql('select count(*) from orders')=='2','changing the name keeps the number and does not send the order')
    # next visit: filled in already; no number given
    await g.click('[data-a=place]');await g.wait_for_timeout(600);await quiet();sid=sql('select id from sessions limit 1')
    for o in sql("select string_agg(id::text,',') from orders").split(','):
        for s in ('accepted','ready','served'): await rpc('staff_order',p_tok=tok,p_order=int(o),p_status=s)
    await rpc('staff_close',p_tok=tok,p_session=sid,p_method='cash',p_discount=0);await expect(g.get_by_text('Thank you for coming!')).to_be_visible();await g.click('[data-a=done]');await g.wait_for_timeout(500)
    await fill(g,'Table 2','Kadak Chai');await g.click('#cartbar button');await g.click('[data-a=place]');ok(await g.input_value('[name=n]')=='R Sen' and await g.input_value('[name=p]')=='9876543210','next visit is already filled in');await g.fill('[name=p]','');await g.click('#df .go');await expect(g.locator('.ord')).to_have_count(1);ok(sql("select cust_phone is null from sessions where status='open'")=='t','the number can be left out')
    await expect(w.locator('#alert .cu')).to_contain_text('R Sen');await w.wait_for_timeout(700);ok('Table 2' in await w.inner_text('#alert') and await w.locator('#alert .cu button').count()==0,'no number, no copy button');await w.click('#alert [data-a=to]');await w.wait_for_timeout(500)
    # waiter adds it
    await w.evaluate("document.querySelector('#sheet .panel [data-a=close]')&&document.querySelector('#sheet .panel [data-a=close]').click()");await w.wait_for_timeout(300);await w.locator('.tb:has(h3:text-is("Table 2"))').click();await w.click('[data-a=cust]');await w.fill('#cuf [name=p]','123');await w.click('#cuf .btn');await w.wait_for_timeout(300);ok('10 digit' in await w.inner_text('#ce'),'waiter form checks the number');await w.fill('#cuf [name=p]','9123456780');await w.click('#cuf .btn');await w.wait_for_timeout(500);ok('91234 56780' in await w.inner_text('.tbl'),'waiter can add a number')
    # a waiter taking an order is not asked
    await w.click('#sheet [data-a=close]');await w.wait_for_timeout(300);await w.locator('.tb:has(h3:text-is("Table 3"))').click()
    async with w.context.expect_page() as pi: await w.click('[data-a=take]')
    s=await pi.value;await s.wait_for_timeout(900);await add(s,'Kadak Chai');await s.click('#cartbar button');await s.click('[data-a=place]');await expect(s.locator('.ord')).to_have_count(1);ok(True,'orders taken by a waiter skip the question')
    # pickup, and old page that never asks
    P=await page(390,800);await fill(P,sql("select label from tables where kind='pickup' limit 1"),'Lemon Tea');await P.click('#cartbar button');await P.click('[data-a=place]');await P.fill('[name=n]','Mita <b>"D\'S"</b>');await P.click('#df .go');await expect(P.locator('.ord')).to_have_count(1);await w.wait_for_timeout(600);ok('Mita <b>"D\'S"</b>' in await w.inner_text('#alert'),'pickup is asked too, odd names are safe');await quiet()
    j=await rpc('join_table',p_table=code('Table 4'),p_lat=23.5316,p_lng=87.3464,p_acc=10);kid=int(sql("select id from items where name='Kadak Chai'"));await rpc('cart_add',p_token=j['token'],p_item=kid);ok((await rpc('place_order',p_token=j['token'],p_req='z')).get('error')=='details','database refuses an order without a name')
    # name only, then off
    await rpc('admin_settings',p_tok=tok,p_new={'ask_details':'name'});h=await page(390,800);await fill(h,'Table 5','Kadak Chai');await h.click('#cartbar button');await h.click('[data-a=place]');ok(await h.locator('[name=p]').count()==0 and await h.locator('[name=n]').count()==1,'name only setting');await rpc('admin_settings',p_tok=tok,p_new={'ask_details':'off'});await h.reload();await h.wait_for_timeout(900);await h.click('#cartbar button');await h.click('[data-a=place]');await expect(h.locator('.ord')).to_have_count(1);ok(True,'can be switched off')
    # admin
    await ad.click('.tabs [data-t=orders]');await ad.wait_for_timeout(500);await ad.locator('.od:has-text("Table 2") summary').first.click();ok('91234 56780' in await ad.inner_text('.od[open]'),'admin order details');await ad.screenshot(path=S+'d7.png')
    async with ad.expect_download() as dl: await ad.click('[data-a=csv]')
    t=open(await (await dl.value).path()).read();ok('"Customer","Mobile"' in t and '"9123456780"' in t,'spreadsheet has name and number')
    # clean-up
    sql("update sessions set closed_at=now()-interval '31 days' where id='%s'"%sid);await rpc('join_table',p_table=code('Table 6'),p_lat=23.5316,p_lng=87.3464,p_acc=10);ok(sql("select cust_phone is null and cust_name='R Sen' from sessions where id='%s'"%sid)=='t' and sql("select count(*) from sessions where cust_phone='9123456780'")=='1','numbers older than 30 days are wiped, newer ones kept')
    await b.close()
  print('ERRORS',errs)
asyncio.run(main())
