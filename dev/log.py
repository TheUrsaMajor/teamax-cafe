# Activity log checks: every kind of action leaves one readable line, nothing secret is stored, only admins can read it. Also the save bar and tablet layouts.
import asyncio,subprocess,json,sys
from playwright.async_api import async_playwright,expect
S='/home/claude/teamax/build/';U='http://localhost:8787';errs=[];n=0
def sql(q): return subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True).stdout.strip()
def ok(c,m):
    global n;n+=1;print(('PASS ' if c else 'FAIL ')+m)
    if not c:errs.append(m)
G={'p_lat':23.5316,'p_lng':87.3464,'p_acc':20}
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome');c=await b.new_context(viewport={'width':1200,'height':850},accept_downloads=True);ad=await c.new_page();ad.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))))
    await ad.goto(U+'/admin');await ad.fill('[name=c]','LOCAL-TEST');await ad.fill('[name=n]','Owner');await ad.fill('[name=p]','test-pass-1');await ad.click('form button');await ad.wait_for_selector('.kp')
    rpc=lambda f,**a:ad.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a])
    tok=await ad.evaluate("JSON.parse(localStorage.getItem('tm:staff')).token");last=0
    def new():
        nonlocal last;r=sql(f"select coalesce(json_agg(json_build_array(kind,who,what,table_label,flag,n) order by id),'[]') from activity where id>{last}");last=int(sql('select max(id) from activity'));return json.loads(r)
    def has(want,label):
        got=new();g=[(x[0],x[1],x[2]) for x in got];ok(g==want,label+('' if g==want else f'\n   got  {got}\n   want {want}'));return got
    has([('system','System','started the activity log'),('system','System','changed stop orders outside opening hours from on to off'),('admin','Owner','created the first admin login'),('admin','Owner','signed in')],'setup and first sign-in')
    A=lambda f,**k:rpc(f,p_tok=tok,**k)
    await A('admin_save_staff',p_id=None,p_name='Raja',p_role='waiter',p_secret='246810');rid=int(sql("select id from staff where name='Raja'"));has([('admin','Owner','added Raja as a waiter')],'add person')
    await rpc('staff_login',p_name='Raja',p_secret='999999');await rpc('staff_login',p_name='secretpass99',p_secret='x');w=(await rpc('staff_login',p_name='raja',p_secret='246810'))['token'];has([('system','System','refused a wrong password for Raja'),('system','System','refused a sign-in: no login has that name'),('waiter','Raja','signed in')],'wrong password, unknown name, waiter sign-in')
    W=lambda f,**k:rpc(f,p_tok=w,**k)
    code=sql("select code from tables where label='Table 1'");await rpc('join_table',p_table=code,p_lat=23.9,p_lng=87.3,p_acc=10);await rpc('join_table',p_table=code,p_pass='zz')
    j=await rpc('join_table',p_table=code,**G);t=j['token'];await rpc('join_table',p_table=code,p_code='0001',**G);t2=(await rpc('join_table',p_table=code,p_code=j['code'],**G))['token'];await rpc('set_name',p_token=t2,p_name='Ria')
    r=has([('customer','Someone','tried to join but was too far from the cafe'),('customer','Someone','typed a wrong cafe code'),('customer','Guest 1','started the table'),('customer','Someone','typed a wrong table code'),('customer','Guest 2','joined the table'),('customer','Ria','changed their name from Guest 2')],'guests joining, refused tries');ok(all(x[3]=='Table 1' for x in r),'table shown on each guest line')
    kid=int(sql("select id from items where name='Kadak Chai'"));bid=int(sql("select id from items where name='Classic Burger'"))
    for _ in range(3): s=await rpc('cart_add',p_token=t,p_item=kid)
    await rpc('cart_qty',p_token=t,p_line=s['cart'][0]['id'],p_qty=1);await rpc('cart_add',p_token=t2,p_item=bid,p_variant='Veg',p_addons=['Extra cheese'],p_note='no onion')
    r=has([('customer','Guest 1','added Kadak Chai to the cart'),('customer','Guest 1','took Kadak Chai out of the cart'),('customer','Ria','added Classic Burger (Veg, Extra cheese) to the cart')],'cart: repeats become one line');ok([x[5] for x in r]==[3,2,1],'with counts 3, 2, 1')
    await W('staff_stock',p_ids=[kid],p_on=False);await rpc('place_order',p_token=t,p_req='a');await W('staff_stock',p_ids=[kid],p_on=True);await W('staff_pause',p_on=True);await rpc('place_order',p_token=t,p_req='a');await W('staff_pause',p_on=False)
    await rpc('place_order',p_token=t,p_req='a',p_note='Fast please');has([('waiter','Raja','turned Kadak Chai off'),('customer','Guest 1','tried to order, but this was off the menu: Kadak Chai'),('waiter','Raja','turned Kadak Chai on'),('waiter','Raja','paused new orders'),('customer','Guest 1','tried to order, but new orders were paused'),('waiter','Raja','started taking orders again'),('customer','Guest 1','placed order 1 for ₹106: 1 × Kadak Chai, 1 × Classic Burger (Veg, Extra cheese) [no onion]. Note: Fast please')],'refused orders, pause, order placed')
    o=int(sql('select max(id) from orders'));l=int(sql(f"select min(id) from order_items where order_id={o}"))
    await W('staff_order',p_order=o,p_status='accepted');await W('staff_item',p_line=l,p_status='done');await W('staff_item',p_line=l,p_status='cancelled');await W('staff_order',p_order=o,p_status='ready');await W('staff_order',p_order=o,p_status='served');await W('staff_order',p_order=o,p_status='ready',p_reason='undo');await W('staff_order',p_order=o,p_status='served')
    has([('waiter','Raja',x) for x in ['accepted order 1','ticked off Kadak Chai in order 1','took Kadak Chai off order 1','marked order 1 ready','served order 1','marked order 1 as not served yet','served order 1']],'order from accepted to served')
    await rpc('ask',p_token=t,p_type='water');q=int(sql('select max(id) from requests'));await W('staff_request_done',p_id=q);await rpc('cart_add',p_token=t,p_item=kid);await rpc('place_order',p_token=t,p_req='b');o2=int(sql('select max(id) from orders'));await rpc('cancel_order',p_token=t,p_order=o2)
    x=await W('staff_open_table',p_table=1);await rpc('cart_add',p_token=x['token'],p_item=kid);await rpc('place_order',p_token=x['token'],p_req='c');o3=int(sql('select max(id) from orders'));await A('staff_order',p_order=o3,p_status='cancelled',p_reason='Kitchen is too busy right now')
    has([('customer','Guest 1','asked for drinking water'),('waiter','Raja','answered the call for drinking water after 0 min'),('customer','Guest 1','added Kadak Chai to the cart'),('customer','Guest 1','placed order 2 for ₹12: 1 × Kadak Chai'),('customer','Guest 1','cancelled order 2'),('waiter','Raja','opened the table to take an order'),('waiter','Raja','added Kadak Chai to the cart'),('waiter','Raja','placed order 3 for ₹12: 1 × Kadak Chai'),('admin','Owner','cancelled order 3: Kitchen is too busy right now')],'help calls, cancellations, waiter ordering for a table')
    sid=sql("select id from sessions where status='open'");await rpc('ask',p_token=t,p_type='bill',p_note='Paying by UPI');await W('staff_move',p_session=sid,p_table=2);await W('staff_close',p_session=sid,p_method='upi',p_discount=4);await rpc('rate',p_token=t,p_rating=2,p_comment='Slow')
    has([('customer','Guest 1','asked for the bill: Paying by UPI'),('waiter','Raja','moved the guests here from Table 1'),('waiter','Raja','closed the table, ₹90 paid by UPI, after ₹4 discount'),('customer','Guest 1','rated the visit 2 of 5: Slow')],'bill, move, payment, rating')
    # admin through the real forms
    await ad.click('.tabs [data-t=menu]');await ad.click('.btn[data-a=edit]>>nth=0');await ad.fill('[name=name]','Gajar Halwa');await ad.fill('[name=price]','99');await ad.click('#save');await expect(ad.locator('#toast')).to_have_text('Item saved');await ad.wait_for_timeout(400)
    await ad.click('.mi:has(b:text-is("Gajar Halwa")) .btn');await ad.fill('[name=price]','109');await ad.check('[name=is_special]');await ad.click('#save');await ad.wait_for_timeout(500)
    await ad.click('.mi:has(b:text-is("Gajar Halwa")) .btn');await ad.click('#save');await ad.wait_for_timeout(500)
    await ad.click('.mi:has(b:text-is("Classic Burger")) .btn');await ad.locator('.vr input').nth(1).fill('85');await ad.click('#save');await ad.wait_for_timeout(500)
    await ad.click('.mi:has(b:text-is("Gajar Halwa")) .btn');await ad.click('[data-a=delitem]');await ad.click('[data-a=delitem]');await ad.wait_for_timeout(500)
    ol=lambda v:f'Veg ₹{v}, Paneer ₹89, Chicken ₹89'
    g=new();ok([x[2] for x in g[:3]]==['added Gajar Halwa to Chai at ₹99','changed the price of Gajar Halwa from ₹99 to ₹109','edited Gajar Halwa: Specials from off to on'] and len(g)==5 and g[3][2].startswith('changed the price of Classic Burger from Veg ₹79') and 'to Veg ₹85' in g[3][2] and g[4][2]=='deleted Gajar Halwa from the menu',f'menu edits; saving with no change logs nothing {[x[2] for x in g[3:]]}')
    await A('admin_save_cat',p={'name':'Rolls'});cid=int(sql("select id from categories where name='Rolls'"));await A('admin_save_cat',p={'id':cid,'name':'Rolls','addons':[{'n':'Extra egg','p':10}],'active':False});await A('admin_delete_cat',p_id=cid);await A('staff_stock',p_ids=[int(x) for x in sql("select string_agg(id::text,' ') from items where category_id=(select id from categories where name='Lassi')").split()],p_on=False);await A('staff_stock',p_ids=[int(x) for x in sql("select string_agg(id::text,' ') from items").split()],p_on=True)
    has([('admin','Owner','added the section Rolls'),('admin','Owner','hid the section Rolls'),('admin','Owner','changed the paid extras for Rolls from none to Extra egg ₹10'),('admin','Owner','deleted the section Rolls'),('admin','Owner','turned off 5 items: Salty Lassi, Sweet Lassi, Mango Lassi, Chocolate Lassi, Dry Fruit Lassi'),('admin','Owner','turned on 5 items: Salty Lassi, Sweet Lassi, Mango Lassi, Chocolate Lassi, Dry Fruit Lassi')],'sections, extras, whole section on and off')
    await ad.click('.tabs [data-t=tables]');await ad.click('.btn[data-a=tbl]');await ad.fill('#tf [name=l]','Terrace 1');await ad.click('#save');await ad.wait_for_timeout(500);await ad.locator('.qrs [data-a=tbl]').last.click();await ad.click('[data-a=newcode]');await ad.click('[data-a=newcode]');await ad.wait_for_timeout(500);await ad.locator('.qrs [data-a=tbl]').last.click();await ad.click('[data-a=deltbl]');await ad.click('[data-a=deltbl]');await ad.wait_for_timeout(500)
    await ad.click('.tabs [data-t=settings]');await expect(ad.locator('#dirty')).to_have_text('Nothing changed yet');await ad.fill('[name=close]','22:30');await ad.fill('[name=upi_id]','teamax@upi');await ad.select_option('[name=log_days]','180');await expect(ad.locator('#dirty')).to_have_text('Changes not saved yet');await ad.click('#save');await expect(ad.locator('#dirty')).to_have_text('All changes saved')
    await ad.click('.tabs [data-t=team]');await ad.click('.mi:has-text("Raja") .btn');await ad.fill('#pf [name=p]','135790');await ad.click('#save');await ad.wait_for_timeout(500);await ad.click('.mi:has-text("Raja") .btn');await ad.click('[data-a=delp]');await ad.click('[data-a=delp]');await ad.wait_for_timeout(500)
    g=new();ok([x[2] for x in g[:3]]==['added Terrace 1','made a new QR code for Terrace 1. The old one stopped working','removed Terrace 1'] and [x[2] for x in g[4:]]==['changed the password for Raja','removed access for Raja'] and all(x in g[3][2] for x in ['closing time from 23:00 to 22:30','UPI ID from nothing to teamax@upi','days to keep the log from 90 to 180']) ,f'tables, settings, team {[x[2] for x in g]}')
    for _ in range(7): await rpc('staff_login',p_name='Owner',p_secret='wrong')
    g=new();ok(len(g)==2 and g[0][5]==5 and 'locked the login of Owner' in g[1][2],f'repeated wrong passwords fold into one line, then the lock {g}')
    for _ in range(12): await rpc('join_table',p_table=code,p_lat=23.9,p_lng=87.3,p_acc=10)
    ok(len(new())==0,'a flood of refused tries only raises one count')
    ok(sql("select count(*) from activity where what ilike '%246810%' or what ilike '%135790%' or what ilike '%secretpass%' or what ilike '%test-pass%' or what ~ '23\\.9|87\\.3'")=='0','no passwords or guest locations in the log')
    sql("insert into sessions(table_id,join_code,opened_at,last_at) values(3,'1111',now()-interval '1 hour',now()-interval '1 hour')");await rpc('join_table',p_table=sql("select code from tables where id=3"),**G);g=new();ok(g[0][:3]==['system','System','closed the table after 40 quiet minutes with no order'],'automatic table closing')
    # who can read or change it
    lw=json.loads(sql("select json_build_object('a',1)"));await A('admin_save_staff',p_id=None,p_name='Sonam',p_role='waiter',p_secret='246810');sw=(await rpc('staff_login',p_name='Sonam',p_secret='246810'))['token'];D={'p_from':'2020-01-01','p_to':'2035-01-01'}
    ok('not_admin' in str(await rpc('admin_log',p_tok=sw,**D)) and 'auth' in str(await rpc('admin_log',p_tok='x',**D)),'waiters and outsiders cannot read the log')
    r=subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',"set role anon; select * from activity"],capture_output=True,text=True).stderr;r2=subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',"set role anon; select app.log('order','fake')"],capture_output=True,text=True).stderr;ok('denied' in r and 'denied' in r2,'nobody can read or fake entries directly')
    # clearing old entries
    sql("insert into activity(at,kind,who,area,what) select now()-interval '200 days','system','System','order','old' from generate_series(1,30)");sql("select app.log('order','x'||g,p_kind=>'waiter',p_who=>'Load') from generate_series(1,260) g");ok(sql("select count(*) from activity where what='old'")=='0' and int(sql("select count(*) from activity where what like 'cleared%'"))>=1,'entries past the chosen age are cleared, and that is logged')
    # the page
    await ad.click('.tabs [data-t=log]');await ad.wait_for_selector('.lg');ok(await ad.locator('.lg').count()==100,'first 100 shown');tot=int((await ad.locator('#lk .pill').first.locator('span').inner_text()))
    while await ad.locator('[data-a=lmore]').count(): await ad.click('[data-a=lmore]');await ad.wait_for_timeout(250)
    ok(await ad.locator('.lg').count()==tot==int(sql('select count(*) from activity')),f'older entries load to the end with none missing or repeated: {tot}')
    async with ad.expect_download() as dl: await ad.click('[data-a=lcsv]')
    f=open(await (await dl.value).path(),encoding='utf-8-sig',newline='').read();ok(len(f.split('\r\n'))==tot+1,'spreadsheet has every entry')
    await ad.fill('#lq','burger');await ad.wait_for_timeout(700);ok(await ad.locator('.lg').count()==int(sql("select count(*) from activity where what ilike '%burger%'")),'search');await ad.fill('#lq','%');await ad.wait_for_timeout(700);ok(await ad.locator('.lg').count()==0,'search treats % as plain text');await ad.fill('#lq','');await ad.wait_for_timeout(700)
    await ad.click('#lk [data-k=admin]');await ad.wait_for_timeout(400);ok(await ad.locator('.lg').count()==await ad.locator('.lg.admin').count()>5,'admin filter');await ad.click('#lk [data-k=""]');await ad.wait_for_timeout(300);await ad.select_option('#la','order');await ad.wait_for_timeout(400);sql("delete from activity where who='Load'");await ad.click('#lk [data-k=flag]');await ad.wait_for_timeout(400);ok(await ad.locator('.lg:not(.fl)').count()==0 and await ad.locator('.lg').count()==int(sql("select count(*) from activity where flag and area='order'"))==3,'important + orders filter');await ad.click('#lk [data-k=""]');await ad.select_option('#la','');await ad.wait_for_timeout(500);await ad.screenshot(path=S+'l1.png')
    await rpc('join_table',p_table=sql("select code from tables where id=5"),**G);await expect(ad.locator('.lg').first).to_contain_text('started the table',timeout=13000);ok(True,'new entries appear by themselves')
    await ad.locator('.lg:has-text("rated the visit") button.tt').click();await ad.wait_for_timeout(500);ls=await ad.locator('.lg p').all_inner_texts();ok('started the table' in ls[0] and 'rated the visit' in ls[-1] and len(ls)==int(sql(f"select count(*) from activity where session_id='{sid}'")),f'one visit, start to finish, {len(ls)} lines');await ad.screenshot(path=S+'l2.png',full_page=True);await ad.click('[data-a=lback]');await ad.wait_for_timeout(400);ok(await ad.locator('#lq').count()==1,'back to the full log')
    await ad.set_viewport_size({'width':360,'height':740});await ad.wait_for_timeout(300);await ad.screenshot(path=S+'l3.png');await ad.set_viewport_size({'width':768,'height':1024});await ad.wait_for_timeout(300);await ad.screenshot(path=S+'l4.png')
    # every admin page and form at phone and tablet sizes
    bad=[];OUT="()=>{const W=innerWidth,sc=e=>{for(let p=e.parentElement;p;p=p.parentElement){const o=getComputedStyle(p).overflowX;if(o=='auto'||o=='scroll'||o=='hidden')return true}return false};return [document.documentElement.scrollWidth-W,...[...document.querySelectorAll('#app *,#sheet.on .panel *')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&r.height&&(r.right>W+1||r.left<-1)&&!sc(e)}).slice(0,3).map(e=>e.tagName+'.'+e.className)]}"
    for wd,h in ((320,640),(360,740),(412,915),(600,960),(768,1024),(800,1280),(820,1180),(1024,768),(1180,820),(1280,800)):
        await ad.set_viewport_size({'width':wd,'height':h})
        for tb in ('home','orders','menu','tables','feedback','team','log','settings'):
            await ad.click(f'.tabs [data-t={tb}]');await ad.wait_for_timeout(230);r=await ad.evaluate(OUT)
            if r!=[0]: bad.append((wd,tb,r))
            bh=await ad.evaluate("document.querySelector('.bar').offsetHeight")
            if bh>(112 if wd<=1180 else 64): bad.append((wd,tb,'bar',bh))
            for s in {'menu':['.btn[data-a=edit]>>nth=0','.btn[data-a=cat]>>nth=0','.mi .btn>>nth=0'],'team':['.ph1 [data-a=person]','.mi .btn>>nth=0'],'tables':['.btn[data-a=tbl]','.qrs [data-a=tbl]>>nth=0']}.get(tb,[]):
                await ad.locator(s).click();await ad.wait_for_timeout(280);r=await ad.evaluate(OUT)
                v=await ad.evaluate("()=>{const f=document.querySelector('#sheet .fa').getBoundingClientRect(),p=document.querySelector('#sheet .panel').getBoundingClientRect(),b=[...document.querySelectorAll('#sheet .fa .btn')].map(e=>e.getBoundingClientRect());return Math.abs(f.bottom-p.bottom)<2&&f.bottom<=innerHeight+1&&Math.abs(b[0].top-b[1].top)<2&&b.every(x=>x.height>=44&&x.height<56)}")
                if r!=[0] or not v: bad.append((wd,tb,s,r,v))
                await ad.click('#sheet .fa [data-a=close]');await ad.wait_for_timeout(260)
    ok(not bad,f'admin: 8 pages and 7 forms fit at 10 screen sizes, save bar always in view {bad[:6]}')
    # keyboard: pretend 300px of the screen is covered
    await ad.set_viewport_size({'width':360,'height':740});await ad.click('.tabs [data-t=team]');await ad.click('.ph1 [data-a=person]');await ad.wait_for_timeout(300);await ad.focus('#pf [name=p]');await ad.evaluate("(()=>{const v=visualViewport;Object.defineProperty(v,'height',{get:()=>440,configurable:true});v.dispatchEvent(new Event('resize'))})()");await ad.wait_for_timeout(400)
    r=await ad.evaluate("()=>[document.querySelector('#save').getBoundingClientRect().bottom,document.querySelector('#pf [name=p]').getBoundingClientRect().bottom,document.querySelector('#pf .fa').getBoundingClientRect().top]");ok(r[0]<=440 and r[1]<=r[2],f'with the keyboard open, the Save button and the box being typed in stay visible {r}');await ad.screenshot(path=S+'l5.png')
    await b.close()
  print(n,'checks,',len(errs),'problems',errs)
asyncio.run(main())
