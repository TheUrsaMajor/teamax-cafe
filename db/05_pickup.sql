-- Pickup point: one QR code, but every phone that scans it gets its own order and number instead of sharing a table.
-- Also: QR codes are permanent. Once a table has a code, nothing can change it.
alter table public.tables add column kind text not null default 'table' check(kind in('table','pickup'));
alter table public.sessions add column solo boolean not null default false, add column label text;
drop index public.one_open_session;
create unique index one_open_session on public.sessions(table_id) where status='open' and not solo;
create index open_pickups on public.sessions(table_id) where status='open' and solo;
create function app.fixed_code() returns trigger language plpgsql set search_path='' as $$ begin if new.code<>old.code then raise exception 'QR codes are permanent'; end if; return new; end $$;
create trigger fixed_code before update on public.tables for each row execute function app.fixed_code();
create function app.place(p_session uuid) returns text language sql stable security definer set search_path='' as $$ select coalesce(s.label,t.label) from public.sessions s join public.tables t on t.id=s.table_id where s.id=p_session $$;

create or replace function app.order_json(o public.orders) returns jsonb language sql stable security definer set search_path='' as $$
 select jsonb_build_object('id',o.id,'n',o.number,'table',o.table_label,'session',o.session_id,'status',o.status,'note',o.note,'sub',o.subtotal,'by',o.placed_by,'at',o.created_at,'accepted',o.accepted_at,'ready',o.ready_at,'served',o.served_at,'cancelled',o.cancelled_at,'reason',o.cancel_reason,'staff',o.handled_by,'pick',(select solo from public.sessions where id=o.session_id),
 'items',(select coalesce(jsonb_agg(jsonb_build_object('id',i.id,'item',i.item_id,'name',i.name,'v',i.variant,'a',i.addons,'note',i.note,'p',i.price,'q',i.qty,'s',i.status,'g',i.guest_id,'who',i.guest_name) order by i.id),'[]') from public.order_items i where i.order_id=o.id)) $$;
create or replace function public.table_info(p_table text) returns jsonb language sql stable security definer set search_path='' as $$
 select coalesce((select jsonb_build_object('label',t.label,'busy',exists(select 1 from public.sessions s where s.table_id=t.id and s.status='open' and not s.solo),'pickup',t.kind='pickup') from public.tables t where t.code=lower(p_table) and t.active),'{"error":"bad_table"}') $$;
create or replace function public.guest_state(p_token text) returns jsonb language plpgsql stable security definer set search_path='' as $$
declare g public.guests; begin g:=app.guest(p_token);
 return (select jsonb_build_object('sid',s.id,'me',g.id,'label',coalesce(s.label,t.label),'pickup',s.solo,'tcode',t.code,'code',s.join_code,'closed',s.status='closed','stale',s.status='closed' and s.closed_at<now()-interval '3 hours','pay',s.pay_method,'v',(select menu_version from public.settings where id=1),'open',app.is_open(),
  'guests',(select jsonb_agg(jsonb_build_object('id',x.id,'n',x.name,'h',x.hue,'s',x.is_staff) order by x.id) from public.guests x where x.session_id=s.id),
  'cart',(select coalesce(jsonb_agg(jsonb_build_object('id',c.id,'g',c.guest_id,'item',c.item_id,'v',c.variant,'a',c.addons,'note',c.note,'q',c.qty) order by c.id),'[]') from public.cart_items c where c.session_id=s.id),
  'orders',(select coalesce(jsonb_agg(app.order_json(o) order by o.id desc),'[]') from public.orders o where o.session_id=s.id),
  'reqs',(select coalesce(jsonb_agg(jsonb_build_object('id',r.id,'type',r.type,'note',r.note,'at',r.created_at)),'[]') from public.requests r where r.session_id=s.id and r.status='open'),
  'bill',app.bill(s.id),'rated',exists(select 1 from public.feedback f where f.guest_id=g.id))
  from public.sessions s join public.tables t on t.id=s.table_id where s.id=g.session_id); end $$;
