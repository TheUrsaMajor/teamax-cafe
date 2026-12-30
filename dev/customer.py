# Customer-side checks: extras, browse menu, sticky bar, review button, repeat visits.
import asyncio,subprocess,json
from playwright.async_api import async_playwright,expect
def sql(q): return subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True).stdout.strip()
U='http://localhost:8787';S='/home/claude/teamax/build/';bad=[];n=0
def ok(c,m):
    global n;n+=1;print(('PASS ' if c else 'FAIL ')+m)
    if not c:bad.append(m)
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome')
    async def phone(w=360,h=740,mobile=True):
        c=await b.new_context(viewport={'width':w,'height':h},device_scale_factor=2,geolocation={'latitude':23.5316,'longitude':87.3464},permissions=['geolocation'],has_touch=mobile);g=await c.new_page()
        g.on('pageerror',lambda e:(print('ERR',e),bad.append(str(e))));g.on('console',lambda m:m.type=='error' and 'proxy' not in m.text and print('console',m.text));return g
    code=lambda t:sql(f"select code from tables where label='Table {t}'")
    st=lambda f,**k:json.dumps(k)
    tok='st1';sql("insert into staff(name,role,secret_hash) values('T','admin','x')");sql("insert into staff_sessions select encode(extensions.digest('st1','sha256'),'hex'),id,now()+interval '1 day' from staff where name='T'")
    g=await phone();await g.goto(f'{U}/?t={code(1)}');await expect(g.locator('#pals')).to_be_hidden();await g.click('[data-a=join]');await expect(g.locator('#dock')).to_be_visible();await g.wait_for_timeout(500)
    await g.screenshot(path=S+'n1.png')
    # photos
    ok(await g.locator('.it img').count()==0,'no photos on menu items')
    await g.evaluate("document.querySelectorAll('#rail img,.cat header img').forEach(i=>i.loading='eager')");await g.wait_for_timeout(900)
    ok(await g.locator('#rail button').count()==20 and await g.evaluate("[...document.querySelectorAll('#rail button')].every(b=>{const i=b.querySelector('img');return i&&i.naturalWidth>50})"),'all 20 sidebar sections have a working photo')
    ok(await g.evaluate("[...document.querySelectorAll('.cat')].every(b=>{const i=b.querySelector('header img');return i&&i.naturalWidth>50})"),'all 20 section headings have a working photo')
    # sticky bar
    await g.evaluate('scrollTo(0,4000)');await g.wait_for_timeout(300)
    r=await g.evaluate("['#find','.vegb','#pals'].map(s=>{const r=document.querySelector(s).getBoundingClientRect();return [r.top,r.left,r.right,r.width]})");ok(all(0<=x[0]<20 for x in r) and r[0][2]<=r[1][1] and r[1][2]<=r[2][1] and r[2][2]<=360,'search, veg and Add friends stay in view while scrolling '+str([round(x[3]) for x in r]));await g.screenshot(path=S+'n2.png')
    await g.click('#pals');await expect(g.locator('.bigcode')).to_be_visible();await g.click('[data-a=close]');await g.wait_for_timeout(300)
    # browse menu
    await g.click('#browse');await g.wait_for_timeout(400);await g.screenshot(path=S+'n3.png');ok(await g.locator('.bg').count()==4 and await g.locator('.br').count()==20,'browse menu shows 4 groups and 20 sections')
    ok(await g.evaluate("[...document.querySelectorAll('.browse li')].length")==123,'browse menu holds all 123 items')
    await g.locator('.bf[data-n="Burgers"]').click();await g.wait_for_timeout(250);await g.locator('.br:has-text("Burgers")').scroll_into_view_if_needed();await g.screenshot(path=S+'n4.png');ok(await g.locator('.browse ul:not([hidden]) li').count()==5,'arrow opens the items in a section')
    await g.click('.browse li button:has-text("Mint Burger")');await g.wait_for_timeout(500);r=await g.locator('.it:has(h3:text-is("Mint Burger"))').bounding_box();ok(60<r['y']<600,'tapping an item goes to it, y=%d'%r['y'])
    miss=[]
    for c in await g.evaluate("[...document.querySelectorAll('#rail button')].map(b=>[b.dataset.id,b.textContent])"):
        await g.click('#browse');await g.wait_for_timeout(260);await g.evaluate(f"document.querySelector('.bj[data-id=\"{c[0]}\"]').click()");await g.wait_for_timeout(420)
        y=await g.evaluate(f"document.querySelector('#c-{c[0]}').getBoundingClientRect().top");on=await g.evaluate("(document.querySelector('#rail .on')||{dataset:{}}).dataset.id")
        end=await g.evaluate("innerHeight+scrollY>=document.documentElement.scrollHeight-2")
        if not(55<=y<=70 or end) or (on!=c[0] and not end): miss.append((c[1],round(y),on))
    ok(not miss,'browse menu lands on every section and the sidebar follows '+str(miss))
    for q in [('zzz',0),('paneer',1)]:
        await g.fill('#find',q[0]);await g.wait_for_timeout(350)
    ok(await g.locator('.it').count()==sum(1 for _ in range(int(sql("select count(*) from items i join categories c on c.id=category_id where (i.name||' '||description||' '||c.name) ilike '%paneer%'")))),'search finds every paneer item')
    await g.click('#browse');await g.wait_for_timeout(300);await g.click('.bj:has-text("Lassi")');await g.wait_for_timeout(500);ok(await g.input_value('#find')=='' and await g.locator('.it').count()==123,'browsing clears an old search')
    # extras
    await g.click('#rail button:has-text("Burgers")');await g.wait_for_timeout(500);B=g.locator('.it:has(h3:text-is("Classic Burger"))');await B.locator('.add').click();await g.wait_for_timeout(300)
    await g.click('.opt:has-text("Chicken")');await g.click('.opt:has-text("Extra cheese")');ok(await g.inner_text('#pa')=='Add for ₹104','chicken burger with cheese is 89 + 15');await g.click('[data-a=pq][data-d="1"]');ok(await g.inner_text('#pa')=='Add for ₹208','two of them are 208');await g.screenshot(path=S+'n5.png');await g.click('#pa');await g.wait_for_timeout(500)
    await B.locator('[data-a=add]').click();await g.wait_for_timeout(300);await g.click('.opt:has-text("Chicken")');await g.click('#pa');await g.wait_for_timeout(500);ok(sql("select count(*)||'/'||sum(qty) from cart_items")=='2/3','with and without cheese stay separate')
    await g.click('#rail button:has-text("Sandwiches")');await g.wait_for_timeout(500);await g.locator('.it:has(h3:text-is("Cheese Corn Bites")) .add').click();await g.wait_for_timeout(400);ok(await g.locator('#sheet.on').count()==0,'Cheese Corn Bites adds straight away, no cheese extra')
    await g.locator('.it:has(h3:text-is("Tandoori Sandwich")) .add').click();await g.wait_for_timeout(300);ok(await g.locator('.opt:has-text("Extra cheese")').count()==1,'sandwiches offer extra cheese');await g.click('[data-a=close]');await g.wait_for_timeout(300)
    await g.click('#rail button:has-text("Chai")');await g.wait_for_timeout(300);await g.locator('.it:has(h3:text-is("Kadak Chai"))').locator('h3').click();await g.wait_for_timeout(300);ok(await g.locator('.opt').count()==0 and await g.locator('#sheet img').count()==0,'chai has no extras, item page has no photo');await g.click('[data-a=close]');await g.wait_for_timeout(300)
    r=await g.evaluate("(()=>{const a=document.querySelector('#browse').getBoundingClientRect(),b=document.querySelector('#cartbar').getBoundingClientRect(),d=document.querySelector('#dock').getBoundingClientRect();return a.bottom<=b.top&&b.bottom<=d.top&&a.right<=innerWidth})()");ok(r,'browse button, cart bar and bottom bar never overlap');await g.screenshot(path=S+'n6.png')
    ok('₹376' in await g.inner_text('#cartbar'),'cart total 2x104 + 89 + 79 = 376: '+(await g.inner_text('#cartbar b')))
    # tampering
    t=await g.evaluate("JSON.parse(localStorage.getItem(Object.keys(localStorage).find(k=>/^tm:[0-9a-f]{10}$/.test(k))))")
    call=lambda f,a:g.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a])
    bid=int(sql("select id from items where name='Classic Burger'"));kid=int(sql("select id from items where name='Kadak Chai'"))
    R=[await call('cart_add',{'p_token':t,'p_item':i,'p_variant':v,'p_addons':a}) for i,v,a in [(bid,'Veg',['Free gold']),(bid,'Veg',['Extra cheese','Extra cheese']),(kid,'',['Extra cheese']),(bid,'Fish',[]),(bid,'',[])]];ok(all(x.get('error')=='bad_variant' for x in R),'made-up extras and options are refused')
    # order, staff view, reorder
    await g.click('#cartbar button');await g.wait_for_timeout(300);await g.screenshot(path=S+'n7.png');await g.click('[data-a=place]');await expect(g.get_by_text('Waiting for our staff')).to_be_visible();ok(sql("select subtotal from orders")=='376.00','order saved at 376 with cheese in the price');ok(sql("select string_agg(name||price||array_to_string(addons,','),';' order by id) from order_items")=='Classic Burger104.00Extra cheese;Classic Burger89.00;Cheese Corn Bites79.00','kitchen lines carry the extra')
    w=await phone(1100,760,False);await w.goto(U+'/staff');await w.evaluate("localStorage.setItem('tm:staff',JSON.stringify({token:'st1',name:'T',role:'admin'}))");await w.reload();await w.click('#go');await expect(w.locator('#alert')).to_contain_text('+ Extra cheese');await w.screenshot(path=S+'n8.png');ok(True,'waiter alert shows the extra cheese');await w.click('#alert [data-a=to]');await expect(w.locator('.tick')).to_contain_text('+ Extra cheese')
    await w.evaluate("window.print=()=>{}");await w.click('.tick [data-a=print]');ok('+ Extra cheese' in await w.evaluate("document.querySelector('#kot').textContent"),'kitchen ticket prints the extra')
    await expect(g.get_by_text('The kitchen is on it')).to_be_visible();await g.click('[data-a=again]');await g.wait_for_timeout(700);ok(sql("select sum(qty)||'/'||count(*) filter(where cardinality(addons)=1) from cart_items")=='4/1','Order again keeps the cheese');await g.click('[data-a=place]');await g.wait_for_timeout(600);ok(sql("select sum(subtotal) from orders")=='752.00','second order adds to the same bill, 752')
    # admin price change mid-visit
    a=await phone(1200,850,False);await a.goto(U+'/admin');await a.evaluate("localStorage.setItem('tm:staff',JSON.stringify({token:'st1',name:'T',role:'admin'}))");await a.reload();await a.click('.tabs [data-t=menu]');await a.wait_for_timeout(500);await a.locator('.mc:has(h2:text-is("Sandwiches")) [data-a=cat]').click();await a.wait_for_timeout(300);await a.screenshot(path=S+'n9.png');await a.click('[data-a=xadd]');await a.locator('.xr').nth(1).locator('input').nth(0).fill('Extra veggies');await a.click('#save');await expect(a.locator('#fe')).to_contain_text('own name and a price');await a.locator('.xr').nth(1).locator('input').nth(1).fill('10');await a.click('#save');await expect(a.locator('#toast')).to_contain_text('Section saved')
    await g.click('[data-a=close]');await g.wait_for_timeout(500);await g.click('#rail button:has-text("Sandwiches")');await g.wait_for_timeout(400);await g.locator('.it:has(h3:text-is("Peri Peri Sandwich")) .add').click();await g.wait_for_timeout(300);await g.click('.opt:has-text("Extra veggies")');await g.click('.opt:has-text("Extra cheese")');ok(await g.inner_text('#pa')=='Add for ₹104','owner adds a new extra, guests see it live (79+15+10)');await g.click('#pa');await g.wait_for_timeout(400)
    sql("update categories set addons='[{\"n\":\"Extra cheese\",\"p\":15}]' where name='Sandwiches'");sql("select app.ping('menu')");await g.wait_for_timeout(700);await g.click('#cartbar button');await g.click('[data-a=place]');await g.wait_for_timeout(500);ok(sql("select count(*) from orders")=='2','an extra removed by the owner cannot be ordered');
    while await g.locator('[data-a=lq][data-d="-1"]').count(): await g.locator('[data-a=lq][data-d="-1"]').first.click();await g.wait_for_timeout(250)
    # close with discount, totals page
    sql("select staff_order('st1',id,'served') from orders");sql("select staff_close('st1',(select id from sessions where status='open'),'upi',52)")
    await expect(g.get_by_text('Thank you for coming')).to_be_visible(timeout=8000);await g.wait_for_timeout(300);await g.screenshot(path=S+'n10.png');x=await g.inner_text('.total');ok('₹752' in x and '₹52' in x and '₹700' in x and 'Paid by UPI' in x,'totals page shows items, discount, total, how they paid')
    h=await g.get_attribute('.rev','href');ok(h=='https://search.google.com/local/writereview?placeid=ChIJs9ghbYxx9zkReDlMd8StocE' and await g.get_attribute('.rev','target')=='_blank','Google review button opens your review page')
    await g.reload();await expect(g.locator('.rev')).to_be_visible();ok(True,'still there after reopening the page')
    await g.click('[data-a=star][data-n="1"]');await g.fill('#rc','Slow');await g.click('[data-a=rate]');await g.wait_for_timeout(400);ok(await g.locator('.rev').is_visible(),'review button is the same for unhappy guests')
    await g.click('[data-a=done]');await g.wait_for_timeout(600);ok(await g.locator('#where h1').inner_text()=='Table 1' and await g.locator('[data-a=start]').count()==1,'after Done, the same phone can start again');await g.click('[data-a=start]');await g.click('[data-a=join]');await expect(g.locator('#dock')).to_be_visible();ok(True,'and a new order can begin')
    # a week later
    sql("select staff_close('st1',(select id from sessions where status='open'),'empty',0)");await g.wait_for_timeout(500);sql("update sessions set closed_at=now()-interval '7 days' where status='closed'");await g.reload();await expect(g.get_by_text('Welcome to Table 1')).to_be_visible();ok(True,'coming back days later starts fresh, not on the old bill')
    # widths
    for wd in (320,360,412,768,1280):
        z=await phone(wd,740);await z.goto(f'{U}/?t={code(3) if wd==320 else code(4) if wd==360 else code(5) if wd==412 else code(6) if wd==768 else code(7)}');await z.click('[data-a=join]');await expect(z.locator('#dock')).to_be_visible();await z.locator('.add').nth(1).click();await z.wait_for_timeout(500);await z.add_style_tag(content='.cat{content-visibility:visible!important}')
        o=await z.evaluate("()=>{const W=innerWidth;return [document.documentElement.scrollWidth-W,[...document.querySelectorAll('#bar *,.it *,.cat header *,#dock *,#browse,#cartbar *')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&(r.right>W+1||r.left<-1)}).length]}");ok(o==[0,0],f'{wd}px wide: nothing cut off {o}')
        if wd in(320,1280): await z.screenshot(path=S+f'nw{wd}.png')
    await b.close()
  print(n,'checks,',len(bad),'problems',bad)
asyncio.run(main())
