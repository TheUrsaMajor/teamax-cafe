-- Activity log: one plain sentence for everything guests, waiters, admins and the system do.
-- It is written inside the same transaction as the action itself, so an entry exists only if the action really happened.
create table public.activity(id bigint generated always as identity primary key, at timestamptz not null default now(), kind text not null check(kind in('customer','waiter','admin','system')), who text not null, area text not null, what text not null, table_label text, session_id uuid, flag boolean not null default false, n int not null default 1);
create index on public.activity(at desc,id desc); create index on public.activity(session_id);
alter table public.activity enable row level security; revoke all on public.activity from anon, authenticated;

update public.settings set data='{"log_days":"90"}'||data where id=1;

create function app.rs(n numeric) returns text language sql immutable set search_path='' as $$ select '₹'||trim_scale(coalesce(n,0))::text $$;
create function app.act_as(k text,n text) returns void language plpgsql set search_path='' as $$ begin perform set_config('app.kind',k,true); perform set_config('app.who',n,true); end $$;
create function app.need(t text) returns text language sql immutable set search_path='' as $$ select case t when 'waiter' then 'the waiter' when 'water' then 'drinking water' when 'cutlery' then 'cutlery or tissues' when 'clean' then 'the table to be cleaned' when 'bill' then 'the bill' else 'something else' end $$;
create function app.opts(v text,a text[]) returns text language sql immutable set search_path='' as $$ select coalesce(' ('||nullif(concat_ws(', ',nullif(v,''),nullif(array_to_string(a,', '),'')),'')||')','') $$;

-- Repeats of the same thing by the same person within 10 minutes become one line with a count.
-- p_wide also merges when other lines came between (used for refused attempts, so nobody can flood the log).
create function app.log(p_area text,p_what text,p_session uuid default null,p_flag boolean default false,p_n int default 1,p_table text default null,p_kind text default null,p_who text default null,p_wide boolean default false) returns void language plpgsql security definer set search_path='' as $$
declare k text:=coalesce(p_kind,nullif(current_setting('app.kind',true),''),'system'); w text:=coalesce(p_who,nullif(current_setting('app.who',true),''),'System'); tb text:=p_table; r public.activity; i bigint; d int; c int; msg text:=left(p_what,500); begin
 if tb is null and p_session is not null then tb:=app.place(p_session); end if;
 if p_wide or p_area='cart' then
  select * into r from public.activity a where a.at>now()-interval '10 minutes' and a.kind=k and a.who=w and a.session_id is not distinct from p_session and (not p_wide or (a.what=msg and a.table_label is not distinct from tb)) order by a.at desc,a.id desc limit 1;
  if r.id is not null and r.what=msg and r.table_label is not distinct from tb then update public.activity set n=n+p_n,at=clock_timestamp() where id=r.id; return; end if; end if;
 insert into public.activity(at,kind,who,area,what,table_label,session_id,flag,n) values(clock_timestamp(),k,w,p_area,msg,tb,p_session,p_flag,p_n) returning id into i;
 if i%200=0 then d:=least(730,greatest(7,coalesce(app.cfg('log_days')::numeric::int,90))); delete from public.activity where at<now()-make_interval(days=>d); get diagnostics c=row_count;
  if c>0 then insert into public.activity(kind,who,area,what) values('system','System','settings','cleared '||c||' log entries older than '||d||' days'); end if; end if;
exception when others then raise warning 'log: %',sqlerrm; end $$;

-- Every action already proves who is asking through these two; they now also remember it for the log.
create or replace function app.guest(p_token text) returns public.guests language plpgsql stable security definer set search_path='' as $$
declare g public.guests; k text; w text; begin select * into g from public.guests where token=p_token; if g.id is null then raise exception 'no_guest'; end if; 
 if g.is_staff then select st.role,st.name into k,w from public.staff st where left(st.name,14)||' (staff)'=g.name order by st.active desc limit 1; end if;
 perform app.act_as(coalesce(k,case when g.is_staff then 'waiter' else 'customer' end),coalesce(w,g.name)); return g; end $$;
