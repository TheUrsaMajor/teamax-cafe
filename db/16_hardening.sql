-- Fixes from the security audit of 2 January 2027. Each block says what it stops.
create unlogged table app.hits(k text,w bigint,n int not null default 1,until timestamptz not null,primary key(k,w));
alter table app.hits enable row level security; alter table app.bill_seq enable row level security; alter table app.push_cfg enable row level security; alter table app.push_queue enable row level security;
revoke all on app.hits from public;
-- Counts one more try and says how many there were in this stretch of time.
create function app.hit(p_k text,p_secs int) returns int language sql security definer set search_path='' as $$
 insert into app.hits(k,w,until) values(p_k,floor(extract(epoch from now())/p_secs)::bigint,now()+make_interval(secs=>p_secs)) on conflict(k,w) do update set n=app.hits.n+1 returning n $$;
create function app.hits_now(p_k text,p_secs int) returns int language sql stable security definer set search_path='' as $$ select coalesce((select n from app.hits where k=p_k and w=floor(extract(epoch from now())/p_secs)::bigint),0) $$;
-- The caller's internet address, scrambled. The first header is set by the network in front of the database and can't be faked by the caller.
create function app.net() returns text language plpgsql stable security definer set search_path='' as $$ declare h jsonb; i text; begin
 h:=nullif(current_setting('request.headers',true),'')::jsonb; i:=coalesce(nullif(h->>'cf-connecting-ip',''),nullif(trim(split_part(h->>'x-forwarded-for',',',1)),'')); if i is null then return '-'; end if;
 return left(md5(i||(select code_secret from public.settings where id=1)),16); exception when others then return '-'; end $$;
-- Hidden control characters and text-direction tricks are dropped. Joiners used by Bengali and Hindi stay.
create function app.clean(t text) returns text language sql immutable set search_path='' as $$ select trim(regexp_replace(regexp_replace(coalesce(t,''),'[\u0001-\u001f\u007f-\u009f\u200b\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]+',' ','g'),'\s+',' ','g')) $$;
create function app.guest_name(t text) returns text language sql immutable set search_path='' as $$ select left(trim(regexp_replace(app.clean(left(t,200)),'\(\s*staff\s*\)?','','gi')),20) $$;
-- The live channel of the staff screens gets a name nobody outside can know, so strangers can't listen to it or flood it.
create function app.rt() returns text language sql stable security definer set search_path='' as $$ select 'staff-'||left(md5(code_secret||'live'),24) from public.settings where id=1 $$;
create or replace function app.ping(p_topic text,p_event text default 'x') returns void language plpgsql security definer set search_path='' as $$
begin perform realtime.send('{}'::jsonb,p_event,case when p_topic='staff' then app.rt() else p_topic end,false); exception when others then null; end $$;

-- One phone can't flood the log or the database.
create or replace function app.open_guest(p_token text) returns public.guests language plpgsql security definer set search_path='' as $$
declare g public.guests; s text; begin g:=app.guest(p_token); if not g.is_staff and app.hit('g'||g.id,60)>150 then raise exception 'slow_down'; end if;
 select status into s from public.sessions where id=g.session_id for update; if s<>'open' then raise exception 'closed'; end if;
 update public.sessions set last_at=now() where id=g.session_id; return g; end $$;

-- A guest could send "paid ₹9999 by UPI" as a call for help, and it looked like a real payment claim.
create or replace function public.ask(p_token text,p_type text,p_note text default '') returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; t text:=left(trim(coalesce(p_note,'')),200); begin if coalesce(p_type,'') not in('waiter','water','cutlery','clean','bill','other') then return '{"error":"bad"}'; end if; g:=app.open_guest(p_token);
 if not g.is_staff and g.here_at<now()-interval '3 hours' and app.geo(null,null,null,null) is not null then return '{"error":"geo_again"}'; end if;
 if (select count(*) from public.requests where session_id=g.session_id and created_at>now()-interval '10 minutes')>=15 then return '{"error":"too_many"}'; end if;
 if p_type='other' and t='' then return '{"error":"empty"}'; end if;
 update public.requests set note=t where session_id=g.session_id and type=p_type and type<>'other' and status='open';
 if not found then insert into public.requests(session_id,table_label,guest_name,type,note) select g.session_id,coalesce(s.label,t1.label),g.name,p_type,t from public.sessions s join public.tables t1 on t1.id=s.table_id where s.id=g.session_id; perform app.ping('staff','request'); end if;
 perform app.ping('s-'||g.session_id); return public.guest_state(p_token); end $$;
