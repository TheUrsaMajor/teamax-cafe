# One-tap Bluetooth printing, with a pretend printer that records the dots it is sent.
import asyncio,subprocess
from playwright.async_api import async_playwright,expect
from PIL import Image
S='/home/claude/teamax/build/';U='http://localhost:8787';errs=[]
FAKE="""(()=>{const P=window.__p={mode:'ok',opens:0,closes:0,asked:0,data:[],prints:0};window.print=()=>P.prints++;
const port={writable:null,async open(){P.opens++;if(P.mode=='off')throw new DOMException('x','NetworkError');if(P.mode=='first'){P.mode='ok';throw new DOMException('x','NetworkError')}this.writable=new WritableStream({write(c){if(P.mode=='die')throw new Error('gone');for(const x of c)P.data.push(x)}})},async close(){P.closes++;this.writable=null},async forget(){localStorage.removeItem('granted')}};
Object.defineProperty(navigator,'serial',{configurable:true,value:{async getPorts(){return localStorage.getItem('granted')?[port]:[]},async requestPort(){P.asked++;if(P.mode=='cancel')throw new DOMException('x','NotFoundError');localStorage.setItem('granted','1');return port}}});
const mk=(u,p)=>({uuid:u,properties:p,async writeValueWithResponse(b){if(b.length>180)throw new Error('big');for(const x of b)P.data.push(x)},async writeValueWithoutResponse(b){for(const x of b)P.data.push(x)}});
const dev={id:'le1',gatt:{connected:false,async connect(){P.leopens=(P.leopens||0)+1;this.connected=true;return this},disconnect(){this.connected=false},async getPrimaryServices(){return P.mode=='notprinter'?[]:[{async getCharacteristics(){return [mk('0000ff01-0000-1000-8000-00805f9b34fb',{notify:true}),mk('0000ff03-0000-1000-8000-00805f9b34fb',{writeWithoutResponse:true}),mk('0000ff02-0000-1000-8000-00805f9b34fb',{write:true})]}}]}}};
Object.defineProperty(navigator,'bluetooth',{configurable:true,value:{async requestDevice(){P.leasked=(P.leasked||0)+1;if(P.mode=='cancel')throw new DOMException('User cancelled the requestDevice() chooser.','NotFoundError');return dev}}});})()"""
def sql(q): return subprocess.run(['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','teamax','-Atc',q],capture_output=True,text=True).stdout.strip()
def ok(c,m):
    print(('PASS ' if c else 'FAIL ')+m)
    if not c:errs.append(m)
