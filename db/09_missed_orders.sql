-- Missed orders: when nobody accepts an order within a few minutes, ring louder, tell the guest, and notify staff phones even when no screen is open.
alter table public.orders add column late_n int not null default 0, add column late_at timestamptz;

-- Phones that asked for these notifications. Each belongs to a sign-in, so signing out or losing access removes it.
create table public.push_subs(endpoint text primary key,token_hash text not null references public.staff_sessions(token_hash) on delete cascade,p256dh text not null,auth text not null,tested_at timestamptz,created_at timestamptz not null default now());
create index push_subs_token on public.push_subs(token_hash);
alter table public.push_subs enable row level security; revoke all on public.push_subs from public,anon,authenticated;
-- Keys are made by the sender itself on first use and never leave the database and the sender.
create table app.push_cfg(id int primary key default 1 check(id=1),hook text not null default replace(gen_random_uuid()::text||gen_random_uuid()::text,'-',''),pub text,priv text,url text);
insert into app.push_cfg(id) values(1);
create table app.push_queue(id bigint generated always as identity primary key,endpoint text,title text not null,body text not null,tag text not null,at timestamptz not null default now());
revoke all on app.push_cfg,app.push_queue from public;

create function app.late_mins() returns int language sql stable security definer set search_path='' as $$ select case when coalesce(app.cfg('late_mins'),'3') ~ '^[0-9]{1,2}$' then coalesce(app.cfg('late_mins'),'3')::int else 3 end $$;
-- Wakes the sender. Does nothing where the database has no way to call out (the test copy).
create function app.push_send() returns void language plpgsql security definer set search_path='' as $$
declare c app.push_cfg; begin select * into c from app.push_cfg where id=1;
 if c.url is null or not exists(select 1 from app.push_queue) or to_regnamespace('net') is null then return; end if;
 execute 'select net.http_post(url=>$1,body=>$2,timeout_milliseconds=>10000)' using c.url,jsonb_build_object('hook',c.hook);
exception when others then raise warning 'push: %',sqlerrm; end $$;

-- Runs every 30 seconds. Notifies at 1x, 2x and 3x the waiting time, then stops.
create function app.escalate() returns int language plpgsql security definer set search_path='' as $$
declare m int:=app.late_mins(); o public.orders; w int; c int:=0; begin
 delete from app.push_queue where at<now()-interval '10 minutes'; if m=0 then return 0; end if;
 for o in select * from public.orders where status='new' and late_n<3 and created_at>now()-interval '2 hours' and created_at<=now()-make_interval(mins=>m*(late_n+1)) order by id for update skip locked loop
  w:=floor(extract(epoch from now()-o.created_at)/60); c:=c+1;
  update public.orders set late_n=least(3,greatest(late_n+1,w/m)),late_at=coalesce(late_at,now()) where id=o.id;
  if o.late_n=0 then perform app.log('order','waited '||w||' minute'||case when w=1 then '' else 's' end||' with nobody accepting order '||o.number||', so staff were alerted again',o.session_id,p_flag=>true,p_kind=>'system',p_who=>'System'); end if;
  perform app.ping('s-'||o.session_id); perform app.ping('staff');
  if exists(select 1 from public.push_subs) then insert into app.push_queue(title,body,tag) values(o.table_label||' is still waiting','Nobody has accepted order '||o.number||' for '||w||' minute'||case when w=1 then '' else 's' end||'. Tap to open the waiter screen.','o'||o.id); end if;
 end loop; perform app.push_send(); return c; end $$;

create function public.staff_late(p_tok text) returns jsonb language plpgsql stable security definer set search_path='' as $$ begin perform app.staff(p_tok);
 return jsonb_build_object('now',now(),'late',case when app.late_mins()=0 then '[]' else (select coalesce(jsonb_agg(jsonb_build_object('id',id,'n',number,'table',table_label,'at',created_at) order by id),'[]') from public.orders where status='new' and created_at<=now()-make_interval(mins=>app.late_mins())) end); end $$;
create function public.staff_push_key(p_tok text) returns jsonb language plpgsql stable security definer set search_path='' as $$ begin perform app.staff(p_tok); return jsonb_build_object('key',(select pub from app.push_cfg where id=1)); end $$;
create function public.staff_push_on(p_tok text,p_endpoint text,p_key text,p_auth text) returns jsonb language plpgsql security definer set search_path='' as $$
declare h text:=encode(extensions.digest(coalesce(p_tok,''),'sha256'),'hex'); begin perform app.staff(p_tok);
 if length(p_endpoint)>1000 or p_endpoint !~ '^https://(fcm\.googleapis\.com|([a-z0-9-]+\.)*push\.apple\.com|([a-z0-9-]+\.)*push\.services\.mozilla\.com|([a-z0-9-]+\.)*notify\.windows\.com)/' or p_key !~ '^[A-Za-z0-9_-]{80,100}=*$' or p_auth !~ '^[A-Za-z0-9_-]{16,40}=*$' then return '{"error":"bad_push"}'; end if;
 insert into public.push_subs(endpoint,token_hash,p256dh,auth) values(p_endpoint,h,p_key,p_auth) on conflict(endpoint) do update set token_hash=h,p256dh=p_key,auth=p_auth; return '{"ok":true}'; end $$;