create or replace function public.ask(p_token text,p_type text,p_note text default '') returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; begin g:=app.open_guest(p_token);
 if not g.is_staff and g.here_at<now()-interval '3 hours' and app.geo(null,null,null,null) is not null then return '{"error":"geo_again"}'; end if;
 if (select count(*) from public.requests where session_id=g.session_id and created_at>now()-interval '10 minutes')>=15 then return '{"error":"too_many"}'; end if;
 if p_type='other' and trim(p_note)='' then return '{"error":"empty"}'; end if;
 update public.requests set note=left(trim(p_note),200) where session_id=g.session_id and type=p_type and type<>'other' and status='open';
 if not found then insert into public.requests(session_id,table_label,guest_name,type,note) select g.session_id,coalesce(s.label,t.label),g.name,p_type,left(trim(p_note),200) from public.sessions s join public.tables t on t.id=s.table_id where s.id=g.session_id; perform app.ping('staff','request'); end if;
 perform app.ping('s-'||g.session_id); return public.guest_state(p_token); end $$;
create or replace function public.staff_state(p_tok text) returns jsonb language plpgsql stable security definer set search_path='' as $$
declare st public.staff; begin st:=app.staff(p_tok);
 return jsonb_build_object('me',st.name,'role',st.role,'pass',app.pass_code(),'v',(select menu_version from public.settings where id=1),'paused',coalesce(app.cfg('paused'),'false')='true','open',app.is_open(),'now',now(),
 'orders',(select coalesce(jsonb_agg(app.order_json(o) order by o.id),'[]') from public.orders o where o.status in('new','accepted','ready') or (o.status in('served','cancelled') and coalesce(o.served_at,o.cancelled_at)>now()-interval '45 minutes')),
 'reqs',(select coalesce(jsonb_agg(jsonb_build_object('id',r.id,'type',r.type,'note',r.note,'table',r.table_label,'who',r.guest_name,'at',r.created_at,'session',r.session_id) order by r.id),'[]') from public.requests r where r.status='open'),
 'tables',(select coalesce(jsonb_agg(jsonb_build_object('id',t.id,'label',t.label,'area',t.area,'kind',t.kind,'s',(select jsonb_build_object('id',s.id,'code',s.join_code,'at',s.opened_at,'guests',(select count(*) from public.guests g where g.session_id=s.id and not g.is_staff),'bill',app.bill(s.id),'cart',(select coalesce(sum(qty),0) from public.cart_items c where c.session_id=s.id)) from public.sessions s where s.table_id=t.id and s.status='open' and not s.solo)) order by t.sort,t.id),'[]') from public.tables t where t.active),
 'pickups',(select coalesce(jsonb_agg(jsonb_build_object('id',t.id,'label',s.label,'area','','kind','pickup','s',jsonb_build_object('id',s.id,'code',s.join_code,'at',s.opened_at,'guests',1,'bill',app.bill(s.id),'cart',(select coalesce(sum(qty),0) from public.cart_items c where c.session_id=s.id))) order by s.opened_at),'[]') from public.sessions s join public.tables t on t.id=s.table_id where s.solo and s.status='open' and exists(select 1 from public.orders x where x.session_id=s.id and x.status<>'cancelled'))); end $$;
