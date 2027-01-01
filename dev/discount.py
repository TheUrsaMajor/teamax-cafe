# Discount in rupees or per cent on the waiter's bill.
import asyncio,subprocess
from playwright.async_api import async_playwright,expect
S='/home/claude/teamax/build/';U='http://localhost:8787';errs=[]
sql=lambda q:subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True).stdout.strip()
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m)
    if not c:errs.append(m)
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome');c=await b.new_context(viewport={'width':390,'height':844});w=await c.new_page();w.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))))
    await w.goto(U+'/admin');await w.fill('[name=c]','LOCAL-TEST');await w.fill('[name=n]','Owner');await w.fill('[name=p]','test-pass-1');await w.click('form button');await w.wait_for_selector('.kp')
    rpc=lambda f,**a:w.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a]);tok=await w.evaluate("JSON.parse(localStorage.getItem('tm:staff')).token")
    it=lambda n:int(sql(f"select id from items where name='{n}'"))
    async def table(l,items):
        j=await rpc('join_table',p_table=sql(f"select code from tables where label='{l}'"),p_lat=23.5316,p_lng=87.3464,p_acc=10)
        for n in items: await rpc('cart_add',p_token=j['token'],p_item=it(n))
        await rpc('place_order',p_token=j['token'],p_req='r'+l);o=int(sql('select max(id) from orders'))
        for s in('accepted','ready','served'): await rpc('staff_order',p_tok=tok,p_order=o,p_status=s)
        return j['token']
    t1=await table('Table 1',['Cold Coffee','Chocolate Lassi','Kadak Chai','Max Cappuccino']) # 79+79+12+39=209
    await table('Table 2',['Cold Coffee']);await table('Table 3',['Cold Coffee'])
    await w.goto(U+'/staff');await w.click('#go');await w.click('.tabs [data-t=tables]');tb=lambda l:w.locator(f'.tb:has(h3:text-is("{l}"))').click()
    await tb('Table 1');ok(await w.inner_text('.seg .on')=='₹','starts in rupees');await w.fill('#disc','9');ok(await w.inner_text('#tt')=='₹200' and await w.is_hidden('#dl'),'rupee discount works as before')
    await w.click('.seg [data-v="%"]');ok(await w.input_value('#disc')=='' and await w.inner_text('#tt')=='₹209','switching clears the box, so 9 rupees never becomes 9%')
    await w.fill('#disc','10');ok(await w.inner_text('#tt')=='₹188' and '10% off' in await w.inner_text('#dl') and '₹21' in await w.inner_text('#dl'),'10% of ₹209 is ₹21, total ₹188');await w.wait_for_timeout(400);await w.screenshot(path=S+'x1.png')
    await w.fill('#disc','12.5');ok(await w.inner_text('#tt')=='₹183','12.5% works');await w.fill('#disc','150');ok(await w.inner_text('#tt')=='₹0' and '100% off' in await w.inner_text('#dl'),'never more than 100%')
    await w.fill('#disc','10');await w.evaluate("document.activeElement.blur()");await rpc('staff_pause',p_tok=tok,p_on=True);await rpc('staff_pause',p_tok=tok,p_on=False);await w.wait_for_timeout(700);ok(await w.input_value('#disc')=='10' and await w.inner_text('#tt')=='₹188','stays when the screen updates')
    await w.click('.pay [data-m=cash]');await w.wait_for_timeout(600);ok(sql("select discount||'/'||total from sessions order by opened_at limit 1")=='21.00/188.00','saved as ₹21 off, ₹188 paid');g=await rpc('guest_state',p_token=t1);ok(g['bill']['total']==188 and g['bill']['discount']==21,'guest sees the same bill');ok('after ₹21 discount' in sql("select string_agg(what,'|') from activity where what like '%discount%'"),'discount is in the log')
    await tb('Table 2');ok(await w.inner_text('.seg .on')=='%' and await w.input_value('#disc')=='','next table remembers %, but not the amount');await w.click('.pay [data-m=cash]');await w.wait_for_timeout(500)
    await rpc('admin_settings',p_tok=tok,p_new={'tax_pct':'5'});await w.reload();await w.click('#go');await w.click('.tabs [data-t=tables]');await tb('Table 3');await w.fill('#disc','10');t=await w.inner_text('#tt');print('tax case',t,(await w.inner_text('.panel')).replace(chr(10),' ')[:160]);ok(t=='₹75','discount comes off before tax');await w.click('.pay [data-m=upi]');await w.wait_for_timeout(500);ok(sql("select discount||'/'||total from sessions order by opened_at desc limit 1")=='8.00/75.00','screen and saved bill agree with tax')
    ok(await w.evaluate('document.documentElement.scrollWidth')<=390,'fits a phone');await b.close()
  print('ERRORS',errs)
asyncio.run(main())
