# Missed orders: red alert, admin warning, guest message, phone notifications, and no false alarms.
import asyncio,subprocess
from playwright.async_api import async_playwright,expect
S='/home/claude/teamax/build/';U='http://localhost:8787';errs=[]
def sql(q):
    r=subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True)
    if r.stderr: print('SQL',r.stderr[:200])
    return r.stdout.strip()
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m)
    if not c:errs.append(m)
EP='https://fcm.googleapis.com/fcm/send/test-device'
STUB='''(()=>{let s=null;const mk=()=>({endpoint:"%s",toJSON:()=>({keys:{p256dh:"B".repeat(87),auth:"a".repeat(22)}}),unsubscribe:async()=>{s=null;localStorage.removeItem("_ps")}});
PushManager.prototype.getSubscription=async()=>localStorage.getItem("_ps")?mk():null;PushManager.prototype.subscribe=async o=>{window._k=o.applicationServerKey.length;localStorage.setItem("_ps","1");return mk()};
const A=window.AudioContext;window._siren=0;const c=A.prototype.createOscillator;A.prototype.createOscillator=function(){const o=c.call(this);const st=o.start.bind(o);o.start=t=>{if(o.type=="square")window._siren++;st(t)};return o}})()'''%EP
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome')
    async def page(w,h):
        c=await b.new_context(viewport={'width':w,'height':h},geolocation={'latitude':23.5316,'longitude':87.3464},permissions=['geolocation','notifications']);await c.add_init_script(STUB);g=await c.new_page();g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))));return g
    ad=await page(1200,850);await ad.goto(U+'/admin');await ad.fill('[name=c]','LOCAL-TEST');await ad.fill('[name=n]','Owner');await ad.fill('[name=p]','test-pass-1');await ad.click('form button');await ad.wait_for_selector('.kp')
    rpc=lambda f,**a:ad.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a])
    tok=await ad.evaluate("JSON.parse(localStorage.getItem('tm:staff')).token");code=lambda l:sql(f"select code from tables where label='{l}'")
    w=await page(1180,820);await w.goto(U+'/staff');await w.fill('[name=n]','Owner');await w.fill('[name=p]','test-pass-1');await w.click('form button');await expect(w.locator('#strip b').first).to_be_visible()
    # phone alerts
    sql("update app.push_cfg set pub='%s'"%('B'+'A'*86));await ad.click('.tabs [data-t=settings]');ok(await ad.input_value('[name=late_mins]')=='3','starts at 3 minutes');await ad.click('[data-a=pushon]');await expect(ad.locator('#pb')).to_contain_text('This device gets missed-order alerts')
    ok(sql('select count(*) from push_subs')=='1' and await ad.evaluate('window._k')==65,'phone alerts turn on');await ad.locator('#pb').scroll_into_view_if_needed();await ad.screenshot(path=S+'m1.png')
    await ad.click('[data-a=pushtest]');await expect(ad.locator('#toast')).to_contain_text('Test sent');ok(sql("select title from app.push_queue")=='Alerts are working','test notification is queued');sql('delete from app.push_queue')
    bad=await rpc('staff_push_on',p_tok=tok,p_endpoint='https://evil.example/x',p_key='B'*87,p_auth='a'*22);ok(bad=={'error':'bad_push'},'only real browser notification services are accepted')
    ok('denied' in str(await rpc('push_work',p_hook='x')) and 'denied' in str(await rpc('push_keys',p_hook='x',p_pub='a',p_priv='b')),'the sending keys are out of reach');ok('auth' in str(await rpc('staff_push_key',p_tok='zzz')) and 'auth' in str(await rpc('staff_late',p_tok='zzz')),'needs a staff sign-in')
    async def order(l,item='Kadak Chai',sz=(390,800)):
        g=await page(*sz);await g.goto(f'{U}/?t={code(l)}');await g.click('[data-a=join]');await g.wait_for_timeout(700);await g.locator(f'.it:has(h3:text-is("{item}")) .add').click();await g.wait_for_timeout(350);await g.click('#cartbar button');await g.click('[data-a=place]');await expect(g.locator('.ord')).to_have_count(1);return g
    age=lambda n,m:sql(f"update orders set created_at=now()-interval '{m}' where number={n}")
    g=await order('Table 1');await expect(w.locator('#alert')).to_be_visible();ok(await w.get_attribute('#alert','class')!='late','a fresh order shows the normal alert');await w.wait_for_timeout(500);await w.click('#alert [data-a=later]');ok(await w.is_hidden('#alert'),'snoozed')
    age(1,'2 minutes 50 seconds');ok(sql('select app.escalate()')=='0' and not await g.locator('.ltb').count(),'nothing before 3 minutes')
    age(1,'3 minutes 5 seconds');n0=await w.evaluate('window._siren');ok(sql('select app.escalate()')=='1','missed at 3 minutes')
    await expect(w.locator('#alert.late')).to_be_visible();await w.wait_for_timeout(300);t=await w.inner_text('#alert');ok('not accepted for 3 min' in t and 'Table 1' in t,'alert returns in red although it was snoozed');ok(await w.evaluate('window._siren')>n0,'siren sounds');await w.screenshot(path=S+'m2.png')
    await expect(g.locator('.ltb')).to_contain_text('Nobody has accepted this yet');ok(await g.locator('.ltb a[href="tel:+917585888694"]').count()==1,'guest sees it and can call the cafe');await g.wait_for_timeout(3500);await g.screenshot(path=S+'m3.png')
    await expect(ad.locator('#late .strip')).to_contain_text('Table 1');ok(await ad.evaluate('window._siren')>0,'admin page warns with a sound');await ad.evaluate('scrollTo(0,0)');await ad.screenshot(path=S+'m4.png')
    ok(sql("select title||'|'||body from app.push_queue")=="Table 1 is still waiting|Nobody has accepted order 1 for 3 minutes. Tap to open the waiter screen.",'phone notification text')
    ok(sql("select count(*) from activity where flag and what like 'waited 3 minutes with nobody accepting order 1%'")=='1','log marks it as important');ok(sql('select app.escalate()')=='0','no repeat right away')
    await w.click('#alert [data-a=later]');ok(await w.is_hidden('#alert') and 'not accepted for 3 min' in await w.inner_text('#strip'),'snoozed again, a red bar stays on top');await w.click('.tabs [data-t=tables]');await w.wait_for_timeout(300);ok(await w.locator('#strip .lt').count()==1,'red bar is on every tab');await w.screenshot(path=S+'m5.png')
    sql('delete from app.push_queue');age(1,'6 minutes 2 seconds');a=sql('select app.escalate()');age(1,'9 minutes 2 seconds');c=sql('select app.escalate()');age(1,'15 minutes');d=sql('select app.escalate()');ok((a,c,d)==('1','1','0'),'phones are told 3 times, then it stops');ok(sql("select count(*) from activity where what like 'waited%'")=='1','one log line per order')
    # several at once
    g2=await order('Table 2');g3=await order('Table 3','Lemon Tea');await w.wait_for_timeout(600);age(2,'4 minutes');sql('select app.escalate()');await w.wait_for_timeout(700);await expect(w.locator('#alert.late')).to_be_visible();ok(await w.locator('.qc1').count()>=2 and await w.locator('.qc1.lt').count()>=1 and await w.locator('.qc1:not(.lt)').count()==1,'with several tables only the late ones are red');await w.screenshot(path=S+'m6.png')
    # accept clears everywhere
    await w.wait_for_timeout(600);o2=sql('select id from orders where number=2');await w.click(f'#alert [data-a=to][data-id="{o2}"]');await w.wait_for_timeout(900);ok(await g2.locator('.ltb').count()==0 and 'Being made' in await g2.inner_text('.ord'),'guest message goes when it is accepted')
    for n in (1,3): await rpc('staff_order',p_tok=tok,p_order=int(sql(f'select id from orders where number={n}')),p_status='accepted')
    await w.wait_for_timeout(900);ok(await w.is_hidden('#alert') and await w.locator('#strip .lt').count()==0,'waiter screen back to normal');await expect(ad.locator('#late .strip')).to_have_count(0);ok(True,'admin warning goes too');age(3,'20 minutes');ok(sql('select app.escalate()')=='0','accepted orders never alert')
    g4=await order('Table 4');await g4.click('[data-a=cancel]');await g4.click('[data-a=cancel]');await g4.wait_for_timeout(500);age(4,'5 minutes');ok(sql('select app.escalate()')=='0','cancelled orders never alert')
    # settings
    await ad.select_option('[name=late_mins]','0');await ad.click('#save');await ad.wait_for_timeout(500);g5=await order('Table 5');await w.wait_for_timeout(500);age(5,'30 minutes');ok(sql('select app.escalate()')=='0','can be switched off');await w.wait_for_timeout(5500);ok(await w.get_attribute('#alert','class')!='late','off on the waiter screen too')
    await rpc('admin_settings',p_tok=tok,p_new={'late_mins':'10'});age(5,'9 minutes');ok(sql('select app.escalate()')=='0','longer wait is respected')
    # alert turns red by itself even if the server timer fails, sign-out removes the phone
    await rpc('admin_settings',p_tok=tok,p_new={'late_mins':'3'});await w.evaluate('1');await expect(w.locator('#alert.late')).to_be_visible(timeout=20000);ok(True,'waiter screen turns red without the server timer')
    ok((await rpc('staff_push_off',p_tok=tok,p_endpoint=EP)).get('ok') and sql('select count(*) from push_subs')=='0','alerts turn off');await ad.reload();await ad.wait_for_selector('.kp');await ad.wait_for_timeout(600);ok(sql('select count(*) from push_subs')=='1','a phone that had alerts keeps them after reopening')
    await rpc('staff_logout',p_tok=tok);ok(sql('select count(*) from push_subs')=='0','signing out stops its notifications')
    m=await page(360,740);await m.goto(U+'/staff');await m.fill('[name=n]','Owner');await m.fill('[name=p]','test-pass-1');await m.click('form button');await expect(m.locator('#alert.late')).to_be_visible();await m.wait_for_timeout(400);await m.screenshot(path=S+'m7.png');ok(await m.evaluate('document.documentElement.scrollWidth')<=360,'fits a small phone')
    await b.close()
  print('ERRORS',errs)
asyncio.run(main())
