# Plus, minus, Customise and the menu browser while a waiter takes an order.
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
    async def page(w,h,**k):
        g=await (await b.new_context(viewport={'width':w,'height':h},**k)).new_page();g.set_default_timeout(8000);g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))));return g
    ad=await page(1200,900);await ad.goto(U+'/admin');await ad.fill('[name=c]','LOCAL-TEST');await ad.fill('[name=n]','Owner');await ad.fill('[name=p]','test-pass-1');await ad.click('form button');await ad.wait_for_selector('.kp')
    rpc=lambda f,**a:ad.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a]);tok=await ad.evaluate("JSON.parse(localStorage.getItem('tm:staff')).token")
    await rpc('admin_save_staff',p_tok=tok,p_id=None,p_name='Raja',p_role='waiter',p_secret='waiter-1');I=lambda n:int(sql(f"select id from items where name='{n}' limit 1"))
    for name,w,h,k in(('tablet',1180,820,{}),('phone',360,720,dict(has_touch=True,is_mobile=True)),('upright',820,1180,{})):
      wide=w>=900;g=await page(w,h,**k);await g.goto(U+'/staff');await g.fill('[name=n]','Raja');await g.fill('[name=p]','waiter-1');await g.click('form button');await g.wait_for_timeout(700)
      while await g.locator('#alert:not([hidden])').count(): await g.click('#alert [data-a=later]');await g.wait_for_timeout(150)
      await g.click('.tabs [data-t=tables]');tbl={'tablet':'Table 1','phone':'Table 2','upright':'Table 3'}[name];await g.locator(f'.tb:has(h3:text-is("{tbl}"))').click();await g.wait_for_selector('.opx')
      T=lambda n:g.locator(f'.opx:has(.nm:text-matches("^\\\\s*{n}\\\\s*$"))').first;find=lambda q:g.fill('#opq',q);tot=lambda:g.evaluate("(JSON.parse(localStorage.getItem('tm:draft'))||{})");L=lambda:g.evaluate("Object.values(JSON.parse(localStorage.getItem('tm:draft'))||{}).flatMap(d=>d.lines.map(l=>l.q+' '+l.n+(l.v?' '+l.v:'')+(l.a.length?' +'+l.a.join('+'):'')+(l.t?' '+l.t:'')))")
      st=T('Kadak Chai');await g.click('.opc button:has-text("Chai")');await st.locator('.add').click();await st.locator('[data-a=opplus]').click();await st.locator('[data-a=opplus]').click();await st.locator('[data-a=opless]').click();ok(await L()==['2 Kadak Chai'] and await st.locator('.step b').inner_text()=='2',f'{name}: add, plus, minus on the item')
      await T('Masala Chai').locator('.add').click();await T('Masala Chai').locator('[data-a=opless]').click();ok(await L()==['2 Kadak Chai'] and await T('Masala Chai').locator('.add').count()==1,f'{name}: minus to zero brings Add back')
      await g.evaluate("()=>{const s=[...document.querySelectorAll('.opx')].find(x=>/Kadak/.test(x.textContent)).querySelector('[data-a=opplus]');for(let i=0;i<30;i++)[...document.querySelectorAll('.opx')].find(x=>/Kadak/.test(x.textContent)).querySelector('[data-a=opplus]').click()}");ok(await L()==['20 Kadak Chai'],f'{name}: fast tapping stops at 20')
      for _ in range(18): await st.locator('[data-a=opless]').click()
      tp=T('Green Tea').locator('.nm');await (tp.tap() if k else tp.click());await g.wait_for_timeout(80);await (tp.tap() if k else tp.click());await T('Green Tea').locator('[data-a=opless]').click();await T('Green Tea').locator('[data-a=opless]').click();ok(await L()==['2 Kadak Chai'],f'{name}: tapping the name adds too')
      # customise an item that is in the order already: choose which, or add another
      await T('Kadak Chai').locator('[data-a=opcz]').click();await expect(g.locator('.opw')).to_be_visible();await g.click('.opw [data-a=opnew]');await g.click('[data-a=opchip]:has-text("No sugar")');await g.screenshot(path=S+f'k-{name}-1.png');await g.click('#oppa');ok(await L()==['2 Kadak Chai','1 Kadak Chai No sugar'] and await st.locator('.step b').inner_text()=='3',f'{name}: a customised one is its own line, the item shows 3')
      await st.locator('[data-a=opless]').click();await expect(g.locator('.opw .opr')).to_have_count(2);await g.screenshot(path=S+f'k-{name}-2.png');await g.locator('.opw .opr').nth(1).locator('[data-d="1"]').click();ok(await L()==['2 Kadak Chai','2 Kadak Chai No sugar'],f'{name}: with two kinds, minus asks which one');await g.locator('.opw .opr').nth(1).locator('[data-d="-1"]').click();await g.locator('.opw .opr').nth(1).locator('[data-d="-1"]').click();await g.locator('.opw .opr').nth(0).locator('[data-d="-1"]').click();await g.locator('.opw .opr').nth(0).locator('[data-d="-1"]').click();ok(await L()==[] and not await g.evaluate("document.querySelector('#sheet').classList.contains('on')"),f'{name}: emptied there, the sheet closes')
      # choices: Add asks, plus repeats the same
      await find('classic burger');c=T('Classic Burger');await c.locator('.add').click();await g.check('#opf input[value=Chicken]');await g.check('#opf input[value="Extra cheese"]');await g.click('#oppa');await c.locator('[data-a=opplus]').click();ok(await L()==['2 Classic Burger Chicken +Extra cheese'],f'{name}: plus repeats the same choice');await c.locator('.nm').click();ok(await g.locator('#opf').is_visible(),f'{name}: tapping the name offers a fresh choice');await g.check('#opf input[value=Veg]');await g.click('#oppa');ok(len(await L())==2,f'{name}: veg one added next to it');await find('')
      # the browser
      await g.locator('[data-a=browse]:visible').click();await expect(g.locator('.browse')).to_be_visible();ok(await g.locator('.browse .bj').count()==await g.locator('.opc button').count(),f'{name}: browser lists every section');await g.wait_for_timeout(300);await g.screenshot(path=S+f'k-{name}-3.png')
      B=lambda sec:g.locator(f'.browse .br:has(b:text-is("{sec}")) .bf');R=lambda n:g.locator(f'.browse li:has(span:text-matches("^{n}"))').first
      await B('Chai').click();await B('Burgers').click();await R('Elaichi Chai').locator('.add').click();await R('Elaichi Chai').locator('[data-a=opplus]').click();ok('2 Elaichi Chai' in await L() and '2 in this order' in await g.locator('.browse .br:has(b:text-is("Chai"))').inner_text(),f'{name}: adding inside the browser')
      await R('Tandoori Burger').locator('.add').click();await g.click('#oppa');await expect(g.locator('.browse')).to_be_visible();ok(await g.locator('.browse .bf[aria-expanded=true]').count()==2 and await R('Tandoori Burger').locator('.step b').inner_text()=='1',f'{name}: after choosing options the browser is back, same sections open');await R('Elaichi Chai').scroll_into_view_if_needed();await g.screenshot(path=S+f'k-{name}-4.png')
      await R('Elaichi Chai').locator('[data-a=opcz]').first.click();await g.click('.opw [data-a=opnew]');await g.fill('#opnote','Less hot');await g.click('#oppa');await expect(g.locator('.browse')).to_be_visible();await R('Elaichi Chai').locator('[data-a=opplus]').click();await g.click('.opw [data-a=opbk]');ok(await g.locator('.browse').is_visible(),f'{name}: back to the menu from the which-one list')
      # something goes off while the browser is open
      await rpc('staff_stock',p_tok=tok,p_ids=[I('Rose Chai')],p_on=False);await expect(R('Rose Chai')).to_contain_text('Sold out');ok(await g.locator('.browse .bf[aria-expanded=true]').count()==2,f'{name}: sold out shows at once, sections stay open');await rpc('staff_stock',p_tok=tok,p_ids=[I('Rose Chai')],p_on=True)
      await g.locator('.browse .bj:has(b:text-is("Momos"))').click();await g.wait_for_timeout(200);ok(await g.inner_text('.opc .on span')=='Momos',f'{name}: tapping a section goes there')
      ok(await g.evaluate('document.documentElement.scrollWidth')<=w and await g.evaluate("[...document.querySelectorAll('.opx')].every(x=>x.scrollWidth<=x.clientWidth+1&&x.querySelector('.cz')?.getBoundingClientRect().right<=x.getBoundingClientRect().right)"),f'{name}: everything fits');await g.screenshot(path=S+f'k-{name}-5.png')
      want=sorted(await L());await g.locator('[data-a=browse]:visible').click();await g.click('[data-a=opdone]');
      if not wide: await g.wait_for_selector('.opo .opr');await g.screenshot(path=S+f'k-{name}-6.png')
      n=int(sql('select count(*) from orders'));await g.locator('[data-a=opsend]:visible').click();await expect(g.locator('#toast')).to_contain_text('sent for '+tbl);got=sorted(sql("select i.qty||' '||i.name||case when i.variant<>'' then ' '||i.variant else '' end||case when cardinality(i.addons)>0 then ' +'||array_to_string(i.addons,'+') else '' end||case when i.note<>'' then ' '||i.note else '' end from order_items i where order_id=(select max(id) from orders)").split('\n'));ok(got==want and int(sql('select count(*) from orders'))==n+1,f'{name}: the kitchen gets exactly this {got}')
      await g.click('.tabs [data-t=menu]');await g.wait_for_selector('.sw');await g.click('.tools [data-a=browse]');ok(await g.locator('.browse .sw').count()>20 and await g.locator('.browse .add').count()==0,f'{name}: the Menu on/off tab keeps its own browser');sql("update orders set status='accepted' where status='new'");await g.close()
    await b.close()
  print('ERRORS',errs)
asyncio.run(main())
