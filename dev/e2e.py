import asyncio,subprocess,sys
from playwright.async_api import async_playwright,expect
def sql(q): return subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True).stdout.strip()
U='http://localhost:8787';errs=[]
IN={'latitude':23.5316,'longitude':87.3464,'accuracy':20};OUT={'latitude':23.55,'longitude':87.30,'accuracy':20}
n=0
def ok(c,m):
    global n;n+=1;print(('PASS ' if c else 'FAIL ')+m);
    if not c:errs.append(m)
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome')
    async def phone(geo=IN,w=360,h=740,perm=True):
        c=await b.new_context(viewport={'width':w,'height':h},device_scale_factor=1.5,geolocation=geo,permissions=['geolocation'] if perm else [])
        g=await c.new_page();g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))));return g
    vis=lambda g,t:expect(g.get_by_text(t).first).to_be_visible(timeout=6000)
    # admin first-time setup
    ad=await phone(w=1200,h=850);await ad.goto(U+'/admin');await ad.fill('[name=c]','WRONG');await ad.fill('[name=n]','Owner');await ad.fill('[name=p]','test-pass-1');await ad.click('form button');await vis(ad,"setup code isn't right");ok(True,'wrong setup code refused')
    await ad.fill('[name=c]','LOCAL-TEST');await ad.click('form button');await vis(ad,'Order value');ok(True,'admin created')
    await ad.click('[data-t=team]');await ad.click('[data-a=person]');await ad.fill('#pf [name=n]','Ravi');await ad.fill('#pf [name=p]','246810');await ad.click('#save');await vis(ad,'Waiter: orders');ok(True,'waiter login added')
    await ad.wait_for_timeout(500);await ad.click('[data-t=tables]');await ad.wait_for_timeout(700);await ad.screenshot(path='/home/claude/teamax/build/a_tables.png')
    # waiter
    w=await phone(w=1100,h=760);await w.goto(U+'/staff');await w.fill('[name=n]','ravi');await w.fill('[name=p]','000000');await w.click('form button');await vis(w,"don't match");await w.fill('[name=p]','246810');await w.click('form button');await vis(w,'No open orders');ok(True,'waiter sign in, wrong PIN refused')
    pas=await w.inner_text('#strip b')
    code=sql("select code from tables where label='Table 4'")
    # far away phone
    f=await phone(OUT);await f.goto(f'{U}/?t={code}');await f.click('[data-a=join]');await vis(f,'You seem to be away');ok(sql('select count(*) from sessions')=='0','phone 5 km away cannot order');await f.screenshot(path='/home/claude/teamax/build/far.png')
    await f.fill('#pf input','0000' if pas!='0000' else '1111');await f.click('#pf .btn');await vis(f,"isn't right");ok(True,'wrong cafe code refused')
    # denied location
    d=await phone(perm=False);await d.goto(f'{U}/?t={sql("select code from tables where label=$$Table 7$$")}');await d.click('[data-a=join]');await expect(d.locator('#pf')).to_be_visible(timeout=12000);await d.fill('#pf input',pas);await d.click('#pf .btn');await vis(d,"You're at Table 7");ok(True,'cafe code works when location is blocked')
    # A joins
    a=await phone();await a.goto(f'{U}/?t={code}');await a.click('[data-a=join]');await vis(a,"You're at Table 4")
    tc=sql("select join_code from sessions s join tables t on t.id=s.table_id where t.label='Table 4' and status='open'")
    # B scans, needs code
    q=await phone();await q.goto(f'{U}/?t={code}');await vis(q,'Someone at this table');await q.fill('#cf input','0001');await q.click('#cf .btn');await vis(q,"code isn't right");await q.fill('#cf input',tc);await q.click('#cf .btn');await vis(q,"You're in.");ok(True,'friend joins with table code, wrong code refused')
    # C via link
    c=await phone();await c.goto(f'{U}/?t={code}&c={tc}');await c.click('[data-a=join]');await vis(c,"You're in.");ok(True,'friend joins with shared link')
    await q.click('[data-a=close]') if await q.locator('#sheet.on').count() else None
    # rapid taps
    ab=a.locator('.it:has(h3:text-is("Masala Chai"))');await ab.locator('.add').click()
    for _ in range(4): await ab.locator('[data-a=add]').click()
    for _ in range(2): await ab.locator('[data-a=less]').click()
    await q.locator('.it:has(h3:text-is("Green Tea")) .add').click()
    await a.wait_for_timeout(900)
    ok(sql("select qty from cart_items c join items i on i.id=item_id where i.name='Masala Chai'")=='3','8 fast taps end at the right quantity')
    t=await a.inner_text('#cartbar');ok('4 items' in t and '₹75' in t,'cart shared live: '+t.replace('\n',' '))
    await c.click('#rail button:has-text("Burgers")');await c.wait_for_timeout(400);await c.locator('.it:has(h3:text-is("Peri Peri Burger")) .add').click();await c.click('.opt:has-text("Chicken")');await c.fill('#inote','<b>no mayo</b>');await c.click('#pa');await c.wait_for_timeout(500)
    await a.click('#cartbar button');await vis(a,'Peri Peri Burger');await a.fill('#onote','Chai first please');await a.wait_for_timeout(100);await a.screenshot(path='/home/claude/teamax/build/cart3.png')
    # turn item off while in cart
    await w.click('[data-t=menu]');await w.fill('#stock','green');await w.click('.sw');await vis(a,'No longer available. Remove');ok(True,'item turned off shows in open carts live')
    await a.click('[data-a=place]');await vis(a,'No longer available: Green Tea');ok(sql('select count(*) from orders')=='0','order with sold-out item blocked')
    await w.click('.sw');await w.wait_for_timeout(500);await w.click('[data-t=orders]')
    # two people press place order at once
    await q.click('#cartbar button');await q.wait_for_timeout(300);await a.wait_for_timeout(300)
    await asyncio.gather(a.click('[data-a=place]'),q.click('[data-a=place]'));t0=asyncio.get_event_loop().time()
    await expect(w.locator('#alert .big')).to_have_text('Table 4',timeout=5000);ok(True,f'waiter alerted in {asyncio.get_event_loop().time()-t0:.2f}s')
    await a.wait_for_timeout(500);ok(sql('select count(*) from orders')=='1','two people pressing Place order together makes one order')
    ok(sql('select subtotal from orders')=='204.00','order total from database prices: '+sql('select subtotal from orders'))
    await w.screenshot(path='/home/claude/teamax/build/w_alert.png');ok('<b>no mayo</b>' in await w.inner_text('#alert'),'typed code is shown as plain text')
    await w.wait_for_timeout(450);await w.click('#alert [data-a=to]');await vis(a,'Being made');ok(True,'customer sees Being made live')
    await a.screenshot(path='/home/claude/teamax/build/track.png')
    await a.click('[data-a=close]');await a.wait_for_timeout(300);await a.click('#dock [data-a=call]');await a.wait_for_timeout(300);await a.click('[data-t=waiter]');await expect(w.locator('#alert .say')).to_contain_text('Call the waiter',timeout=5000);await w.screenshot(path='/home/claude/teamax/build/w_req.png');await w.wait_for_timeout(450);await w.click('#alert [data-a=did]');ok(True,'call waiter reaches staff')
    # second order + board screenshot
    await d.locator('.add').nth(3).click();await d.wait_for_timeout(300);await d.click('#cartbar button');await d.click('[data-a=place]');await expect(w.locator('#alert .big')).to_have_text('Table 7',timeout=5000);await w.wait_for_timeout(450);await w.click('#alert [data-a=later]');await w.wait_for_timeout(300);await w.screenshot(path='/home/claude/teamax/build/w_board.png')
    # item unavailable
    await w.locator('.tick.accepted li:has-text("Green Tea") .tk').click();await w.click('[data-a=nos]>>nth=1');await a.wait_for_timeout(600);ok(sql("select subtotal from orders where table_label='Table 4'")=='189.00','removing an item fixes the bill')
    await w.locator('.tick.accepted [data-a=to]').click();await w.locator('.tick.ready [data-a=to]').click();await w.wait_for_timeout(400);ok(sql("select status from orders where table_label='Table 4'")=='served','order goes to served')
    # bill + close
    await a.click('[data-a=close]');await a.wait_for_timeout(300);await a.click('#dock [data-a=orders]');await a.wait_for_timeout(300);await a.click('details summary');await a.screenshot(path='/home/claude/teamax/build/bill.png');await a.click('[data-p=UPI]');await expect(w.locator('#alert .say')).to_contain_text('Paying by UPI',timeout=5000);await w.wait_for_timeout(450);await w.click('#alert [data-a=did]');ok(True,'bill request with payment method')
    await w.click('[data-t=tables]');await w.wait_for_timeout(300);await w.screenshot(path='/home/claude/teamax/build/w_tables.png');await w.click('.tb:has-text("Table 4")');await w.fill('#disc','9');await w.wait_for_timeout(300);await w.screenshot(path='/home/claude/teamax/build/w_close.png');await w.click('#askp [data-m=upi]');await vis(a,'Thank you for coming');await vis(q,'Thank you for coming');ok(sql("select total from sessions where pay_method='upi'")=='180.00','table closed with discount, total 180')
    await a.click('[data-n="5"]');await a.fill('#rc','Loved it');await a.screenshot(path='/home/claude/teamax/build/thanks.png');await a.click('[data-a=rate]');await vis(a,'Thank you, that helps us');ok(sql('select rating from feedback')=='5','feedback saved')
    # old phone cannot order after close
    r=await q.evaluate("async()=>{const k=JSON.parse(localStorage.getItem(Object.keys(localStorage).find(x=>x.startsWith('tm:')&&x.length==13)));const f=await fetch('/rest/v1/rpc/cart_add',{method:'POST',body:JSON.stringify({p_token:k,p_item:1})});return await f.text()}");ok('closed' in r,'phone cannot order after leaving: '+r)
    # staff order on behalf
    await w.click('.tb:has-text("Table 2")')
    await w.wait_for_timeout(400)
    if await w.locator('[data-a=take]:visible').count(): await w.click('[data-a=take]:visible')
    await w.wait_for_selector('.opx');await w.locator('.opx .add').nth(0).click();await w.click('[data-a=opsend]:visible');await vis(w,'sent for Table 2');ok(True,'waiter takes order for a table')
    await w.wait_for_timeout(450);await w.click('.tabs [data-t=orders]');await w.wait_for_timeout(300);await w.click('.tick.new [data-a=to]');await w.wait_for_timeout(300);await w.click('.tabs [data-t=tables]');await w.wait_for_timeout(300)
    await w.click('.tb:has-text("Table 2")');await w.click('[data-a=mv]');await w.click('[data-a=mvto]:has-text("Table 9")');await w.wait_for_timeout(400);ok(sql("select table_label from orders order by id desc limit 1")=='Table 9','move table')
    # offline
    await d.click('[data-a=close]');await d.wait_for_timeout(400);await d.context.set_offline(True);await d.locator('.add').nth(5).evaluate('e=>e.click()');await vis(d,'No connection');await d.context.set_offline(False);ok(True,'offline is explained')
    # admin
    await ad.click('[data-t=home]');await ad.wait_for_timeout(700);await ad.screenshot(path='/home/claude/teamax/build/a_home.png');await ad.click('.tabs [data-t=orders]');await ad.wait_for_timeout(600);await ad.click('.od>>nth=-1');await ad.screenshot(path='/home/claude/teamax/build/a_orders.png')
    await ad.click('.tabs [data-t=menu]');await ad.wait_for_timeout(500);await ad.click('button[data-a=edit]>>nth=0');await ad.fill('[name=name]','Gajar Halwa');await ad.fill('[name=price]','99');await ad.fill('[name=description]','Warm carrot halwa');await ad.check('[name=is_special]');await ad.fill('[name=special_note]','Only this winter');await ad.set_input_files('#file','site/img/rolls.webp');await expect(ad.locator('#ph img')).to_be_visible();await ad.screenshot(path='/home/claude/teamax/build/a_edit.png');await ad.click('#save');await vis(ad,'Item saved')
    await vis(d,'Gajar Halwa');ok(True,'new seasonal special with photo appears on phones live');await d.evaluate('closeSheet=0;scrollTo(0,0)');await d.reload();await d.wait_for_timeout(900);await d.screenshot(path='/home/claude/teamax/build/special.png')
    await ad.click('.tabs [data-t=settings]');await ad.wait_for_timeout(400);await ad.screenshot(path='/home/claude/teamax/build/a_settings.png');await ad.click('[data-a=here]');await ad.wait_for_timeout(300);await ad.fill('[name=announcement]','Winter specials are here');await ad.click('#save');await vis(ad,'Settings saved');await vis(d,'Winter specials are here');ok(True,'settings update live')
    await w.click('[data-a=pause]');await vis(d,'paused new orders');ok(True,'pause orders shows to guests')
    # permissions: waiter can't use admin functions; anon can't read tables
    r=await w.evaluate("async()=>{const k=JSON.parse(localStorage.getItem('tm:staff')).token;return (await (await fetch('/rest/v1/rpc/admin_settings',{method:'POST',body:JSON.stringify({p_tok:k})})).text())}");ok('not_admin' in r,'waiter login cannot open admin data')
    r=subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc','set role anon; select * from staff'],capture_output=True,text=True).stderr;ok('permission denied' in r,'public cannot read tables directly')
    r=subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc','set role anon; select app.pass_code()'],capture_output=True,text=True).stderr;ok('permission denied' in r,'public cannot read the cafe code')
    # print pdf of QR cards
    await ad.evaluate("window.print=()=>{window._p=1}");await ad.click('.tabs [data-t=tables]');await ad.wait_for_timeout(800);await ad.click('[data-a=printqr]>>nth=0');await ad.wait_for_timeout(300);await ad.evaluate("document.body.classList.add('pq')");await ad.pdf(path='/home/claude/teamax/build/qr.pdf',format='A4',print_background=True)
    await b.close()
  print(n,'checks,',len(errs),'problems',errs)
asyncio.run(main())
