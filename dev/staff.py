# Waiter-side checks: several tables ordering at once, two waiter screens, browse menu on the waiter and admin menus.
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
        c=await b.new_context(viewport={'width':w,'height':h},geolocation={'latitude':23.5316,'longitude':87.3464},permissions=['geolocation'],has_touch=w<500);g=await c.new_page();g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))));return g
    ad=await page(1200,850);await ad.goto(U+'/admin');await ad.fill('[name=c]','LOCAL-TEST');await ad.fill('[name=n]','Owner');await ad.fill('[name=p]','test-pass-1');await ad.click('form button');await expect(ad.get_by_text('Order value').first).to_be_visible()
    rpc=lambda f,a:ad.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a])
    tok=await ad.evaluate("JSON.parse(localStorage.getItem('tm:staff')).token")
    for nm in ('Raja','Sonam'): await rpc('admin_save_staff',{'p_tok':tok,'p_id':None,'p_name':nm,'p_role':'waiter','p_secret':'246810','p_active':True})
    async def waiter(nm,w,h):
        g=await page(w,h);await g.goto(U+'/staff');await g.fill('[name=n]',nm);await g.fill('[name=p]','246810');await g.click('form button');await expect(g.locator('#strip b')).to_be_visible();return g
    t=await waiter('Raja',1180,800);m=await waiter('Sonam',360,740)
    codes=dict(x.split('|') for x in sql("select label,code from tables order by sort limit 6").split('\n'));items=json.loads(sql("select json_agg(json_build_object('id',id,'n',name)) from (select id,name from items where variants='[]' order by id limit 60) x"));g={}
    async def seat(l,c): g[l]=(await rpc('join_table',{'p_table':c,'p_lat':23.5316,'p_lng':87.3464,'p_acc':20}))['token']
    await asyncio.gather(*[seat(l,c) for l,c in codes.items()])
    want={}
    async def order(l,k,num=2):
        its=[items[(hash(l)+k*7+j*11)%60] for j in range(num)];want.setdefault(l,[]).append(sorted({i['n'] for i in its}))
        for i in its: await rpc('cart_add',{'p_token':g[l],'p_item':i['id']})
        r=await rpc('place_order',{'p_token':g[l],'p_req':f'{l}-{k}'});assert 'error' not in r,r
    async def match(w,root,card):
        got=await w.evaluate("([r,c])=>[...document.querySelectorAll(r+' '+c)].map(e=>[e.querySelector('h3').textContent,[...e.querySelectorAll('li')].map(l=>(l.querySelector('.nm')||l.children[1]).firstChild.textContent.trim()).sort()])",[root,card])
        w_=sorted([l,x] for l in want for x in want[l]);return sorted(got)==w_
    # one, then six tables at the same moment
    await order('Table 1',0);await expect(t.locator('#alert .big')).to_have_text('Table 1');ok(True,'one order: big single alert')
    await asyncio.gather(*[order(l,0) for l in codes if l!='Table 1']);await expect(t.locator('.qc1')).to_have_count(6,timeout=6000);await expect(m.locator('.qc1')).to_have_count(6,timeout=6000)
    ok(await match(t,'#alert','.qc1') and await match(m,'#alert','.qc1'),'six tables order together: all six on both waiter screens, each with its own items')
    await rpc('ask',{'p_token':g['Table 5'],'p_type':'water'});await expect(t.locator('.qc1.req')).to_have_count(1);ok(True,'a call for help joins the same list');await t.screenshot(path=S+'s1.png');await m.screenshot(path=S+'s2.png')
    r=await m.evaluate("document.querySelector('#alert').scrollWidth<=innerWidth");ok(r,'phone alert fits the width')
    # accept one on the tablet; it leaves both screens, others stay
    await t.locator('.qc1:has(h3:text-is("Table 3")) [data-a=to]').click();await expect(m.locator('.qc1:has(h3:text-is("Table 3"))')).to_have_count(0,timeout=5000);ok(await m.locator('.qc1').count()==6 and sql("select string_agg(table_label,',') from orders where status='accepted'")=='Table 3','accepting Table 3 changes only Table 3, on both screens')
    # both waiters accept different and same orders at once
    await t.wait_for_timeout(500)
    await asyncio.gather(t.locator('.qc1:has(h3:text-is("Table 2")) [data-a=to]').click(),m.locator('.qc1:has(h3:text-is("Table 2")) [data-a=to]').click());await t.wait_for_timeout(500);ok(sql("select count(*) from order_events e join orders o on o.id=e.order_id where o.table_label='Table 2' and what='accepted'")=='1','two waiters accepting the same order count once')
    # moved button never takes the tap
    first=await t.locator('.qc1 h3').first.inner_text();bx=await t.locator('.qc1 [data-a=to]').first.bounding_box();oid=sql(f"select id from orders where table_label='{first}'")
    r=await t.evaluate("""async([x,y,id,tok])=>{const before=document.elementFromPoint(x,y).dataset.id;await fetch('/rest/v1/rpc/staff_order',{method:'POST',body:JSON.stringify({p_tok:tok,p_order:+id,p_status:'accepted'})});for(let i=0;i<300;i++){const e=document.elementFromPoint(x,y),b=e&&e.closest('[data-a]');if(!b||b.dataset.id!==before){if(b)b.dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:x,clientY:y}));return [before,b&&b.dataset.a,b&&b.dataset.id]}await new Promise(r=>setTimeout(r,10))}return 'never moved'}""",[bx['x']+20,bx['y']+20,oid,tok]);await t.wait_for_timeout(500)
    ok(sql("select count(*) from orders where status='accepted'")=='3',f'a button that slides under the finger is ignored {r}')
    # list isn't redrawn under a pressed finger
    bx=await t.locator('.qc1 [data-a=to]').last.bounding_box();lid=await t.locator('.qc1 [data-a=to]').last.get_attribute('data-id');await t.mouse.move(bx['x']+20,bx['y']+20);await t.mouse.down();await order('Table 1',1);await t.wait_for_timeout(500);await t.mouse.up();await t.wait_for_timeout(700);ok(sql(f"select status from orders where id={lid}")=='accepted','a tap still counts when a new order lands during it')
    await expect(t.locator('.qc1:has(h3:text-is("Table 1")),#alert .big:text-is("Table 1")').first).to_be_visible();ok(True,'and the new order then shows')
    await order('Table 2',1);await order('Table 6',1,3);nn=int(sql("select count(*) from orders where status='new'"));await expect(t.locator('.qc1:not(.req)')).to_have_count(nn);await t.click('[data-a=all]');await t.wait_for_timeout(1200);ok(sql("select count(*) from orders where status='new'")=='0',f'accept all took {nn} orders')
    if await t.locator('#alert:not([hidden])').count(): await t.click('#alert [data-a=later]')
    if await m.locator('#alert:not([hidden])').count(): await m.click('#alert [data-a=later]')
    ok(await m.evaluate("(()=>{const t=document.querySelector('.tabs');return t.scrollWidth<=t.clientWidth})()"),'all three tabs fit on a phone')
    # board
    ok(await match(t,'#v','.tick'),'board holds every order with the right table and items');ok(await t.locator('.tc').count()==7,'table row lists all 6 tables');await t.screenshot(path=S+'s3.png');await m.screenshot(path=S+'s4.png')
    ok(await t.locator('.tick:has(h3:text-is("Table 1"))').count()==2 and 'Also open' in await t.locator('.tick:has(h3:text-is("Table 1"))').first.inner_text(),'two orders from one table point to each other')
    await t.click('.tc:has-text("Table 1")');ok(await t.locator('.tick').count()==2,'tapping a table shows only that table');await order('Table 4',1);await t.wait_for_timeout(600);ok(await t.locator('#alert .big').inner_text()=='Table 4','new orders still alert while one table is picked');await t.click('#alert [data-a=to]');await t.wait_for_timeout(300);ok(await t.locator('#v .tick').count()==2,'and the picked table stays picked');await t.click('.tc:has-text("All tables")')
    await t.click('[data-v=table]');ok(await t.locator('.tgp').count()==6 and await match(t,'#v','.tick'),'by table: six groups, nothing missing');await t.screenshot(path=S+'s5.png',full_page=True)
    if await m.locator('#alert:not([hidden])').count(): await m.click('#alert [data-a=later]')
    await m.click('[data-v=table]');await m.wait_for_timeout(200);await m.screenshot(path=S+'s6.png')
    # reading position holds while orders arrive
    await m.evaluate("scrollTo(0,900)");await m.wait_for_timeout(200);k=await m.evaluate("(()=>{const e=[...document.querySelectorAll('.tick')].find(e=>e.getBoundingClientRect().top>150);return [e.dataset.o,e.getBoundingClientRect().top]})()");await m.click('[data-a=later]') if await m.locator('#alert:not([hidden])').count() else None
    await rpc('ask',{'p_token':g[(await m.locator('.tgp h2').first.evaluate("e=>e.firstChild.textContent.trim()"))],'p_type':'waiter'});await expect(m.locator('#alert .big')).to_be_visible();y=await m.evaluate(f"document.querySelector('.tick[data-o=\"{k[0]}\"]').getBoundingClientRect().top");ok(abs(y-k[1])<3,f'page stays where the waiter was reading ({k[1]:.0f} to {y:.0f})');await m.click('#alert [data-a=did]')
    # a slow screen can't move an order backwards
    o=sql("select min(id) from orders");c=lambda s,r='':rpc('staff_order',{'p_tok':tok,'p_order':int(o),'p_status':s,'p_reason':r})
    await c('ready');await c('accepted');a=sql(f"select status from orders where id={o}");await c('served');await c('ready');a2=sql(f"select status from orders where id={o}");x=await c('cancelled');a3=sql(f"select status from orders where id={o}");await c('ready','undo');a4=sql(f"select status from orders where id={o}");ok([a,a2,a3,a4]==['ready','served','served','ready'] and x.get('error')=='too_late',f'late taps never move an order back, undo works {[a,a2,a3,a4]}')
    async def quiet(w):
        while await w.locator('#alert:not([hidden])').count(): await w.click('#alert [data-a=later]');await w.wait_for_timeout(150)
    await quiet(t);await quiet(m);await t.click('[data-v=stage]');await t.click('[data-t=tables]');await t.wait_for_timeout(300);await t.screenshot(path=S+'s7.png');ok('ready' in await t.locator('.tb:has-text("Table 1")').inner_text(),'table tiles show order progress')
    # browse menu on both menus
    async def br(w,find,act,tag):
        if tag[0]=='w': await quiet(w)
        await w.wait_for_timeout(400);await w.fill(find,'green');await w.click('[data-a=browse]');await w.wait_for_timeout(350);await w.screenshot(path=S+tag+'1.png')
        ok(await w.locator('.br').count()==20 and await w.locator('.bg').count()==4 and await w.locator('.browse li').count()==123,tag+': browse menu has 4 groups, 20 sections, 123 items')
        await w.click('.bf[data-n="Burgers"]');await w.locator('.br:has-text("Burgers")').scroll_into_view_if_needed();s=w.locator('.browse li:has-text("Mint Burger") .sw');await s.click();await w.wait_for_timeout(500);ok(sql("select available from items where name='Mint Burger'")=='f' and '1 off' in await w.locator('.br:has-text("Burgers")').inner_text(),tag+': switch inside browse turns the item off');await w.wait_for_timeout(300);await w.screenshot(path=S+tag+'2.png')
        await w.click('.browse li button:has-text("Mint Burger")');await w.wait_for_timeout(500);i=sql("select id from items where name='Mint Burger'");r=await w.evaluate(f"(()=>{{const e=document.querySelector('#i-{i}'),r=e.getBoundingClientRect();return [r.top,r.bottom,innerHeight,document.querySelector('.tools').getBoundingClientRect().bottom,e.querySelector('.sw').getAttribute('aria-checked')]}})()");ok(r[0]>=r[3] and r[1]<r[2] and r[4]=='false' and await w.input_value(find)=='',f'{tag}: tapping an item goes to it, clears the search, switch matches');await w.screenshot(path=S+tag+'3.png')
        await w.click(f'#i-{i} .sw');await w.wait_for_timeout(500);ok(sql("select available from items where name='Mint Burger'")=='t',tag+': back on from the list')
        bad=[]
        for cid in sql('select id from categories where active').split():
            await w.click('[data-a=browse]');await w.wait_for_timeout(120);await w.evaluate(f"document.querySelector('.bj[data-id=\"{cid}\"]').click()");await w.wait_for_timeout(120);r=await w.evaluate(f"(()=>{{const r=document.querySelector('#c-{cid}').getBoundingClientRect(),b=document.querySelector('.tools').getBoundingClientRect().bottom;return r.top>=b-1&&r.top<innerHeight-40}})()")
            if not r: bad.append(cid)
        ok(not bad,f'{tag}: every section opens in view, below the search bar {bad}')
        r=await w.evaluate("document.documentElement.scrollWidth-innerWidth");ok(r<=0,f'{tag}: fits the screen')
    for w,nm in ((t,'wt'),(m,'wp')):
        await quiet(w);await w.click('[data-t=menu]');await br(w,'#stock','stock',nm)
    await ad.click('.tabs [data-t=menu]');await br(ad,'#mf','avail','ad')
    await ad.set_viewport_size({'width':360,'height':740});await ad.wait_for_timeout(300);await br(ad,'#mf','avail','ap')
    # everything adds up
    ok(sql("select count(*)=count(distinct number) from orders")=='t' and sql("select sum(subtotal)=(select sum(price*qty) from order_items) from orders")=='t','every order number unique, totals match')
    await b.close()
  print(n,'checks,',len(errs),'problems',errs)
asyncio.run(main())
