create extension if not exists pgcrypto with schema extensions;
create schema if not exists app;
revoke all on schema app from public;

create table public.settings(id int primary key default 1 check(id=1), data jsonb not null default '{}', menu_version bigint not null default 1, code_secret text not null default encode(extensions.gen_random_bytes(12),'hex'), setup_hash text);
create table public.categories(id bigint generated always as identity primary key, name text not null, sort int not null default 0, color text not null default '#FFD23F', image_url text, active boolean not null default true, note text not null default '');
create table public.items(id bigint generated always as identity primary key, category_id bigint not null references public.categories(id), name text not null, description text not null default '', price numeric(8,2) not null check(price>=0), diet text check(diet in('veg','egg','nonveg')), variants jsonb not null default '[]', image_url text, available boolean not null default true, active boolean not null default true, is_special boolean not null default false, special_note text not null default '', season_from date, season_to date, tag text not null default '', sort int not null default 0, deleted boolean not null default false, updated_at timestamptz not null default now());
create index on public.items(category_id);
create table public.tables(id bigint generated always as identity primary key, label text not null, area text not null default '', code text not null unique default lower(encode(extensions.gen_random_bytes(5),'hex')), sort int not null default 0, active boolean not null default true, bad_tries int not null default 0, bad_until timestamptz);
create table public.staff(id bigint generated always as identity primary key, name text not null, role text not null check(role in('admin','waiter')), secret_hash text not null, active boolean not null default true, fails int not null default 0, locked_until timestamptz, created_at timestamptz not null default now());
create unique index on public.staff(lower(name));
create table public.staff_sessions(token_hash text primary key, staff_id bigint not null references public.staff(id) on delete cascade, expires_at timestamptz not null);
create index on public.staff_sessions(staff_id);
create table public.sessions(id uuid primary key default gen_random_uuid(), table_id bigint not null references public.tables(id), join_code text not null, status text not null default 'open' check(status in('open','closed')), opened_at timestamptz not null default now(), last_at timestamptz not null default now(), closed_at timestamptz, closed_by text, pay_method text, discount numeric(8,2) not null default 0, tax_pct numeric(5,2) not null default 0, total numeric(10,2));
create unique index one_open_session on public.sessions(table_id) where status='open';
create index on public.sessions(table_id);
create table public.guests(id bigint generated always as identity primary key, session_id uuid not null references public.sessions(id) on delete cascade, token text not null unique default encode(extensions.gen_random_bytes(18),'hex'), name text not null, hue int not null default 0, is_staff boolean not null default false, here_at timestamptz not null default now(), created_at timestamptz not null default now());
create index on public.guests(session_id);
create table public.cart_items(id bigint generated always as identity primary key, session_id uuid not null references public.sessions(id) on delete cascade, guest_id bigint not null references public.guests(id) on delete cascade, item_id bigint not null references public.items(id), variant text not null default '', note text not null default '', qty int not null check(qty between 1 and 20), unique(session_id,guest_id,item_id,variant,note));
create index on public.cart_items(guest_id); create index on public.cart_items(item_id);
create table public.day_counter(day date primary key, n int not null);
create table public.orders(id bigint generated always as identity primary key, session_id uuid not null references public.sessions(id), table_id bigint not null references public.tables(id), table_label text not null, day date not null, number int not null, status text not null default 'new' check(status in('new','accepted','ready','served','cancelled')), note text not null default '', req_id text not null, subtotal numeric(10,2) not null default 0, placed_by text not null, cancel_reason text, created_at timestamptz not null default now(), accepted_at timestamptz, ready_at timestamptz, served_at timestamptz, cancelled_at timestamptz, handled_by text, unique(session_id,req_id), unique(day,number));
create index on public.orders(status); create index on public.orders(created_at); create index on public.orders(table_id);
create table public.order_items(id bigint generated always as identity primary key, order_id bigint not null references public.orders(id) on delete cascade, item_id bigint references public.items(id), guest_id bigint references public.guests(id) on delete set null, guest_name text not null, name text not null, variant text not null default '', note text not null default '', price numeric(8,2) not null, qty int not null, status text not null default 'open' check(status in('open','done','cancelled')));
create index on public.order_items(order_id); create index on public.order_items(item_id); create index on public.order_items(guest_id);
create table public.order_events(id bigint generated always as identity primary key, order_id bigint not null references public.orders(id) on delete cascade, what text not null, by_name text not null, at timestamptz not null default now());
create index on public.order_events(order_id);
create table public.requests(id bigint generated always as identity primary key, session_id uuid not null references public.sessions(id) on delete cascade, table_label text not null, guest_name text not null, type text not null check(type in('waiter','water','cutlery','clean','bill','other')), note text not null default '', status text not null default 'open' check(status in('open','done')), created_at timestamptz not null default now(), done_at timestamptz, done_by text);
create index on public.requests(session_id); create index on public.requests(status);
create table public.feedback(id bigint generated always as identity primary key, session_id uuid not null references public.sessions(id) on delete cascade, guest_id bigint not null unique references public.guests(id) on delete cascade, rating int not null check(rating between 1 and 5), comment text not null default '', created_at timestamptz not null default now());
create index on public.feedback(session_id);

do $$ declare t text; begin
 for t in select tablename from pg_tables where schemaname='public' loop
  execute format('alter table public.%I enable row level security',t);
  execute format('revoke all on public.%I from anon, authenticated',t);
 end loop; end $$;
alter default privileges in schema public revoke execute on functions from public, anon, authenticated;

-- ---------- helpers ----------
create function app.ping(p_topic text, p_event text default 'x') returns void language plpgsql security definer set search_path='' as $$
begin perform realtime.send('{}'::jsonb,p_event,p_topic,false); exception when others then null; end $$;
create function app.cfg(k text) returns text language sql stable security definer set search_path='' as $$ select nullif(data->>k,'') from public.settings where id=1 $$;
create function app.today() returns date language sql stable set search_path='' as $$ select ((now() at time zone 'Asia/Kolkata') - interval '4 hours')::date $$;
create function app.pass_code() returns text language sql stable security definer set search_path='' as $$
 select lpad(((('x'||substr(md5(code_secret||app.today()::text),1,7))::bit(28)::int) % 10000)::text,4,'0') from public.settings where id=1 $$;
