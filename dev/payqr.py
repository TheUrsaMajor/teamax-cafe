# Checkout when the cafe's UPI details are a printed counter QR: QR first, no button that UPI apps refuse.
import asyncio,subprocess,cv2,zxingcpp
from playwright.async_api import async_playwright,expect
S='/home/claude/teamax/build/';U='http://localhost:8787';errs=[]
def sql(q): return subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True).stdout.strip()
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m)
    if not c:errs.append(m)
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome')
    c=await b.new_context(viewport={'width':360,'height':740},has_touch=True,geolocation={'latitude':23.5316,'longitude':87.3464},permissions=['geolocation']);g=await c.new_page();g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))))
    sql("update settings set data=data||'{\"upi_id\":\"upi://pay?pa=Vyapar.100000000001@testbank&pn=Default&mc=8999&tr=STQU100000000001&cu=INR\",\"upi_name\":\"TeaMax Cafe\"}' where id=1")
    await g.goto(U+'/?t='+sql("select code from tables where label='Table 1'"));rpc=lambda f,**a:g.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a])
    await g.click('[data-a=join]');await g.wait_for_timeout(900);await g.locator('.it:has(h3:text-is("Kadak Chai")) .add').click();await g.click('#cartbar button');await g.click('[data-a=place]');await expect(g.locator('.ord')).to_have_count(1);tok=sql("select 1")
    sql("update orders set status='accepted'");await g.reload();await g.wait_for_timeout(1200);await g.evaluate("[...document.querySelectorAll('button')].find(b=>/order|bill/i.test(b.textContent)&&b.offsetParent&&!/start/i.test(b.textContent)).click()")
    await expect(g.locator('.pqr svg.qr')).to_be_visible()
    ok(await g.locator('a[href^="upi:"]').count()==0,'no button that the UPI app would refuse');ok('Pay ₹12 by UPI' in await g.inner_text('.pqr'),'QR is there straight away with the amount');await g.locator('.pqr').scroll_into_view_if_needed();await g.screenshot(path=S+'q1.png')
    async with g.expect_download() as d: await g.click('[data-a=saveqr]')
    await (await d.value).save_as(S+'q2.png');v=zxingcpp.read_barcodes(cv2.imread(S+'q2.png'))[0].text;ok('pa=Vyapar.100000000001@testbank' in v and 'am=12.00' in v and 'tr=STQU100000000001' in v,'saved picture scans with the right shop and amount')
    await g.click('[data-a=saypaid]');await expect(g.locator('.orders')).to_contain_text('checking your payment');ok(True,'guest can tell the staff');ok(await g.evaluate('document.documentElement.scrollWidth')<=360,'fits a small phone')
    await b.close()
  print('ERRORS',errs)
asyncio.run(main())
