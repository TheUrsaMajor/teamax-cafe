-- Bill control. A waiter marks a bill as cancelled, deleted, free or written off and gives a reason; an admin approves it. Nothing is ever removed
-- from the system: a deleted bill keeps its number, its items and who did what, and an admin can bring it back.
-- Guests can pay one bill in several ways, and staff confirm each part as it comes in.
alter table public.sessions add column got jsonb not null default '[]',add column due_note text,add column printed_at timestamptz;
update public.sessions set got=jsonb_build_array(jsonb_build_object('m','upi','a',paid)) where paid>0;
alter table public.requests add column pm text not null default 'upi' check(pm in('upi','cash','card'));
alter table public.bill_changes add column ok_by text;
create table public.bill_asks(id bigint generated always as identity primary key,session_id uuid not null references public.sessions(id),kind text not null check(kind in('void','deleted','free','lost','fix','reopen')),p jsonb not null default '{}',reason text not null,before jsonb not null,by_name text not null,at timestamptz not null default now(),status text not null default 'open' check(status in('open','yes','no','back')),ok_by text,ok_at timestamptz,note text not null default '');
create unique index bill_asks_one on public.bill_asks(session_id) where status='open'; create index bill_asks_session on public.bill_asks(session_id);
-- Cash taken or given back on a later cafe day than the bill's own, so both days' drawers stay right.
create table public.bill_cash(id bigint generated always as identity primary key,session_id uuid not null references public.sessions(id),bill_day date not null,day date not null,amount numeric(10,2) not null);
create index bill_cash_days on public.bill_cash(day); create index bill_cash_bill_days on public.bill_cash(bill_day);
alter table public.bill_asks enable row level security; alter table public.bill_cash enable row level security; revoke all on public.bill_asks,public.bill_cash from public,anon,authenticated;

create function app.pays_of(j jsonb,k text) returns numeric language sql immutable set search_path='' as $$ select coalesce(sum((x->>'a')::numeric),0) from jsonb_array_elements(j) x where x->>'m'=k $$;
-- The payments up to a total, for when the bill became smaller than what was already paid.
create function app.pays_clip(j jsonb,t numeric) returns jsonb language sql immutable set search_path='' as $$
 select coalesce(jsonb_agg(jsonb_build_object('m',m,'a',least(a,t-(c-a))) order by o),'[]') from(select x->>'m' m,(x->>'a')::numeric a,o,sum((x->>'a')::numeric) over(order by o) c from jsonb_array_elements(j) with ordinality e(x,o)) z where t-(c-a)>0 $$;
create function app.off_sales(m text) returns boolean language sql immutable set search_path='' as $$ select coalesce(m,'') in('void','deleted','free','lost') $$;
-- The biggest discount a waiter may give. Empty means no limit.
create function app.disc_over(p_role text,p_sub numeric,p_d numeric) returns boolean language sql stable security definer set search_path='' as $$
 select p_role<>'admin' and coalesce(app.cfg('disc_max'),'') ~ '^[0-9]{1,3}(\.[0-9]{1,2})?$' and p_d>0 and p_d>round(p_sub*(app.cfg('disc_max'))::numeric/100,2)+0.5 $$;
create function app.push_admins(p_title text,p_body text,p_tag text) returns void language plpgsql security definer set search_path='' as $$ begin
 insert into app.push_queue(endpoint,title,body,tag) select u.endpoint,p_title,p_body,p_tag from public.push_subs u join public.staff_sessions x on x.token_hash=u.token_hash and x.expires_at>now() join public.staff s on s.id=x.staff_id and s.active and s.role='admin'; perform app.push_send(); exception when others then raise warning 'push admins: %',sqlerrm; end $$;
create function app.bill_word(k text,n int) returns text language sql immutable set search_path='' as $$ select case k when 'void' then 'cancel bill '||n when 'deleted' then 'delete bill '||n when 'free' then 'make bill '||n||' free' when 'lost' then 'write off bill '||n when 'reopen' then 'open the table of bill '||n||' again' else 'change bill '||n end $$;