create function app.is_open() returns boolean language plpgsql stable security definer set search_path='' as $$
declare t time := (now() at time zone 'Asia/Kolkata')::time; o time; c time; begin
 if coalesce(app.cfg('enforce_hours'),'true')<>'true' then return true; end if;
 o:=coalesce(app.cfg('open'),'10:00')::time; c:=coalesce(app.cfg('close'),'23:00')::time;
 if o=c then return true; elsif o<c then return t>=o and t<c; else return t>=o or t<c; end if; end $$;
create function app.dist(la1 float8,lo1 float8,la2 float8,lo2 float8) returns float8 language sql immutable set search_path='' as $$
 select 2*6371000*asin(least(1,sqrt(power(sin(radians(la2-la1)/2),2)+cos(radians(la1))*cos(radians(la2))*power(sin(radians(lo2-lo1)/2),2)))) $$;
-- null = allowed, otherwise an error object
create function app.geo(p_lat float8,p_lng float8,p_acc float8,p_pass text) returns jsonb language plpgsql stable security definer set search_path='' as $$
declare la float8:=app.cfg('lat')::float8; lo float8:=app.cfg('lng')::float8; r float8:=coalesce(app.cfg('radius')::float8,150); d float8; begin
 if coalesce(app.cfg('geo_on'),'true')<>'true' or la is null or lo is null then return null; end if;
 if p_pass is not null and p_pass=app.pass_code() then return null; end if;
 if p_pass is not null and p_pass<>'' then return '{"error":"bad_pass"}'; end if;
 if p_lat is null or p_lng is null then return '{"error":"geo_needed"}'; end if;
 d:=app.dist(la,lo,p_lat,p_lng);
 if d<=r+least(greatest(coalesce(p_acc,0),0),100) then return null; end if;
 return jsonb_build_object('error','too_far','metres',round(d)); end $$;
create function app.live(i public.items) returns boolean language sql stable set search_path='' as $$
 select i.active and not i.deleted and (i.season_from is null or i.season_from<=(now() at time zone 'Asia/Kolkata')::date) and (i.season_to is null or i.season_to>=(now() at time zone 'Asia/Kolkata')::date) $$;
create function app.price(i public.items,v text) returns numeric language sql immutable set search_path='' as $$
 select case when jsonb_array_length(i.variants)=0 then case when v='' then i.price end else (select (x->>'p')::numeric from jsonb_array_elements(i.variants) x where x->>'n'=v limit 1) end $$;
create function app.guest(p_token text) returns public.guests language plpgsql stable security definer set search_path='' as $$
declare g public.guests; begin select * into g from public.guests where token=p_token; if g.id is null then raise exception 'no_guest'; end if; return g; end $$;
create function app.open_guest(p_token text) returns public.guests language plpgsql security definer set search_path='' as $$
declare g public.guests; s text; begin g:=app.guest(p_token); select status into s from public.sessions where id=g.session_id for update; if s<>'open' then raise exception 'closed'; end if;
 update public.sessions set last_at=now() where id=g.session_id; return g; end $$;
create function app.staff(p_tok text,p_admin boolean default false) returns public.staff language plpgsql stable security definer set search_path='' as $$
declare s public.staff; begin
 select st.* into s from public.staff_sessions x join public.staff st on st.id=x.staff_id where x.token_hash=encode(extensions.digest(coalesce(p_tok,''),'sha256'),'hex') and x.expires_at>now() and st.active;
 if s.id is null then raise exception 'auth'; end if; if p_admin and s.role<>'admin' then raise exception 'not_admin'; end if; return s; end $$;
create function app.recalc(p_order bigint) returns void language sql security definer set search_path='' as $$
 update public.orders set subtotal=coalesce((select sum(price*qty) from public.order_items where order_id=p_order and status<>'cancelled'),0) where id=p_order $$;
create function app.bill(p_session uuid) returns jsonb language sql stable security definer set search_path='' as $$
 select jsonb_build_object('sub',t.s,'discount',se.discount,'tax_pct',x.p,'tax',round((t.s-se.discount)*x.p/100,2),'total',greatest(0,round((t.s-se.discount)*(1+x.p/100))))
 from public.sessions se, lateral(select coalesce(sum(subtotal),0) s from public.orders where session_id=se.id and status<>'cancelled') t,
 lateral(select case when se.status='closed' then se.tax_pct else coalesce(app.cfg('tax_pct')::numeric,0) end p) x where se.id=p_session $$;
create function app.order_json(o public.orders) returns jsonb language sql stable security definer set search_path='' as $$
 select jsonb_build_object('id',o.id,'n',o.number,'table',o.table_label,'session',o.session_id,'status',o.status,'note',o.note,'sub',o.subtotal,'by',o.placed_by,'at',o.created_at,'accepted',o.accepted_at,'ready',o.ready_at,'served',o.served_at,'cancelled',o.cancelled_at,'reason',o.cancel_reason,'staff',o.handled_by,
 'items',(select coalesce(jsonb_agg(jsonb_build_object('id',i.id,'item',i.item_id,'name',i.name,'v',i.variant,'note',i.note,'p',i.price,'q',i.qty,'s',i.status,'g',i.guest_id,'who',i.guest_name) order by i.id),'[]') from public.order_items i where i.order_id=o.id)) $$;
create function app.bump() returns trigger language plpgsql security definer set search_path='' as $$
begin update public.settings set menu_version=menu_version+1 where id=1; perform app.ping('menu'); return null; end $$;
create trigger bump after insert or update or delete on public.items for each statement execute function app.bump();
create trigger bump after insert or update or delete on public.categories for each statement execute function app.bump();
create trigger bump after update of data on public.settings for each statement execute function app.bump();