alter table public.requests add constraint paid_has_amount check(type<>'paid' or coalesce(amount,0)>0);

create or replace function public.set_name(p_token text,p_name text) returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; n text:=app.guest_name(p_name); begin g:=app.open_guest(p_token); if n<>'' and not g.is_staff then update public.guests set name=n where id=g.id; end if; perform app.ping('s-'||g.session_id); return '{"ok":true}'; end $$;

-- Passwords: six wrong tries stop that device for up to 10 minutes, not the person's own tablet. Forty wrong tries from anywhere stop the name for 30 minutes.
create or replace function public.staff_login(p_name text,p_secret text) returns jsonb language plpgsql security definer set search_path='' as $$
declare s public.staff; tk text; ip text:=app.net(); dev text; c int; w int:=600; begin
 if ip<>'-' and app.hit('l'||ip,w)>40 then return '{"error":"locked"}'; end if; if length(coalesce(p_secret,''))>200 or length(coalesce(p_name,''))>100 then return '{"error":"bad_login"}'; end if;
 select * into s from public.staff where lower(name)=lower(trim(p_name)) and active for update;
 if s.id is null then perform extensions.crypt(p_secret,extensions.gen_salt('bf',9)); perform app.log('signin','refused a sign-in: no login has that name',p_flag=>true,p_kind=>'system',p_who=>'System',p_wide=>true); return '{"error":"bad_login"}'; end if;
 dev:='p'||s.id||':'||ip; if s.locked_until>now() or app.hits_now(dev,w)>=6 then return '{"error":"locked"}'; end if;
 if s.secret_hash<>extensions.crypt(p_secret,s.secret_hash) then c:=app.hit(dev,w); update public.staff set fails=case when fails>=39 then 0 else fails+1 end,locked_until=case when fails>=39 then now()+interval '30 minutes' end where id=s.id;
  perform app.log('signin',case when s.fails>=39 then 'locked the login of '||s.name||' for 30 minutes after too many wrong passwords' when c>=6 then 'locked the login of '||s.name||' on one device for 10 minutes after too many wrong passwords' else 'refused a wrong password for '||s.name end,p_flag=>true,p_kind=>'system',p_who=>'System',p_wide=>true); return '{"error":"bad_login"}'; end if;
 tk:=encode(extensions.gen_random_bytes(24),'hex'); update public.staff set fails=0,locked_until=null where id=s.id; delete from app.hits h where h.k=dev; delete from public.staff_sessions where expires_at<now();
 insert into public.staff_sessions values(encode(extensions.digest(tk,'sha256'),'hex'),s.id,now()+case when s.role='admin' then interval '14 days' else interval '30 days' end);
 perform app.act_as(s.role,s.name); perform app.log('signin','signed in');
 return jsonb_build_object('token',tk,'name',s.name,'role',s.role); end $$;
create function app.weak(p text,nm text) returns boolean language sql immutable set search_path='' as $$
 select p ~ '^(.)\1+$' or position(p in '01234567890123456789')>0 or position(p in '98765432109876543210')>0 or lower(p) ~ '^(password|teamax|qwerty|admin|welcome|waiter|staff)[0-9@!#]*$' or regexp_replace(lower(p),'[^a-z]','','g')=regexp_replace(lower(nm),'[^a-z]','','g') and lower(nm) ~ '[a-z]' $$;

