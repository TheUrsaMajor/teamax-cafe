-- The counter till. One tablet keeps working without internet and sends what it did once the connection is back.
-- Rules: every action has its own key and is applied once; a bill closed at the till stays exactly as it was printed and paid;
-- when something changed in both places, nothing is dropped or merged by guessing: it is kept apart and a person is told.
-- Also here: a list of problems (screens that broke, failed backups, a silent tablet) with an alert to the admins' phones.
create table app.tills(dev text primary key check(length(dev) between 16 and 60),name text not null,by_name text not null,at timestamptz not null default now(),active boolean not null default true,tok text,seen timestamptz not null default now(),away boolean not null default false,free boolean not null default false,out_at timestamptz,bill_n int not null);
create unique index one_till on app.tills(active) where active;
create table app.till_ops(key text primary key,dev text not null,at timestamptz not null default now(),op jsonb not null,ok boolean not null,res text);
create table app.till_map(sid uuid primary key,real uuid not null);
create table public.faults(id bigint generated always as identity primary key,key text not null unique,kind text not null check(kind in('guest','staff','admin','till','check','system')),title text not null,detail text not null default '',who text,ver text,n int not null default 1,at timestamptz not null default now(),last_at timestamptz not null default now(),pushed_at timestamptz,seen_at timestamptz,seen_by text);
alter table public.faults enable row level security; revoke all on public.faults from public,anon,authenticated; create index faults_open on public.faults(last_at) where seen_at is null;

-- ---------- problems ----------
create function app.fault(p_kind text,p_key text,p_title text,p_detail text default '',p_who text default null,p_ver text default null,p_push boolean default true,p_body text default null) returns void language plpgsql security definer set search_path='' as $$
declare f public.faults; begin
 insert into public.faults(key,kind,title,detail,who,ver) values(left(p_key,80),p_kind,left(p_title,200),left(coalesce(p_detail,''),900),left(p_who,60),left(p_ver,20))
  on conflict(key) do update set n=faults.n+1,last_at=now(),title=excluded.title,detail=excluded.detail,who=coalesce(excluded.who,faults.who),ver=coalesce(excluded.ver,faults.ver),seen_at=null,seen_by=null returning * into f;
 perform app.ping('staff');
 if p_push and coalesce(f.pushed_at,'-infinity')<now()-interval '6 hours' and app.hit('faultpush',3600)<=8 then update public.faults set pushed_at=now() where id=f.id; perform app.push_admins('TeaMax needs a look',coalesce(p_body,p_title),'af'||f.id); end if;