-- ---------- customer ----------
create function public.get_menu() returns jsonb language sql stable security definer set search_path='' as $$
 select jsonb_build_object('v',s.menu_version,'open',app.is_open(),
 'cafe',(select jsonb_object_agg(k,s.data->k) from unnest(array['name','phone','instagram','facebook','whatsapp','zomato','swiggy','review_url','maps_url','upi_id','upi_name','open','close','paused','announcement','tax_pct','tax_label','geo_on']) k),
 'cats',(select coalesce(jsonb_agg(jsonb_build_object('id',c.id,'name',c.name,'color',c.color,'img',c.image_url,'note',c.note) order by c.sort,c.id),'[]') from public.categories c where c.active),
 'items',(select coalesce(jsonb_agg(jsonb_strip_nulls(jsonb_build_object('id',i.id,'c',i.category_id,'n',i.name,'d',i.description,'p',i.price,'t',i.diet,'v',case when jsonb_array_length(i.variants)>0 then i.variants end,'img',i.image_url,'off',case when not i.available then true end,'sp',case when i.is_special then true end,'spn',nullif(i.special_note,''),'tag',nullif(i.tag,''))) order by i.sort,i.id),'[]') from public.items i join public.categories c on c.id=i.category_id and c.active where app.live(i)))
 from public.settings s where s.id=1 $$;

create function public.table_info(p_table text) returns jsonb language sql stable security definer set search_path='' as $$
 select coalesce((select jsonb_build_object('label',t.label,'busy',exists(select 1 from public.sessions s where s.table_id=t.id and s.status='open')) from public.tables t where t.code=lower(p_table) and t.active),'{"error":"bad_table"}') $$;

create function app.add_guest(p_session uuid,p_name text,p_staff boolean) returns text language plpgsql security definer set search_path='' as $$
declare n int; tk text; begin select count(*) into n from public.guests where session_id=p_session and not is_staff;
 insert into public.guests(session_id,name,hue,is_staff,here_at) values(p_session,coalesce(nullif(left(trim(p_name),20),''),'Guest '||(n+1)),(n*67+38)%360,p_staff,case when p_staff then 'infinity'::timestamptz else now() end) returning token into tk;
 perform app.ping('s-'||p_session); perform app.ping('staff'); return tk; end $$;