def decode(d,f=None):
    i=0;rows=[];W=0;bad=None
    while i<len(d):
        a=d[i:i+2]
        if a==[27,64]: i+=2
        elif a==[27,97]: i+=3
        elif a==[27,74]: bad='feed command, some printers ignore it';break
        elif a==[27,100]: i+=3
        elif a==[29,86]: i+=4
        elif d[i:i+4]==[29,118,48,0]:
            n=d[i+4]+256*d[i+5];h=d[i+6]+256*d[i+7];i+=8;W=n*8
            for _ in range(h): rows.append(d[i:i+n]);i+=n
        else: bad=(i,d[i:i+8]);break
    im=Image.new('1',(W or 8,max(1,len(rows))),1)
    for y,r in enumerate(rows):
        if r:
            for x in range(W):
                if r[x>>3]&(128>>(x&7)): im.putpixel((x,y),0)
    if f: im.save(f)
    return W,len(rows),bad,im
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(channel='chrome')
    async def page(fake=True,ua=None):
        c=await b.new_context(viewport={'width':1180,'height':900},**({'user_agent':ua} if ua else {}));await c.add_init_script(FAKE if fake else "Object.defineProperty(Navigator.prototype,'serial',{get:undefined});delete Navigator.prototype.serial;Object.defineProperty(Navigator.prototype,'bluetooth',{get:undefined});delete Navigator.prototype.bluetooth");g=await c.new_page();g.on('pageerror',lambda e:(print('ERR',e),errs.append(str(e))));return g
    ad=await page();await ad.goto(U+'/admin');await ad.fill('[name=c]','LOCAL-TEST');await ad.fill('[name=n]','Owner');await ad.fill('[name=p]','test-pass-1');await ad.click('form button');await ad.wait_for_selector('.kp')
    rpc=lambda f,**a:ad.evaluate("async([f,a])=>(await (await fetch('/rest/v1/rpc/'+f,{method:'POST',body:JSON.stringify(a)})).json())",[f,a]);tok=await ad.evaluate("JSON.parse(localStorage.getItem('tm:staff')).token")
    await rpc('admin_settings',p_tok=tok,p_new={'fssai':'22345678901234','paper_mm':'58','upi_id':'upi://pay?pa=Vyapar.100000000001@testbank&pn=Default&mc=8999&tr=STQU100000000001&cu=INR','upi_name':'TeaMax Cafe'})
    I=lambda n:int(sql(f"select id from items where name='{n}'"));k=[0]
    async def order(l):
        t=(await rpc('join_table',p_table=sql(f"select code from tables where label='{l}'"),p_lat=23.5316,p_lng=87.3464,p_acc=10))['token']
        for n,v,q,a in [('Max Crunch Combo','Chicken, Chips',2,['Cheese','Mocktail']),('Kadak Chai','',3,[])]: await rpc('cart_add',p_token=t,p_item=I(n),p_variant=v,p_qty=q,p_addons=a)
        k[0]+=1;await rpc('place_order',p_token=t,p_req='r%d'%k[0],p_note='Less sugar');return int(sql('select max(id) from orders'))
    w=await page()
    async def signin(w):
        await w.goto(U+'/staff');await w.fill('[name=n]','Owner');await w.fill('[name=p]','test-pass-1');await w.click('form button');await w.wait_for_timeout(600)
    await signin(w);tab=lambda t:w.click(f'.tabs [data-t={t}]');st=lambda x:w.evaluate('__p.'+x)
    async def mode(m): await w.evaluate("m=>{__p.mode=m;__p.data=[]}",m)
    o1=await order('Table 1')
    for s in('accepted','ready','served'): await rpc('staff_order',p_tok=tok,p_order=o1,p_status=s)
    await w.wait_for_timeout(800);await tab('bills');await expect(w.locator('.prn')).to_contain_text('Connect printer')
    # without a printer set up, the usual print window
    await tab('tables');await w.locator('.tb:has(h3:text-is("Table 1"))').click();await w.click('[data-a=tbill]');await w.click('[data-a=bprint]');await w.wait_for_timeout(600);ok(await st('prints')==1 and await st('opens')==0,'no printer set up: the print window as before');await w.click('#sheet [data-a=close]');await tab('bills')
    await mode('cancel');await w.click('[data-a=pset]');await w.wait_for_timeout(300);ok('No printer chosen' in await w.inner_text('#toast') and 'Connect printer' in await w.inner_text('.prn'),'closing the list changes nothing')
    await mode('first');await w.click('[data-a=pset]');await expect(w.locator('.prn')).to_contain_text('is set up',timeout=8000);W,H,bad,im=decode(await st('data'),S+'p0.png');ok(W==384 and bad is None and H>150,f'connects even if the printer misses the first try, test page {W}x{H}');await w.screenshot(path=S+'p4.png')
    # bill
    await mode('ok');await tab('tables');await w.locator('.tb:has(h3:text-is("Table 1"))').click();await w.click('[data-a=tbill]');await w.click('[data-a=bprint]');await expect(w.locator('#toast')).to_contain_text('Sent to the printer',timeout=8000);d=await st('data');W,H,bad,im=decode(d,S+'p1.png');ok(W==384 and bad is None and H>700,f'bill prints in one tap: {W}x{H} dots, {len(d)//1024} KB');import cv2,numpy as np,zxingcpp
    def scan(im,blur=0):
        a=np.array(im.convert('L'));a=cv2.copyMakeBorder(a,30,30,30,30,cv2.BORDER_CONSTANT,value=255);a=cv2.GaussianBlur(a,(0,0),blur) if blur else a;r=zxingcpp.read_barcodes(a);return r[0].text if r else ''
    ok('am=444.00' in scan(im) and 'am=444.00' in scan(im,2.2),'the payment QR on paper scans, also when blurred');ok(await st('prints')==1 and await st('asked')==2,'no print window and no question');bb=im.convert('L').point(lambda x:255-x).getbbox();ok(bb[0]<=4 and bb[2]>=380,f'uses the full width {bb}')
    n=sql("select prints from sessions");await w.wait_for_timeout(15500);await mode('off');await w.click('[data-a=bprint]');await expect(w.locator('#toast')).to_contain_text("isn't answering",timeout=8000);ok(sql("select prints from sessions")==n,'printer off: clear message, not counted as printed')
    await mode('ok') ;await w.click('#sheet [data-a=close]')
    # kitchen slip
    o2=await order('Table 2');await rpc('staff_order',p_tok=tok,p_order=o2,p_status='accepted');await tab('orders');await w.wait_for_timeout(900);ok(await w.evaluate('__p.data.length')==0,'automatic slips are off at first');await w.click('[data-a=print]');await w.wait_for_timeout(1200);W,H,bad,im=decode(await st('data'),S+'p2.png');ok(W==384 and bad is None and H>250 and sql(f'select kots from orders where id={o2}')=='1',f'kitchen slip in one tap {W}x{H}')
    # automatic
    await tab('bills');await w.click('[data-a=pauto]');await mode('ok');o3=await order('Table 3');await w.wait_for_timeout(900);ok(await w.evaluate('__p.data.length')==0,'nothing prints before accepting');await w.click('#alert [data-s=accepted]');await w.wait_for_timeout(2000);ok(decode(await st('data'))[2] is None and await w.evaluate('__p.data.length')>3000 and sql(f'select kots from orders where id={o3}')=='1','accepting prints the slip by itself')
    L=await w.evaluate('__p.data.length');o4=await order('Table 4');await w.wait_for_timeout(700);await rpc('staff_order',p_tok=tok,p_order=o4,p_status='accepted');await w.wait_for_timeout(2500);ok(sql(f'select kots from orders where id={o4}')=='1' and await w.evaluate('__p.data.length')>L,'also when another device accepts it');await w.wait_for_timeout(1500);ok(sql("select string_agg(kots::text,',' order by id) from orders")=='0,1,1,1','each slip prints once')
    await mode('die');o5=await order('Table 5');await w.wait_for_timeout(700);await rpc('staff_order',p_tok=tok,p_order=o5,p_status='accepted');await expect(w.locator('#toast')).to_contain_text('Table 5, order',timeout=9000);ok('did not print' in await w.inner_text('#toast') and sql(f'select kots from orders where id={o5}')=='0','a slip that fails says so')
    await mode('ok');await w.reload();await w.wait_for_timeout(500)
    if await w.is_visible('#go'): await w.click('#go')
    await w.wait_for_timeout(900);ok(await w.evaluate('__p.data.length')==0,'reloading does not print old orders');await tab('bills');ok('is set up' in await w.inner_text('.prn'),'printer is remembered after a reload');await w.click('[data-a=ptest]');await w.wait_for_timeout(1000);ok(await w.evaluate('__p.data.length')>1000 and await st('asked')==0,'prints again without asking')
    await w.wait_for_timeout(15500);ok(await st('closes')>=1,'lets go of the printer when idle');await w.click('[data-a=poff]');await expect(w.locator('.prn')).to_contain_text('Connect printer');ok(True,'printer can be removed')
    # low energy printers
    await mode('cancel');await w.click('[data-a=pfind]');await expect(w.locator('#toast')).to_contain_text('No printer chosen');await mode('notprinter');await w.click('[data-a=pfind]');await expect(w.locator('#toast')).to_contain_text("isn't a printer",timeout=8000);ok('Connect printer' in await w.inner_text('.prn'),'picking headphones by mistake is explained')
    await mode('ok');await w.click('[data-a=pfind]');await expect(w.locator('.prn')).to_contain_text('is set up',timeout=9000);W,H,bad,im=decode(await st('data'));ok(W==384 and bad is None and H>150,'low energy printer connects and prints the test page');n=await st('leasked');await mode('ok');await w.click('[data-a=ptest]');await w.wait_for_timeout(1500);ok(await st('leasked')==n and decode(await st('data'))[2] is None and await w.evaluate('__p.data.length')>1000,'prints again without asking');await w.screenshot(path=S+'p5.png')
    await w.reload();await w.wait_for_timeout(500)
    if await w.is_visible('#go'): await w.click('#go')
    await tab('bills');await w.wait_for_timeout(300);await w.click('[data-a=ptest]');await expect(w.locator('#toast')).to_contain_text('Sent to the printer',timeout=8000);ok(await st('leasked')==1,'after a reload it asks once');await w.click('[data-a=poff]');await expect(w.locator('.prn')).to_contain_text('Search nearby');await w.screenshot(path=S+'p6.png')
    # admin, 80 mm
    await rpc('admin_settings',p_tok=tok,p_new={'paper_mm':'80'});await rpc('staff_close',p_tok=tok,p_session=sql("select id from sessions where table_id=(select id from tables where label='Table 1')"),p_method='cash',p_discount=0);await ad.click('.tabs [data-t=bills]');await ad.click('[data-a=pset]');await expect(ad.locator('.prn')).to_contain_text('is set up',timeout=8000);await ad.evaluate('__p.data=[]');await ad.click('.bi');await ad.click('[data-a=bprint]');await ad.wait_for_timeout(1500);W,H,bad,im=decode(await ad.evaluate('__p.data'),S+'p3.png');ok(W==576 and bad is None,f'admin page, 3 inch paper {W}x{H}')
    # RawBT, in an older browser
    o=await page(False,'Mozilla/5.0 (Linux; Android 13; Tab) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36');await o.add_init_script("window.__r=[];window.print=()=>window.__r.push('window');addEventListener('click',e=>{const a=e.target.closest&&e.target.closest('a[href^=\"intent:\"]');if(a){e.preventDefault();__r.push(a.href)}},true)");await signin(o);await o.click('.tabs [data-t=bills]');ok('Update Chrome' in await o.inner_text('.prn'),'an old browser is told to update')
    await o.click('[data-a=praw]');await expect(o.locator('.prn')).to_contain_text('through RawBT',timeout=8000);await o.evaluate('__r.length=0');await o.click('.bi');await o.click('[data-a=bprint]');await o.wait_for_timeout(1500);R=await o.evaluate('__r')
    import re,base64
    m=re.fullmatch(r'intent:base64,([A-Za-z0-9+/=]+)#Intent;scheme=rawbt;package=ru\.a402d\.rawbtprinter;end;',R[0]);W,H,bad,im=decode(list(base64.b64decode(m[1])));ok(len(R)==1 and W==576 and bad is None and H>500,f'RawBT gets the whole bill in one tap, no print window ({len(R[0])//1024} KB)');await o.reload();await o.wait_for_timeout(600);await o.click('#sheet [data-a=close]') if await o.is_visible('#sheet [data-a=close]') else None
    if await o.is_visible('#go'): await o.click('#go')
    await o.click('.tabs [data-t=bills]');ok('through RawBT' in await o.inner_text('.prn') and await o.locator('[data-a=pauto]').count()==0,'RawBT is remembered');await o.screenshot(path=S+'p7.png')
    await b.close()
  print('ERRORS',errs)
asyncio.run(main())
