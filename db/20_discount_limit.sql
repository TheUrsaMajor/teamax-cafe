-- The biggest discount a waiter may give, in % of the items. An admin sets it in Settings. Left empty it is 10, so there is always a limit; 100 means no limit.
-- It is checked on what the bill is now, not on what it was when the discount was given, so taking items off can't turn a small discount into a big one.
-- What an admin has given on a table stays allowed for that table, in the same %.
alter table public.sessions add column disc_ok numeric not null default 0;
create function app.disc_lim() returns numeric language sql stable security definer set search_path='' as $$ select case when app.cfg('disc_max') ~ '^[0-9]{1,3}(\.[0-9]{1,2})?$' then least(100,app.cfg('disc_max')::numeric) else 10 end $$;
create or replace function app.disc_over(p_role text,p_sub numeric,p_d numeric) returns boolean language sql stable security definer set search_path='' as $$ select p_role<>'admin' and p_d>0 and p_d>round(p_sub*app.disc_lim()/100,2)+0.5 $$;
create function app.disc_no(p_role text,p_session uuid,p_sub numeric,p_d numeric) returns boolean language sql stable security definer set search_path='' as $$ select app.disc_over(p_role,p_sub,p_d) and p_d>round(p_sub*(select disc_ok from public.sessions where id=p_session)/100,2)+0.5 $$;
-- The discount after items were changed: lowered to what is still allowed. An admin's own change keeps it as it is.
create function app.disc_cap(p_session uuid) returns numeric language sql stable security definer set search_path='' as $$
 select least(s.discount,x.v,case when coalesce(current_setting('app.kind',true),'')<>'admin' then round(x.v*greatest(app.disc_lim(),s.disc_ok)/100) end) from public.sessions s,(select app.sub(p_session) v) x where s.id=p_session $$;
create function app.disc_by_admin() returns trigger language plpgsql security definer set search_path='' as $$ declare b numeric; begin
 if new.discount>0 and coalesce(current_setting('app.kind',true),'')='admin' then b:=app.sub(new.id); if b>0 then new.disc_ok:=least(100,new.discount*100/b); end if; end if; return new; end $$;
create trigger disc_by_admin before update of discount on public.sessions for each row execute function app.disc_by_admin();

do $$ declare x record; d text; begin for x in select * from (values
  ('app.bill','''got'',se.got,','''got'',se.got,''ok'',se.disc_ok,'),
  ('public.staff_state','coalesce(app.cfg(''disc_max''),'''')','app.disc_lim()::text'),
  ('public.staff_close','if d>s.discount and app.disc_over(st.role,sub,d) then','if app.disc_no(st.role,s.id,sub,d) then'),
  ('public.staff_bill','p_discount<>s.discount then','(p_discount<>s.discount or app.disc_no(''waiter'',s.id,app.sub(s.id),p_discount)) then'),
  ('public.staff_bill','if p_discount>s.discount and app.disc_over(st.role,app.sub(s.id),p_discount) then','if app.disc_no(st.role,s.id,app.sub(s.id),p_discount) then'),
  ('public.staff_edit','discount=least(discount,app.sub(id)) where','discount=app.disc_cap(id) where'),
  ('app.till_do','discount=least(discount,app.sub(id)) where','discount=app.disc_cap(id) where'),
  ('app.till_do','if app.disc_over(p_role,sb,d) then','if app.disc_no(p_role,s.id,sb,d) then'),
  ('public.staff_paid','if not s.solo and (app.bill(s.id)','if not s.solo and not app.disc_no(st.role,s.id,app.sub(s.id),s.discount) and (app.bill(s.id)')) v(f,a,b) loop
  d:=pg_get_functiondef(x.f::regproc); if length(d)-length(replace(d,x.a,''))<>length(x.a) then raise exception 'cannot patch % %',x.f,x.a; end if; execute replace(d,x.a,x.b); end loop; end $$;
do $$ declare f record; begin for f in select p.oid::regprocedure::text s from pg_proc p where pronamespace='app'::regnamespace and proname in('disc_lim','disc_no','disc_cap','disc_by_admin') loop execute 'revoke all on function '||f.s||' from public'; end loop; end $$;
