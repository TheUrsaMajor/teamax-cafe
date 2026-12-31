import asyncio
from playwright.async_api import async_playwright,expect
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome');c=await b.new_context(viewport={'width':390,'height':760},geolocation={'latitude':23.5316,'longitude':87.3464},permissions=['geolocation']);a=await c.new_page()
    await a.goto('http://localhost:8787/admin');await a.fill('[name=c]','LOCAL-TEST');await a.fill('[name=n]','Owner');await a.fill('[name=p]','test-pass-1');await a.click('form button');await a.click('.tabs [data-t=tables]');await expect(a.locator('.qrs .box')).to_have_count(11)
    await a.click('[data-a=tbl]:has-text("Add table")');print('suggested name:',await a.input_value('#tf [name=l]'));await a.fill('#tf [name=a]','Outside');await a.click('#save');await expect(a.locator('.qrs .box')).to_have_count(12);await expect(a.locator('.qrs .qr')).to_have_count(12)
    u=await a.locator('.qrs .box:has(h2:text-is("Table 7")) a').first.get_attribute('href');g=await c.new_page();await g.goto(u);await g.click('[data-a=join]');await expect(g.locator('#where h1')).to_have_text('Table 7');print('new table QR opens and joins')
    r=await a.locator('.qrs .box:has(h2:text-is("Table 7"))').first.locator('[data-a=tbl]').click();await a.click('[data-a=deltbl]');await a.click('[data-a=deltbl]');await a.wait_for_timeout(400);print('delete while in use:',await a.inner_text('#toast'))
    await b.close()
asyncio.run(main())
