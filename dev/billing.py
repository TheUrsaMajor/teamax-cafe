# Printed bill, kitchen slip, bill numbers, split payments, corrections.
import asyncio,subprocess,json
from playwright.async_api import async_playwright,expect
S='/home/claude/teamax/build/';U='http://localhost:8787';errs=[]
def sql(q):
    r=subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True)
    if r.stderr: print('SQL',r.stderr[:200])
    return r.stdout.strip()
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m)
    if not c:errs.append(m)
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome')
    async def page(w,h):
        c=await b.new_context(viewport={'width':w,'height':h});await c.add_init_script("window._p=[];window.print=()=>window._p.push([document.body.className,document.querySelector('#kot')&&document.querySelector('#kot').className,(document.querySelector('#pgs')||{}).textContent])");g=await c.new_page();g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))));return g
    ad=await page(1200,900);await ad.goto(U+'/admin');await ad.fill('[name=c]','LOCAL-TEST');await ad.fill('[name=n]','Owner');await ad.fill('[name=p]','test-pass-1');await ad.click('form button');await ad.wait_for_selector('.kp')
    rpc=lambda f,**a:ad.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a]);tok=await ad.evaluate("JSON.parse(localStorage.getItem('tm:staff')).token")
    await rpc('admin_save_staff',p_tok=tok,p_id=None,p_name='Raja',p_role='waiter',p_secret='waiter-1');wt=(await rpc('staff_login',p_name='Raja',p_secret='waiter-1')).get('token')
    if not wt: print('waiter login',sql("select pg_get_function_arguments('public.admin_save_staff'::regproc)"))
    I=lambda n:int(sql(f"select id from items where name='{n}'"));C=lambda l:sql(f"select code from tables where label='{l}'")
    async def table(l,items,serve=True,name=None):
        j=await rpc('join_table',p_table=C(l),p_lat=23.5316,p_lng=87.3464,p_acc=10);t=j['token']
        for n,v,q,a in items:
            r=await rpc('cart_add',p_token=t,p_item=I(n),p_variant=v,p_qty=q,p_addons=a)
            if r.get('error'): print('cart',n,r)
        await rpc('place_order',p_token=t,p_req='r'+l+str(len(sql('select id from orders'))),p_note='Chai first' if not serve else '')
        if serve:
            for s in('accepted','ready','served'): await rpc('staff_order',p_tok=tok,p_order=int(sql('select max(id) from orders')),p_status=s)
        return t,sql(f"select id from sessions where table_id=(select id from tables where label='{l}') and status='open'")
    # settings
    await ad.click('.tabs [data-t=settings]');ok(await ad.input_value('[name=address]')=='Steel Park, Bidhannagar, Durgapur','address is filled in');await ad.fill('[name=fssai]','12345');await ad.click('#save');ok('14 digits' in await ad.inner_text('#toast'),'wrong FSSAI number is caught');await ad.fill('[name=fssai]','12345 678901234');await ad.click('#save');await expect(ad.locator('#dirty')).to_have_text('All changes saved');ok(sql("select data->>'fssai' from settings")=='12345678901234','FSSAI number saved');await ad.locator('[name=fssai]').scroll_into_view_if_needed();await ad.screenshot(path=S+'b0.png')
    T1,s1=await table('Table 1',[('Max Crunch Combo','Chicken, Chips',2,['Cheese','Mocktail']),('Kadak Chai','',3,[]),('Classic Burger','Veg',1,['Extra cheese'])]) # 408+36+94=538
    w=await page(1180,900);await w.goto(U+'/staff');await w.fill('[name=n]','Owner');await w.fill('[name=p]','test-pass-1');await w.click('form button');await w.wait_for_timeout(500);await w.click('.tabs [data-t=tables]');tb=lambda l:w.locator(f'.tb:has(h3:text-is("{l}"))').click()
    await tb('Table 1');await w.click('.seg [data-v="%"]');await w.fill('#disc','10');await w.click('[data-a=tbill]');await expect(w.locator('.pv')).to_be_visible();t=await w.inner_text('.pv');ok(all(x in t for x in ('TeaMax Cafe','Steel Park, Bidhannagar, Durgapur','FSSAI Lic. No. 12345678901234','Table 1','Max Crunch Combo (Chicken, Chips)','+ Cheese, + Mocktail','408.00','Items 6','538.00','- 54.00','₹484.00')),'bill has every detail and the 10% discount');ok('given when printed' in t and sql('select count(*) from sessions where bill_no is not null')=='0','looking does not use up a number');ok((await rpc('guest_state',p_token=T1))['bill']['total']==484,"guest's phone shows the same discount")
    await w.click('[data-a=bprint]');await w.wait_for_timeout(600);ok((await w.evaluate('_p'))==[['staff noscroll pk','w80','@page{size:80mm auto;margin:0}']] or (await w.evaluate('_p'))[0][1:]==['w80','@page{size:80mm auto;margin:0}'],'prints on 80 mm paper');ok('Bill no. 1' in await w.evaluate("document.querySelector('#kot').innerText||document.querySelector('#kot').textContent"),'first bill is number 1');await w.locator('.pv .pp1').screenshot(path=S+'b1.png')
    # print as the printer sees it
    await w.emulate_media(media='print');await w.screenshot(path=S+'b2.png');ok(await w.is_hidden('#app') and await w.is_hidden('#sheet') and await w.is_visible('#kot'),'only the bill goes on paper');ok(await w.evaluate("document.querySelector('#kot .pp1').scrollWidth<=document.querySelector('#kot .pp1').clientWidth"),'nothing is cut off at 80 mm');await w.emulate_media(media='screen')
    # change items on an open table
    await w.click('[data-a=bedit]');ln=sql("select id from order_items where name='Kadak Chai'");await w.click(f'[data-a=bq][data-id="{ln}"][data-d="-1"]');await w.click('#bs');await expect(w.locator('.pv')).to_contain_text('526.00');ok(sql("select qty from order_items where name='Kadak Chai'")=='2','open table: 3 chai changed to 2');await w.click('#sheet [data-a=back]');await w.wait_for_timeout(300);ok(await w.input_value('#disc')=='54' and await w.inner_text('#tt')=='₹472','discount stays when going back')
    # split
    await w.click('[data-a=split]');ok(await w.is_disabled('#bs') and '₹472 still to enter' in await w.inner_text('#pyl'),'split starts empty');await w.fill('#py-cash','200');await w.click('[data-a=rest][data-m=upi]');ok(await w.input_value('#py-upi')=='272' and await w.is_enabled('#bs'),'Rest fills in what is left');await w.fill('#py-cash','210');ok(await w.is_disabled('#bs') and '₹10 too much' in await w.inner_text('#pyl'),'cannot close when it does not add up');await w.fill('#py-cash','200');await w.wait_for_timeout(200);await w.screenshot(path=S+'b3.png');await w.click('#bs');await w.wait_for_timeout(700)
    ok(sql(f"select pay_method||total||pays::text||bill_no from sessions where id='{s1}'")=='split472.00[{"a": 200, "m": "cash"}, {"a": 272, "m": "upi"}]1','closed with both payments, number 1');ok('₹472 paid by ₹200 cash and ₹272 UPI' in sql("select string_agg(what,'|') from activity where what like 'closed%'"),'log shows the split')
    bad=[(await rpc('staff_close',p_tok=tok,p_session=(await table('Table 2',[('Kadak Chai','',1,[])]))[1],p_method='split',p_discount=0,p_pays=x)).get('error') if k==0 else (await rpc('staff_close',p_tok=tok,p_session=sql("select id from sessions where status='open'"),p_method='split',p_discount=0,p_pays=x)).get('error') for k,x in enumerate([[{'m':'cash','a':5}],[{'m':'cash','a':-5},{'m':'upi','a':17}],[{'m':'gold','a':12}]])];ok(bad==['bad_split']*3,f'wrong splits refused by the database {bad}')
    await rpc('staff_close',p_tok=tok,p_session=sql("select id from sessions where status='open'"),p_method='cash',p_discount=0)
    # bills tab and corrections
    await w.click('.tabs [data-t=bills]');await expect(w.locator('.bi')).to_have_count(2);await w.screenshot(path=S+'b4.png');ok('Cash ₹200, UPI ₹272' in await w.inner_text('#v'),'bills list shows the split');await w.locator('.bi:has-text("Bill 1,")').click();await w.click('[data-a=bfix]');await w.wait_for_timeout(300)
    await w.click('#bs');ok('short reason' in await w.inner_text('#be'),'a reason is needed');await w.click('[data-t="Wrong quantity"]');await w.click('#bs');await w.wait_for_timeout(400);ok('Nothing was changed' in await w.inner_text('#be'),'saving without a change is caught')
    cl=sql("select id from order_items where name='Classic Burger'");await w.click(f'[data-a=bq][data-id="{cl}"][data-d="-1"]');ok(await w.inner_text('#bt')=='₹378' and 'too much' in await w.inner_text('#pyl'),'taking off the burger makes it ₹378');await w.click('#bs');ok("don't add up" in await w.inner_text('#be'),'payments must match the new total');await w.fill('#py-upi','');await w.click('[data-a=rest][data-m=upi]');ok('Give ₹94 back' in await w.inner_text('#bb'),'says how much to give back');await w.screenshot(path=S+'b5.png');await w.click('#bs');await expect(w.locator('.pv')).to_contain_text('₹378.00');ok('Corrected by Owner' in await w.inner_text('#sheet') and '₹472 to ₹378' in await w.inner_text('#sheet'),'history is kept on the bill');await w.screenshot(path=S+'b6.png')
    st=await rpc('admin_stats',p_tok=tok,p_from='2020-01-01',p_to='2099-01-01');ok(st['collected']==390 and st['pay']=={'cash':212,'upi':178},f"sales follow the correction {st['pay']}");ok((await rpc('guest_state',p_token=T1))['bill']['total']==378,'guest sees the corrected bill')
    # reopen
    await w.click('[data-a=bopen]');await w.click('[data-t="Closed by mistake"]');await w.click('#bs');await w.wait_for_timeout(700);ok(sql(f"select status||bill_no from sessions where id='{s1}'")=='open1','table opens again and keeps its number');await w.click('.tabs [data-t=tables]');await tb('Table 1');await w.wait_for_timeout(200);await w.click('.pay [data-m=card]');await w.wait_for_timeout(600);ok(sql(f"select pay_method||total||bill_no from sessions where id='{s1}'")=='card378.001','closed again by card')
    # wrong payment type, one tap follow
    await w.click('.tabs [data-t=bills]');await w.wait_for_timeout(500);await w.locator('.bi:has-text("Bill 2,")').click();await w.click('[data-a=bfix]');await w.fill('#py-cash','');await w.click('[data-a=rest][data-m=upi]');await w.click('[data-t="Wrong payment type"]');await w.click('#bs');await w.wait_for_timeout(600);ok(sql("select pay_method from sessions where bill_no=2")=='upi','cash changed to UPI')
    # cancel
    await w.click('[data-a=bmark]');await w.click('[data-k=void]');await w.click('[data-t="Entered twice"]');await w.click('#bs');await w.wait_for_timeout(600);ok('Bill cancelled' in await w.inner_text('.pv') and await w.locator('[data-a=bfix]').count()==0 and sql("select total||pay_method from sessions where bill_no=2")=='0.00void','bill cancelled, number kept');st=await rpc('admin_stats',p_tok=tok,p_from='2020-01-01',p_to='2099-01-01');ok(st['collected']==378 and st['sales']==432,'cancelled bill leaves the sales')
    await w.click('#sheet [data-a=close]')
    # kitchen slip
    await table('Table 3',[('Max Duo Feast','Veg, 2 burgers',1,['Mocktail']),('Kadak Chai','',2,[])],serve=False);await rpc('staff_order',p_tok=tok,p_order=int(sql('select max(id) from orders')),p_status='accepted');await w.click('.tabs [data-t=orders]');await w.wait_for_timeout(600)
    if await w.is_visible('#alert'): await w.click('#alert [data-a=later]')
    await w.click('[data-a=print]');await w.wait_for_timeout(500);t=await w.evaluate("document.querySelector('#kot').textContent");ok(all(x in t for x in ('Kitchen order','Table 3','Max Duo Feast','Veg, 2 burgers','+ Mocktail','Chai first','Total items','3')) and '₹' not in t,'kitchen slip: table, items, choices, note, no prices');await w.emulate_media(media='print');await w.locator('#kot .pp1').screenshot(path=S+'b7.png');await w.emulate_media(media='screen');await w.click('[data-a=print]');await w.wait_for_timeout(300);ok('printed before' in await w.evaluate("document.querySelector('#kot').textContent"),'second slip says it was printed before')
    # 58 mm, GST
    await rpc('admin_settings',p_tok=tok,p_new={'paper_mm':'58','gst_type':'regular','gstin':'19ABCDE1234F1Z5','tax_pct':'5'});o=int(sql('select max(id) from orders'))
    for s in('ready','served'): await rpc('staff_order',p_tok=tok,p_order=o,p_status=s)
    await w.reload();await w.click('#go');await w.click('.tabs [data-t=tables]');await tb('Table 3');await w.click('[data-a=tbill]');await w.click('[data-a=bprint]');await w.wait_for_timeout(600);t=await w.evaluate("document.querySelector('#kot').textContent");ok(all(x in t for x in ('Tax invoice','GSTIN 19ABCDE1234F1Z5','CGST 2.5%','SGST 2.5%','Round off','₹402.00')),'GST bill splits CGST and SGST');ok((await w.evaluate('_p.slice(-1)[0]'))[1:]==['w58','@page{size:58mm auto;margin:0}'],'58 mm paper');await w.emulate_media(media='print');ok(await w.evaluate("document.querySelector('#kot .pp1').scrollWidth<=document.querySelector('#kot .pp1').clientWidth"),'nothing is cut off at 58 mm');await w.locator('#kot .pp1').screenshot(path=S+'b8.png');await w.emulate_media(media='screen')
    await rpc('admin_settings',p_tok=tok,p_new={'gst_type':'composition','tax_pct':'0'})
    x=await rpc('staff_close',p_tok=tok,p_session=sql("select id from sessions where status='open'"),p_method='unpaid',p_discount=0);ok(x.get('error') is None and sql("select string_agg(bill_no::text,',' order by bill_no) from sessions where bill_no is not null")=='1,2,3','numbers run 1, 2, 3 with no gaps')
    await rpc('admin_settings',p_tok=tok,p_new={'fssai':'22345678901234','paper_mm':'58'});await w.click('#sheet [data-a=close]');await w.wait_for_timeout(300);await w.click('.tabs [data-t=bills]');await w.wait_for_timeout(500);await w.locator('.bi:has-text("Bill 1,")').click();await w.wait_for_timeout(400);ok('FSSAI Reg. No. 22345678901234' in await w.inner_text('.pv'),'registration number is named as one');await w.locator('.pv .pp1').screenshot(path=S+'b11.png')
    # waiter rights, guests, age
    s3=sql("select id from sessions where bill_no=3");r=await rpc('staff_fix',p_tok=wt,p_session=s3,p={'lines':[],'pays':[{'m':'cash','a':383}],'reason':'Paid later'});ok(r.get('method')=='cash','a waiter can mark an unpaid bill as paid');sql("update sessions set closed_at=now()-interval '3 days' where bill_no=3");f={'lines':[],'pays':[{'m':'upi','a':383}],'reason':'Wrong type'};ok((await rpc('staff_fix',p_tok=wt,p_session=s3,p=f)).get('error')=='old_bill','waiters only within 24 hours');ok((await rpc('staff_fix',p_tok=tok,p_session=s3,p=f)).get('method')=='upi','admins can go back further')
    ok(all(['auth' in str(await rpc(fn,**a)) for fn,a in [('staff_fix',dict(p_tok=T1,p_session=s3,p=f)),('staff_bill',dict(p_tok=T1,p_session=s3)),('staff_reopen',dict(p_tok=T1,p_session=s3,p_reason='abc')),('staff_bills',dict(p_tok=T1))]]),'guests cannot touch bills')
    # self-paid by UPI keeps a discount
    T5,s5=await table('Table 5',[('Cold Coffee','',1,[])]);await rpc('staff_bill',p_tok=tok,p_session=s5,p_discount=9);await rpc('say_paid',p_token=T5);await rpc('staff_paid',p_tok=tok,p_id=int(sql("select id from requests where type='paid' and status='open'")),p_ok=True);ok(sql(f"select status||total||discount||pays::text from sessions where id='{s5}'")=='closed70.009.00[{"a": 70.00, "m": "upi"}]','guest pays the discounted amount and it closes itself')
    # admin
    await ad.click('.tabs [data-t=bills]');await ad.wait_for_timeout(600);ok(await ad.locator('.bi').count()>=3,'admin bills page');await ad.screenshot(path=S+'b9.png')
    async with ad.expect_download() as dl: await ad.click('[data-a=bcsv]')
    c=open(await (await dl.value).path()).read();ok('"Cash","UPI","Card"' in c and '"Cancelled"' in c,'bills spreadsheet')
    m=await page(360,740);await m.goto(U+'/staff');await m.fill('[name=n]','Owner');await m.fill('[name=p]','test-pass-1');await m.click('form button');await m.wait_for_timeout(500);await m.click('.tabs [data-t=bills]');await m.locator('.bi').first.click();await m.wait_for_timeout(500);ok(await m.evaluate('document.documentElement.scrollWidth')<=360,'fits a small phone');await m.screenshot(path=S+'b10.png')
    await b.close()
  print('ERRORS',errs)
asyncio.run(main())