exception when others then raise warning 'fault: %',sqlerrm; end $$;
create function app.faults_open() returns int language sql stable security definer set search_path='' as $$ select count(*)::int from public.faults where seen_at is null $$;
-- Screens report their own errors here. Guests are not signed in, so what they send is limited, and never goes into a notification.
create function public.report_fault(p_screen text,p_msg text,p_src text default '',p_ver text default '',p_ua text default '',p_tok text default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare s public.staff; k text:='guest'; m text:=left(app.clean(left(coalesce(p_msg,''),600)),300); src text:=left(app.clean(left(coalesce(p_src,''),600)),300); ky text; w text; begin
 if m='' or app.hit('flt'||app.net(),600)>20 or app.hit('fltall',3600)>200 then return '{"ok":true}'; end if;
 if p_tok is not null and p_screen in('staff','admin') then select st.* into s from public.staff_sessions x join public.staff st on st.id=x.staff_id where x.token_hash=encode(extensions.digest(p_tok,'sha256'),'hex') and x.expires_at>now() and st.active; if s.id is not null then k:=p_screen; w:=s.name; end if; end if;
 ky:='e'||md5(k||m||regexp_replace(src,'\?v=\w+','')); if k='guest' and not exists(select 1 from public.faults where key=ky) and (select count(*) from public.faults where kind='guest' and at>now()-interval '1 day')>=40 then return '{"ok":true}'; end if;
 perform app.fault(k,ky,case k when 'guest' then 'The guest menu had a problem on someone''s phone' when 'staff' then 'The waiter screen had a problem' else 'The admin panel had a problem' end,m||case when src<>'' then ' | '||src else '' end||case when coalesce(p_ua,'')<>'' then ' | '||left(app.clean(left(p_ua,300)),160) else '' end,w,p_ver,true,case k when 'guest' then 'The guest menu had a problem on someone''s phone. Open Admin to see it.' when 'staff' then 'The waiter screen had a problem on the device of '||w||'.' else 'The admin panel had a problem.' end); return '{"ok":true}'; end $$;
create function public.admin_faults(p_tok text,p_seen bigint[] default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; begin st:=app.staff(p_tok,true); if p_seen is not null then update public.faults set seen_at=now(),seen_by=st.name where id=any(p_seen) and seen_at is null; perform app.ping('staff'); end if;
 return jsonb_build_object('open',(select coalesce(jsonb_agg(to_jsonb(f)-'key'-'pushed_at' order by f.last_at desc),'[]') from(select * from public.faults where seen_at is null order by last_at desc limit 60) f),'done',(select coalesce(jsonb_agg(to_jsonb(f)-'key'-'pushed_at' order by f.seen_at desc),'[]') from(select * from public.faults where seen_at is not null order by seen_at desc limit 20) f)); end $$;

-- ---------- is the till there? ----------
-- Silent: it was open with its screen on, and has not been heard for 75 seconds today. A tablet that was closed or switched off on purpose says so first.
create function app.till_silent() returns boolean language sql stable security definer set search_path='' as $$ select exists(select 1 from app.tills where active and not away and seen<now()-interval '75 seconds' and app.bday(seen)=app.today()) $$;
create function app.till_out() returns boolean language sql stable security definer set search_path='' as $$ select exists(select 1 from app.tills where active and not free) and app.till_silent() $$;
-- For the till itself: every open bill line by line, what goes on a printed bill, and the next numbers it may use.
create function app.till_json(p_tok text) returns jsonb language sql stable security definer set search_path='' as $$
 select jsonb_build_object('name',t.name,'seen',t.seen,'silent',app.till_silent(),'free',t.free,'me',t.tok=h.h)||case when t.tok=h.h then jsonb_build_object('bn',greatest(t.bill_n,(select coalesce(max(bill_no),0)+1 from public.sessions where bill_no>=100000)),'on',(select coalesce(max(number),700)+1 from public.orders where day=app.today() and number between 701 and 9999),'day',app.today(),
  'cafe',(select jsonb_object_agg(k,x.data->>k) from public.settings x,unnest(array['name','address','phone','fssai','gst_type','gstin','tax_label','bill_foot','paper_mm','upi_id','upi_name','instagram']) k where x.id=1),
  'bl',(select coalesce(jsonb_object_agg(s.id,jsonb_build_object('no',s.bill_no,'prints',s.prints,'lines',(select coalesce(jsonb_agg(jsonb_build_object('id',i.id,'oid',o.id,'o',o.number,'n',i.name,'v',i.variant,'a',i.addons,'t',i.note,'i',i.item_id,'p',i.price,'q',i.qty) order by i.id),'[]') from public.order_items i join public.orders o on o.id=i.order_id where o.session_id=s.id and o.status<>'cancelled' and i.status<>'cancelled'))),'{}') from public.sessions s where s.status='open' and exists(select 1 from public.orders where session_id=s.id))) else '{}' end
 from app.tills t,(select encode(extensions.digest(coalesce(p_tok,''),'sha256'),'hex') h) h where t.active $$;
create function public.staff_till(p_tok text,p_dev text,p_on boolean,p_force boolean default false) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; o app.tills; begin st:=app.staff(p_tok); if coalesce(length(p_dev),0) not between 16 and 60 then return '{"error":"bad"}'; end if; perform pg_advisory_xact_lock(7719);
 select * into o from app.tills where active;
 if not coalesce(p_on,false) then update app.tills set active=false where dev=p_dev and active; if found then perform app.log('settings','turned off offline work on the counter tablet',p_flag=>true); perform app.ping('menu'); perform app.ping('staff'); end if; return '{"ok":true}'; end if;
 if o.dev is not null and o.dev<>p_dev and not coalesce(p_force,false) then return jsonb_build_object('error','other_till','name',o.name,'seen',o.seen); end if;
 update app.tills set active=false where active and dev<>p_dev;
 insert into app.tills(dev,name,by_name,tok,bill_n) values(p_dev,st.name,st.name,encode(extensions.digest(p_tok,'sha256'),'hex'),greatest(100101,(select coalesce(max(bill_no),0)+1 from public.sessions where bill_no>=100000),(select coalesce(max(bill_n),0)+100 from app.tills)))
  on conflict(dev) do update set active=true,name=excluded.name,by_name=excluded.by_name,tok=excluded.tok,seen=now(),away=false,free=false,out_at=null;
 if o.dev is distinct from p_dev then perform app.log('settings',case when o.dev is null then 'made this device the counter till, which works without internet' else 'made this device the counter till instead of the one of '||o.name end,p_flag=>true); if o.dev is not null then perform app.push_admins('The counter till was changed',st.name||' made another device the counter till.','at'); end if; end if;
 perform app.ping('menu'); perform app.ping('staff'); return '{"ok":true}'; end $$;
-- The till says it is here. p_sum comes once, after everything made without internet has arrived.
create function public.till_beat(p_tok text,p_dev text,p_sum jsonb default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; t app.tills; b boolean; n int; k int; begin st:=app.staff(p_tok); b:=app.till_silent(); select * into t from app.tills where dev=p_dev and active for update; if t.dev is null then return '{"error":"not_till"}'; end if;
 update app.tills set seen=now(),away=false,free=false,out_at=null,tok=encode(extensions.digest(p_tok,'sha256'),'hex'),name=st.name where dev=p_dev;
 if b or t.out_at is not null or t.free then perform app.ping('menu'); perform app.ping('staff'); end if;
 if jsonb_typeof(p_sum)='object' then n:=greatest(0,least(9999,coalesce((p_sum->>'orders')::int,0))); k:=greatest(0,least(9999,coalesce((p_sum->>'bills')::int,0)));
  if n+k>0 then perform app.log('table','sent '||n||' order'||case when n=1 then '' else 's' end||' and '||k||' bill'||case when k=1 then '' else 's' end||' made without internet'); perform app.push_admins('The counter tablet is back online',n||' order'||case when n=1 then '' else 's' end||' and '||k||' bill'||case when k=1 then '' else 's' end||' made without internet have been added.','ab'); end if; end if;
 return public.staff_state(p_tok); end $$;
create function public.till_away(p_tok text,p_dev text) returns jsonb language plpgsql security definer set search_path='' as $$ begin perform app.staff(p_tok); update app.tills set away=true,seen=now() where dev=p_dev and active; return '{"ok":true}'; end $$;
create function public.staff_till_free(p_tok text) returns jsonb language plpgsql security definer set search_path='' as $$ begin perform app.staff(p_tok); update app.tills set free=true where active and not free; if found then perform app.log('settings','said the counter tablet is switched off, so guests can order from their phones again',p_flag=>true); perform app.ping('menu'); perform app.ping('staff'); end if; return public.staff_state(p_tok); end $$;

-- ---------- what the till did without internet ----------
create function app.bno(n int) returns text language sql immutable set search_path='' as $$ select case when n>=100000 then 'T-'||(n-100000) else n::text end $$;
create function app.till_num(d date,n int) returns int language plpgsql security definer set search_path='' as $$ begin perform pg_advisory_xact_lock(7720); if n between 701 and 9999 and not exists(select 1 from public.orders where day=d and number=n) then return n; end if; return (select greatest(700,coalesce(max(number),700))+1 from public.orders where day=d and number>=701); end $$;
create function app.till_bill(p_session uuid,n int) returns int language plpgsql security definer set search_path='' as $$ declare k int; begin select bill_no into k from public.sessions where id=p_session; if k is not null then if n is not null and n<>k then perform app.log('table','bill '||app.bno(k)||' has the number '||app.bno(n)||' on the paper from the counter tablet',p_session,p_wide=>true); end if; return k; end if;
 if n between 100001 and 999999 and not exists(select 1 from public.sessions where bill_no=n) then update public.sessions set bill_no=n where id=p_session; return n; end if; return app.number(p_session); end $$;
-- An order is known by its number here, or by the key the till gave it. A line by its number, or its place in that order.
create function app.till_order(r jsonb) returns bigint language sql stable security definer set search_path='' as $$ select case when r ? 'id' then (r->>'id')::bigint else (select id from public.orders where req_id=r->>'req' and created_at>now()-interval '9 days' order by id desc limit 1) end $$;
create function app.till_line(r jsonb) returns bigint language sql stable security definer set search_path='' as $$ select case when r ? 'id' then (r->>'id')::bigint else (select id from public.order_items where order_id=app.till_order(r) order by id offset (r->>'i')::int limit 1) end $$;
create function app.till_ses(p uuid) returns uuid language sql stable security definer set search_path='' as $$ select coalesce((select real from app.till_map where sid=p),p) $$;
create function app.till_put(p_session uuid,p_table bigint,p_req text,p_num int,p_lines jsonb,p_note text,p_at timestamptz,p_by text) returns bigint language plpgsql security definer set search_path='' as $$
declare g bigint; o public.orders; x jsonb; i public.items; a text[]; d date:=app.bday(p_at); nm text:=left(p_by,14)||' (staff)'; num int; lb text; c numeric; begin
 if coalesce(jsonb_typeof(p_lines),'')<>'array' or jsonb_array_length(p_lines) not between 1 and 200 then raise exception 'no lines'; end if;
 select id into g from public.guests where session_id=p_session and is_staff and name=nm order by id limit 1; if g is null then perform app.add_guest(p_session,nm,true); select id into g from public.guests where session_id=p_session and is_staff and name=nm order by id limit 1; end if;
 num:=app.till_num(d,p_num); update public.sessions s set label=t.label||' '||num from public.tables t where s.id=p_session and t.id=s.table_id and s.solo and s.label is null; update public.sessions set last_at=now() where id=p_session; lb:=app.place(p_session);
 insert into public.orders(session_id,table_id,table_label,day,number,note,req_id,placed_by,created_at) values(p_session,p_table,lb,d,num,left(app.clean(left(coalesce(p_note,''),600)),300),p_req,nm,p_at) returning * into o;
 for x in select value from jsonb_array_elements(p_lines) loop i:=null; select * into i from public.items where id=(x->>'i')::bigint; select coalesce(array_agg(e order by e),'{}') into a from jsonb_array_elements_text(coalesce(x->'a','[]')) e;
  if (x->>'q')::int not between 1 and 50 or (x->>'p')::numeric not between 0 and 100000 then raise exception 'bad line'; end if;
  insert into public.order_items(order_id,item_id,guest_id,guest_name,name,variant,note,price,qty,addons) values(o.id,i.id,g,nm,coalesce(i.name,left(app.clean(left(x->>'n',200)),80)),left(coalesce(x->>'v',''),120),left(app.clean(left(coalesce(x->>'t',''),300)),120),(x->>'p')::numeric,(x->>'q')::int,a);
  c:=app.unit(i,coalesce(x->>'v',''),a); if c is not null and c>(x->>'p')::numeric then perform app.fault('check','p'||o.id||'-'||coalesce(i.id,0),lb||': '||coalesce(i.name,x->>'n')||' was sold at '||app.rs((x->>'p')::numeric)||' without internet, but the menu now says '||app.rs(c),'Order '||num||', taken by '||p_by,p_by,p_push=>false); end if; end loop;
 perform app.recalc(o.id); insert into public.order_events(order_id,what,by_name,at) values(o.id,'new',nm,p_at);
 update public.orders set status='accepted',handled_by=p_by,accepted_at=p_at,kots=1 where id=o.id; insert into public.order_events(order_id,what,by_name,at) values(o.id,'accepted',p_by,p_at); return o.id; end $$;

create function app.till_do(x jsonb,p_at timestamptz,p_by text,p_role text,p_tok text) returns text language plpgsql security definer set search_path='' as $$
declare k text:=x->>'k'; sid0 uuid:=(x->>'sid')::uuid; s public.sessions; g public.sessions; tb public.tables; o public.orders; l public.order_items; oid bigint; lid bigint; y jsonb; f jsonb; msg text; known bigint[]; keep bigint[]; extra bigint[]; nid uuid; sb numeric; tot numeric; d numeric; ps jsonb; m text; n int; lb text; begin
 if k is null then raise exception 'unknown action'; end if;
 if k='take' then
  if coalesce(length(x->>'req'),0) not between 8 and 60 then raise exception 'bad req'; end if; perform pg_advisory_xact_lock(hashtextextended(x->>'req',7));
  select * into o from public.orders where req_id=x->>'req' and created_at>now()-interval '9 days' order by id desc limit 1;
  if o.id is not null then if o.session_id<>sid0 then insert into app.till_map values(sid0,o.session_id) on conflict(sid) do update set real=excluded.real; end if; return 'dup'; end if; -- it had arrived just before the connection dropped
  select * into tb from public.tables where id=(x->>'table')::bigint for update; if tb.id is null then raise exception 'no table'; end if;
  select * into s from public.sessions where id=app.till_ses(sid0) for update;
  if s.id is null or s.status<>'open' then nid:=case when s.id is null then sid0 else gen_random_uuid() end;
   if tb.kind='pickup' then insert into public.sessions(id,table_id,join_code,solo,opened_at) values(nid,tb.id,'0000',true,p_at);
   else select * into g from public.sessions where table_id=tb.id and status='open' and not solo for update;
    if g.id is null then insert into public.sessions(id,table_id,join_code,opened_at) values(nid,tb.id,lpad((floor(random()*9000)+1000)::int::text,4,'0'),p_at);
    elsif not exists(select 1 from public.orders where session_id=g.id and status<>'cancelled') and (x->>'done' is null or g.opened_at<=(x->>'done')::timestamptz) then nid:=g.id; -- the same guests, who scanned the code meanwhile
    else insert into public.sessions(id,table_id,join_code,solo,label,opened_at) values(nid,tb.id,'0000',true,tb.label||' (offline)',p_at);
     if x->>'done' is null then perform app.fault('check','c'||nid,tb.label||' has two open bills: one from guests'' phones and one from the counter tablet','Open '||tb.label||' (offline) on the waiter screen. Put it together with the other bill, or take the payment separately.',p_by,p_push=>false); end if; end if; end if;
   if nid<>sid0 then insert into app.till_map values(sid0,nid) on conflict(sid) do update set real=excluded.real; end if; select * into s from public.sessions where id=nid; end if;
  perform app.till_put(s.id,s.table_id,x->>'req',(x->>'n')::int,x->'lines',x->>'note',p_at,p_by); return 'ok'; end if;

 if k in('order','item') then oid:=app.till_order(x->'o'); select * into o from public.orders where id=oid for update; if o.id is null then return 'gone'; end if; m:=x->>'s';
  if o.status='cancelled' or (select status from public.sessions where id=o.session_id)='closed' then return 'skip'; end if;
  if k='order' then if m not in('accepted','ready','served','cancelled') or o.status=m or (m='accepted' and o.status in('ready','served')) or (m='ready' and o.status='served' and not coalesce((x->>'u')::boolean,false)) or (m='cancelled' and o.status='served') then return 'skip'; end if;
   update public.orders set status=m,handled_by=p_by,accepted_at=case when m<>'cancelled' then coalesce(accepted_at,p_at) else accepted_at end,ready_at=case when m in('ready','served') then coalesce(ready_at,p_at) else ready_at end,served_at=case when m='served' then p_at end,cancelled_at=case when m='cancelled' then p_at end,cancel_reason=case when m='cancelled' then coalesce(nullif(left(app.clean(left(x->>'r',400)),200),''),'Cancelled by cafe') end where id=oid;
   if m='served' then update public.order_items set status='done' where order_id=oid and status='open'; end if; insert into public.order_events(order_id,what,by_name,at) values(oid,m,p_by,p_at);
  else lid:=app.till_line(x->'l'); select * into l from public.order_items where id=lid and order_id=oid; if l.id is null or m not in('open','done','cancelled') or l.status=m then return 'skip'; end if;
   update public.order_items set status=m where id=lid; perform app.recalc(oid); if m='cancelled' or l.status='cancelled' then insert into public.order_events(order_id,what,by_name,at) values(oid,case when m='cancelled' then 'removed ' else 'restored ' end||l.name,p_by,p_at); end if;
   if not exists(select 1 from public.order_items where order_id=oid and status<>'cancelled') then update public.orders set status='cancelled',cancelled_at=p_at,cancel_reason='Items not available',handled_by=p_by where id=oid; insert into public.order_events(order_id,what,by_name,at) values(oid,'cancelled',p_by,p_at); end if; end if;
  perform app.ping('s-'||o.session_id); return 'ok'; end if;

 if k='req' then select session_id into nid from public.requests where id=(x->>'id')::bigint; select * into s from public.sessions where id=nid for update; update public.requests set status='done',done_at=p_at,done_by=p_by where id=(x->>'id')::bigint and status='open' returning type,pm,amount into m,lb,d;
  if m='paid' and coalesce((x->>'ok')::boolean,false) and s.status='open' then update public.sessions set paid=paid+d,got=app.pays_add(got,jsonb_build_array(jsonb_build_object('m',lb,'a',d))) where id=s.id; perform app.log('table','confirmed '||app.pm_note(d,lb)||' received',s.id); end if; if nid is not null then perform app.ping('s-'||nid); end if; return 'ok'; end if;

 if k in('edit','disc','bprint') then select * into s from public.sessions where id=app.till_ses(sid0) for update; if s.id is null then return 'gone'; end if;
  if k='bprint' then if s.status='open' or s.bill_no is not null then n:=app.till_bill(s.id,(x->>'no')::int); update public.sessions set prints=prints+1,printed_at=coalesce(printed_at,p_at) where id=s.id; perform app.log('table','printed bill '||app.bno(n)||case when s.prints>0 then ' again' else '' end,s.id); end if; return 'ok'; end if;
  if s.status<>'open' then return 'skip'; end if;
  if k='disc' then d:=least(greatest(0,(x->>'d')::numeric),app.sub(s.id)); if d<>s.discount then update public.sessions set discount=d where id=s.id; perform app.log('table',case when d>0 then 'set a '||app.rs(d)||' discount' else 'removed the discount' end,s.id,p_flag=>d>0); end if; return 'ok'; end if;
  select jsonb_agg(jsonb_build_object('id',i.id,'q',(e->>'q')::int)) into y from jsonb_array_elements(x->'lines') e join public.order_items i on i.id=app.till_line(e->'l') and i.status<>'cancelled' join public.orders r on r.id=i.order_id and r.status<>'cancelled' and r.session_id=s.id;
  perform app.edit_lines(s.id,y,p_by); update public.sessions set discount=least(discount,app.sub(id)) where id=s.id; return 'ok'; end if;

 if k<>'close' then raise exception 'unknown action'; end if;
 -- The bill as it was printed and paid at the till. It decides: items, amounts and payment end up exactly like this.
 m:=x->>'m'; ps:=coalesce(x->'pays','[]'); d:=(x->>'d')::numeric; tot:=(x->>'tot')::numeric; if m not in('cash','upi','card','split','unpaid','empty') or d<0 or tot<0 or not(ps='[]' or app.pays_ok(ps)) or (m not in('unpaid','empty') and app.pays_sum(ps)<>tot) then raise exception 'bad bill'; end if;
 select * into tb from public.tables where id=(x->>'table')::bigint; select * into g from public.sessions where id=sid0 for update; select * into s from public.sessions where id=app.till_ses(sid0) for update;
 if g.status='closed' or s.status='closed' then -- someone closed it on another device too
  if g.status is distinct from 'closed' then g:=s; end if;
  if s.status='open' then sb:=round(app.sub(s.id)*(1+coalesce((x->>'tax')::numeric,0)/100)); update public.sessions set status='closed',closed_at=p_at,closed_by=p_by,discount=0,tax_pct=coalesce((x->>'tax')::numeric,0),pay_method=case when m='unpaid' then m else app.pays_kind(app.pays_clip(ps,sb),'cash') end where id=s.id; update public.orders set status='served',served_at=p_at where session_id=s.id and status in('new','accepted','ready'); perform app.till_bill(s.id,(x->>'no')::int); update public.sessions set total=sb,pays=case when m='unpaid' then '[]' else app.pays_clip(ps,sb) end where id=s.id;
  elsif coalesce(g.total,0)=tot and app.pays_add(g.pays,'[]')=app.pays_add(ps,'[]') and abs(extract(epoch from g.closed_at-p_at))<900 then return 'dup'; end if; -- the same closing, which had arrived just before the connection dropped
  perform app.fault('check','d'||sid0,tb.label||' was closed twice: on another phone for '||app.rs(coalesce(g.total,0))||' ('||coalesce(app.pays_text(g.pays),g.pay_method,'nothing')||') and on the counter tablet for '||app.rs(tot)||' ('||coalesce(app.pays_text(ps),m)||')',case when s.status='open' then 'Only what was ordered later, '||app.rs(sb)||', was added from the tablet''s bill. ' else 'The bill from the other phone was kept. ' end||'Check which payment is right, and correct the bill in Bills if needed.',p_by); return 'clash'; end if;
 if s.id is null then insert into public.sessions(id,table_id,join_code,solo,label,opened_at) values(sid0,tb.id,'0000',true,tb.label||case when tb.kind='pickup' then '' else ' (offline)' end,p_at) returning * into s; end if;
 -- orders of this bill that never arrived are made from the bill itself
 for f in select distinct e->'l'->'req' from jsonb_array_elements(x->'lines') e where e->'l' ? 'req' and app.till_order(e->'l') is null loop
  perform app.till_put(s.id,s.table_id,f#>>'{}',null,(select jsonb_agg(e order by (e->'l'->>'i')::int) from jsonb_array_elements(x->'lines') e where e->'l'->'req'=f),'',p_at,p_by); end loop;
 select coalesce(array_agg(distinct q),'{}') into known from(select app.till_order(e) q from jsonb_array_elements(coalesce(x->'orders','[]')) e union select app.till_order(e->'l') from jsonb_array_elements(x->'lines') e where e->'l' ? 'req' union select i.order_id from jsonb_array_elements(x->'lines') e join public.order_items i on i.id=(e->'l'->>'id')::bigint where e->'l' ? 'id') z where q is not null;
 select array_agg(id) into extra from public.orders where session_id=s.id and status<>'cancelled' and not id=any(known);
 if extra is not null then -- guests ordered this from their phones after the tablet went offline: it becomes a bill of its own
  insert into public.sessions(table_id,join_code,solo,label,opened_at) values(s.table_id,lpad((floor(random()*9000)+1000)::int::text,4,'0'),true,app.place(s.id),p_at) returning id into nid; update public.orders set session_id=nid where id=any(extra); end if;
 keep:='{}'; for y in select value from jsonb_array_elements(x->'lines') loop lid:=app.till_line(y->'l');
  select i.* into l from public.order_items i join public.orders r on r.id=i.order_id where i.id=lid and r.session_id=s.id; if l.id is null then msg:='An item on the bill, '||coalesce(y->>'n','?')||', was not found'; continue; end if; keep:=keep||l.id;
  if l.qty<>(y->>'q')::int or l.price<>(y->>'p')::numeric or l.status='cancelled' then msg:=coalesce(msg,'Someone had changed the items on another phone'); update public.order_items set qty=(y->>'q')::int,price=(y->>'p')::numeric,status='done' where id=l.id; update public.orders set status='served',cancelled_at=null,cancel_reason=null where id=l.order_id and status='cancelled'; end if; end loop;
 update public.order_items i set status='cancelled' from public.orders r where r.id=i.order_id and r.session_id=s.id and r.status<>'cancelled' and i.status<>'cancelled' and not i.id=any(keep); perform app.recalc(id) from public.orders where session_id=s.id;
 update public.orders r set status='cancelled',cancelled_at=p_at,cancel_reason='Taken off the bill',handled_by=p_by where session_id=s.id and status<>'cancelled' and not exists(select 1 from public.order_items i where i.order_id=r.id and i.status<>'cancelled');
 update public.orders set status='served',served_at=coalesce(served_at,p_at),ready_at=coalesce(ready_at,p_at),accepted_at=coalesce(accepted_at,p_at) where session_id=s.id and status in('new','accepted','ready'); update public.order_items i set status='done' from public.orders r where r.id=i.order_id and r.session_id=s.id and i.status='open';
 sb:=app.sub(s.id); if sb<>(x->>'sub')::numeric then msg:=coalesce(msg,'The items add up to '||app.rs(sb)||' here but '||app.rs((x->>'sub')::numeric)||' on the tablet'); end if;
 n:=case when sb>0 or tot>0 then app.till_bill(s.id,(x->>'no')::int) end; lb:=coalesce(s.label,tb.label);
 update public.sessions set discount=least(d,sb),tax_pct=coalesce((x->>'tax')::numeric,0),status='closed',closed_at=p_at,closed_by=p_by,due_note=case when m='unpaid' then nullif(left(app.clean(left(x#>>'{why,reason}',400)),120),'') end,pay_method=case when m in('unpaid','empty') then m else app.pays_kind(ps,case when m='split' then 'cash' else m end) end,
  solo=solo and not(label like '% (offline)' and tb.kind='table'),label=case when label like '% (offline)' and tb.kind='table' then null else label end where id=s.id;
 if app.place(s.id)<>lb then update public.orders set table_label=app.place(s.id) where session_id=s.id; end if;
 update public.sessions set total=tot,pays=ps where id=s.id; delete from public.cart_items where session_id=s.id; update public.requests set status='done',done_at=p_at,done_by=p_by where session_id=s.id and status='open';
 if nid is not null then if not exists(select 1 from public.sessions where table_id=s.table_id and status='open' and not solo) and tb.kind='table' then update public.sessions set solo=false,label=null where id=nid; else update public.sessions set label=tb.label||' (offline)' where id=nid and tb.kind='table'; end if;
  perform app.fault('check','x'||nid,tb.label||': '||cardinality(extra)||' order'||case when cardinality(extra)=1 then '' else 's' end||' from guests'' phones came in after the tablet lost its connection','The tablet''s bill '||coalesce(app.bno(n),'')||' did not have '||case when cardinality(extra)=1 then 'it' else 'them' end||', so '||tb.label||' is open again with what is still to be paid.',p_by); end if;
 if msg is not null then perform app.fault('check','m'||s.id,tb.label||', bill '||coalesce(app.bno(n),'')||' of '||app.rs(tot)||' was changed in two places',msg||'. The bill was kept as it was printed and paid at the tablet.',p_by); end if;
 if app.disc_over(p_role,sb,d) then perform app.fault('check','o'||s.id,tb.label||', bill '||coalesce(app.bno(n),'')||': a '||app.rs(d)||' discount is above the limit for waiters','Given without internet by '||p_by,p_by); end if;
 if exists(select 1 from public.day_close where day=app.bday(p_at)) and app.pays_of(ps,'cash')>0 then perform app.fault('check','q'||s.id,'Cash of '||app.rs(app.pays_of(ps,'cash'))||' arrived after that day was closed','Bill '||coalesce(app.bno(n),'')||' of '||to_char(app.bday(p_at),'DD Mon')||' was made without internet and sent later. Count that day again in Reports.',p_by); end if;
 if m='unpaid' and coalesce(x#>>'{why,kind}','') in('void','free','lost') then f:=public.staff_fix(p_tok,s.id,jsonb_build_object('kind',x#>>'{why,kind}','reason',coalesce(x#>>'{why,reason}','Made without internet'))); end if;
 perform app.ping('s-'||s.id); return 'ok'; end $$;

create function public.till_sync(p_tok text,p_dev text,p_ops jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; w public.staff; t app.tills; x jsonb; ky text; done text[]:='{}'; r text; a timestamptz; begin st:=app.staff(p_tok); if coalesce(jsonb_typeof(p_ops),'')<>'array' or jsonb_array_length(p_ops)>40 then return '{"error":"bad"}'; end if;
 select * into t from app.tills where dev=p_dev for update; if t.dev is null then return '{"error":"not_till"}'; end if;
 for x in select value from jsonb_array_elements(p_ops) loop ky:=left(x->>'key',80); continue when ky is null;
  if exists(select 1 from app.till_ops where key=ky) then done:=done||ky; continue; end if;
  begin a:=least(now(),greatest(now()-interval '8 days',(x->>'at')::timestamptz)); w:=null; select * into w from public.staff where name=x->>'by' limit 1; if w.id is null then w:=st; end if;
   perform app.act_as(w.role,w.name); perform set_config('app.at',a::text,true); r:=app.till_do(x,a,w.name,w.role,p_tok); perform set_config('app.at','',true); insert into app.till_ops(key,dev,op,ok,res) values(ky,p_dev,x,true,r);
   if x->>'no' ~ '^\d{6}$' then update app.tills set bill_n=greatest(bill_n,(x->>'no')::int+1) where dev=p_dev; end if;
  exception when others then perform set_config('app.at','',true); perform app.act_as(st.role,st.name); insert into app.till_ops(key,dev,op,ok,res) values(ky,p_dev,x,false,sqlerrm); -- kept in full, so it can be entered by hand and nothing behind it waits
   perform app.fault('till','t'||ky,'Something made without internet could not be added: '||case x->>'k' when 'take' then 'an order' when 'close' then 'a bill of '||coalesce('Rs '||(x->>'tot'),'') else 'a change' end,left(sqlerrm,200)||' | '||left(x::text,600),st.name); end;
  done:=done||ky; end loop;
 perform app.act_as(st.role,st.name); perform app.ping('staff'); delete from app.till_ops where ok and at<now()-interval '60 days'; return jsonb_build_object('ok',true,'done',to_jsonb(done)); end $$;

-- Puts a visit from the tablet together with the one guests opened at the same table.
create function public.staff_join(p_tok text,p_session uuid) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; s public.sessions; g public.sessions; lb text; begin st:=app.staff(p_tok); select * into s from public.sessions where id=p_session for update; if s.id is null or s.status<>'open' or not s.solo or coalesce(s.label,'') not like '% (offline)' then return '{"error":"gone"}'; end if;
 select label into lb from public.tables where id=s.table_id; select * into g from public.sessions where table_id=s.table_id and status='open' and not solo for update;
 if g.id is null then update public.sessions set solo=false,label=null where id=s.id; update public.orders set table_label=lb where session_id=s.id; perform app.log('table','made it a normal table again',s.id);
 else update public.orders set session_id=g.id,table_label=lb where session_id=s.id; update public.requests set session_id=g.id,table_label=lb where session_id=s.id; update public.sessions set paid=paid+s.paid,got=app.pays_add(got,s.got) where id=g.id;
  update public.sessions set status='closed',closed_at=now(),closed_by='auto',pay_method='empty',discount=0 where id=s.id; perform app.log('table','put the two bills of this table together',g.id,p_flag=>true); perform app.ping('s-'||g.id); end if;
 update public.faults set seen_at=now(),seen_by=st.name where key in('c'||s.id) and seen_at is null; perform app.ping('staff'); return public.staff_state(p_tok); end $$;

-- ---------- looked at every 30 seconds by the same timer as missed orders ----------
create function app.watch() returns void language plpgsql security definer set search_path='' as $$
declare t app.tills; b app.backup; begin select * into t from app.tills where active;
 if t.dev is not null and t.out_at is null and app.till_silent() then update app.tills set out_at=now() where dev=t.dev; perform app.ping('menu'); perform app.ping('staff');
  perform app.log('table','stopped hearing from the counter tablet, so guests are asked to order with the staff',p_flag=>true,p_kind=>'system',p_who=>'System'); perform app.push_admins('The counter tablet lost its connection','It keeps taking orders by itself. Guests are asked to order with your staff until it is back.','ab'); end if;
 if app.hit('watch',1800)=1 then select * into b from app.backup where id=1;
  if b.url is not null and coalesce(b.at,now()-interval '30 hours')<now()-interval '27 hours' then perform app.fault('system','backup','The daily backup has not worked since '||coalesce(to_char(b.at at time zone 'Asia/Kolkata','DD Mon, HH12:MI am'),'it was set up'),coalesce(b.err,'No answer from the backup'),p_body=>'The daily backup has not worked. Open Settings in Admin and tap Back up now.'); end if;
  if pg_database_size(current_database())>400*1024*1024 then perform app.fault('system','size','The database is almost full: '||pg_size_pretty(pg_database_size(current_database()))||' of 500 MB used','The free plan stops taking orders at 500 MB. Move to the paid plan or shorten the log.'); end if;
  delete from public.faults where last_at<now()-interval '90 days'; delete from app.till_map m where not exists(select 1 from public.sessions where id=m.real); end if;
exception when others then raise warning 'watch: %',sqlerrm; end $$;

do $$ declare x record; d text; begin for x in select * from (values
  ('app.escalate','delete from app.hits where until<now();','delete from app.hits where until<now(); perform app.watch();'),
  ('app.log','values(clock_timestamp(),k,w,p_area,msg,','values(coalesce(nullif(current_setting(''app.at'',true),'''')::timestamptz,clock_timestamp()),k,w,p_area,msg||case when coalesce(current_setting(''app.at'',true),'''')<>'''' then '' (without internet)'' else '''' end,'),
  ('public.staff_state','''rt'',app.rt(),','''rt'',app.rt(),''till'',app.till_json(p_tok),'),
  ('public.staff_late','''rt'',app.rt(),','''rt'',app.rt(),''faults'',app.faults_open(),'),
  ('public.get_menu','''open'',app.is_open(),','''open'',app.is_open(),''till'',app.till_out(),'),
  ('public.guest_state','''open'',app.is_open(),','''open'',app.is_open(),''till'',app.till_out(),'),
  ('public.place_order','if g.here_at<now()','if app.till_out() then perform app.log(''order'',''tried to order, but the counter tablet was offline'',g.session_id,p_wide=>true); return ''{"error":"till"}''; end if;
  if g.here_at<now()'),
  ('public.say_paid','d:=app.upi_part(g.session_id);','if app.till_out() then return ''{"error":"till"}''; end if; d:=app.upi_part(g.session_id);'),
  ('public.pay_split','d:=(app.bill(g.session_id)','if app.till_out() and p_parts<>''[]'' then return ''{"error":"till"}''; end if; d:=(app.bill(g.session_id)'),
  ('app.log_visit','''bill ''||new.bill_no','''bill ''||app.bno(new.bill_no)'),
  ('public.staff_bill_print','''printed bill ''||k','''printed bill ''||app.bno(k)'),
  ('app.bill_do','(select bill_no from public.sessions','(select app.bno(bill_no) from public.sessions'),
  ('app.rlost','''Bill ''||s.bill_no','''Bill ''||app.bno(s.bill_no)'),
  ('app.backup_tables','''public.activity'',','''public.activity'',''public.faults'',''app.till_ops'',')) v(f,a,b) loop
  d:=pg_get_functiondef(x.f::regproc); if x.f='app.log_visit' then x.a:=', '||x.a; x.a:=replace(x.a,', ''bill',''', bill'); x.b:=replace(x.b,'''bill',''', bill'); end if;
  if length(d)-length(replace(d,x.a,''))<>length(x.a) then raise exception 'cannot patch % %',x.f,x.a; end if; execute replace(d,x.a,x.b); end loop; end $$;
create or replace function app.bill_word(k text,n int) returns text language sql immutable set search_path='' as $$ select case k when 'void' then 'cancel bill '||app.bno(n) when 'deleted' then 'delete bill '||app.bno(n) when 'free' then 'make bill '||app.bno(n)||' free' when 'lost' then 'write off bill '||app.bno(n) when 'reopen' then 'open the table of bill '||app.bno(n)||' again' else 'change bill '||app.bno(n) end $$;
do $$ declare f record; begin for f in select p.oid::regprocedure::text s,n.nspname from pg_proc p join pg_namespace n on n.oid=p.pronamespace where (n.nspname='public' and p.proname in('report_fault','admin_faults','staff_till','till_beat','till_away','staff_till_free','till_sync','staff_join')) or (n.nspname='app' and p.proname in('fault','faults_open','till_silent','till_out','till_json','bno','till_num','till_bill','till_order','till_line','till_ses','till_put','till_do','watch')) loop
 execute 'revoke all on function '||f.s||' from public'; if f.nspname='public' then execute 'revoke all on function '||f.s||' from authenticated'; execute 'grant execute on function '||f.s||' to anon, service_role'; end if; end loop; end $$;