create function public.join_table(p_table text,p_code text default null,p_name text default null,p_lat float8 default null,p_lng float8 default null,p_acc float8 default null,p_pass text default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare t public.tables; s public.sessions; e jsonb; n int; begin
 select * into t from public.tables where code=lower(p_table) and active for update;
 if t.id is null then return '{"error":"bad_table"}'; end if;
 if t.bad_until>now() and (coalesce(p_code,'')<>'' or coalesce(p_pass,'')<>'') then return '{"error":"wait"}'; end if;
 e:=app.geo(p_lat,p_lng,p_acc,p_pass);
 if e is not null then
  if e->>'error'='bad_pass' then update public.tables set bad_tries=case when bad_tries>=7 then 0 else bad_tries+1 end,bad_until=case when bad_tries>=7 then now()+interval '10 minutes' end where id=t.id; end if;
  return e; end if;
 select * into s from public.sessions where table_id=t.id and status='open';
 if s.id is not null and s.last_at<now()-interval '40 minutes' and not exists(select 1 from public.orders where session_id=s.id and status<>'cancelled') then
  update public.sessions set status='closed',closed_at=now(),closed_by='auto',total=0 where id=s.id; s:=null; end if;
 if s.id is null then
  insert into public.sessions(table_id,join_code) values(t.id,lpad((floor(random()*9000)+1000)::int::text,4,'0')) returning * into s;
 elsif coalesce(p_code,'')='' then return jsonb_build_object('error','code_needed','label',t.label);
 elsif p_code<>s.join_code then
  update public.tables set bad_tries=case when bad_tries>=7 then 0 else bad_tries+1 end,bad_until=case when bad_tries>=7 then now()+interval '10 minutes' end where id=t.id;
  return '{"error":"bad_code"}'; end if;
 select count(*) into n from public.guests where session_id=s.id; if n>=30 then return '{"error":"full"}'; end if;
 update public.tables set bad_tries=0 where id=t.id and bad_tries>0;
 return jsonb_build_object('token',app.add_guest(s.id,p_name,false),'code',s.join_code); end $$;

create function public.verify_here(p_token text,p_lat float8 default null,p_lng float8 default null,p_acc float8 default null,p_pass text default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; e jsonb; t public.tables; begin g:=app.guest(p_token);
 select tb.* into t from public.tables tb join public.sessions s on s.table_id=tb.id where s.id=g.session_id for update of tb;
 if t.bad_until>now() and coalesce(p_pass,'')<>'' then return '{"error":"wait"}'; end if;
 e:=app.geo(p_lat,p_lng,p_acc,p_pass); if e is not null then
  if e->>'error'='bad_pass' then update public.tables set bad_tries=case when bad_tries>=7 then 0 else bad_tries+1 end,bad_until=case when bad_tries>=7 then now()+interval '10 minutes' end where id=t.id; end if; return e; end if;
 update public.guests set here_at=greatest(here_at,now()) where id=g.id; return '{"ok":true}'; end $$;

create function public.guest_state(p_token text) returns jsonb language plpgsql stable security definer set search_path='' as $$
declare g public.guests; begin g:=app.guest(p_token);
 return (select jsonb_build_object('sid',s.id,'me',g.id,'label',t.label,'tcode',t.code,'code',s.join_code,'closed',s.status='closed','pay',s.pay_method,'v',(select menu_version from public.settings where id=1),'open',app.is_open(),
  'guests',(select jsonb_agg(jsonb_build_object('id',x.id,'n',x.name,'h',x.hue,'s',x.is_staff) order by x.id) from public.guests x where x.session_id=s.id),
  'cart',(select coalesce(jsonb_agg(jsonb_build_object('id',c.id,'g',c.guest_id,'item',c.item_id,'v',c.variant,'note',c.note,'q',c.qty) order by c.id),'[]') from public.cart_items c where c.session_id=s.id),
  'orders',(select coalesce(jsonb_agg(app.order_json(o) order by o.id desc),'[]') from public.orders o where o.session_id=s.id),
  'reqs',(select coalesce(jsonb_agg(jsonb_build_object('id',r.id,'type',r.type,'note',r.note,'at',r.created_at)),'[]') from public.requests r where r.session_id=s.id and r.status='open'),
  'bill',app.bill(s.id),'rated',exists(select 1 from public.feedback f where f.guest_id=g.id))
  from public.sessions s join public.tables t on t.id=s.table_id where s.id=g.session_id); end $$;

create function public.set_name(p_token text,p_name text) returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; begin g:=app.open_guest(p_token); if trim(p_name)<>'' then update public.guests set name=left(trim(p_name),20) where id=g.id; end if; perform app.ping('s-'||g.session_id); return '{"ok":true}'; end $$;

create function public.cart_add(p_token text,p_item bigint,p_variant text default '',p_qty int default 1,p_note text default '') returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; i public.items; n int; begin g:=app.open_guest(p_token);
 select * into i from public.items where id=p_item; if i.id is null or not app.live(i) or not i.available then return '{"error":"sold_out"}'; end if;
 if app.price(i,p_variant) is null then return '{"error":"bad_variant"}'; end if;
 select count(*) into n from public.cart_items where session_id=g.session_id; if n>=80 then return '{"error":"cart_full"}'; end if;
 insert into public.cart_items(session_id,guest_id,item_id,variant,note,qty) values(g.session_id,g.id,p_item,p_variant,left(trim(p_note),120),least(20,greatest(1,p_qty)))
 on conflict(session_id,guest_id,item_id,variant,note) do update set qty=least(20,cart_items.qty+excluded.qty);
 perform app.ping('s-'||g.session_id); return public.guest_state(p_token); end $$;

create function public.cart_qty(p_token text,p_line bigint,p_qty int) returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; begin g:=app.open_guest(p_token);
 if p_qty<=0 then delete from public.cart_items where id=p_line and session_id=g.session_id; else update public.cart_items set qty=least(20,p_qty) where id=p_line and session_id=g.session_id; end if;
 perform app.ping('s-'||g.session_id); return public.guest_state(p_token); end $$;

create function public.place_order(p_token text,p_req text,p_note text default '') returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; bad jsonb; oid bigint; num int; tb public.tables; d date:=app.today(); begin g:=app.open_guest(p_token);
 if exists(select 1 from public.orders where session_id=g.session_id and req_id=p_req) then return public.guest_state(p_token); end if;
 if not g.is_staff then
  if not app.is_open() then return '{"error":"shut"}'; end if;
  if app.cfg('paused')='true' then return '{"error":"paused"}'; end if;
  if g.here_at<now()-interval '60 minutes' and app.geo(null,null,null,null) is not null then return '{"error":"geo_again"}'; end if;
  if (select count(*) from public.orders where session_id=g.session_id and status='new')>=5 then return '{"error":"too_many"}'; end if;
 end if;
 if not exists(select 1 from public.cart_items where session_id=g.session_id) then return '{"error":"empty"}'; end if;
 select jsonb_agg(distinct i.name) into bad from public.cart_items c join public.items i on i.id=c.item_id where c.session_id=g.session_id and (not app.live(i) or not i.available or app.price(i,c.variant) is null);
 if bad is not null then return jsonb_build_object('error','sold_out','items',bad); end if;
 select t.* into tb from public.tables t join public.sessions s on s.table_id=t.id where s.id=g.session_id;
 insert into public.day_counter values(d,1) on conflict(day) do update set n=day_counter.n+1 returning n into num;
 insert into public.orders(session_id,table_id,table_label,day,number,note,req_id,placed_by) values(g.session_id,tb.id,tb.label,d,num,left(trim(p_note),300),p_req,g.name) returning id into oid;
 insert into public.order_items(order_id,item_id,guest_id,guest_name,name,variant,note,price,qty) select oid,i.id,c.guest_id,gu.name,i.name,c.variant,c.note,app.price(i,c.variant),c.qty from public.cart_items c join public.items i on i.id=c.item_id join public.guests gu on gu.id=c.guest_id where c.session_id=g.session_id order by c.id;
 delete from public.cart_items where session_id=g.session_id; perform app.recalc(oid);
 insert into public.order_events(order_id,what,by_name) values(oid,'new',g.name);
 perform app.ping('s-'||g.session_id); perform app.ping('staff','order'); return public.guest_state(p_token); end $$;

create function public.cancel_order(p_token text,p_order bigint) returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; n int; begin g:=app.open_guest(p_token);
 update public.orders set status='cancelled',cancelled_at=now(),cancel_reason='Cancelled by customer',handled_by=g.name where id=p_order and session_id=g.session_id and status='new'; get diagnostics n=row_count;
 if n=0 then return '{"error":"too_late"}'; end if;
 insert into public.order_events(order_id,what,by_name) values(p_order,'cancelled',g.name);
 perform app.ping('s-'||g.session_id); perform app.ping('staff'); return public.guest_state(p_token); end $$;

create function public.ask(p_token text,p_type text,p_note text default '') returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; begin g:=app.open_guest(p_token);
 if not g.is_staff and g.here_at<now()-interval '3 hours' and app.geo(null,null,null,null) is not null then return '{"error":"geo_again"}'; end if;
 if (select count(*) from public.requests where session_id=g.session_id and created_at>now()-interval '10 minutes')>=15 then return '{"error":"too_many"}'; end if;
 if p_type='other' and trim(p_note)='' then return '{"error":"empty"}'; end if;
 update public.requests set note=left(trim(p_note),200) where session_id=g.session_id and type=p_type and type<>'other' and status='open';
 if not found then insert into public.requests(session_id,table_label,guest_name,type,note) select g.session_id,t.label,g.name,p_type,left(trim(p_note),200) from public.sessions s join public.tables t on t.id=s.table_id where s.id=g.session_id; perform app.ping('staff','request'); end if;
 perform app.ping('s-'||g.session_id); return public.guest_state(p_token); end $$;

create function public.rate(p_token text,p_rating int,p_comment text default '') returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; begin g:=app.guest(p_token); if p_rating not between 1 and 5 then return '{"error":"bad"}'; end if;
 insert into public.feedback(session_id,guest_id,rating,comment) values(g.session_id,g.id,p_rating,left(trim(p_comment),500)) on conflict(guest_id) do nothing; return '{"ok":true}'; end $$;

-- ---------- staff ----------
create function public.staff_login(p_name text,p_secret text) returns jsonb language plpgsql security definer set search_path='' as $$
declare s public.staff; tk text; begin
 select * into s from public.staff where lower(name)=lower(trim(p_name)) and active for update;
 if s.id is null then perform extensions.crypt(p_secret,extensions.gen_salt('bf',8)); return '{"error":"bad_login"}'; end if;
 if s.locked_until>now() then return '{"error":"locked"}'; end if;
 if s.secret_hash<>extensions.crypt(p_secret,s.secret_hash) then update public.staff set fails=case when fails>=5 then 0 else fails+1 end,locked_until=case when fails>=5 then now()+interval '10 minutes' end where id=s.id; return '{"error":"bad_login"}'; end if;
 tk:=encode(extensions.gen_random_bytes(24),'hex'); update public.staff set fails=0,locked_until=null where id=s.id; delete from public.staff_sessions where expires_at<now();
 insert into public.staff_sessions values(encode(extensions.digest(tk,'sha256'),'hex'),s.id,now()+case when s.role='admin' then interval '14 days' else interval '30 days' end);
 return jsonb_build_object('token',tk,'name',s.name,'role',s.role); end $$;
create function public.staff_logout(p_tok text) returns jsonb language sql security definer set search_path='' as $$ delete from public.staff_sessions where token_hash=encode(extensions.digest(p_tok,'sha256'),'hex'); select '{"ok":true}'::jsonb $$;
create function public.needs_setup() returns boolean language sql stable security definer set search_path='' as $$ select not exists(select 1 from public.staff where role='admin') $$;
create function public.first_setup(p_code text,p_name text,p_secret text) returns jsonb language plpgsql security definer set search_path='' as $$
declare h text; begin select setup_hash into h from public.settings where id=1 for update;
 if exists(select 1 from public.staff where role='admin') then return '{"error":"already_done"}'; end if;
 if h is null or h<>extensions.crypt(trim(p_code),h) then perform pg_sleep(1); return '{"error":"bad_setup_code"}'; end if;
 if length(p_secret)<8 then return '{"error":"short_password"}'; end if; if trim(p_name)='' then return '{"error":"empty"}'; end if;
 insert into public.staff(name,role,secret_hash) values(left(trim(p_name),30),'admin',extensions.crypt(p_secret,extensions.gen_salt('bf',10))); update public.settings set setup_hash=null where id=1;
 return public.staff_login(p_name,p_secret); end $$;

create function public.staff_state(p_tok text) returns jsonb language plpgsql stable security definer set search_path='' as $$
declare st public.staff; begin st:=app.staff(p_tok);
 return jsonb_build_object('me',st.name,'role',st.role,'pass',app.pass_code(),'v',(select menu_version from public.settings where id=1),'paused',coalesce(app.cfg('paused'),'false')='true','open',app.is_open(),'now',now(),
 'orders',(select coalesce(jsonb_agg(app.order_json(o) order by o.id),'[]') from public.orders o where o.status in('new','accepted','ready') or (o.status in('served','cancelled') and coalesce(o.served_at,o.cancelled_at)>now()-interval '45 minutes')),
 'reqs',(select coalesce(jsonb_agg(jsonb_build_object('id',r.id,'type',r.type,'note',r.note,'table',r.table_label,'who',r.guest_name,'at',r.created_at,'session',r.session_id) order by r.id),'[]') from public.requests r where r.status='open'),
 'tables',(select coalesce(jsonb_agg(jsonb_build_object('id',t.id,'label',t.label,'area',t.area,'s',(select jsonb_build_object('id',s.id,'code',s.join_code,'at',s.opened_at,'guests',(select count(*) from public.guests g where g.session_id=s.id and not g.is_staff),'bill',app.bill(s.id),'cart',(select coalesce(sum(qty),0) from public.cart_items c where c.session_id=s.id)) from public.sessions s where s.table_id=t.id and s.status='open')) order by t.sort,t.id),'[]') from public.tables t where t.active)); end $$;

create function public.staff_order(p_tok text,p_order bigint,p_status text,p_reason text default '') returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; o public.orders; begin st:=app.staff(p_tok); select * into o from public.orders where id=p_order for update; if o.id is null then return '{"error":"gone"}'; end if;
 if o.status=p_status then return public.staff_state(p_tok); end if;
 if p_status not in('accepted','ready','served','cancelled') or o.status='cancelled' or (select status from public.sessions where id=o.session_id)='closed' then return '{"error":"too_late"}'; end if;
 update public.orders set status=p_status,handled_by=st.name,accepted_at=case when p_status<>'cancelled' then coalesce(accepted_at,now()) else accepted_at end,
  ready_at=case when p_status in('ready','served') then coalesce(ready_at,now()) when p_status='accepted' then null else ready_at end,
  served_at=case when p_status='served' then now() end, cancelled_at=case when p_status='cancelled' then now() end, cancel_reason=case when p_status='cancelled' then coalesce(nullif(left(trim(p_reason),200),''),'Cancelled by cafe') end where id=p_order;
 if p_status='served' then update public.order_items set status='done' where order_id=p_order and status='open'; end if;
 insert into public.order_events(order_id,what,by_name) values(p_order,p_status,st.name);
 perform app.ping('s-'||o.session_id); perform app.ping('staff'); return public.staff_state(p_tok); end $$;

create function public.staff_item(p_tok text,p_line bigint,p_status text) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; o public.orders; l public.order_items; begin st:=app.staff(p_tok); select * into l from public.order_items where id=p_line; select * into o from public.orders where id=l.order_id for update;
 if o.id is null or p_status not in('open','done','cancelled') or o.status='cancelled' or (select status from public.sessions where id=o.session_id)='closed' then return '{"error":"too_late"}'; end if;
 update public.order_items set status=p_status where id=p_line; perform app.recalc(o.id);
 if p_status='cancelled' or l.status='cancelled' then insert into public.order_events(order_id,what,by_name) values(o.id,case when p_status='cancelled' then 'removed ' else 'restored ' end||l.name,st.name); end if;
 if not exists(select 1 from public.order_items where order_id=o.id and status<>'cancelled') then update public.orders set status='cancelled',cancelled_at=now(),cancel_reason='Items not available',handled_by=st.name where id=o.id; insert into public.order_events(order_id,what,by_name) values(o.id,'cancelled',st.name); end if;
 perform app.ping('s-'||o.session_id); perform app.ping('staff'); return public.staff_state(p_tok); end $$;

create function public.staff_request_done(p_tok text,p_id bigint) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; s uuid; begin st:=app.staff(p_tok); update public.requests set status='done',done_at=now(),done_by=st.name where id=p_id and status='open' returning session_id into s;
 if s is not null then perform app.ping('s-'||s); perform app.ping('staff'); end if; return public.staff_state(p_tok); end $$;
create function public.staff_stock(p_tok text,p_ids bigint[],p_on boolean) returns jsonb language plpgsql security definer set search_path='' as $$
begin perform app.staff(p_tok); update public.items set available=p_on,updated_at=now() where id=any(p_ids); return '{"ok":true}'; end $$;
create function public.staff_pause(p_tok text,p_on boolean) returns jsonb language plpgsql security definer set search_path='' as $$
begin perform app.staff(p_tok); update public.settings set data=jsonb_set(data,'{paused}',to_jsonb(p_on)) where id=1; perform app.ping('staff'); return public.staff_state(p_tok); end $$;
create function public.staff_close(p_tok text,p_session uuid,p_method text,p_discount numeric default 0) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; s public.sessions; tx numeric:=coalesce(app.cfg('tax_pct')::numeric,0); sub numeric; begin st:=app.staff(p_tok); select * into s from public.sessions where id=p_session for update;
 if s.id is null or s.status='closed' then return '{"error":"gone"}'; end if;
 if p_method not in('cash','upi','card','unpaid','empty') then return '{"error":"bad"}'; end if;
 if exists(select 1 from public.orders where session_id=s.id and status in('new','accepted','ready')) then return '{"error":"pending"}'; end if;
 select coalesce(sum(subtotal),0) into sub from public.orders where session_id=s.id and status<>'cancelled';
 if p_method='empty' and sub>0 then return '{"error":"has_bill"}'; end if;
 if p_discount<0 or p_discount>sub then return '{"error":"bad_discount"}'; end if;
 update public.sessions set discount=coalesce(p_discount,0),tax_pct=tx,status='closed',closed_at=now(),closed_by=st.name,pay_method=p_method where id=s.id;
 update public.sessions set total=(app.bill(s.id)->>'total')::numeric where id=s.id; delete from public.cart_items where session_id=s.id;
 update public.requests set status='done',done_at=now(),done_by=st.name where session_id=s.id and status='open';
 perform app.ping('s-'||s.id); perform app.ping('staff'); return public.staff_state(p_tok); end $$;
create function public.staff_move(p_tok text,p_session uuid,p_table bigint) returns jsonb language plpgsql security definer set search_path='' as $$
declare lb text; begin perform app.staff(p_tok); select label into lb from public.tables where id=p_table and active for update; if lb is null then return '{"error":"gone"}'; end if;
 if exists(select 1 from public.sessions where table_id=p_table and status='open') then return '{"error":"busy"}'; end if;
 update public.sessions set table_id=p_table where id=p_session and status='open'; if not found then return '{"error":"gone"}'; end if;
 update public.orders set table_id=p_table,table_label=lb where session_id=p_session; update public.requests set table_label=lb where session_id=p_session;
 perform app.ping('s-'||p_session); perform app.ping('staff'); return public.staff_state(p_tok); end $$;
create function public.staff_open_table(p_tok text,p_table bigint) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; s public.sessions; tk text; tc text; begin st:=app.staff(p_tok); select code into tc from public.tables where id=p_table and active for update; if tc is null then return '{"error":"gone"}'; end if;
 select * into s from public.sessions where table_id=p_table and status='open';
 if s.id is null then insert into public.sessions(table_id,join_code) values(p_table,lpad((floor(random()*9000)+1000)::int::text,4,'0')) returning * into s; end if;
 select token into tk from public.guests where session_id=s.id and is_staff and name=left(st.name,14)||' (staff)' limit 1;
 if tk is null then tk:=app.add_guest(s.id,left(st.name,14)||' (staff)',true); end if; return jsonb_build_object('token',tk,'table',tc); end $$;

-- ---------- admin ----------
create function public.admin_check(p_tok text) returns boolean language plpgsql stable security definer set search_path='' as $$ begin perform app.staff(p_tok,true); return true; end $$;
create function public.admin_stats(p_tok text,p_from date,p_to date) returns jsonb language plpgsql stable security definer set search_path='' as $$
begin perform app.staff(p_tok,true); return (with o as(select * from public.orders where day between p_from and p_to), k as(select * from o where status<>'cancelled'), l as(select i.* from public.order_items i join k on k.id=i.order_id where i.status<>'cancelled')
 select jsonb_build_object('orders',(select count(*) from k),'sales',(select coalesce(sum(subtotal),0) from k),'cancelled',(select count(*) from o where status='cancelled'),'served',(select count(*) from k where status='served'),'pending',(select count(*) from k where status<>'served'),
 'mins',(select round(avg(extract(epoch from served_at-created_at)/60)::numeric,1) from k where served_at is not null),
 'collected',(select coalesce(sum(total),0) from public.sessions where status='closed' and pay_method<>'unpaid' and ((closed_at at time zone 'Asia/Kolkata')-interval '4 hours')::date between p_from and p_to),
 'pay',(select coalesce(jsonb_object_agg(pay_method,t),'{}') from(select pay_method,sum(total) t from public.sessions where status='closed' and pay_method is not null and pay_method<>'empty' and ((closed_at at time zone 'Asia/Kolkata')-interval '4 hours')::date between p_from and p_to group by 1) q),
 'top',(select coalesce(jsonb_agg(to_jsonb(tp)),'[]') from(select name||case when variant<>'' then ' ('||variant||')' else '' end n,sum(qty) q,sum(qty*price) s from l group by 1 order by 2 desc,3 desc limit 10) tp),
 'hours',(select coalesce(jsonb_object_agg(h,c),'{}') from(select extract(hour from created_at at time zone 'Asia/Kolkata')::int h,count(*) c from k group by 1) q),
 'days',(select coalesce(jsonb_agg(q order by q.d),'[]') from(select day d,count(*) c,sum(subtotal) s from k group by 1) q),
 'rating',(select jsonb_build_object('avg',round(avg(rating),1),'n',count(*)) from public.feedback where ((created_at at time zone 'Asia/Kolkata')-interval '4 hours')::date between p_from and p_to))); end $$;
create function public.admin_orders(p_tok text,p_from date,p_to date) returns jsonb language plpgsql stable security definer set search_path='' as $$
begin perform app.staff(p_tok,true); return (select coalesce(jsonb_agg(app.order_json(o)||jsonb_build_object('day',o.day,'pay',(select pay_method from public.sessions where id=o.session_id),'events',(select jsonb_agg(jsonb_build_object('w',e.what,'by',e.by_name,'at',e.at) order by e.id) from public.order_events e where e.order_id=o.id)) order by o.id desc),'[]') from (select * from public.orders where day between p_from and p_to order by id desc limit 1000) x join public.orders o on o.id=x.id); end $$;
create function public.admin_menu(p_tok text) returns jsonb language plpgsql stable security definer set search_path='' as $$
begin perform app.staff(p_tok); return jsonb_build_object('cats',(select coalesce(jsonb_agg(to_jsonb(c) order by c.sort,c.id),'[]') from public.categories c),'items',(select coalesce(jsonb_agg(to_jsonb(i)-'deleted' order by i.sort,i.id),'[]') from public.items i where not i.deleted)); end $$;
create function public.admin_save_item(p_tok text,p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare i bigint:=(p->>'id')::bigint; v jsonb:=coalesce(p->'variants','[]'); begin perform app.staff(p_tok,true);
 if trim(coalesce(p->>'name',''))='' or (p->>'category_id') is null then return '{"error":"empty"}'; end if;
 if exists(select 1 from jsonb_array_elements(v) x where trim(coalesce(x->>'n',''))='' or coalesce((x->>'p')::numeric,-1)<0) then return '{"error":"bad_variant"}'; end if;
 if i is null then insert into public.items(category_id,name,price,sort) values((p->>'category_id')::bigint,p->>'name',0,(select coalesce(max(sort),0)+1 from public.items where category_id=(p->>'category_id')::bigint)) returning id into i; end if;
 update public.items set category_id=(p->>'category_id')::bigint,name=left(trim(p->>'name'),80),description=left(coalesce(p->>'description',''),240),price=case when jsonb_array_length(v)>0 then (select min((x->>'p')::numeric) from jsonb_array_elements(v) x) else coalesce((p->>'price')::numeric,0) end,
  diet=nullif(p->>'diet',''),variants=v,image_url=nullif(p->>'image_url',''),available=coalesce((p->>'available')::boolean,true),active=coalesce((p->>'active')::boolean,true),is_special=coalesce((p->>'is_special')::boolean,false),special_note=left(coalesce(p->>'special_note',''),60),
  season_from=nullif(p->>'season_from','')::date,season_to=nullif(p->>'season_to','')::date,tag=left(coalesce(p->>'tag',''),20),sort=coalesce((p->>'sort')::int,sort),updated_at=now() where id=i;
 return jsonb_build_object('id',i); end $$;
create function public.admin_delete_item(p_tok text,p_id bigint) returns jsonb language plpgsql security definer set search_path='' as $$
begin perform app.staff(p_tok,true); update public.items set deleted=true where id=p_id; delete from public.cart_items where item_id=p_id; return '{"ok":true}'; end $$;
create function public.admin_save_cat(p_tok text,p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare i bigint:=(p->>'id')::bigint; begin perform app.staff(p_tok,true); if trim(coalesce(p->>'name',''))='' then return '{"error":"empty"}'; end if;
 if coalesce(p->>'color','#FFD23F') !~ '^#[0-9A-Fa-f]{6}$' then return '{"error":"bad"}'; end if;
 if i is null then insert into public.categories(name,sort) values(p->>'name',(select coalesce(max(sort),0)+1 from public.categories)) returning id into i; end if;
 update public.categories set name=left(trim(p->>'name'),40),color=coalesce(p->>'color',color),image_url=nullif(p->>'image_url',''),active=coalesce((p->>'active')::boolean,true),note=left(coalesce(p->>'note',''),120),sort=coalesce((p->>'sort')::int,sort) where id=i; return jsonb_build_object('id',i); end $$;
create function public.admin_delete_cat(p_tok text,p_id bigint) returns jsonb language plpgsql security definer set search_path='' as $$
begin perform app.staff(p_tok,true); if exists(select 1 from public.items where category_id=p_id and not deleted) then return '{"error":"not_empty"}'; end if;
 if exists(select 1 from public.items where category_id=p_id) then update public.categories set active=false,name=name||' (removed)' where id=p_id; else delete from public.categories where id=p_id; end if; return '{"ok":true}'; end $$;
create function public.admin_tables(p_tok text) returns jsonb language plpgsql stable security definer set search_path='' as $$
begin perform app.staff(p_tok,true); return (select coalesce(jsonb_agg(jsonb_build_object('id',id,'label',label,'area',area,'code',code,'sort',sort) order by sort,id),'[]') from public.tables where active); end $$;
create function public.admin_save_table(p_tok text,p_id bigint,p_label text,p_area text default '',p_new_code boolean default false) returns jsonb language plpgsql security definer set search_path='' as $$
begin perform app.staff(p_tok,true); if trim(coalesce(p_label,''))='' then return '{"error":"empty"}'; end if;
 if p_id is null then insert into public.tables(label,area,sort) values(left(trim(p_label),30),left(trim(p_area),30),(select coalesce(max(sort),0)+1 from public.tables));
 else update public.tables set label=left(trim(p_label),30),area=left(trim(p_area),30),code=case when p_new_code then lower(encode(extensions.gen_random_bytes(5),'hex')) else code end where id=p_id; end if;
 perform app.ping('staff'); return public.admin_tables(p_tok); end $$;
create function public.admin_delete_table(p_tok text,p_id bigint) returns jsonb language plpgsql security definer set search_path='' as $$
begin perform app.staff(p_tok,true); if exists(select 1 from public.sessions where table_id=p_id and status='open') then return '{"error":"busy"}'; end if; update public.tables set active=false where id=p_id; perform app.ping('staff'); return public.admin_tables(p_tok); end $$;
create function public.admin_settings(p_tok text,p_new jsonb default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare k text; begin perform app.staff(p_tok,true);
 if p_new is not null then
  foreach k in array array['lat','lng','radius','tax_pct'] loop if coalesce(p_new->>k,'')<>'' and p_new->>k !~ '^-?[0-9]+(\.[0-9]+)?$' then return '{"error":"bad_number"}'; end if; end loop;
  foreach k in array array['open','close'] loop if coalesce(p_new->>k,'')<>'' and p_new->>k !~ '^[0-2][0-9]:[0-5][0-9]$' then return '{"error":"bad_time"}'; end if; end loop;
  update public.settings set data=data||p_new where id=1; end if;
 return (select data from public.settings where id=1); end $$;
create function public.admin_staff(p_tok text) returns jsonb language plpgsql stable security definer set search_path='' as $$
begin perform app.staff(p_tok,true); return (select jsonb_agg(jsonb_build_object('id',id,'name',name,'role',role,'active',active) order by id) from public.staff where active); end $$;
create function public.admin_save_staff(p_tok text,p_id bigint,p_name text,p_role text,p_secret text default null,p_active boolean default true) returns jsonb language plpgsql security definer set search_path='' as $$
declare me public.staff; begin me:=app.staff(p_tok,true); if trim(coalesce(p_name,''))='' or p_role not in('admin','waiter') then return '{"error":"empty"}'; end if;
 if p_id is not null and p_id=me.id and (p_role<>'admin' or not p_active) then return '{"error":"self"}'; end if;
 if coalesce(p_secret,'')<>'' and length(p_secret)<(case when p_role='admin' then 8 else 6 end) then return '{"error":"short_password"}'; end if;
 if exists(select 1 from public.staff where lower(name)=lower(trim(p_name)) and id is distinct from p_id and active) then return '{"error":"name_taken"}'; end if;
 if p_id is null then if coalesce(p_secret,'')='' then return '{"error":"short_password"}'; end if; insert into public.staff(name,role,secret_hash) values(left(trim(p_name),30),p_role,extensions.crypt(p_secret,extensions.gen_salt('bf',9)));
 else update public.staff set name=case when p_active then left(trim(p_name),30) else name||' #'||id end,role=p_role,active=p_active,fails=0,locked_until=null,secret_hash=case when coalesce(p_secret,'')<>'' then extensions.crypt(p_secret,extensions.gen_salt('bf',9)) else secret_hash end where id=p_id;
  if coalesce(p_secret,'')<>'' or not p_active then delete from public.staff_sessions where staff_id=p_id and token_hash<>encode(extensions.digest(p_tok,'sha256'),'hex'); end if; end if;
 return public.admin_staff(p_tok); end $$;
create function public.admin_feedback(p_tok text) returns jsonb language plpgsql stable security definer set search_path='' as $$
begin perform app.staff(p_tok,true); return (select coalesce(jsonb_agg(q),'[]') from(select f.rating,f.comment,f.created_at at,g.name who,t.label tbl from public.feedback f join public.guests g on g.id=f.guest_id join public.sessions s on s.id=f.session_id join public.tables t on t.id=s.table_id order by f.id desc limit 200) q); end $$;

do $$ declare f text; begin
 for f in select p.oid::regprocedure::text from pg_proc p join pg_namespace n on n.oid=p.pronamespace where n.nspname='app' loop execute 'revoke all on function '||f||' from public'; end loop;
 for f in select p.oid::regprocedure::text from pg_proc p where p.pronamespace='public'::regnamespace and p.proname in('get_menu','table_info','join_table','verify_here','guest_state','set_name','cart_add','cart_qty','place_order','cancel_order','ask','rate','staff_login','staff_logout','needs_setup','first_setup','staff_state','staff_order','staff_item','staff_request_done','staff_stock','staff_pause','staff_close','staff_move','staff_open_table','admin_check','admin_stats','admin_orders','admin_menu','admin_save_item','admin_delete_item','admin_save_cat','admin_delete_cat','admin_tables','admin_save_table','admin_delete_table','admin_settings','admin_staff','admin_save_staff','admin_feedback') loop
  execute 'revoke all on function '||f||' from public, authenticated'; execute 'grant execute on function '||f||' to anon, service_role'; end loop; end $$;