-- Every change to a closed bill goes through here. Raises a short code when something is wrong, so nothing is half done.
create function app.bill_do(p_session uuid,k text,p jsonb,r text,p_by text,p_ok text) returns void language plpgsql security definer set search_path='' as $$
declare s public.sessions; c public.bill_changes; a jsonb; z jsonb; d numeric; sb numeric; tot numeric; ps jsonb; gb numeric; nb numeric; w text; begin select * into s from public.sessions where id=p_session for update;
 if s.id is null or s.status<>'closed' or coalesce(s.pay_method,'empty')='empty' or app.off_sales(s.pay_method)<>(k='restore') then raise exception using message='gone',errcode='P0009'; end if;
 a:=app.snap(s.id); perform app.number(s.id);
 if k in('void','deleted') then
  update public.orders set status='cancelled',cancelled_at=now(),cancel_reason='Bill cancelled: '||r,handled_by=p_by where session_id=s.id and status<>'cancelled';
  update public.sessions set discount=0,total=0,pays='[]',pay_method=k where id=s.id;
 elsif k in('free','lost') then
  if k='lost' and s.pay_method<>'unpaid' then raise exception using message='is_paid',errcode='P0009'; end if;
  if k='lost' and app.pays_sum(s.pays)>0 then raise exception using message='part_paid',errcode='P0009'; end if;
  update public.sessions set total=0,pays='[]',pay_method=k where id=s.id;
 elsif k='restore' then
  select * into c from public.bill_changes where session_id=s.id and after->>'method'=s.pay_method order by id desc limit 1; if c.id is null then raise exception using message='gone',errcode='P0009'; end if;
  update public.orders set status='served',cancelled_at=null,cancel_reason=null where session_id=s.id and status='cancelled' and cancel_reason like 'Bill cancelled: %';
  update public.sessions set discount=(c.before->>'discount')::numeric,total=(c.before->>'total')::numeric,pays=c.before->'pays',pay_method=c.before->>'method' where id=s.id;
 elsif k='settle' then
  d:=s.total-app.pays_sum(s.pays); ps:=p->'pays'; if s.pay_method<>'unpaid' or d<=0 then raise exception using message='gone',errcode='P0009'; end if;
  if not app.pays_ok(ps) or app.pays_sum(ps)<>d then raise exception using message='bad_split',errcode='P0009'; end if;
  ps:=app.pays_add(s.pays,ps); update public.sessions set pays=ps,pay_method=app.pays_kind(ps,'cash') where id=s.id;
 elsif k='fix' then
  perform app.edit_lines(s.id,p->'lines',p_by); sb:=app.sub(s.id); if sb=0 then raise exception using message='use_void',errcode='P0009'; end if;
  d:=coalesce((p->>'discount')::numeric,s.discount); if d<0 or d>sb then raise exception using message='bad_discount',errcode='P0009'; end if;
  tot:=greatest(0,round((sb-d)*(1+s.tax_pct/100))); ps:=case when coalesce((p->>'unpaid')::boolean,false) then '[]' else p->'pays' end;
  if not coalesce((p->>'unpaid')::boolean,false) and (not app.pays_ok(ps) or app.pays_sum(ps)<>tot) then raise exception using message='bad_split',errcode='P0009'; end if; ps:=app.pays_add(ps,'[]');
  update public.sessions set discount=d,total=tot,pays=ps,got=app.pays_clip(got,tot),paid=app.pays_sum(app.pays_clip(got,tot)),pay_method=case when coalesce((p->>'unpaid')::boolean,false) then 'unpaid' else app.pays_kind(ps,'cash') end where id=s.id;
  if app.snap(s.id)=a then raise exception using message='no_change',errcode='P0009'; end if;
 elsif k='reopen' then
  if s.solo then raise exception using message='gone',errcode='P0009'; end if;
  perform 1 from public.tables where id=s.table_id for update; if exists(select 1 from public.sessions where table_id=s.table_id and status='open' and not solo) then raise exception using message='busy',errcode='P0009'; end if;
 else raise exception using message='bad',errcode='P0009'; end if;
 nb:=case when k='reopen' then 0 else app.pays_of((select pays from public.sessions where id=s.id),'cash') end-app.pays_of(a->'pays','cash');
 if nb<>0 and app.bday(s.closed_at)<>app.today() then insert into public.bill_cash(session_id,bill_day,day,amount) values(s.id,app.bday(s.closed_at),app.today(),nb); end if;
 if k='reopen' then update public.sessions set status='open',closed_at=null,closed_by=null,pay_method=null,total=null,pays='[]',due_note=null,last_at=now() where id=s.id; end if;
 update public.sessions set fixes=fixes+case when k='settle' then 0 else 1 end where id=s.id;
 z:=app.snap(s.id); gb:=case when k='reopen' then 0 else greatest(0,app.pays_sum(a->'pays')-app.pays_sum(z->'pays')) end;
 insert into public.bill_changes(session_id,by_name,kind,reason,before,after,back,ok_by) values(s.id,p_by,k,r,a,z,gb,p_ok);
 w:=case k when 'void' then 'cancelled bill ' when 'deleted' then 'deleted bill ' when 'free' then 'made free bill ' when 'lost' then 'wrote off bill ' when 'restore' then 'brought back bill ' when 'settle' then 'took the payment for unpaid bill ' when 'reopen' then 'opened the table again after it was closed at '||app.rs((a->>'total')::numeric)||', bill ' else 'corrected bill ' end;
 w:=w||(select bill_no from public.sessions where id=s.id);
 if k not in('settle','reopen') and a->'total'<>z->'total' then w:=w||' from '||app.rs((a->>'total')::numeric)||' to '||app.rs((z->>'total')::numeric); end if;
 if k='settle' then w:=w||', '||app.pays_text(p->'pays'); elsif k in('fix','restore') and a->'pays'<>z->'pays' then w:=w||', now '||case when z->>'method'='unpaid' then 'unpaid' else coalesce(app.pays_text(z->'pays'),'nothing to pay') end; end if;
 if gb>0 then w:=w||', '||app.rs(gb)||' to give back'; end if; if p_ok is not null then w:=w||'. Asked by '||p_by||', approved by '||p_ok; end if;
 perform app.log('table',w||case when r<>'' then '. Reason: '||r else '' end,s.id,p_flag=>k<>'settle'); perform app.ping('s-'||s.id); perform app.ping('staff'); end $$;

