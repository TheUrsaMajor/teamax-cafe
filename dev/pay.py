# UPI payment from the table, staff confirmation, and the add-ons editor.
import asyncio,subprocess,json
from urllib.parse import urlparse,parse_qs
from playwright.async_api import async_playwright,expect
S='/home/claude/teamax/build/';U='http://localhost:8787';errs=[];n=0
QR='upi://pay?pa=Shop.1234@testbank&pn=Default&mc=8999&tr=STQU1234&cu=INR'
def sql(q): return subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True).stdout.strip()
def ok(c,m):
    global n;n+=1;print(('PASS ' if c else 'FAIL ')+m)
    if not c:errs.append(m)
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome')
    async def page(w,h):
        c=await b.new_context(viewport={'width':w,'height':h},geolocation={'latitude':23.5316,'longitude':87.3464},permissions=['geolocation','clipboard-read','clipboard-write']);g=await c.new_page();g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))));return g
    ad=await page(1200,850);await ad.goto(U+'/admin');await ad.fill('[name=c]','LOCAL-TEST');await ad.fill('[name=n]','Owner');await ad.fill('[name=p]','test-pass-1');await ad.click('form button');await ad.wait_for_selector('.kp')
    tok=await ad.evaluate("JSON.parse(localStorage.getItem('tm:staff')).token");rpc=lambda f,**a:ad.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a])
    w=await page(1180,820);await w.goto(U+'/staff');await w.fill('[name=n]','Owner');await w.fill('[name=p]','test-pass-1');await w.click('form button');await expect(w.locator('#strip b')).to_be_visible()
    code=lambda l:sql(f"select code from tables where label='{l}'")
    async def sit(l,item,w_=390):
        g=await page(w_,800);await g.goto(f'{U}/?t={code(l)}');await g.click('[data-a=join]');await g.wait_for_timeout(700);await g.locator(f'.it:has(h3:text-is("{item}")) .add').click();await g.click('#cartbar button');await g.click('[data-a=place]');await expect(g.locator('.ord')).to_have_count(1);return g
    adv=lambda l,*ss:[rpc('staff_order',p_tok=tok,p_order=int(sql(f"select max(id) from orders where table_label='{l}'")),p_status=s) for s in ss]
    async def quiet():
        while await w.locator('#alert:not([hidden])').count(): await w.click('#alert [data-a=later]');await w.wait_for_timeout(150)
    # no UPI set
    g=await sit('Table 1','Masala Chai');ok(await g.locator('a[href^="upi:"]').count()==0 and await g.locator('.chips button').count()==3,'without a UPI ID nothing changes')
    # set the whole link through Settings
    await ad.click('.tabs [data-t=settings]');await ad.fill('[name=upi_id]',QR);await ad.click('#save');await expect(ad.locator('#dirty')).to_have_text('All changes saved');await g.wait_for_timeout(900)
    ok(await g.locator('a[href^="upi:"]').count()==0 and 'as soon as we accept' in await g.inner_text('.orders'),'no pay button until the order is accepted')
    r=await rpc('say_paid',p_token=await g.evaluate("Object.values(localStorage).map(x=>{try{return JSON.parse(x)}catch(e){}}).find(x=>typeof x=='string'&&x.length>30)||''"));ok('error' in str(r),'claim before acceptance refused')
    for c in adv('Table 1','accepted'): await c
    a=g.locator('a[href^="upi:"]');await expect(a).to_be_visible();q=parse_qs(urlparse(await a.get_attribute('href')).query);ok(q=={'pa':['Shop.1234@testbank'],'pn':['TeaMax Cafe'],'mc':['8999'],'tr':['STQU1234'],'am':['20.00'],'cu':['INR'],'tn':['TeaMax Table 1']},f'pay link carries the shop QR details and exact amount {q}')
    await g.click('[data-a=payqr]');await expect(g.locator('.pqr svg.qr')).to_be_visible();await g.locator('.pqr').scroll_into_view_if_needed();await g.wait_for_timeout(200);await g.screenshot(path=S+'y1.png');await g.locator('.pqr svg.qr').screenshot(path=S+'yq.png')
    import cv2,zxingcpp;im=cv2.imread(S+'yq.png');im=cv2.copyMakeBorder(cv2.resize(im,None,fx=3,fy=3,interpolation=cv2.INTER_NEAREST),60,60,60,60,cv2.BORDER_CONSTANT,value=(255,255,255));ok(zxingcpp.read_barcodes(im)[0].text==await a.get_attribute('href'),'on-screen QR scans to the same payment')
    await g.click('[data-a=copyupi]');ok(await g.evaluate('navigator.clipboard.readText()')=='Shop.1234@testbank','copy UPI ID')
    await quiet();await g.click('[data-a=saypaid]');await expect(w.locator('#alert .say')).to_contain_text('₹20');ok('checking your payment' in await g.inner_text('.orders'),'guest told it is being checked');await w.wait_for_timeout(500);await w.screenshot(path=S+'y2.png')
    await w.click('#alert [data-a=notgot]');await expect(g.locator('#toast')).to_contain_text("can't see your payment");ok(sql("select paid from sessions where status='open'")=='0.00' and await g.locator('[data-a=saypaid]').count()==1,'not received: nothing recorded, guest can try again')
    await g.click('[data-a=saypaid]');await expect(w.locator('#alert .say')).to_be_visible();await w.wait_for_timeout(500);rid=int(sql("select max(id) from requests"))
    await asyncio.gather(rpc('staff_paid',p_tok=tok,p_id=rid,p_ok=True),rpc('staff_paid',p_tok=tok,p_id=rid,p_ok=True));ok(sql("select paid from sessions where status='open'")=='20.00','two staff confirming at once count it once');await expect(g.locator('.okp')).to_contain_text('Payment received');ok(sql("select count(*) from sessions where status='open'")=='1','table stays open while food is still coming')
    # orders more after paying
    await g.click('#sheet [data-a=close]');await g.wait_for_timeout(300);await g.locator('.it:has(h3:text-is("Kadak Chai")) .add').click();await g.click('#cartbar button');await g.click('[data-a=place]');await g.wait_for_timeout(300)
    for c in adv('Table 1','accepted','ready','served'): await c
    await expect(g.locator('a[href*="am=12.00"]')).to_be_visible();ok('Left to pay' in await g.inner_text('.orders'),'second order: only the remaining ₹12 is asked')
    for c in [rpc('staff_order',p_tok=tok,p_order=int(sql("select min(id) from orders")),p_status=s) for s in ('ready','served')]: await c
    await quiet();await w.click('.tabs [data-t=tables]');await w.click('.tb:has-text("Table 1")');await expect(w.locator('#sq')).to_have_text('Show QR to pay ₹12');await w.fill('#disc','5');ok(await w.inner_text('#sq')=='Show QR to pay ₹7','waiter QR follows the discount');await w.fill('#disc','');await w.click('#sq');await expect(w.locator('.pqs svg.qr')).to_be_visible();await w.wait_for_timeout(300);await w.screenshot(path=S+'y3.png');await w.click('[data-a=back]');await expect(w.locator('#sq')).to_be_visible();await w.click('#sheet [data-a=close]')
    await g.click('[data-a=saypaid]');await expect(w.locator('#alert [data-a=got]')).to_be_visible();await w.wait_for_timeout(500);await w.click('#alert [data-a=got]');await expect(g.locator('.thanks')).to_be_visible();ok(sql("select status||pay_method||total||'/'||paid from sessions order by opened_at limit 1")=='closedupi32.00/32.00','all served and confirmed: table closes itself, guest sees the review page')
    # part UPI, rest cash
    h=await sit('TSL 1','Elaichi Chai')
    for c in adv('TSL 1','accepted'): await c
    await quiet();await h.click('[data-a=saypaid]');await w.wait_for_timeout(700);await quiet();await w.click('.tabs [data-t=orders]');await w.wait_for_timeout(500);ok('Check payment' in await w.inner_text('.tcs'),'orders screen marks the table Check payment');await w.click('.rq [data-a=got]');await w.wait_for_timeout(500);await h.click('#sheet [data-a=close]');await h.wait_for_timeout(300);await h.locator('.it:has(h3:text-is("Lemon Tea")) .add').click();await h.click('#cartbar button');await h.click('[data-a=place]');await h.wait_for_timeout(400)
    for o in sql("select id from orders where table_label='TSL 1'").split():
        for s_ in ('accepted','ready','served'): await rpc('staff_order',p_tok=tok,p_order=int(o),p_status=s_)
    await quiet();await w.click('.tabs [data-t=tables]');await w.click('.tb:has-text("TSL 1")');await w.wait_for_timeout(500);ok(await w.inner_text('#lp')=='₹20','sheet shows ₹15 paid, ₹20 left');await w.click('[data-m=cash]');await w.wait_for_timeout(600)
    st=await rpc('admin_stats',p_tok=tok,p_from='2020-01-01',p_to='2035-01-01');ok({k:float(v) for k,v in st['pay'].items()}=={'upi':47.0,'cash':20.0},f"payments summary splits UPI and cash {st['pay']}")
    # pickup prepaid
    k=await sit('Pickup','Green Tea')
    lab=sql("select label from sessions where solo");
    for c in adv(lab,'accepted'): await c
    await k.click('[data-a=saypaid]');await w.wait_for_timeout(700);await w.click('#alert [data-a=got]') if await w.locator('#alert [data-a=got]').count() else None;await w.wait_for_timeout(500);ok(sql("select status||paid from sessions where solo")=='open15.00','pickup can be paid before it is ready, and stays open')
    for c in adv(lab,'ready'): await c
    await quiet();await w.click('.tabs [data-t=orders]');await w.click('.tick .btn.go');await w.wait_for_timeout(400);await w.screenshot(path=S+'y4.png');ok(await w.locator('#askp').is_hidden(),'paid pickup: no payment question');await w.click('#donep button');await w.wait_for_timeout(600);ok(sql("select status||pay_method from sessions where solo")=='closedupi','one tap hands it over')
    r=await rpc('staff_paid',p_tok='x',p_id=rid,p_ok=True);ok('auth' in str(r),'guests cannot confirm payments themselves')
    t=sql("select string_agg(what,'|') from activity where area='table'");ok(all(x in t for x in ['said they paid ₹20 by UPI','could not find the ₹20 UPI payment','confirmed ₹20 received by UPI']),'payment steps are in the log')
    # add-ons
    m=await page(390,800);await m.goto(U+'/');await m.wait_for_timeout(900)
    async def opts(nm): 
        await m.locator(f'.it:has(h3:text-is("{nm}")) h3').click();await m.wait_for_timeout(300);t=await m.locator('.opt').all_inner_texts();await m.click('#sheet [data-a=close]');await m.wait_for_timeout(300);return [x.replace('\n',' ') for x in t]
    v=[await opts(x) for x in ('Masala Maggi','Cheesy Maggi','Masala Omelette','Cheese Omelette','Boiled Eggs (2)','Masala Boiled Eggs')];ok(all(any('Extra cheese' in y for y in x) for x in v[:4]) and v[4]==v[5]==[],f'cheese on Maggi and omelettes, not on boiled eggs {v}')
    await ad.click('.tabs [data-t=menu]');await ad.wait_for_timeout(500);await ad.click('.xl[data-id="8"]');await ad.fill('.xr input>>nth=0','Cheese dip');await ad.click('#save');ok('price' in await ad.inner_text('#fe'),'add-on needs a price');await ad.fill('.xr input>>nth=1','20');await ad.uncheck('.xo label:has-text("Cheese Loaded Fries") input');await ad.click('[data-a=xadd]');await ad.locator('.xr').last.locator('input').first.fill('Mayo');await ad.locator('.xr').last.locator('input').nth(1).fill('10');await ad.screenshot(path=S+'y5.png');await ad.click('#save');await expect(ad.locator('.xl[data-id="8"]')).to_contain_text('Cheese dip ₹20, Mayo ₹10');await m.wait_for_timeout(300);await m.reload();await m.wait_for_timeout(900);x=await opts('Classic Fries');y=await opts('Cheese Loaded Fries');ok(len(x)==2 and y==[],f'new add-ons reach guests, only on the chosen items {x}')
    await ad.click('.xl[data-id="8"]');await ad.locator('.xr [data-a=vdel]').last.click();await ad.locator('.xr input').nth(1).fill('25');await ad.click('#save');await expect(ad.locator('.xl[data-id="8"]')).to_contain_text('Cheese dip ₹25');ok(sql("select addons from categories where id=8")=='[{"n": "Cheese dip", "p": 25}]','edit price and remove')
    await ad.locator('.mc#c-9 [data-a=cat]').click();await ad.click('#save');await ad.wait_for_timeout(500);ok('Extra cheese' in sql("select addons from categories where id=9"),'editing a section keeps its add-ons')
    await m.click('#browse');await m.wait_for_timeout(300);await m.click('.bj:has-text("Lassi")');await m.wait_for_timeout(700);await m.click('#browse');await m.wait_for_timeout(400);ok(await m.locator('.br.on').count()==1 and 'underline' not in await m.locator('.br.on b').evaluate("e=>getComputedStyle(e).textDecorationLine"),'no underline in the browse menu')
    await ad.set_viewport_size({'width':360,'height':740});await ad.wait_for_timeout(200);await ad.screenshot(path=S+'y6.png')
    await b.close()
  print(n,'checks,',len(errs),'problems',errs)
asyncio.run(main())
