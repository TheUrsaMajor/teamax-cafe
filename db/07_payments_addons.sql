-- Paying by UPI from the table, and one place to manage add-ons.
-- A web page cannot see the cafe's bank account, so a guest's "I've paid" is only a claim until a member of staff confirms the money arrived.
alter table public.requests drop constraint requests_type_check, add constraint requests_type_check check(type in('waiter','water','cutlery','clean','bill','other','paid')), add column amount numeric(10,2);
alter table public.sessions add column paid numeric(10,2) not null default 0;

create or replace function app.bill(p_session uuid) returns jsonb language sql stable security definer set search_path='' as $$
 select jsonb_build_object('sub',t.s,'discount',se.discount,'tax_pct',x.p,'tax',round((t.s-se.discount)*x.p/100,2),'total',y.v,'paid',se.paid,'due',greatest(0,y.v-se.paid))
 from public.sessions se, lateral(select coalesce(sum(subtotal),0) s from public.orders where session_id=se.id and status<>'cancelled') t,
 lateral(select case when se.status='closed' then se.tax_pct else coalesce(app.cfg('tax_pct')::numeric,0) end p) x, lateral(select greatest(0,round((t.s-se.discount)*(1+x.p/100))) v) y where se.id=p_session $$;

create function public.say_paid(p_token text) returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; d numeric; begin g:=app.open_guest(p_token); perform 1 from public.sessions where id=g.session_id for update;
 if exists(select 1 from public.orders where session_id=g.session_id and status='new') then return '{"error":"not_accepted"}'; end if;
 d:=(app.bill(g.session_id)->>'due')::numeric; if d<=0 then return public.guest_state(p_token); end if;
 if (select count(*) from public.requests where session_id=g.session_id and created_at>now()-interval '10 minutes')>=15 then return '{"error":"too_many"}'; end if;
 if not exists(select 1 from public.requests where session_id=g.session_id and type='paid' and status='open') then
  insert into public.requests(session_id,table_label,guest_name,type,note,amount) values(g.session_id,app.place(g.session_id),g.name,'paid',app.rs(d)||' by UPI',d); perform app.ping('staff','request'); end if;
 perform app.ping('s-'||g.session_id); return public.guest_state(p_token); end $$;

create function public.staff_paid(p_tok text,p_id bigint,p_ok boolean) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; r public.requests; s public.sessions; begin st:=app.staff(p_tok); select * into r from public.requests where id=p_id and type='paid';
 if r.id is null then return '{"error":"gone"}'; end if;
 select * into s from public.sessions where id=r.session_id for update; select * into r from public.requests where id=p_id for update;
 if r.status='done' or s.status='closed' then return public.staff_state(p_tok); end if;
 update public.requests set status='done',done_at=now(),done_by=st.name where id=r.id;
 if p_ok then update public.sessions set paid=paid+r.amount where id=s.id; perform app.log('table','confirmed '||app.rs(r.amount)||' received by UPI',s.id);
  -- everything served and nothing left to pay: the visit is over
  if not s.solo and (app.bill(s.id)->>'due')::numeric=0 and not exists(select 1 from public.orders where session_id=s.id and status in('new','accepted','ready')) then return public.staff_close(p_tok,s.id,'upi',0); end if;
 else perform app.log('table','could not find the '||app.rs(r.amount)||' UPI payment',s.id,p_flag=>true); end if;
 perform app.ping('s-'||s.id); perform app.ping('staff'); return public.staff_state(p_tok); end $$;

create or replace function app.log_help() returns trigger language plpgsql security definer set search_path='' as $$ begin
 if new.type='paid' then if tg_op='INSERT' then perform app.log('table','said they paid '||new.note,new.session_id); end if; return null; end if;
 if tg_op='INSERT' or (new.status='open' and new.note<>old.note) then perform app.log('help','asked for '||app.need(new.type)||case when new.note<>'' then ': '||new.note else '' end,new.session_id);
 elsif old.status='open' and new.status='done' and exists(select 1 from public.sessions where id=new.session_id and status='open') then perform app.log('help','answered the call for '||app.need(new.type)||' after '||greatest(0,round(extract(epoch from now()-new.created_at)/60))||' min',new.session_id); end if; return null; end $$;

-- The payments summary splits a bill that was part UPI, part something else.
do $$ declare d text:=pg_get_functiondef('public.admin_stats'::regproc); a text:='select pay_method,sum(total) t from public.sessions where'; begin
 if position(a in d)=0 then raise exception 'admin_stats changed'; end if;
 execute replace(d,a,'select v.m pay_method,sum(v.a) t from public.sessions se, lateral(values(se.pay_method,se.total-least(se.paid,se.total)),(''upi'',least(se.paid,se.total))) v(m,a) where v.a<>0 and'); end $$;

create function public.admin_save_addons(p_tok text,p_cat bigint,p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare p_addons jsonb:=p->'addons'; p_off bigint[]:=array(select x::bigint from jsonb_array_elements_text(p->'off') x); begin perform app.staff(p_tok,true);
 if coalesce(jsonb_typeof(p_addons),'')<>'array' or jsonb_array_length(p_addons)>20 or exists(select 1 from jsonb_array_elements(p_addons) x where trim(coalesce(x->>'n',''))='' or length(x->>'n')>40 or coalesce((x->>'p')::numeric,-1)<0) or (select count(*)<>count(distinct lower(trim(x->>'n'))) from jsonb_array_elements(p_addons) x) then return '{"error":"bad_addon"}'; end if;
 update public.categories set addons=(select coalesce(jsonb_agg(jsonb_build_object('n',trim(x->>'n'),'p',(x->>'p')::numeric) order by o),'[]') from jsonb_array_elements(p_addons) with ordinality e(x,o)) where id=p_cat; if not found then return '{"error":"gone"}'; end if;
 update public.items set no_addons=(id=any(p_off)),updated_at=now() where category_id=p_cat and not deleted and no_addons<>(id=any(p_off)); return '{"ok":true}'; end $$;

do $$ declare f text; begin
 for f in select p.oid::regprocedure::text from pg_proc p where p.pronamespace='public'::regnamespace and p.proname in('say_paid','staff_paid','admin_save_addons') loop execute 'revoke all on function '||f||' from public, authenticated'; execute 'grant execute on function '||f||' to anon, service_role'; end loop; end $$;

update public.categories set addons='[{"n":"Extra cheese","p":15}]' where name in('Maggi','Eggs & Omelettes') and addons='[]';
update public.items set no_addons=true where name in('Boiled Eggs (2)','Masala Boiled Eggs');