-- p: {kind:void|deleted|free|lost|fix|settle|restore, reason, lines, discount, pays, unpaid}. An admin's change happens at once. A waiter's change that
-- lowers the sales, the money or the cash is tried out, undone, and kept as a request for an admin.
create or replace function public.staff_fix(p_tok text,p_session uuid,p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; s public.sessions; r text; k text; a jsonb; z jsonb; need boolean:=false; begin st:=app.staff(p_tok); if jsonb_typeof(p)<>'object' then return '{"error":"bad"}'; end if;
 r:=left(app.clean(left(p->>'reason',400)),120); k:=coalesce(p->>'kind',case when coalesce((p->>'void')::boolean,false) then 'void' else 'fix' end);
 if k not in('void','deleted','free','lost','fix','settle','restore') then return '{"error":"bad"}'; end if;
 select * into s from public.sessions where id=p_session for update; if s.id is null or s.status<>'closed' then return '{"error":"gone"}'; end if;
 if k='restore' and st.role<>'admin' then return '{"error":"not_admin"}'; end if;
 if k<>'settle' and not (k='lost' and s.pay_method='unpaid') and s.closed_at<now()-(case when st.role='admin' then interval '60 days' else interval '24 hours' end) then return '{"error":"old_bill"}'; end if;
 if k<>'settle' and length(r)<3 then return '{"error":"no_reason"}'; end if;
 if exists(select 1 from public.bill_asks where session_id=s.id and status='open') then return '{"error":"waiting"}'; end if;
 a:=app.snap(s.id);
 begin perform app.bill_do(s.id,k,p,r,st.name,null); z:=app.snap(s.id);
  if st.role<>'admin' and k<>'settle' and (k<>'fix' or (z->>'total')::numeric<(a->>'total')::numeric or app.pays_sum(z->'pays')<app.pays_sum(a->'pays') or app.pays_of(z->'pays','cash')<app.pays_of(a->'pays','cash')) then raise exception using message='ask',errcode='P0008'; end if;
 exception when sqlstate 'P0009' then return jsonb_build_object('error',sqlerrm); when sqlstate 'P0008' then need:=true; end;
 if need then perform app.number(s.id); perform app.bill_ask(s.id,k,(p-'reason')||jsonb_build_object('z',jsonb_build_object('total',z->'total','pays',z->'pays','method',z->'method')),r,a,st.name); end if;
 return public.staff_bill(p_tok,s.id)||jsonb_build_object('asked',need); end $$;
create function app.bill_ask(p_session uuid,k text,p jsonb,r text,a jsonb,p_by text) returns void language plpgsql security definer set search_path='' as $$ declare n int; w text; begin select bill_no into n from public.sessions where id=p_session; w:=app.bill_word(k,n);
 insert into public.bill_asks(session_id,kind,p,reason,before,by_name) values(p_session,k,p,r,a,p_by);
 perform app.log('table','asked an admin to '||w||' of '||app.rs((a->>'total')::numeric)||'. Reason: '||r,p_session,p_flag=>true); perform app.ping('staff');
 perform app.push_admins('A bill needs your approval',p_by||' wants to '||w||', '||app.rs((a->>'total')::numeric)||'. Reason: '||r,'a'||n); end $$;
create or replace function public.staff_reopen(p_tok text,p_session uuid,p_reason text) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; s public.sessions; r text:=left(app.clean(left(p_reason,400)),120); a jsonb; begin st:=app.staff(p_tok); select * into s from public.sessions where id=p_session for update;
 if s.id is null or s.status<>'closed' then return '{"error":"gone"}'; end if; if s.closed_at<now()-interval '24 hours' then return '{"error":"old_bill"}'; end if; if length(r)<3 then return '{"error":"no_reason"}'; end if;
 if exists(select 1 from public.bill_asks where session_id=s.id and status='open') then return '{"error":"waiting"}'; end if; a:=app.snap(s.id);
 begin perform app.bill_do(s.id,'reopen','{}',r,st.name,null); if st.role<>'admin' and app.pays_sum(a->'pays')>0 then raise exception using message='ask',errcode='P0008'; end if;
 exception when sqlstate 'P0009' then return jsonb_build_object('error',sqlerrm); when sqlstate 'P0008' then perform app.number(s.id); perform app.bill_ask(s.id,'reopen','{}',r,a,st.name); return public.staff_bill(p_tok,s.id)||'{"asked":true}'; end;
 return public.staff_state(p_tok); end $$;
create function public.admin_decide(p_tok text,p_id bigint,p_ok boolean,p_note text default '') returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; k public.bill_asks; n text:=left(app.clean(left(p_note,400)),120); b int; begin st:=app.staff(p_tok,true); select * into k from public.bill_asks where id=p_id; if k.id is null then return '{"error":"gone"}'; end if;
 perform 1 from public.sessions where id=k.session_id for update; select * into k from public.bill_asks where id=p_id for update; if k.status<>'open' then return '{"error":"answered"}'; end if;
 select bill_no into b from public.sessions where id=k.session_id;
 if coalesce(p_ok,false) then if app.snap(k.session_id)<>k.before then return '{"error":"changed"}'; end if;
  begin perform app.bill_do(k.session_id,k.kind,k.p,k.reason,k.by_name,st.name); exception when sqlstate 'P0009' then return jsonb_build_object('error',sqlerrm); end;
 else perform app.log('table','did not approve the request of '||k.by_name||' to '||app.bill_word(k.kind,b)||case when n<>'' then '. Note: '||n else '' end,k.session_id,p_flag=>true); end if;
 update public.bill_asks set status=case when coalesce(p_ok,false) then 'yes' else 'no' end,ok_by=st.name,ok_at=now(),note=n where id=k.id; perform app.ping('staff'); return public.staff_bill(p_tok,k.session_id); end $$;
create function public.staff_unask(p_tok text,p_id bigint) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; k public.bill_asks; begin st:=app.staff(p_tok); select * into k from public.bill_asks where id=p_id for update; if k.id is null then return '{"error":"gone"}'; end if; if k.status<>'open' then return '{"error":"answered"}'; end if;
 if k.by_name<>st.name then return '{"error":"not_yours"}'; end if; update public.bill_asks set status='back',ok_by=st.name,ok_at=now() where id=k.id;
 perform app.log('table','took back the request to '||app.bill_word(k.kind,(select bill_no from public.sessions where id=k.session_id)),k.session_id); perform app.ping('staff'); return public.staff_bill(p_tok,k.session_id); end $$;
create function app.ask_json(p_session uuid) returns jsonb language sql stable security definer set search_path='' as $$
 select jsonb_build_object('id',id,'k',kind,'r',reason,'by',by_name,'at',at,'st',status,'ok',ok_by,'note',note) from public.bill_asks where session_id=p_session and (status='open' or (status='no' and ok_at>now()-interval '24 hours')) order by id desc limit 1 $$;

drop function public.staff_close(text,uuid,text,numeric,jsonb);
-- p_why, for a table that is closed without money: {reason, kind:void|free|lost}. Without a kind the bill waits to be paid later.
create function public.staff_close(p_tok text,p_session uuid,p_method text,p_discount numeric default 0,p_pays jsonb default null,p_why jsonb default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; s public.sessions; tx numeric:=coalesce(app.cfg('tax_pct')::numeric,0); sub numeric; d numeric:=coalesce(p_discount,0); tot numeric; self numeric; gt jsonb; ps jsonb; m text:=p_method; r text:=left(app.clean(left(p_why->>'reason',400)),120); f jsonb; begin st:=app.staff(p_tok); select * into s from public.sessions where id=p_session for update;
 if s.id is null or s.status='closed' then return '{"error":"gone"}'; end if;
 if coalesce(m,'') not in('cash','upi','card','split','unpaid','empty') or coalesce(p_why->>'kind','void') not in('void','free','lost') then return '{"error":"bad"}'; end if;
 if exists(select 1 from public.orders where session_id=s.id and status in('new','accepted','ready')) then return '{"error":"pending"}'; end if;
 sub:=app.sub(s.id);
 if m='empty' and sub>0 then return '{"error":"has_bill"}'; end if;
 if d<0 or d>sub then return '{"error":"bad_discount"}'; end if; if d>s.discount and app.disc_over(st.role,sub,d) then return '{"error":"disc_max"}'; end if;
 if p_why is not null and length(r)<3 then return '{"error":"no_reason"}'; end if;
 tot:=greatest(0,round((sub-d)*(1+tx/100))); gt:=app.pays_clip(s.got,tot); self:=app.pays_sum(gt); if m='unpaid' and tot<=self then m:='cash'; end if;
 if m='split' and (not app.pays_ok(p_pays) or app.pays_sum(p_pays)<>tot-self) then return '{"error":"bad_split"}'; end if;
 ps:=app.pays_add(gt,case when m='split' then p_pays when m in('cash','upi','card') and tot>self then jsonb_build_array(jsonb_build_object('m',m,'a',tot-self)) else '[]' end);
 if sub>0 then perform app.number(s.id); end if;
 update public.sessions set due_note=case when m='unpaid' then nullif(r,'') end,discount=d,tax_pct=tx,status='closed',closed_at=now(),closed_by=st.name,pay_method=case when m in('unpaid','empty') then m else app.pays_kind(ps,case when m='split' then 'cash' else m end) end where id=s.id;
 update public.sessions set total=tot,pays=ps where id=s.id; delete from public.cart_items where session_id=s.id;
 update public.requests set status='done',done_at=now(),done_by=st.name where session_id=s.id and status='open';
 if m='unpaid' and p_why->>'kind' is not null then f:=public.staff_fix(p_tok,s.id,jsonb_build_object('kind',p_why->>'kind','reason',r)); end if;
 perform app.ping('s-'||s.id); perform app.ping('staff'); return public.staff_state(p_tok)||case when f ? 'error' then jsonb_build_object('warn',f->>'error') else jsonb_build_object('asked',coalesce((f->>'asked')::boolean,false)) end; end $$;

-- ---------- guests pay in more than one way ----------
-- What is still to pay, less what the guest has said they'll give in cash or by card, is the part for UPI.
create function app.upi_part(p_session uuid) returns numeric language sql stable security definer set search_path='' as $$
 select greatest(0,(app.bill(p_session)->>'due')::numeric-coalesce((select sum(amount) from public.requests where session_id=p_session and type='paid' and status='open' and pm<>'upi'),0)) $$;
create function app.pm_note(a numeric,m text) returns text language sql immutable set search_path='' as $$ select app.rs(a)||case m when 'cash' then ' in cash' when 'card' then ' by card' else ' by UPI' end $$;
create or replace function public.say_paid(p_token text) returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; d numeric; begin g:=app.open_guest(p_token); perform 1 from public.sessions where id=g.session_id for update;
 if exists(select 1 from public.orders where session_id=g.session_id and status='new') then return '{"error":"not_accepted"}'; end if;
 d:=app.upi_part(g.session_id); if d<=0 then return public.guest_state(p_token); end if;
 if (select count(*) from public.requests where session_id=g.session_id and created_at>now()-interval '10 minutes')>=15 then return '{"error":"too_many"}'; end if;
 if not exists(select 1 from public.requests where session_id=g.session_id and type='paid' and pm='upi' and status='open') then
  insert into public.requests(session_id,table_label,guest_name,type,note,amount,pm) values(g.session_id,app.place(g.session_id),g.name,'paid',app.pm_note(d,'upi'),d,'upi'); perform app.ping('staff','request'); end if;
 perform app.ping('s-'||g.session_id); return public.guest_state(p_token); end $$;
-- p_parts: [{"m":"cash","a":200},{"m":"card","a":100}], the rest is for UPI. An empty list takes the plan back.
create function public.pay_split(p_token text,p_parts jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; d numeric; begin if coalesce(jsonb_typeof(p_parts),'')<>'array' or (p_parts<>'[]' and (not app.pays_ok(p_parts) or app.pays_of(p_parts,'upi')>0)) then return '{"error":"bad"}'; end if;
 g:=app.open_guest(p_token); perform 1 from public.sessions where id=g.session_id for update;
 if exists(select 1 from public.orders where session_id=g.session_id and status='new') then return '{"error":"not_accepted"}'; end if;
 if exists(select 1 from public.requests where session_id=g.session_id and type='paid' and pm='upi' and status='open') then return '{"error":"upi_waiting"}'; end if;
 if (select count(*) from public.requests where session_id=g.session_id and created_at>now()-interval '10 minutes')>=15 then return '{"error":"too_many"}'; end if;
 d:=(app.bill(g.session_id)->>'due')::numeric; if app.pays_sum(p_parts)>d then return jsonb_build_object('error','too_much','due',d); end if;
 update public.requests set status='done',done_at=now(),done_by='Guest' where session_id=g.session_id and type='paid' and status='open' and pm<>'upi';
 insert into public.requests(session_id,table_label,guest_name,type,note,amount,pm) select g.session_id,app.place(g.session_id),g.name,'paid',app.pm_note((x->>'a')::numeric,x->>'m'),(x->>'a')::numeric,x->>'m' from jsonb_array_elements(p_parts) x order by x->>'m' desc;
 if p_parts<>'[]' then perform app.ping('staff','request'); else perform app.ping('staff'); end if; perform app.ping('s-'||g.session_id); return public.guest_state(p_token); end $$;
create or replace function public.staff_paid(p_tok text,p_id bigint,p_ok boolean) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; r public.requests; s public.sessions; begin st:=app.staff(p_tok); select * into r from public.requests where id=p_id and type='paid';
 if r.id is null then return '{"error":"gone"}'; end if;
 select * into s from public.sessions where id=r.session_id for update; select * into r from public.requests where id=p_id for update;
 if r.status='done' or s.status='closed' then return public.staff_state(p_tok); end if;
 update public.requests set status='done',done_at=now(),done_by=st.name where id=r.id;
 if p_ok then update public.sessions set paid=paid+r.amount,got=app.pays_add(got,jsonb_build_array(jsonb_build_object('m',r.pm,'a',r.amount))) where id=s.id; perform app.log('table','confirmed '||app.rs(r.amount)||' received '||case r.pm when 'cash' then 'in cash' when 'card' then 'by card' else 'by UPI' end,s.id);
  -- everything served and nothing left to pay: the visit is over
  if not s.solo and (app.bill(s.id)->>'due')::numeric=0 and not exists(select 1 from public.orders where session_id=s.id and status in('new','accepted','ready')) then return public.staff_close(p_tok,s.id,'upi',s.discount); end if;
 else perform app.log('table',case when r.pm='upi' then 'could not find the '||app.rs(r.amount)||' UPI payment' else 'did not get the '||app.pm_note(r.amount,r.pm) end,s.id,p_flag=>true); end if;
 perform app.ping('s-'||s.id); perform app.ping('staff'); return public.staff_state(p_tok); end $$;
create or replace function app.log_help() returns trigger language plpgsql security definer set search_path='' as $$ begin
 if new.type='paid' then if tg_op='INSERT' then perform app.log('table',case when new.pm='upi' then 'said they paid ' else 'wants to pay ' end||new.note,new.session_id); end if; return null; end if;
 if tg_op='INSERT' or (new.status='open' and new.note<>old.note) then perform app.log('help','asked for '||app.need(new.type)||case when new.note<>'' then ': '||new.note else '' end,new.session_id);
 elsif old.status='open' and new.status='done' and exists(select 1 from public.sessions where id=new.session_id and status='open') then perform app.log('help','answered the call for '||app.need(new.type)||' after '||greatest(0,round(extract(epoch from now()-new.created_at)/60))||' min',new.session_id); end if; return null; end $$;

-- ---------- lists ----------
-- Something was taken off after the bill had been printed.
create function app.bill_late(q public.sessions) returns boolean language sql stable security definer set search_path='' as $$ select q.printed_at is not null and exists(select 1 from public.order_events e join public.orders o on o.id=e.order_id where o.session_id=q.id and e.at>q.printed_at and e.at<q.closed_at and (e.what like 'removed %' or e.what ~ '^changed .* from \d+ to \d+$' or e.what='cancelled')) $$;
create function app.bill_row(q public.sessions) returns jsonb language sql stable security definer set search_path='' as $$
 select jsonb_build_object('id',q.id,'no',q.bill_no,'label',app.place(q.id),'at',q.closed_at,'total',q.total,'pays',q.pays,'method',q.pay_method,'by',q.closed_by,'fixes',q.fixes,'discount',q.discount,'prints',q.prints,'note',q.due_note,'cust',q.cust_name,'fixed',q.fixes>0 and exists(select 1 from public.bill_changes c where c.session_id=q.id and c.kind='fix'),'ask',app.ask_json(q.id),
  'was',case when app.off_sales(q.pay_method) then (select (c.before->>'total')::numeric from public.bill_changes c where c.session_id=q.id and c.after->>'method'=q.pay_method order by c.id desc limit 1) end,
  'why',case when app.off_sales(q.pay_method) then (select jsonb_build_object('r',c.reason,'by',c.by_name,'ok',c.ok_by) from public.bill_changes c where c.session_id=q.id and c.after->>'method'=q.pay_method order by c.id desc limit 1) end,
  'late',app.bill_late(q)) $$;
-- Staff see the last 24 hours and every bill still unpaid. Admins see any dates, deleted bills, all requests and all unpaid bills.
create or replace function public.staff_bills(p_tok text,p_from date default null,p_to date default null) returns jsonb language plpgsql stable security definer set search_path='' as $$
declare st public.staff; ad boolean; rg boolean; begin st:=app.staff(p_tok); ad:=st.role='admin'; rg:=ad and p_from is not null and p_to is not null; if rg and (p_to<p_from or p_to-p_from>=400) then return '{"error":"bad_range"}'; end if;
 return jsonb_build_object('role',st.role,
  'bills',(select coalesce(jsonb_agg(app.bill_row(q) order by q.closed_at desc),'[]') from(select * from public.sessions where status='closed' and coalesce(pay_method,'empty')<>'empty' and closed_by<>'auto' and (ad or pay_method<>'deleted')
   and case when rg then closed_at>=app.dstart(p_from) and closed_at<app.dstart(p_to+1) else closed_at>now()-interval '24 hours' end order by closed_at desc limit 1000) q),
  'sum',case when rg then (with q as materialized(select x.pay_method m,x.total,x.discount,x.prints,x.total-case when x.pay_method='unpaid' then app.pays_sum(x.pays) else 0 end due,x.pay_method not in('void','deleted','free','lost') sale,
     case when x.pay_method in('void','deleted','free','lost') then (select (c.before->>'total')::numeric from public.bill_changes c where c.session_id=x.id and c.after->>'method'=x.pay_method order by c.id desc limit 1) else x.total end was,
     x.fixes>0 and exists(select 1 from public.bill_changes c where c.session_id=x.id and c.kind='fix') fixed,x.printed_at is not null and exists(select 1 from public.orders o join public.order_events e on e.order_id=o.id where o.session_id=x.id and e.at>x.printed_at and e.at<x.closed_at and (e.what like 'removed %' or e.what ~ '^changed .* from \d+ to \d+$' or e.what='cancelled')) late
     from public.sessions x where x.status='closed' and coalesce(x.pay_method,'empty')<>'empty' and x.closed_by<>'auto' and x.closed_at>=app.dstart(p_from) and x.closed_at<app.dstart(p_to+1))
    select coalesce(jsonb_object_agg(k,jsonb_build_object('n',n,'v',v)),'{}') from(select z.k,count(*) n,sum(z.v) v from q cross join lateral(values('all',sale,was),('paid',sale and m<>'unpaid',was),('unpaid',m='unpaid',due),('void',m='void',was),('deleted',m='deleted',was),('free',m='free',was),('lost',m='lost',was),('fixed',fixed,was),('disc',sale and discount>0,discount),('late',late,was),('again',prints>1,was)) z(k,y,v) where z.y group by z.k) g) end,
  'pay',case when rg then (select jsonb_build_object('cash',coalesce(sum(a) filter(where m='cash'),0),'upi',coalesce(sum(a) filter(where m='upi'),0),'card',coalesce(sum(a) filter(where m='card'),0))
    from(select y->>'m' m,(y->>'a')::numeric a from public.sessions x cross join lateral jsonb_array_elements(x.pays) y where x.status='closed' and x.closed_at>=app.dstart(p_from) and x.closed_at<app.dstart(p_to+1)) z) end,
  'dues',(select coalesce(jsonb_agg(app.bill_row(q) order by q.closed_at desc),'[]') from(select * from public.sessions where status='closed' and pay_method='unpaid' and (ad or closed_at>now()-interval '60 days') order by closed_at desc limit 300) q),
  'asks',case when ad then (select coalesce(jsonb_agg(app.bill_row(s)||jsonb_build_object('to',k.p) order by k.id),'[]') from public.bill_asks k join public.sessions s on s.id=k.session_id where k.status='open') else '[]' end); end $$;

create function app.asks_open() returns int language sql stable security definer set search_path='' as $$ select count(*)::int from public.bill_asks where status='open' $$;
do $$ declare x record; d text; begin
 for x in select * from (values
  ('app.bill','(select greatest(0,round((t.s-se.discount)*(1+x.p/100))) v) y','(select case when se.pay_method in(''free'',''lost'') then 0 else greatest(0,round((t.s-se.discount)*(1+x.p/100))) end v) y'),
  ('public.get_menu','''upi_name'',','''upi_name'',''upi_btn'','),
  ('app.bill','''paid'',se.paid,','''paid'',se.paid,''got'',se.got,'),
  ('public.staff_state','''rt'',app.rt(),','''rt'',app.rt(),''asks'',app.asks_open(),''disc_max'',case when st.role=''admin'' then '''' else coalesce(app.cfg(''disc_max''),'''') end,'),
  ('public.staff_state','''note'',r.note,''table''','''note'',r.note,''pm'',r.pm,''amount'',r.amount,''table'''),
  ('public.staff_late','''rt'',app.rt(),','''rt'',app.rt(),''asks'',app.asks_open(),'),
  ('public.guest_state','''note'',r.note,''at''','''note'',r.note,''pm'',r.pm,''amount'',r.amount,''at'''),
  ('public.staff_bill','if p_discount<0 or p_discount>app.sub(s.id) then return ''{"error":"bad_discount"}''; end if;','if p_discount<0 or p_discount>app.sub(s.id) then return ''{"error":"bad_discount"}''; end if; if p_discount>s.discount and app.disc_over(st.role,app.sub(s.id),p_discount) then return ''{"error":"disc_max"}''; end if;'),
  ('public.staff_bill','''prints'',s.prints,','''prints'',s.prints,''note'',s.due_note,''role'',st.role,''me'',st.name,''ask'',app.ask_json(s.id),''settle'',s.pay_method=''unpaid'',''restore'',st.role=''admin'' and app.off_sales(s.pay_method) and s.closed_at>now()-interval ''60 days'','),
  ('public.staff_bill','s.status=''closed'' and coalesce(s.pay_method,'''') not in(''void'',''empty'') and s.closed_at>now()-case','s.status=''closed'' and not app.off_sales(s.pay_method) and coalesce(s.pay_method,'''')<>''empty'' and s.closed_at>now()-case'),
  ('public.staff_bill','not s.solo and coalesce(s.pay_method,'''') not in(''void'',''empty'')','not s.solo and not app.off_sales(s.pay_method) and coalesce(s.pay_method,'''')<>''empty'''),
  ('public.staff_bill','''b'',back)','''b'',back,''ok'',ok_by,''m'',after->''pays'')'),
  ('public.staff_bill_print','coalesce(s.pay_method,'''')<>''void''','not app.off_sales(s.pay_method)'),
  ('public.staff_bill_print','set prints=prints+1','set prints=prints+1,printed_at=coalesce(printed_at,now())'),
  ('app.log_visit','''closed the table unpaid, '' end||app.rs(new.total)||'' due''','''closed the table unpaid, '' end||app.rs(new.total-app.pays_sum(new.pays))||'' due''||case when new.due_note is not null then '' ('' ||new.due_note||'')'' else '''' end'),
  ('app.rb','not in(''void'',''empty'')','not in(''void'',''empty'',''deleted'',''free'',''lost'')'),
  ('app.rlost','select case c.kind when ''void'' then ''bill'' else ''fix'' end','select case when c.kind in(''void'',''deleted'') then ''bill'' when c.kind in(''free'',''lost'') then ''free'' else ''fix'' end'),
  ('app.rlost','when c.kind=''void'' then ''Bill cancelled''','when c.kind=''void'' then ''Bill cancelled'' when c.kind=''deleted'' then ''Bill deleted'' when c.kind=''free'' then ''Given free'' when c.kind=''lost'' then ''Written off'''),
  ('app.rlost','where c.at>=app.dstart(f) and c.at<app.dstart(t+1)','where c.at>=app.dstart(f) and c.at<app.dstart(t+1) and c.kind not in(''settle'',''restore'') and (not app.off_sales(c.kind) or (s.pay_method=c.kind and c.id=(select max(v.id) from public.bill_changes v where v.session_id=s.id)))'),
  ('app.drawer','case kind when ''in'' then amount else -amount end),0) from public.cash_log where day=p_day)','case kind when ''in'' then amount else -amount end),0) from public.cash_log where day=p_day)+(select coalesce(sum(case when day=p_day then amount else 0 end-case when bill_day=p_day then amount else 0 end),0) from public.bill_cash where day=p_day or bill_day=p_day)'),
  ('public.admin_day','''cats'',(select','''older'',(select coalesce(sum(amount),0) from public.bill_cash where day=p_day),''later'',(select coalesce(sum(amount),0) from public.bill_cash where bill_day=p_day),''cats'',(select'),
  ('public.admin_settings','(''late_mins'',0,99)','(''late_mins'',0,99),(''disc_max'',0,100)'),
  ('app.log_settings','"log_days":[','"disc_max":["biggest discount a waiter can give, in %","show"],"upi_btn":["Pay button that opens the UPI app","show"],"log_days":['),
  ('app.backup_tables','array[''public.activity'',''public.bill_changes'',','array[''public.activity'',''public.bill_asks'',''public.bill_cash'',''public.bill_changes'',')) v(f,a,b) loop
  d:=pg_get_functiondef(x.f::regproc); if length(d)-length(replace(d,x.a,''))<>length(x.a) then raise exception 'cannot patch % %',x.f,x.a; end if; execute replace(d,x.a,x.b); end loop; end $$;
do $$ declare f record; begin for f in select p.oid::regprocedure::text s,n.nspname from pg_proc p join pg_namespace n on n.oid=p.pronamespace where (n.nspname='public' and p.proname in('staff_close','admin_decide','staff_unask','pay_split')) or (n.nspname='app' and p.proname in('pays_of','pays_clip','off_sales','disc_over','push_admins','bill_word','bill_do','bill_ask','ask_json','bill_late','upi_part','pm_note','bill_row','asks_open')) loop
 execute 'revoke all on function '||f.s||' from public'; if f.nspname='public' then execute 'revoke all on function '||f.s||' from authenticated'; execute 'grant execute on function '||f.s||' to anon, service_role'; end if; end loop; end $$;