drop function public.staff_open_table(text,bigint);
create function public.staff_open_table(p_tok text,p_table bigint,p_session uuid default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; s public.sessions; tk text; tb public.tables; begin st:=app.staff(p_tok); select * into tb from public.tables where id=p_table and active for update; if tb.id is null then return '{"error":"gone"}'; end if;
 if tb.kind='pickup' then if p_session is not null then select * into s from public.sessions where id=p_session and table_id=p_table and status='open'; if s.id is null then return '{"error":"gone"}'; end if; end if;
 else select * into s from public.sessions where table_id=p_table and status='open' and not solo; end if;
 if s.id is null then insert into public.sessions(table_id,join_code,solo) values(p_table,lpad((floor(random()*9000)+1000)::int::text,4,'0'),tb.kind='pickup') returning * into s; end if;
 select token into tk from public.guests where session_id=s.id and is_staff and name=left(st.name,14)||' (staff)' limit 1;
 if tk is null then tk:=app.add_guest(s.id,left(st.name,14)||' (staff)',true); end if; return jsonb_build_object('token',tk,'table',tb.code); end $$;
create or replace function public.staff_move(p_tok text,p_session uuid,p_table bigint) returns jsonb language plpgsql security definer set search_path='' as $$
declare lb text; begin perform app.staff(p_tok); select label into lb from public.tables where id=p_table and active and kind='table' for update; if lb is null then return '{"error":"gone"}'; end if;
 if exists(select 1 from public.sessions where table_id=p_table and status='open') then return '{"error":"busy"}'; end if;
 update public.sessions set table_id=p_table where id=p_session and status='open' and not solo; if not found then return '{"error":"gone"}'; end if;
 update public.orders set table_id=p_table,table_label=lb where session_id=p_session; update public.requests set table_label=lb where session_id=p_session;
 perform app.ping('s-'||p_session); perform app.ping('staff'); return public.staff_state(p_tok); end $$;
create or replace function public.admin_tables(p_tok text) returns jsonb language plpgsql stable security definer set search_path='' as $$
begin perform app.staff(p_tok,true); return (select coalesce(jsonb_agg(jsonb_build_object('id',id,'label',label,'area',area,'code',code,'kind',kind,'sort',sort) order by sort,id),'[]') from public.tables where active); end $$;
drop function public.admin_save_table(text,bigint,text,text,boolean);
create function public.admin_save_table(p_tok text,p_id bigint,p_label text,p_area text default '',p_kind text default 'table') returns jsonb language plpgsql security definer set search_path='' as $$
declare l text:=left(trim(coalesce(p_label,'')),30); a text:=left(trim(coalesce(p_area,'')),30); begin perform app.staff(p_tok,true); if l='' or p_kind not in('table','pickup') then return '{"error":"empty"}'; end if;
 if exists(select 1 from public.tables where active and lower(label)=lower(l) and id is distinct from p_id) then return '{"error":"table_taken"}'; end if;
 if p_id is not null then update public.tables set label=l,area=a where id=p_id;
 else -- a removed table that comes back under the same name keeps its printed QR code
  update public.tables set active=true,label=l,area=a,sort=(select coalesce(max(sort),0)+1 from public.tables) where id=(select id from public.tables where not active and lower(label)=lower(l) and kind=p_kind order by id desc limit 1);
  if not found then insert into public.tables(label,area,kind,sort) values(l,a,p_kind,(select coalesce(max(sort),0)+1 from public.tables)); end if; end if;
 perform app.ping('staff'); return public.admin_tables(p_tok); end $$;
create or replace function public.admin_delete_table(p_tok text,p_id bigint) returns jsonb language plpgsql security definer set search_path='' as $$
begin perform app.staff(p_tok,true); if exists(select 1 from public.sessions where table_id=p_id and status='open' and (not solo or exists(select 1 from public.orders o where o.session_id=sessions.id and o.status<>'cancelled'))) then return '{"error":"busy"}'; end if; update public.tables set active=false where id=p_id; perform app.ping('staff'); return public.admin_tables(p_tok); end $$;
create or replace function public.admin_feedback(p_tok text) returns jsonb language plpgsql stable security definer set search_path='' as $$
begin perform app.staff(p_tok,true); return (select coalesce(jsonb_agg(q),'[]') from(select f.rating,f.comment,f.created_at at,g.name who,coalesce(s.label,t.label) tbl from public.feedback f join public.guests g on g.id=f.guest_id join public.sessions s on s.id=f.session_id join public.tables t on t.id=s.table_id order by f.id desc limit 200) q); end $$;
do $$ declare f text; begin
 for f in select p.oid::regprocedure::text from pg_proc p where p.pronamespace='public'::regnamespace and p.proname in('staff_open_table','admin_save_table') loop execute 'revoke all on function '||f||' from public, authenticated'; execute 'grant execute on function '||f||' to anon, service_role'; end loop; end $$;

insert into public.tables(label,area,kind,sort) select v.l,v.a,v.k,(select coalesce(max(sort),0) from public.tables)+v.n from (values('TSL 1','The Style Lounge','table',1),('TSL 2','The Style Lounge','table',2),('TSL 3','The Style Lounge','table',3),('TSL 4','The Style Lounge','table',4),('Pickup','Outside','pickup',5)) v(l,a,k,n);
