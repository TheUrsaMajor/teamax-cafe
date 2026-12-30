import asyncio
from playwright.async_api import async_playwright
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome')
    for w in (320,360,390,800,1200):
      g=await b.new_page(viewport={'width':w,'height':740});await g.goto('http://localhost:8787/');await g.wait_for_selector('.it');await g.add_style_tag(content='.cat{content-visibility:visible!important}')
      r=await g.evaluate("()=>{const W=document.querySelector('#list').getBoundingClientRect().right;return [...document.querySelectorAll('.it *,.cat header *')].filter(e=>e.getBoundingClientRect().right>W+1).length+' cut off, page overflow '+(document.documentElement.scrollWidth-innerWidth)}");print(w,r)
    await b.close()
asyncio.run(main())