-- A wrong opening hour such as 25:00 stopped the whole menu. Settings are now checked before they are saved.
create or replace function public.admin_settings(p_tok text,p_new jsonb default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare r record; v text; begin perform app.staff(p_tok,true);
 if p_new is not null then if jsonb_typeof(p_new)<>'object' or length(p_new::text)>20000 then return '{"error":"bad"}'; end if;
  for r in select * from (values('lat',-90,90),('lng',-180,180),('radius',10,5000),('tax_pct',0,50),('log_days',7,730),('late_mins',0,99)) z(k,lo,hi) loop v:=coalesce(p_new->>r.k,''); if v<>'' then if v !~ '^-?[0-9]{1,6}(\.[0-9]{1,12})?$' then return '{"error":"bad_number"}'; end if; if v::numeric<r.lo or v::numeric>r.hi then return '{"error":"bad_number"}'; end if; end if; end loop;
  foreach v in array array['open','close'] loop if coalesce(p_new->>v,'')<>'' and p_new->>v !~ '^([01][0-9]|2[0-3]):[0-5][0-9]$' then return '{"error":"bad_time"}'; end if; end loop;
  update public.settings set data=data||p_new where id=1; end if;
 return (select data from public.settings where id=1); end $$;

-- Smaller changes to functions that stay as they are otherwise.
do $$ declare x record; d text; begin
 for x in select * from (values
  ('app.add_guest','left(trim(p_name),case when p_staff then 30 else 20 end)','case when p_staff then left(trim(p_name),30) else app.guest_name(p_name) end'),
  ('app.set_cust','left(trim(regexp_replace(coalesce(p_name,''''),''\s+'','' '',''g'')),40)','left(app.clean(left(p_name,200)),40)'),
  ('public.set_details','left(trim(p_name),20) where id=g.id','coalesce(nullif(app.guest_name(p_name),''''),name) where id=g.id'),
  ('public.place_order','begin g:=app.open_guest(p_token);','begin if coalesce(length(p_req),0) not between 1 and 60 then return ''{"error":"bad"}''; end if; g:=app.open_guest(p_token);'),
  ('public.join_table','if t.bad_until>now()','if app.net()<>''-'' and app.hit(''j''||app.net(),600)>60 then return ''{"error":"slow_down"}''; end if;'||chr(10)||' if t.bad_until>now()'),
  ('public.join_table','(select count(*) from public.sessions where table_id=t.id and solo and status=''open'')>=80','(select count(*) from public.sessions s2 where s2.table_id=t.id and s2.solo and s2.status=''open'' and exists(select 1 from public.orders where session_id=s2.id))>=80'),
  ('public.admin_save_staff','if exists(select 1 from public.staff where lower(name)','if coalesce(p_secret,'''')<>'''' and app.weak(p_secret,p_name) then return ''{"error":"weak_password"}''; end if;'||chr(10)||' if exists(select 1 from public.staff where lower(name)'),
  ('public.admin_save_staff','where id=p_id;','where id=p_id; delete from app.hits where k like ''p''||p_id||'':%'';'),
  ('public.staff_state','''mm'',','''rt'',app.rt(),''mm'','),
  ('public.staff_late','''now'',now(),','''now'',now(),''rt'',app.rt(),'),
  ('app.escalate','delete from app.push_queue where at<now()-interval ''10 minutes'';','delete from app.push_queue where at<now()-interval ''10 minutes''; delete from app.hits where until<now();')) v(f,a,b) loop
  d:=pg_get_functiondef(x.f::regproc); if length(d)-length(replace(d,x.a,''))<>length(x.a) then raise exception 'cannot patch % %',x.f,x.a; end if; execute replace(d,x.a,x.b); end loop; end $$;
-- Waiters no longer open the guest page to order for a table, so the key that allowed it goes.
drop function public.staff_open_table(text,bigint,uuid);