create or replace function app.staff(p_tok text,p_admin boolean default false) returns public.staff language plpgsql stable security definer set search_path='' as $$
declare s public.staff; begin
 select st.* into s from public.staff_sessions x join public.staff st on st.id=x.staff_id where x.token_hash=encode(extensions.digest(coalesce(p_tok,''),'sha256'),'hex') and x.expires_at>now() and st.active;
 if s.id is null then raise exception 'auth'; end if; if p_admin and s.role<>'admin' then raise exception 'not_admin'; end if; perform app.act_as(s.role,s.name); return s; end $$;

-- ---------- sign in and out ----------
create or replace function public.staff_login(p_name text,p_secret text) returns jsonb language plpgsql security definer set search_path='' as $$
declare s public.staff; tk text; begin
 select * into s from public.staff where lower(name)=lower(trim(p_name)) and active for update;
 if s.id is null then perform extensions.crypt(p_secret,extensions.gen_salt('bf',8)); perform app.log('signin','refused a sign-in: no login has that name',p_flag=>true,p_kind=>'system',p_who=>'System',p_wide=>true); return '{"error":"bad_login"}'; end if;
 if s.locked_until>now() then return '{"error":"locked"}'; end if;
 if s.secret_hash<>extensions.crypt(p_secret,s.secret_hash) then update public.staff set fails=case when fails>=5 then 0 else fails+1 end,locked_until=case when fails>=5 then now()+interval '10 minutes' end where id=s.id; 
  perform app.log('signin',case when s.fails>=5 then 'locked the login of '||s.name||' for 10 minutes after too many wrong passwords' else 'refused a wrong password for '||s.name end,p_flag=>true,p_kind=>'system',p_who=>'System',p_wide=>true); return '{"error":"bad_login"}'; end if;
 tk:=encode(extensions.gen_random_bytes(24),'hex'); update public.staff set fails=0,locked_until=null where id=s.id; delete from public.staff_sessions where expires_at<now();
 insert into public.staff_sessions values(encode(extensions.digest(tk,'sha256'),'hex'),s.id,now()+case when s.role='admin' then interval '14 days' else interval '30 days' end);
 perform app.act_as(s.role,s.name); perform app.log('signin','signed in');
 return jsonb_build_object('token',tk,'name',s.name,'role',s.role); end $$;
create or replace function public.staff_logout(p_tok text) returns jsonb language plpgsql security definer set search_path='' as $$
declare h text:=encode(extensions.digest(coalesce(p_tok,''),'sha256'),'hex'); s public.staff; begin select st.* into s from public.staff_sessions x join public.staff st on st.id=x.staff_id where x.token_hash=h;
 if s.id is not null then perform app.log('signin','signed out',p_kind=>s.role,p_who=>s.name); delete from public.staff_sessions where token_hash=h; end if; return '{"ok":true}'; end $$;

