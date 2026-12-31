# Customise button on the menu, one-tap Add, and + repeating the same choice.
import asyncio,subprocess
from playwright.async_api import async_playwright,expect
S='/home/claude/teamax/build/';U='http://localhost:8787';errs=[];n=0
def sql(q): return subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True).stdout.strip()
def ok(c,m):
    global n;n+=1;print(('PASS ' if c else 'FAIL ')+m)
    if not c:errs.append(m)
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome');c=await b.new_context(viewport={'width':390,'height':800},device_scale_factor=2,geolocation={'latitude':23.5316,'longitude':87.3464},permissions=['geolocation']);g=await c.new_page();g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))))
    sql("update settings set data=data||'{\"enforce_hours\":\"false\"}'");sql("update items set available=false where name='Paan Chai'")
    await g.goto(U+'/?t='+sql("select code from tables where id=1"));await g.click('[data-a=join]');await g.wait_for_timeout(800);it=lambda x:g.locator(f'.it:has(h3:text-is("{x}"))')
    L=lambda:sql("select string_agg(i.name||'|'||c.qty||'|'||c.note||'|'||array_to_string(c.addons,','),';' order by c.id) from cart_items c join items i on i.id=c.item_id")
    ok(await g.locator('.cz').count()==122 and await it('Paan Chai').locator('.cz').count()==0,'every item has Customise, except sold out ones');await g.screenshot(path=S+'z1.png')
    r=await it('Kadak Chai').evaluate("e=>{const a=e.querySelector('.cz').getBoundingClientRect(),b=e.querySelector('.add').getBoundingClientRect();return a.bottom<=b.top+1&&a.height>=30}");ok(r,'it sits above Add and is easy to tap')
    await it('Kadak Chai').locator('.add').click();await g.wait_for_timeout(500);ok(await g.locator('#sheet.on').count()==0 and L()=='Kadak Chai|1||','Add is one tap, no pop-up')
    await it('Masala Chai').locator('.cz').click();await g.wait_for_timeout(300);await g.screenshot(path=S+'z2.png');ok('ice' not in ' '.join(await g.locator('[data-a=chip]').all_inner_texts()),'no ice choice on hot chai');await g.click('[data-a=chip]>>nth=0');await g.fill('#inote',await g.input_value('#inote')+', extra hot');await g.click('[data-a=pq][data-d="1"]');await g.click('#pa');await g.wait_for_timeout(500);x=L();ok('Masala Chai|2|' in x and 'extra hot' in x,'instructions and quantity 2 saved: '+x)
    await it('Masala Chai').locator('[data-a=add]').click();await g.wait_for_timeout(500);ok(L().count('Masala Chai')==1 and 'Masala Chai|3|' in L(),'+ adds one more with the same instructions')
    await g.click('#rail button:has-text("Maggi")');await g.wait_for_timeout(500);await it('Masala Maggi').locator('.add').click();await g.wait_for_timeout(500);ok('Masala Maggi|1||' in L() and await g.locator('#sheet.on').count()==0,'Maggi also adds in one tap')
    await it('Cheesy Maggi').locator('.cz').click();await g.click('.opt:has-text("Extra cheese")');await g.click('#pa');await g.wait_for_timeout(500);await it('Cheesy Maggi').locator('[data-a=add]').click();await g.wait_for_timeout(500);ok('Cheesy Maggi|2||Extra cheese' in L(),'cheese kept when adding another')
    await it('Masala Maggi').locator('.cz').click();await g.fill('#inote','no onion');await g.click('#pa');await g.wait_for_timeout(500);await it('Masala Maggi').locator('[data-a=add]').click();await g.wait_for_timeout(300);ok(await g.locator('.cart').count()==1,'two versions of one item: + opens the cart to choose');await g.click('#sheet [data-a=close]');await g.wait_for_timeout(300)
    await g.click('#rail button:has-text("Eggs")');await g.wait_for_timeout(600);om=it('Masala Omelette');ok(await om.locator('.qx').inner_text()=='Extra cheese ₹15' and await it('Boiled Eggs (2)').locator('.qx').count()==0 and await g.locator('.qx').count()==6,'cheese button on Maggi and omelettes only (one hidden while two versions are in the cart)')
    await om.locator('.qx').click();ok(await om.locator('.qx.on').count()==1 and 'Masala Omelette' not in L(),'ticking alone adds nothing');await g.screenshot(path=S+'z4.png');await om.locator('.add').click();await g.wait_for_timeout(500);ok('Masala Omelette|1||Extra cheese' in L(),'Add puts it in with cheese')
    await om.locator('[data-a=add]').click();await g.wait_for_timeout(400);await om.locator('.qx').click();await g.wait_for_timeout(600);ok('Masala Omelette|2||' in L() and 'Masala Omelette|2||Extra' not in L() and L().count('Masala Omelette')==1,'untick in the cart removes cheese, keeps quantity 2');await om.locator('.qx').click();await g.wait_for_timeout(600);ok('Masala Omelette|2||Extra cheese' in L() and L().count('Masala Omelette')==1,'tick again puts it back')
    await om.locator('.qx').click();await om.locator('.qx').click();await om.locator('.qx').click();await om.locator('[data-a=add]').click();await g.wait_for_timeout(1200);x=L();ok(x.count('Masala Omelette')==1 and 'Masala Omelette|3||;' in x+';','fast tapping ends in the right state: '+x)
    await g.click('#rail button:has-text("Burgers")');await g.wait_for_timeout(500);await it('Mint Burger').locator('.add').click();await g.wait_for_timeout(300);ok(await g.locator('#pa').is_visible(),'burgers still ask veg, paneer or chicken');await g.click('#sheet [data-a=close]');await g.wait_for_timeout(300);await g.screenshot(path=S+'z3.png')
    bad=[]
    for w in (320,360,412,768,1024,1280):
        await g.set_viewport_size({'width':w,'height':800});await g.wait_for_timeout(200)
        if await g.evaluate("[...document.querySelectorAll('.it')].some(e=>e.getClientRects().length&&[...e.querySelectorAll('.p,.cz,.act')].some(x=>x.getBoundingClientRect().right>e.getBoundingClientRect().right+1))||document.documentElement.scrollWidth>innerWidth"): bad.append(w)
    ok(not bad,f'fits phones and tablets {bad}');await b.close()
  print(n,'checks,',len(errs),'problems',errs)
asyncio.run(main())