create function public.staff_push_off(p_tok text,p_endpoint text) returns jsonb language plpgsql security definer set search_path='' as $$ begin perform app.staff(p_tok); delete from public.push_subs where endpoint=p_endpoint; return '{"ok":true}'; end $$;
create function public.staff_push_test(p_tok text,p_endpoint text) returns jsonb language plpgsql security definer set search_path='' as $$ begin perform app.staff(p_tok);
 update public.push_subs set tested_at=now() where endpoint=p_endpoint and (tested_at is null or tested_at<now()-interval '5 seconds'); if not found then return '{"error":"bad_push"}'; end if;
 insert into app.push_queue(endpoint,title,body,tag) values(p_endpoint,'Alerts are working','This phone will be told when an order is waiting too long.','test'); perform app.push_send(); return '{"ok":true}'; end $$;

-- For the sender only.
create function public.push_work(p_hook text) returns jsonb language plpgsql security definer set search_path='' as $$
declare c app.push_cfg; j jsonb; begin select * into c from app.push_cfg where id=1; if p_hook is distinct from c.hook then raise exception 'auth'; end if;
 if c.pub is null then return '{"need_keys":true}'; end if;
 with q as(delete from app.push_queue where id>0 returning *) select coalesce(jsonb_agg(jsonb_build_object('endpoint',s.endpoint,'p256dh',s.p256dh,'auth',s.auth,'title',q.title,'body',q.body,'tag',q.tag) order by q.id),'[]') into j
  from q join public.push_subs s on q.endpoint is null or q.endpoint=s.endpoint join public.staff_sessions x on x.token_hash=s.token_hash and x.expires_at>now() join public.staff st on st.id=x.staff_id and st.active;
 return jsonb_build_object('pub',c.pub,'priv',c.priv,'jobs',j); end $$;
create function public.push_keys(p_hook text,p_pub text,p_priv text) returns jsonb language plpgsql security definer set search_path='' as $$ begin
 update app.push_cfg set pub=p_pub,priv=p_priv where id=1 and hook=p_hook and pub is null; return jsonb_build_object('ok',found); end $$;
create function public.push_gone(p_hook text,p_endpoint text) returns jsonb language plpgsql security definer set search_path='' as $$ begin
 if p_hook is distinct from (select hook from app.push_cfg where id=1) then raise exception 'auth'; end if; delete from public.push_subs where endpoint=p_endpoint; return '{"ok":true}'; end $$;

create or replace function pg_temp.patch(f regproc,a text,b text) returns void language plpgsql as $$ declare d text:=pg_get_functiondef(f); begin
 if (length(d)-length(replace(d,a,'')))<>length(a) then raise exception 'cannot patch %: %',f,a; end if; execute replace(d,a,b); end $$;
do $$ begin
 perform pg_temp.patch('app.order_json','''status'',o.status,','''status'',o.status,''late'',o.status=''new'' and o.late_at is not null,');
 perform pg_temp.patch('public.staff_state','''open'',app.is_open(),','''open'',app.is_open(),''late_mins'',app.late_mins(),');
 perform pg_temp.patch('app.log_settings','"log_days":[','"late_mins":["minutes before a missed-order alert","show"],"log_days":[');
end $$;

do $$ declare f text; begin
 for f in select p.oid::regprocedure::text from pg_proc p where p.pronamespace='public'::regnamespace and p.proname in('staff_late','staff_push_key','staff_push_on','staff_push_off','staff_push_test') loop execute 'revoke all on function '||f||' from public, authenticated'; execute 'grant execute on function '||f||' to anon, service_role'; end loop;
 for f in select p.oid::regprocedure::text from pg_proc p where p.pronamespace='public'::regnamespace and p.proname in('push_work','push_keys','push_gone') loop execute 'revoke all on function '||f||' from public, anon, authenticated'; execute 'grant execute on function '||f||' to service_role'; end loop;
 for f in select p.oid::regprocedure::text from pg_proc p where p.pronamespace='app'::regnamespace and p.proname in('late_mins','push_send','escalate') loop execute 'revoke all on function '||f||' from public'; end loop; end $$;