-- ---------- guests ----------
create or replace function public.join_table(p_table text,p_code text default null,p_name text default null,p_lat float8 default null,p_lng float8 default null,p_acc float8 default null,p_pass text default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare t public.tables; s public.sessions; e jsonb; n int; begin
 select * into t from public.tables where code=lower(p_table) and active for update;
 if t.id is null then return '{"error":"bad_table"}'; end if;
 if t.bad_until>now() and (coalesce(p_code,'')<>'' or coalesce(p_pass,'')<>'') then return '{"error":"wait"}'; end if;
 e:=app.geo(p_lat,p_lng,p_acc,p_pass);
 if e is not null then
  if e->>'error'='bad_pass' then update public.tables set bad_tries=case when bad_tries>=7 then 0 else bad_tries+1 end,bad_until=case when bad_tries>=7 then now()+interval '10 minutes' end where id=t.id; end if;
  if e->>'error' in('bad_pass','too_far') then perform app.log('table',case when e->>'error'='too_far' then 'tried to join but was too far from the cafe' else 'typed a wrong cafe code' end,p_table=>t.label,p_kind=>'customer',p_who=>'Someone',p_wide=>true); end if;
  return e; end if;
 if t.kind='pickup' then
  update public.sessions s1 set status='closed',closed_at=now(),closed_by='auto' where table_id=t.id and solo and status='open' and last_at<now()-interval '40 minutes' and not exists(select 1 from public.orders where session_id=s1.id and status<>'cancelled');
  if (select count(*) from public.sessions where table_id=t.id and solo and status='open')>=80 then return '{"error":"full"}'; end if;
  insert into public.sessions(table_id,join_code,solo) values(t.id,'0000',true) returning * into s; update public.tables set bad_tries=0 where id=t.id and bad_tries>0;
  return jsonb_build_object('token',app.add_guest(s.id,p_name,false),'code',s.join_code); end if;
 select * into s from public.sessions where table_id=t.id and status='open' and not solo;
 if s.id is not null and s.last_at<now()-interval '40 minutes' and not exists(select 1 from public.orders where session_id=s.id and status<>'cancelled') then
  update public.sessions set status='closed',closed_at=now(),closed_by='auto',total=0 where id=s.id; s:=null; end if;
 if s.id is null then
  insert into public.sessions(table_id,join_code) values(t.id,lpad((floor(random()*9000)+1000)::int::text,4,'0')) returning * into s;
 elsif coalesce(p_code,'')='' then return jsonb_build_object('error','code_needed','label',t.label);
 elsif p_code<>s.join_code then
  update public.tables set bad_tries=case when bad_tries>=7 then 0 else bad_tries+1 end,bad_until=case when bad_tries>=7 then now()+interval '10 minutes' end where id=t.id;
  perform app.log('table','typed a wrong table code',p_table=>t.label,p_kind=>'customer',p_who=>'Someone',p_wide=>true); return '{"error":"bad_code"}'; end if;
 select count(*) into n from public.guests where session_id=s.id; if n>=30 then return '{"error":"full"}'; end if;
 update public.tables set bad_tries=0 where id=t.id and bad_tries>0;
 return jsonb_build_object('token',app.add_guest(s.id,p_name,false),'code',s.join_code); end $$;
create or replace function public.verify_here(p_token text,p_lat float8 default null,p_lng float8 default null,p_acc float8 default null,p_pass text default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; e jsonb; t public.tables; begin g:=app.guest(p_token);
 select tb.* into t from public.tables tb join public.sessions s on s.table_id=tb.id where s.id=g.session_id for update of tb;
 if t.bad_until>now() and coalesce(p_pass,'')<>'' then return '{"error":"wait"}'; end if;
 e:=app.geo(p_lat,p_lng,p_acc,p_pass); if e is not null then
  if e->>'error'='bad_pass' then update public.tables set bad_tries=case when bad_tries>=7 then 0 else bad_tries+1 end,bad_until=case when bad_tries>=7 then now()+interval '10 minutes' end where id=t.id; end if;
  if e->>'error' in('bad_pass','too_far') then perform app.log('table',case when e->>'error'='too_far' then 'was too far from the cafe to order' else 'typed a wrong cafe code' end,g.session_id,p_wide=>true); end if; return e; end if;
 update public.guests set here_at=greatest(here_at,now()) where id=g.id; return '{"ok":true}'; end $$;
create or replace function public.cart_add(p_token text,p_item bigint,p_variant text default '',p_qty int default 1,p_note text default '',p_addons text[] default '{}') returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; i public.items; n int; a text[]; begin g:=app.open_guest(p_token);
 select * into i from public.items where id=p_item; if i.id is null or not app.live(i) or not i.available then return '{"error":"sold_out"}'; end if;
 select coalesce(array_agg(x order by x),'{}') into a from unnest(coalesce(p_addons,'{}')) x;
 if app.unit(i,p_variant,a) is null then return '{"error":"bad_variant"}'; end if;
 select count(*) into n from public.cart_items where session_id=g.session_id; if n>=80 then return '{"error":"cart_full"}'; end if;
 insert into public.cart_items(session_id,guest_id,item_id,variant,note,qty,addons) values(g.session_id,g.id,p_item,p_variant,left(trim(p_note),120),least(20,greatest(1,p_qty)),a)
 on conflict(session_id,guest_id,item_id,variant,note,addons) do update set qty=least(20,cart_items.qty+excluded.qty);
 perform app.log('cart','added '||i.name||app.opts(p_variant,a)||' to the cart',g.session_id,p_n=>least(20,greatest(1,p_qty)));
 perform app.ping('s-'||g.session_id); return public.guest_state(p_token); end $$;
create or replace function public.cart_qty(p_token text,p_line bigint,p_qty int) returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; c public.cart_items; nm text; q int:=least(20,greatest(0,p_qty)); begin g:=app.open_guest(p_token);
 select * into c from public.cart_items where id=p_line and session_id=g.session_id;
 if c.id is not null and q<>c.qty then select name||app.opts(c.variant,c.addons) into nm from public.items where id=c.item_id;
  if q=0 then delete from public.cart_items where id=c.id; else update public.cart_items set qty=q where id=c.id; end if;
  perform app.log('cart',case when q>c.qty then 'added '||nm||' to the cart' else 'took '||nm||' out of the cart' end,g.session_id,p_n=>abs(q-c.qty)); end if;
 perform app.ping('s-'||g.session_id); return public.guest_state(p_token); end $$;
create or replace function public.place_order(p_token text,p_req text,p_note text default '') returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; bad jsonb; oid bigint; num int; tb public.tables; d date:=app.today(); begin g:=app.open_guest(p_token);
 if exists(select 1 from public.orders where session_id=g.session_id and req_id=p_req) then return public.guest_state(p_token); end if;
 if not g.is_staff then
  if not app.is_open() then perform app.log('order','tried to order, but the cafe was closed',g.session_id,p_wide=>true); return '{"error":"shut"}'; end if;
  if app.cfg('paused')='true' then perform app.log('order','tried to order, but new orders were paused',g.session_id,p_wide=>true); return '{"error":"paused"}'; end if;
  if g.here_at<now()-interval '60 minutes' and app.geo(null,null,null,null) is not null then return '{"error":"geo_again"}'; end if;
  if (select count(*) from public.orders where session_id=g.session_id and status='new')>=5 then return '{"error":"too_many"}'; end if;
 end if;
 if not exists(select 1 from public.cart_items where session_id=g.session_id) then return '{"error":"empty"}'; end if;
 select jsonb_agg(distinct i.name) into bad from public.cart_items c join public.items i on i.id=c.item_id where c.session_id=g.session_id and (not app.live(i) or not i.available or app.unit(i,c.variant,c.addons) is null);
 if bad is not null then perform app.log('order','tried to order, but this was off the menu: '||(select string_agg(x,', ') from jsonb_array_elements_text(bad) x),g.session_id,p_wide=>true); return jsonb_build_object('error','sold_out','items',bad); end if;
 select t.* into tb from public.tables t join public.sessions s on s.table_id=t.id where s.id=g.session_id;
 insert into public.day_counter values(d,1) on conflict(day) do update set n=day_counter.n+1 returning n into num;
 update public.sessions set label=tb.label||' '||num where id=g.session_id and solo and label is null; if found then update public.requests set table_label=tb.label||' '||num where session_id=g.session_id; end if; tb.label:=app.place(g.session_id);
 insert into public.orders(session_id,table_id,table_label,day,number,note,req_id,placed_by) values(g.session_id,tb.id,tb.label,d,num,left(trim(p_note),300),p_req,g.name) returning id into oid;
 insert into public.order_items(order_id,item_id,guest_id,guest_name,name,variant,note,price,qty,addons) select oid,i.id,c.guest_id,gu.name,i.name,c.variant,c.note,app.unit(i,c.variant,c.addons),c.qty,c.addons from public.cart_items c join public.items i on i.id=c.item_id join public.guests gu on gu.id=c.guest_id where c.session_id=g.session_id order by c.id;
 delete from public.cart_items where session_id=g.session_id; perform app.recalc(oid);
 insert into public.order_events(order_id,what,by_name) values(oid,'new',g.name);
 perform app.ping('s-'||g.session_id); perform app.ping('staff','order'); return public.guest_state(p_token); end $$;

-- ---------- what changed, in words ----------
create function app.log_guest() returns trigger language plpgsql security definer set search_path='' as $$ begin
 if tg_op='INSERT' then if new.is_staff then perform app.log('table',case when (select solo from public.sessions where id=new.session_id) then 'started a pickup order for a guest' else 'opened the table to take an order' end,new.session_id);
  else perform app.log('table',case when (select solo from public.sessions where id=new.session_id) then 'started a pickup order' when (select count(*) from public.guests where session_id=new.session_id)=1 then 'started the table' else 'joined the table' end,new.session_id,p_kind=>'customer',p_who=>new.name); end if;
 elsif new.name<>old.name then perform app.log('table','changed their name from '||old.name,new.session_id,p_kind=>'customer',p_who=>new.name); end if; return null; end $$;
create trigger log after insert or update of name on public.guests for each row execute function app.log_guest();

create function app.log_visit() returns trigger language plpgsql security definer set search_path='' as $$ begin
 if new.table_id<>old.table_id then perform app.log('table','moved the guests here from '||(select label from public.tables where id=old.table_id),new.id); end if;
 if new.status='closed' and old.total is null and new.total is not null then
  if new.closed_by='auto' then perform app.log('table','closed the table after 40 quiet minutes with no order',new.id,p_kind=>'system',p_who=>'System');
  elsif new.pay_method='empty' then perform app.log('table','cleared the table, nothing to pay',new.id);
  else perform app.log('table',case when new.pay_method='unpaid' then case when new.solo then 'handed over the order unpaid, ' else 'closed the table unpaid, ' end||app.rs(new.total)||' due' else case when new.solo then 'handed over the order, ' else 'closed the table, ' end||app.rs(new.total)||' paid by '||case new.pay_method when 'upi' then 'UPI' else new.pay_method end end||case when new.discount>0 then ', after '||app.rs(new.discount)||' discount' else '' end,new.id,p_flag=>new.pay_method='unpaid' or new.discount>0); end if; end if; return null; end $$;
create trigger log after update on public.sessions for each row when (new.total is distinct from old.total or new.table_id<>old.table_id) execute function app.log_visit();

create function app.log_order() returns trigger language plpgsql security definer set search_path='' as $$
declare o public.orders; prev text; l text; begin select * into o from public.orders where id=new.order_id;
 if new.what='new' then select string_agg(qty||' × '||name||app.opts(variant,addons)||case when note<>'' then ' ['||note||']' else '' end,', ' order by id) into l from public.order_items where order_id=o.id;
  perform app.log('order','placed order '||o.number||' for '||app.rs(o.subtotal)||': '||l||case when o.note<>'' then '. Note: '||o.note else '' end,o.session_id); return null; end if;
 select what into prev from public.order_events where order_id=o.id and id<new.id and what in('new','accepted','ready','served') order by id desc limit 1;
 perform app.log('order',case when new.what='accepted' then 'accepted order '||o.number when new.what='ready' and prev='served' then 'marked order '||o.number||' as not served yet' when new.what='ready' then 'marked order '||o.number||' ready' when new.what='served' then 'served order '||o.number
  when new.what='cancelled' then 'cancelled order '||o.number||case when o.cancel_reason in('Cancelled by customer','Cancelled by cafe') then '' else ': '||o.cancel_reason end when new.what like 'removed %' then 'took '||substr(new.what,9)||' off order '||o.number when new.what like 'restored %' then 'put '||substr(new.what,10)||' back on order '||o.number else new.what end,
  o.session_id,p_flag=>new.what='cancelled' or new.what like 'removed %'); return null; end $$;
create trigger log after insert on public.order_events for each row execute function app.log_order();

create function app.log_line() returns trigger language plpgsql security definer set search_path='' as $$
declare o public.orders; begin select * into o from public.orders where id=new.order_id; if o.status='served' then return null; end if;
 perform app.log('order',case when new.status='done' then 'ticked off ' else 'unticked ' end||new.name||' in order '||o.number,o.session_id); return null; end $$;
create trigger log after update of status on public.order_items for each row when ((old.status='open' and new.status='done') or (old.status='done' and new.status='open')) execute function app.log_line();

create function app.log_help() returns trigger language plpgsql security definer set search_path='' as $$ begin
 if tg_op='INSERT' or (new.status='open' and new.note<>old.note) then perform app.log('help','asked for '||app.need(new.type)||case when new.note<>'' then ': '||new.note else '' end,new.session_id);
 elsif old.status='open' and new.status='done' and exists(select 1 from public.sessions where id=new.session_id and status='open') then perform app.log('help','answered the call for '||app.need(new.type)||' after '||greatest(0,round(extract(epoch from now()-new.created_at)/60))||' min',new.session_id); end if; return null; end $$;
create trigger log after insert or update on public.requests for each row execute function app.log_help();

create function app.log_rate() returns trigger language plpgsql security definer set search_path='' as $$ begin perform app.log('feedback','rated the visit '||new.rating||' of 5'||case when new.comment<>'' then ': '||new.comment else '' end,new.session_id,p_flag=>new.rating<=2); return null; end $$;
create trigger log after insert on public.feedback for each row execute function app.log_rate();

create function app.val(t text) returns text language sql immutable set search_path='' as $$ select case coalesce(t,'') when '' then 'nothing' when 'true' then 'on' when 'false' then 'off' when 'nonveg' then 'non-veg' else left(t,60) end $$;
-- Names every changed field, with old and new values where names says "show".
create function app.diff(o jsonb,n jsonb,names jsonb) returns text language sql immutable set search_path='' as $$
 select string_agg(l||case when v='show' then ' from '||app.val(o->>k)||' to '||app.val(n->>k) else '' end,', ' order by ord) from (select e.key k,e.value->>0 l,e.value->>1 v,e.ord from jsonb_each(names) with ordinality e(key,value,ord)) q where coalesce(o->>k,'')<>coalesce(n->>k,'') $$;
create function app.optlist(v jsonb) returns text language sql immutable set search_path='' as $$ select string_agg((x->>'n')||' '||app.rs((x->>'p')::numeric),', ') from jsonb_array_elements(v) x $$;

create function app.log_item() returns trigger language plpgsql security definer set search_path='' as $$
declare d text; p text; begin
 if tg_op='INSERT' then perform set_config('app.newitem',new.id::text,true); return null; end if;
 p:=case when jsonb_array_length(new.variants)>0 then app.optlist(new.variants) else app.rs(new.price) end;
 if current_setting('app.newitem',true)=new.id::text then perform set_config('app.newitem','',true); perform app.log('menu','added '||new.name||' to '||(select name from public.categories where id=new.category_id)||' at '||p,p_flag=>true); return null; end if;
 if new.deleted and not old.deleted then perform app.log('menu','deleted '||new.name||' from the menu',p_flag=>true); return null; end if;
 if current_setting('app.stock',true)='1' then return null; end if;
 if new.available<>old.available then perform app.log('menu','turned '||new.name||case when new.available then ' on' else ' off' end); end if;
 if new.active<>old.active then perform app.log('menu',case when new.active then 'showed ' else 'hid ' end||new.name||' on the menu'); end if;
 if (jsonb_array_length(new.variants)=0 and jsonb_array_length(old.variants)=0 and old.price<>new.price) or coalesce(app.optlist(old.variants),'')<>coalesce(app.optlist(new.variants),'') then perform app.log('menu','changed the price of '||new.name||' from '||coalesce(app.optlist(old.variants),app.rs(old.price))||' to '||p,p_flag=>true); end if;
 d:=app.diff(to_jsonb(old)||jsonb_build_object('category_id',(select name from public.categories where id=old.category_id)),to_jsonb(new)||jsonb_build_object('category_id',(select name from public.categories where id=new.category_id)),'{"name":["name","show"],"category_id":["section","show"],"diet":["veg or non-veg","show"],"tag":["label","show"],"description":["description"],"image_url":["photo"],"is_special":["Specials","show"],"special_note":["line under the special"],"season_from":["start date","show"],"season_to":["end date","show"],"no_addons":["no paid extras","show"]}');
 if d is not null then perform app.log('menu','edited '||new.name||': '||d); end if; return null; end $$;
create trigger log after insert or update on public.items for each row execute function app.log_item();

create or replace function public.staff_stock(p_tok text,p_ids bigint[],p_on boolean) returns jsonb language plpgsql security definer set search_path='' as $$
declare c int; l text; begin perform app.staff(p_tok); select count(*),string_agg(name,', ' order by id) into c,l from public.items where id=any(p_ids) and available<>p_on;
 perform set_config('app.stock','1',true); update public.items set available=p_on,updated_at=now() where id=any(p_ids); perform set_config('app.stock','',true);
 if c>0 then perform app.log('menu','turned '||case when c=1 then l||case when p_on then ' on' else ' off' end else case when p_on then 'on ' else 'off ' end||c||' items: '||l end); end if; return '{"ok":true}'; end $$;

create function app.log_cat() returns trigger language plpgsql security definer set search_path='' as $$
declare d text; begin
 if tg_op='DELETE' then perform app.log('menu','deleted the section '||old.name,p_flag=>true); return null; end if;
 if tg_op='INSERT' then perform set_config('app.newcat',new.id::text,true); return null; end if;
 if current_setting('app.newcat',true)=new.id::text then perform set_config('app.newcat','',true); perform app.log('menu','added the section '||new.name,p_flag=>true); return null; end if;
 if new.name=old.name||' (removed)' and not new.active then perform app.log('menu','deleted the section '||old.name,p_flag=>true); return null; end if;
 if new.active<>old.active then perform app.log('menu',case when new.active then 'showed' else 'hid' end||' the section '||new.name); end if;
 if new.addons<>old.addons then perform app.log('menu','changed the paid extras for '||new.name||' from '||coalesce(app.optlist(old.addons),'none')||' to '||coalesce(app.optlist(new.addons),'none'),p_flag=>true); end if;
 d:=app.diff(to_jsonb(old),to_jsonb(new),'{"name":["name","show"],"grp":["group","show"],"sort":["position","show"],"note":["note"],"color":["colour"],"image_url":["photo"]}');
 if d is not null then perform app.log('menu','edited the section '||new.name||': '||d); end if; return null; end $$;
create trigger log after insert or update or delete on public.categories for each row execute function app.log_cat();

create function app.log_table() returns trigger language plpgsql security definer set search_path='' as $$
declare d text; begin if tg_op='INSERT' or (new.active and not old.active) then perform app.log('settings','added '||new.label); return null; end if;
 if old.active and not new.active then perform app.log('settings','removed '||new.label,p_flag=>true); return null; end if;
 d:=app.diff(to_jsonb(old),to_jsonb(new),'{"label":["name","show"],"area":["area","show"]}'); if d is not null then perform app.log('settings','edited '||new.label||': '||d); end if; return null; end $$;
create trigger log after insert or update of label,area,active on public.tables for each row execute function app.log_table();

create function app.log_settings() returns trigger language plpgsql security definer set search_path='' as $$
declare d text; begin
 if coalesce(old.data->>'paused','false')<>coalesce(new.data->>'paused','false') then perform app.log('settings',case when new.data->>'paused'='true' then 'paused new orders' else 'started taking orders again' end,p_flag=>true); end if;
 d:=app.diff(old.data,new.data,'{"open":["opening time","show"],"close":["closing time","show"],"enforce_hours":["stop orders outside opening hours","show"],"geo_on":["location check","show"],"lat":["cafe location"],"lng":["cafe location (east-west)"],"radius":["distance in metres","show"],"upi_id":["UPI ID","show"],"upi_name":["UPI name","show"],"tax_pct":["tax %","show"],"tax_label":["tax name","show"],"name":["cafe name","show"],"phone":["phone","show"],"whatsapp":["WhatsApp","show"],"instagram":["Instagram","show"],"facebook":["Facebook link"],"zomato":["Zomato link"],"swiggy":["Swiggy link"],"maps_url":["Google Maps link"],"review_url":["Google review link"],"site_url":["website address","show"],"announcement":["menu message","show"],"log_days":["days to keep the log","show"]}');
 if d is not null then perform app.log('settings','changed '||d,p_flag=>true); end if; return null; end $$;
create trigger log after update of data on public.settings for each row when (old.data is distinct from new.data) execute function app.log_settings();

create function app.log_staff() returns trigger language plpgsql security definer set search_path='' as $$
declare me text:=nullif(current_setting('app.who',true),''); r text:=case new.role when 'admin' then 'an admin' else 'a waiter' end; begin
 if tg_op='INSERT' then if me is null and new.role='admin' then perform app.log('team','created the first admin login',p_flag=>true,p_kind=>'admin',p_who=>new.name); else perform app.log('team','added '||new.name||' as '||r,p_flag=>true); end if; return null; end if;
 if old.active and not new.active then perform app.log('team','removed access for '||old.name,p_flag=>true); return null; end if;
 if new.name<>old.name then perform app.log('team','renamed '||old.name||' to '||new.name,p_flag=>true); end if;
 if new.role<>old.role then perform app.log('team','made '||new.name||' '||r,p_flag=>true); end if;
 if new.secret_hash<>old.secret_hash then perform app.log('team',case when me=old.name then 'changed their own password' else 'changed the password for '||new.name end,p_flag=>true); end if; return null; end $$;
create trigger log after insert or update of name,role,active,secret_hash on public.staff for each row execute function app.log_staff();

-- ---------- reading it (admins only) ----------
create function public.admin_log(p_tok text,p_from date,p_to date,p_kind text default '',p_area text default '',p_q text default '',p_session uuid default null,p_at timestamptz default null,p_id bigint default null,p_limit int default 100) returns jsonb language plpgsql stable security definer set search_path='' as $$
declare a timestamptz:=((p_from::timestamp+interval '4 hours') at time zone 'Asia/Kolkata'); z timestamptz:=((p_to::timestamp+interval '28 hours') at time zone 'Asia/Kolkata'); lim int:=least(500,greatest(1,p_limit)); pat text:='%'||replace(replace(replace(trim(coalesce(p_q,'')),'\','\\'),'%','\%'),'_','\_')||'%'; begin perform app.staff(p_tok,true);
 return (with f as materialized(select * from public.activity x where (case when p_session is null then x.at>=a and x.at<z else x.session_id=p_session end) and (coalesce(p_area,'')='' or x.area=p_area) and (pat='%%' or x.who ilike pat or x.what ilike pat or x.table_label ilike pat)),
  r as(select * from f where (coalesce(p_kind,'')='' or kind=p_kind or (p_kind='flag' and flag)) and (p_at is null or (at,id)<(p_at,p_id)) order by at desc,id desc limit lim+1)
  select jsonb_build_object('rows',(select coalesce(jsonb_agg(jsonb_build_object('id',id,'at',at,'k',kind,'who',who,'area',area,'what',what,'t',table_label,'s',session_id,'f',flag,'n',n) order by at desc,id desc),'[]') from (select * from r order by at desc,id desc limit lim) y),'more',(select count(*)>lim from r),
   'counts',(select jsonb_build_object('all',count(*),'customer',count(*) filter(where kind='customer'),'waiter',count(*) filter(where kind='waiter'),'admin',count(*) filter(where kind='admin'),'system',count(*) filter(where kind='system'),'flag',count(*) filter(where flag)) from f))); end $$;
create or replace function public.admin_settings(p_tok text,p_new jsonb default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare k text; begin perform app.staff(p_tok,true);
 if p_new is not null then
  foreach k in array array['lat','lng','radius','tax_pct','log_days'] loop if coalesce(p_new->>k,'')<>'' and p_new->>k !~ '^-?[0-9]+(\.[0-9]+)?$' then return '{"error":"bad_number"}'; end if; end loop;
  foreach k in array array['open','close'] loop if coalesce(p_new->>k,'')<>'' and p_new->>k !~ '^[0-2][0-9]:[0-5][0-9]$' then return '{"error":"bad_time"}'; end if; end loop;
  update public.settings set data=data||p_new where id=1; end if;
 return (select data from public.settings where id=1); end $$;

do $$ declare f text; begin for f in select p.oid::regprocedure::text from pg_proc p join pg_namespace n on n.oid=p.pronamespace where n.nspname='app' loop execute 'revoke all on function '||f||' from public'; end loop; end $$;
revoke all on function public.admin_log(text,date,date,text,text,text,uuid,timestamptz,bigint,int) from public, authenticated;
grant execute on function public.admin_log(text,date,date,text,text,text,uuid,timestamptz,bigint,int) to anon, service_role;
insert into public.activity(kind,who,area,what) values('system','System','settings','started the activity log');
