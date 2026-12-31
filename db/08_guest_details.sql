-- Name and mobile number for the bill, asked once per visit just before the first order.
-- The number is shown to staff only: never to other guests at the table, never in the activity log, and it is wiped 30 days after the visit.
alter table public.sessions add column cust_name text, add column cust_phone text;
create index sessions_phone on public.sessions(closed_at) where cust_phone is not null;

-- A 10 digit Indian mobile number however it was typed (+91, 0, spaces). Empty when none was given, null when it can't be right.
create function app.mobile(p text) returns text language sql immutable set search_path='' as $$
 select case when d='' then '' when d ~ '^[6-9][0-9]{9}$' then d end from(select regexp_replace(regexp_replace(coalesce(p,''),'[^0-9]','','g'),'^(0|91|0091)(?=[6-9][0-9]{9}$)','') d) x $$;
create function app.cust(p_session uuid) returns jsonb language sql stable security definer set search_path='' as $$ select jsonb_build_object('cust',case when cust_name is not null then jsonb_build_object('n',cust_name,'p',coalesce(cust_phone,'')) end) from public.sessions where id=p_session $$;

-- p_phone: a number, '' for none, null to leave the one already given as it is.
create function app.set_cust(p_session uuid,p_name text,p_phone text) returns text language plpgsql security definer set search_path='' as $$
declare nm text:=left(trim(regexp_replace(coalesce(p_name,''),'\s+',' ','g')),40); ph text:=app.mobile(p_phone); o public.sessions; begin
 if nm='' then return 'no_name'; end if; if ph is null then return 'bad_phone'; end if;
 select * into o from public.sessions where id=p_session for update; if o.id is null or o.status='closed' then return 'gone'; end if;
 update public.sessions set cust_name=nm,cust_phone=case when p_phone is null then cust_phone else nullif(ph,'') end where id=p_session;
 if o.cust_name is distinct from nm or (p_phone is not null and coalesce(o.cust_phone,'')<>ph) then perform app.log('table','gave the name for the bill: '||nm||case when p_phone is not null and ph<>'' and ph<>coalesce(o.cust_phone,'') then ', with a mobile number' else '' end,p_session); end if;
 return null; end $$;

create function public.set_details(p_token text,p_name text,p_phone text default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; e text; begin g:=app.open_guest(p_token); e:=app.set_cust(g.session_id,p_name,p_phone); if e is not null then return jsonb_build_object('error',e); end if;
 if g.name ~ '^Guest [0-9]+$' then update public.guests set name=left(trim(p_name),20) where id=g.id; end if;
 perform app.ping('s-'||g.session_id); perform app.ping('staff'); return public.guest_state(p_token); end $$;
create function public.staff_details(p_tok text,p_session uuid,p_name text,p_phone text default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare e text; begin perform app.staff(p_tok); e:=app.set_cust(p_session,p_name,p_phone); if e is not null then return jsonb_build_object('error',e); end if;
 perform app.ping('s-'||p_session); perform app.ping('staff'); return public.staff_state(p_tok); end $$;

-- Old numbers are wiped whenever a new visit starts.
create function app.forget_numbers() returns trigger language plpgsql security definer set search_path='' as $$ begin
 update public.sessions set cust_phone=null where cust_phone is not null and closed_at<now()-interval '30 days'; return null; end $$;
create trigger forget after insert on public.sessions for each statement execute function app.forget_numbers();

-- Small additions to functions that already exist.
create function pg_temp.patch(f regproc,a text,b text) returns void language plpgsql as $$ declare d text:=pg_get_functiondef(f); begin
 if (length(d)-length(replace(d,a,'')))<>length(a) then raise exception 'cannot patch %: %',f,a; end if; execute replace(d,a,b); end $$;
do $$ begin
 perform pg_temp.patch('public.guest_state','''bill'',app.bill(s.id),','''bill'',app.bill(s.id),''cust'',case when s.cust_name is not null then jsonb_build_object(''n'',s.cust_name,''p'',s.cust_phone is not null) end,');
 perform pg_temp.patch('public.staff_state','jsonb_agg(app.order_json(o) order by','jsonb_agg(app.order_json(o)||app.cust(o.session_id) order by');
 perform pg_temp.patch('public.staff_state','not g.is_staff),''bill'',app.bill(s.id),','not g.is_staff),''bill'',app.bill(s.id),''cust'',app.cust(s.id)->''cust'',');
 perform pg_temp.patch('public.staff_state','''guests'',1,','''guests'',1,''cust'',app.cust(s.id)->''cust'',');
 perform pg_temp.patch('public.admin_orders','app.order_json(o)||','app.order_json(o)||app.cust(o.session_id)||');
 perform pg_temp.patch('public.get_menu','''geo_on'']','''geo_on'',''ask_details'']');
 perform pg_temp.patch('public.place_order',' select jsonb_agg(distinct i.name) into bad',' if not g.is_staff and coalesce(app.cfg(''ask_details''),''off'')<>''off'' and (select cust_name is null from public.sessions where id=g.session_id) then return ''{"error":"details"}''; end if;'||chr(10)||' select jsonb_agg(distinct i.name) into bad');
 perform pg_temp.patch('app.log_settings','"log_days":[','"ask_details":["name and number before ordering","show"],"log_days":[');
end $$;

do $$ declare f text; begin
 for f in select p.oid::regprocedure::text from pg_proc p where p.pronamespace='public'::regnamespace and p.proname in('set_details','staff_details') loop execute 'revoke all on function '||f||' from public, authenticated'; execute 'grant execute on function '||f||' to anon, service_role'; end loop;
 for f in select p.oid::regprocedure::text from pg_proc p where p.pronamespace='app'::regnamespace and p.proname in('mobile','cust','set_cust','forget_numbers') loop execute 'revoke all on function '||f||' from public'; end loop; end $$;
