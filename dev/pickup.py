# Pickup point, parlour tables and permanent QR codes.
import asyncio,subprocess,json
from playwright.async_api import async_playwright,expect
S='/home/claude/teamax/build/';U='http://localhost:8787';errs=[];n=0
def sql(q): return subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True).stdout.strip()
def ok(c,m):
    global n;n+=1;print(('PASS ' if c else 'FAIL ')+m)
    if not c:errs.append(m)
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome')
    async def page(w,h):
        c=await b.new_context(viewport={'width':w,'height':h},geolocation={'latitude':23.5316,'longitude':87.3464},permissions=['geolocation']);g=await c.new_page();g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))));return g
    ad=await page(1200,850);await ad.goto(U+'/admin');await ad.fill('[name=c]','LOCAL-TEST');await ad.fill('[name=n]','Owner');await ad.fill('[name=p]','test-pass-1');await ad.click('form button');await ad.wait_for_selector('.kp')
    tok=await ad.evaluate("JSON.parse(localStorage.getItem('tm:staff')).token");rpc=lambda f,**a:ad.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a])
    pc=sql("select code from tables where kind='pickup'")
    w=await page(1180,820);await w.goto(U+'/staff');await w.fill('[name=n]','Owner');await w.fill('[name=p]','test-pass-1');await w.click('form button');await expect(w.locator('#strip b')).to_be_visible()
    A,B=await page(360,740),await page(390,844)
    for g in (A,B):
        await g.goto(f'{U}/?t={pc}');await expect(g.locator('.join h2')).to_have_text('Order for pickup')
    await A.screenshot(path=S+'p1.png');await asyncio.gather(A.click('[data-a=join]'),B.click('[data-a=join]'));await A.wait_for_timeout(900)
    ok(sql("select count(*) from sessions where solo and status='open'")=='2' and await A.locator('#pals').is_hidden(),'two phones scan the same QR: two separate orders, no table code asked')
    add=lambda g,nm:g.locator(f'.it:has(h3:text-is("{nm}")) .add').click()
    await add(A,'Masala Chai');await add(B,'Green Tea');await B.wait_for_timeout(700);ok('₹20' in await A.inner_text('#cartbar') and '₹15' in await B.inner_text('#cartbar'),'carts are not shared')
    await A.click('#cartbar button');ok(await A.locator('.cart h2').inner_text()=='Your cart','cart is called Your cart');await A.click('[data-a=place]');await expect(A.locator('.pno b')).to_have_text('1');await B.click('#cartbar button');await B.click('[data-a=place]');await expect(B.locator('.pno b')).to_have_text('2');await A.screenshot(path=S+'p2.png');ok(True,'each gets a big pickup number')
    ok('Pay at the counter' in await A.inner_text('.orders') and await A.locator('[data-a=bill]').count()==0,'told to pay at the counter')
    await expect(w.locator('.qc1')).to_have_count(2);ok(sorted(await w.locator('.qc1 h3').all_inner_texts())==['Pickup 1','Pickup 2'],'waiter alert names Pickup 1 and Pickup 2');await w.click('[data-a=all]');await w.wait_for_timeout(700)
    await w.locator('.tick:has(h3:text-is("Pickup 1")) [data-a=to]').click();await expect(A.locator('.pno.rdy')).to_be_visible();ok('Ready to collect' in await A.inner_text('.orders'),'customer is told it is ready');await A.screenshot(path=S+'p3.png');await w.wait_for_timeout(400);await w.screenshot(path=S+'p4.png')
    await w.locator('.tick:has(h3:text-is("Pickup 1")) .btn.go').click();await w.wait_for_timeout(300);await w.screenshot(path=S+'p5.png');await w.click('#askp [data-m=upi]');await expect(A.locator('.thanks')).to_be_visible();ok(sql("select status||pay_method||total from sessions where label='Pickup 1'")=='closedupi20.00' and sql("select status from orders where number=1")=='served','hand over takes payment and finishes it in one step');ok(await B.locator('.pno b').inner_text()=='2','the other pickup order is untouched');ok(await A.locator('a.rev').count()==1,'review button shown')
    await A.click('[data-a=done]');await A.wait_for_timeout(500);await add(A,'Lemon Tea');await A.click('[data-a=join]');await A.wait_for_timeout(900);await A.click('#cartbar button');await A.click('[data-a=place]');await expect(A.locator('.pno b')).to_have_text('3');ok(True,'same phone can order again and gets a new number')
    # second order inside the same pickup keeps the number
    await A.click('[data-a=close]');await A.wait_for_timeout(300);await add(A,'Kadak Chai');await A.wait_for_timeout(300);await A.click('#cartbar button');await A.click('[data-a=place]');await A.wait_for_timeout(500);ok(await A.locator('.pno b').inner_text()=='3' and sql("select count(*) from orders where table_label='Pickup 3'")=='2','adding more keeps the same pickup number')
    while await w.locator('#alert:not([hidden])').count(): await w.click('#alert [data-a=later]');await w.wait_for_timeout(150)
    await w.click('[data-t=tables]');await w.wait_for_timeout(300);await w.screenshot(path=S+'p6.png');ok(await w.locator('h2.ar').all_inner_texts()==['Tables','The Style Lounge','Pickup'] and await w.locator('.tb').count()==13,'Tables tab groups cafe, parlour and pickup')
    await w.click('.tb:has-text("Pickup 3")');await w.click('#askp [data-m=cash]');await expect(w.locator('#toast')).to_contain_text('not ready yet');ok(sql("select status from sessions where label='Pickup 3'")=='open','cannot hand over an unfinished order');await w.click('#sheet [data-a=close]');await w.wait_for_timeout(300)
    for _ in range(2):
        await w.click('.tb.pk');await w.wait_for_timeout(250)
        async with w.context.expect_page() as pi: await w.click('[data-a=take]')
        s=await pi.value;await s.wait_for_timeout(900);await s.locator('.add').nth(0).click();await s.wait_for_timeout(300);await s.click('#cartbar button');await s.click('[data-a=place]');await expect(s.locator('.pno b')).to_be_visible();await s.close();await w.wait_for_timeout(300)
        while await w.locator('#alert:not([hidden])').count(): await w.click('#alert [data-a=later]');await w.wait_for_timeout(150)
    ok(sql("select string_agg(label,',' order by label) from sessions where solo and label is not null and status='open'")=='Pickup 2,Pickup 3,Pickup 5,Pickup 6','waiter can start pickup orders for people without a phone, each separate')
    await w.click('.tb:has-text("Pickup 5")');await w.wait_for_timeout(250)
    async with w.context.expect_page() as pi: await w.click('[data-a=take]')
    s=await pi.value;await s.wait_for_timeout(900);ok('Pickup 5' in await s.inner_text('#where'),'adding to an existing pickup opens that one');await s.close()
    # parlour
    c=sql("select code from tables where label='TSL 3'");C=await page(360,740);await C.goto(f'{U}/?t={c}');await C.click('[data-a=join]');await C.wait_for_timeout(800);await add(C,'Masala Chai');await C.click('#cartbar button');await C.click('[data-a=place]');await expect(w.locator('#alert .big')).to_have_text('TSL 3',timeout=5000);ok(True,'parlour order reaches the waiter as TSL 3');D=await page(360,740);await D.goto(f'{U}/?t={c}');await expect(D.locator('#cf')).to_be_visible();ok(True,'parlour tables share an order by table code like cafe tables')
    r=await rpc('staff_move',p_tok=tok,p_session=sql("select id from sessions where label='Pickup 2'"),p_table=1);ok(r.get('error')=='gone','a pickup order cannot be moved to a table')
    # QR codes
    before=sql("select string_agg(id||code,',' order by id) from tables");await ad.click('.tabs [data-t=tables]');await ad.wait_for_timeout(700);await ad.screenshot(path=S+'p7.png',full_page=True)
    q=lambda l:ad.locator(f'.qrs .box:has(h2:text-is("{l}")) path').last.get_attribute('d');d0=await q('TSL 1')
    await ad.locator('.qrs .box:has(h2:text-is("TSL 1")) [data-a=tbl]').click();await ad.fill('#tf [name=l]','Salon chair 1');await ad.click('#save');await ad.wait_for_timeout(600);ok(await q('Salon chair 1')==d0,'renaming keeps the exact same QR picture')
    await ad.locator('.qrs .box:has(h2:text-is("Salon chair 1")) [data-a=tbl]').click();await ad.click('[data-a=deltbl]');await ad.click('[data-a=deltbl]');await ad.wait_for_timeout(600);await ad.click('.btn[data-a=tbl]');ok(await ad.input_value('#tf [name=l]')=='Table 7','next table name suggested is Table 7');await ad.screenshot(path=S+'p8.png');await ad.fill('#tf [name=l]','salon chair 1');await ad.click('#save');await ad.wait_for_timeout(700);ok(await q('salon chair 1')==d0,'removed then added again: same QR picture')
    ok(before==sql("select string_agg(id||code,',' order by id) from tables"),'no code changed');e=subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',"update tables set code='zzz'"],capture_output=True,text=True).stderr;ok('permanent' in e,'the database itself refuses to change a code')
    r=await rpc('admin_save_table',p_tok=tok,p_id=None,p_label='Table 1');ok(r.get('error')=='table_taken','two tables cannot have the same name')
    await ad.click('.tabs [data-t=log]');await ad.wait_for_timeout(500);t=await ad.inner_text('#ll');ok(all(x in t for x in ['started a pickup order','handed over the order, ₹20 paid by UPI','Pickup 1','TSL 3','started a pickup order for a guest']),'pickup shows in the log')
    sql("update sessions set last_at=now()-interval '1 hour' where solo and label is null");await rpc('join_table',p_table=pc,p_lat=23.5316,p_lng=87.3464,p_acc=10);ok(sql("select count(*) from sessions where solo and status='open' and label is null")=='1','abandoned pickup scans clear themselves')
    await b.close()
  print(n,'checks,',len(errs),'problems',errs)
asyncio.run(main())
