import asyncio,subprocess
from playwright.async_api import async_playwright
def sql(q): return subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True).stdout.strip()
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome');c=await b.new_context(viewport={'width':360,'height':740},geolocation={'latitude':23.5316,'longitude':87.3464},permissions=['geolocation'])
    g=await c.new_page();d=await c.new_cdp_session(g);await d.send('Emulation.setCPUThrottlingRate',{'rate':6});await d.send('Network.enable');await d.send('Network.emulateNetworkConditions',{'offline':False,'latency':300,'downloadThroughput':90000,'uploadThroughput':40000})
    await g.goto('http://localhost:8787/?t='+sql("select code from tables where label='Table 3'"));await g.wait_for_selector('.it')
    print('slow phone, slow 3G: menu visible at',await g.evaluate('Math.round(performance.now())'),'ms')
    await g.reload();await g.wait_for_selector('.it');print('second visit',await g.evaluate('Math.round(performance.now())'),'ms')
    m=await d.send('Runtime.getHeapUsage');print('memory MB',round(m['usedSize']/1e6,1))
    await d.send('Network.emulateNetworkConditions',{'offline':False,'latency':0,'downloadThroughput':-1,'uploadThroughput':-1});await g.wait_for_selector('[data-a=join]');await g.click('[data-a=join]');await g.wait_for_selector('#dock:not([hidden])');await g.wait_for_timeout(500)
    t=await g.evaluate("()=>new Promise(r=>{const b=document.querySelector('.add'),t=performance.now();b.click();requestAnimationFrame(()=>requestAnimationFrame(()=>r(Math.round(performance.now()-t))))})");print('tap Add to screen update',t,'ms')
    w=await b.new_context(viewport={'width':390,'height':760});s=await w.new_page();await s.goto('http://localhost:8787/staff');await s.fill('[name=n]','Ravi');await s.fill('[name=p]','246810');await s.click('form button');await s.wait_for_timeout(900)
    if await s.locator('[data-a=later]').is_visible(): await s.screenshot(path='build/m1.png');await s.click('[data-a=later]')
    await s.wait_for_timeout(300);await s.screenshot(path='build/m2.png')
    a=await (await b.new_context(viewport={'width':390,'height':760})).new_page();await a.goto('http://localhost:8787/admin');await a.fill('[name=n]','Owner');await a.fill('[name=p]','test-pass-1');await a.click('form button');await a.wait_for_timeout(900);await a.screenshot(path='build/m3.png')
    h=await b.new_page(viewport={'width':1100,'height':760});await h.goto('http://localhost:8787/');await h.wait_for_timeout(900);await h.screenshot(path='build/m4.png')
    await b.close()
asyncio.run(main())
