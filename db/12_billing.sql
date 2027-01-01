-- Billing: continuous bill numbers, split payments, printable bills, corrections with a history.
alter table public.sessions add column bill_no int unique, add column pays jsonb not null default '[]', add column prints int not null default 0, add column fixes int not null default 0;
alter table public.orders add column kots int not null default 0;
create table app.bill_seq(id int primary key check(id=1),n int not null); insert into app.bill_seq values(1,0); revoke all on app.bill_seq from public;
create table public.bill_changes(id bigint generated always as identity primary key,session_id uuid not null references public.sessions(id),at timestamptz not null default now(),by_name text not null,kind text not null,reason text not null,before jsonb not null,after jsonb not null,back numeric not null default 0);
create index bill_changes_session on public.bill_changes(session_id); create index sessions_closed on public.sessions(closed_at) where status='closed';
alter table public.bill_changes enable row level security; revoke all on public.bill_changes from public,anon,authenticated;
update public.settings set data='{"address":"Steel Park, Bidhannagar, Durgapur","gst_type":"none","paper_mm":"80"}'::jsonb||data where id=1;

-- Payments on a bill: [{"m":"cash","a":100},{"m":"upi","a":50}]
create function app.pays_sum(j jsonb) returns numeric language sql immutable set search_path='' as $$ select coalesce(sum((x->>'a')::numeric),0) from jsonb_array_elements(j) x $$;
create function app.pays_add(a jsonb,b jsonb) returns jsonb language sql immutable set search_path='' as $$
 select coalesce(jsonb_agg(jsonb_build_object('m',m,'a',t) order by array_position(array['cash','upi','card'],m)),'[]') from(select x->>'m' m,sum((x->>'a')::numeric) t from jsonb_array_elements(a||b) x group by 1 having sum((x->>'a')::numeric)>0) q $$;
create function app.pays_ok(j jsonb) returns boolean language plpgsql immutable set search_path='' as $$ begin
 return coalesce(jsonb_typeof(j),'')='array' and jsonb_array_length(j)<=3 and not exists(select 1 from jsonb_array_elements(j) x where coalesce(x->>'m','') not in('cash','upi','card') or coalesce((x->>'a')::numeric,0)<=0 or (x->>'a')::numeric<>round((x->>'a')::numeric,2)) and (select count(*)=count(distinct x->>'m') from jsonb_array_elements(j) x); exception when others then return false; end $$;
create function app.pays_text(j jsonb) returns text language sql immutable set search_path='' as $$ select string_agg(app.rs((x->>'a')::numeric)||' '||case x->>'m' when 'upi' then 'UPI' else x->>'m' end,' and ') from jsonb_array_elements(j) x $$;
create function app.pays_kind(j jsonb,dflt text) returns text language sql immutable set search_path='' as $$ select case jsonb_array_length(j) when 0 then dflt when 1 then j->0->>'m' else 'split' end $$;
-- Bills closed before this change
update public.sessions set pays=app.pays_add(case when least(paid,total)>0 then jsonb_build_array(jsonb_build_object('m','upi','a',least(paid,total))) else '[]' end,case when pay_method in('cash','upi','card') and total>least(paid,total) then jsonb_build_array(jsonb_build_object('m',pay_method,'a',total-least(paid,total))) else '[]' end) where status='closed' and total>0;

-- The number comes from one counter row, so there are never gaps or doubles.
create function app.number(p_session uuid) returns int language plpgsql security definer set search_path='' as $$
declare k int; begin select bill_no into k from public.sessions where id=p_session for update; if k is not null then return k; end if;
 update app.bill_seq set n=n+1 where id=1 returning n into k; update public.sessions set bill_no=k where id=p_session; return k; end $$;
create function app.sub(p_session uuid) returns numeric language sql stable security definer set search_path='' as $$ select coalesce(sum(subtotal),0) from public.orders where session_id=p_session and status<>'cancelled' $$;
create function app.snap(p_session uuid) returns jsonb language sql stable security definer set search_path='' as $$
 select jsonb_build_object('total',coalesce(s.total,0),'discount',s.discount,'pays',s.pays,'method',s.pay_method,'sub',app.sub(s.id),'lines',(select coalesce(jsonb_agg(jsonb_build_object('id',i.id,'n',i.name||app.opts(i.variant,i.addons),'q',i.qty,'p',i.price) order by i.id),'[]') from public.order_items i join public.orders o on o.id=i.order_id where o.session_id=s.id and o.status<>'cancelled' and i.status<>'cancelled')) from public.sessions s where s.id=p_session $$;

drop function public.staff_close(text,uuid,text,numeric);
create function public.staff_close(p_tok text,p_session uuid,p_method text,p_discount numeric default 0,p_pays jsonb default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; s public.sessions; tx numeric:=coalesce(app.cfg('tax_pct')::numeric,0); sub numeric; d numeric:=coalesce(p_discount,0); tot numeric; self numeric; ps jsonb; begin st:=app.staff(p_tok); select * into s from public.sessions where id=p_session for update;
 if s.id is null or s.status='closed' then return '{"error":"gone"}'; end if;
 if p_method not in('cash','upi','card','split','unpaid','empty') then return '{"error":"bad"}'; end if;
 if exists(select 1 from public.orders where session_id=s.id and status in('new','accepted','ready')) then return '{"error":"pending"}'; end if;
 sub:=app.sub(s.id);
 if p_method='empty' and sub>0 then return '{"error":"has_bill"}'; end if;
 if d<0 or d>sub then return '{"error":"bad_discount"}'; end if;
 tot:=greatest(0,round((sub-d)*(1+tx/100))); self:=least(s.paid,tot);
 if p_method='split' and (not app.pays_ok(p_pays) or app.pays_sum(p_pays)<>tot-self) then return '{"error":"bad_split"}'; end if;
 ps:=case when p_method='split' then p_pays when p_method in('cash','upi','card') and tot>self then jsonb_build_array(jsonb_build_object('m',p_method,'a',tot-self)) else '[]' end;
 if self>0 then ps:=app.pays_add(ps,jsonb_build_array(jsonb_build_object('m','upi','a',self))); else ps:=app.pays_add(ps,'[]'); end if;
 if sub>0 then perform app.number(s.id); end if;
 update public.sessions set discount=d,tax_pct=tx,status='closed',closed_at=now(),closed_by=st.name,pay_method=case when p_method in('unpaid','empty') then p_method else app.pays_kind(ps,case when p_method='split' then 'cash' else p_method end) end where id=s.id;
 update public.sessions set total=tot,pays=ps where id=s.id; delete from public.cart_items where session_id=s.id;
 update public.requests set status='done',done_at=now(),done_by=st.name where session_id=s.id and status='open';
 perform app.ping('s-'||s.id); perform app.ping('staff'); return public.staff_state(p_tok); end $$;

create or replace function app.log_visit() returns trigger language plpgsql security definer set search_path='' as $$ begin
 if new.table_id<>old.table_id then perform app.log('table','moved the guests here from '||(select label from public.tables where id=old.table_id),new.id); end if;
 if new.status='closed' and old.total is null and new.total is not null then
  if new.closed_by='auto' then perform app.log('table','closed the table after 40 quiet minutes with no order',new.id,p_kind=>'system',p_who=>'System');
  elsif new.pay_method='empty' then perform app.log('table','cleared the table, nothing to pay',new.id);
  else perform app.log('table',case when new.pay_method='unpaid' then case when new.solo then 'handed over the order unpaid, ' else 'closed the table unpaid, ' end||app.rs(new.total)||' due' else case when new.solo then 'handed over the order, ' else 'closed the table, ' end||app.rs(new.total)||' paid by '||case new.pay_method when 'upi' then 'UPI' when 'split' then app.pays_text(new.pays) else new.pay_method end end||case when new.discount>0 then ', after '||app.rs(new.discount)||' discount' else '' end||case when new.bill_no is not null then ', bill '||new.bill_no else '' end,new.id,p_flag=>new.pay_method='unpaid' or new.discount>0); end if; end if; return null; end $$;

-- Everything a printed bill needs. On an open table a discount typed by the waiter is kept, so the guest's phone and the paper agree.
create function public.staff_bill(p_tok text,p_session uuid,p_discount numeric default null) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; s public.sessions; b jsonb; begin st:=app.staff(p_tok); select * into s from public.sessions where id=p_session for update; if s.id is null then return '{"error":"gone"}'; end if;
 if s.status='open' and p_discount is not null and p_discount<>s.discount then if p_discount<0 or p_discount>app.sub(s.id) then return '{"error":"bad_discount"}'; end if;
  update public.sessions set discount=p_discount where id=s.id; s.discount:=p_discount; perform app.log('table',case when p_discount>0 then 'set a '||app.rs(p_discount)||' discount' else 'removed the discount' end,s.id,p_flag=>p_discount>0); perform app.ping('s-'||s.id); perform app.ping('staff'); end if;
 b:=app.bill(s.id);
 return jsonb_build_object('id',s.id,'no',s.bill_no,'open',s.status='open','label',app.place(s.id),'solo',s.solo,'at',coalesce(s.closed_at,now()),'by',coalesce(s.closed_by,st.name),'cust',s.cust_name,'method',s.pay_method,'pays',s.pays,'prints',s.prints,'bill',b,
  'cafe',(select jsonb_object_agg(k,x.data->>k) from public.settings x,unnest(array['name','address','phone','fssai','gst_type','gstin','tax_label','bill_foot','paper_mm','upi_id','upi_name','instagram']) k where x.id=1),
  'nos',(select coalesce(jsonb_agg(number order by id),'[]') from public.orders where session_id=s.id and status<>'cancelled'),
  'pending',exists(select 1 from public.orders where session_id=s.id and status in('new','accepted','ready')),
  'items',(select coalesce(jsonb_agg(jsonb_build_object('n',n,'v',v,'a',a,'p',p,'q',q) order by k),'[]') from(select i.name n,i.variant v,i.addons a,i.price p,sum(i.qty) q,min(i.id) k from public.order_items i join public.orders o on o.id=i.order_id where o.session_id=s.id and o.status<>'cancelled' and i.status<>'cancelled' group by 1,2,3,4) z),
  'lines',(select coalesce(jsonb_agg(jsonb_build_object('id',i.id,'o',o.number,'n',i.name,'v',i.variant,'a',i.addons,'p',i.price,'q',i.qty) order by i.id),'[]') from public.order_items i join public.orders o on o.id=i.order_id where o.session_id=s.id and o.status<>'cancelled' and i.status<>'cancelled'),
  'can',s.status='closed' and coalesce(s.pay_method,'') not in('void','empty') and s.closed_at>now()-case when st.role='admin' then interval '60 days' else interval '24 hours' end,
  'back',s.status='closed' and not s.solo and coalesce(s.pay_method,'') not in('void','empty') and s.closed_at>now()-interval '24 hours' and not exists(select 1 from public.sessions x where x.table_id=s.table_id and x.status='open' and not x.solo),
  'changes',(select coalesce(jsonb_agg(jsonb_build_object('at',at,'by',by_name,'k',kind,'r',reason,'f',before->'total','t',after->'total','b',back) order by id),'[]') from public.bill_changes where session_id=s.id)); end $$;
create function public.staff_bill_print(p_tok text,p_session uuid) returns jsonb language plpgsql security definer set search_path='' as $$
declare s public.sessions; k int; begin perform app.staff(p_tok); select * into s from public.sessions where id=p_session for update; if s.id is null or coalesce(s.pay_method,'')='empty' or (app.sub(s.id)=0 and coalesce(s.pay_method,'')<>'void') then return '{"error":"gone"}'; end if;
 k:=app.number(s.id); update public.sessions set prints=prints+1 where id=s.id; perform app.log('table','printed bill '||k||case when s.prints>0 then ' again' else '' end,s.id); return public.staff_bill(p_tok,p_session); end $$;
create function public.staff_kot(p_tok text,p_order bigint) returns jsonb language plpgsql security definer set search_path='' as $$
declare o public.orders; begin perform app.staff(p_tok); update public.orders set kots=kots+1 where id=p_order returning * into o; if o.id is null then return '{"error":"gone"}'; end if;
 perform app.log('order','printed the kitchen slip for order '||o.number||case when o.kots>1 then ' again' else '' end,o.session_id); perform app.ping('staff'); return '{"ok":true}'; end $$;

-- New quantities for lines already on a bill. Raises a short code when something is wrong, so nothing is half done.
create function app.edit_lines(p_session uuid,p_lines jsonb,p_by text) returns void language plpgsql security definer set search_path='' as $$
declare x jsonb; l public.order_items; o public.orders; q int; begin
 for x in select value from jsonb_array_elements(coalesce(p_lines,'[]')) loop
  select i.* into l from public.order_items i join public.orders r on r.id=i.order_id where i.id=(x->>'id')::bigint and r.session_id=p_session and r.status<>'cancelled' and i.status<>'cancelled' for update of i,r;
  if l.id is null then raise exception using message='gone',errcode='P0009'; end if; q:=(x->>'q')::int; if q is null or q<0 or q>50 then raise exception using message='bad',errcode='P0009'; end if; continue when q=l.qty;
  select * into o from public.orders where id=l.order_id;
  if q=0 then update public.order_items set status='cancelled' where id=l.id; else update public.order_items set qty=q where id=l.id; end if; perform app.recalc(o.id);
  insert into public.order_events(order_id,what,by_name) values(o.id,case when q=0 then 'removed '||l.name else 'changed '||l.name||' from '||l.qty||' to '||q end,p_by);
  if not exists(select 1 from public.order_items where order_id=o.id and status<>'cancelled') then update public.orders set status='cancelled',cancelled_at=now(),cancel_reason='Taken off the bill',handled_by=p_by where id=o.id; end if;
 end loop; end $$;
-- While the table is open
create function public.staff_edit(p_tok text,p_session uuid,p_lines jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; s public.sessions; begin st:=app.staff(p_tok); select * into s from public.sessions where id=p_session for update; if s.id is null or s.status='closed' then return '{"error":"gone"}'; end if;
 begin perform app.edit_lines(s.id,p_lines,st.name); exception when sqlstate 'P0009' then return jsonb_build_object('error',sqlerrm); end;
 update public.sessions set discount=least(discount,app.sub(id)) where id=s.id; perform app.ping('s-'||s.id); perform app.ping('staff'); return public.staff_state(p_tok); end $$;
-- After it was closed: {lines:[{id,q}],discount,pays:[{m,a}],unpaid,void,reason}
create function public.staff_fix(p_tok text,p_session uuid,p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; s public.sessions; r text:=left(trim(coalesce(p->>'reason','')),120); a jsonb; z jsonb; d numeric; sb numeric; tot numeric; ps jsonb; gb numeric; begin st:=app.staff(p_tok); select * into s from public.sessions where id=p_session for update;
 if s.id is null or s.status<>'closed' or coalesce(s.pay_method,'') in('void','empty') then return '{"error":"gone"}'; end if;
 if s.closed_at<now()-(case when st.role='admin' then interval '60 days' else interval '24 hours' end) then return '{"error":"old_bill"}'; end if;
 if length(r)<3 then return '{"error":"no_reason"}'; end if;
 a:=app.snap(s.id); perform app.number(s.id);
 begin
  if coalesce((p->>'void')::boolean,false) then
   update public.orders set status='cancelled',cancelled_at=now(),cancel_reason='Bill cancelled: '||r,handled_by=st.name where session_id=s.id and status<>'cancelled';
   update public.sessions set discount=0,total=0,pays='[]',pay_method='void',fixes=fixes+1 where id=s.id;
  else
   perform app.edit_lines(s.id,p->'lines',st.name); sb:=app.sub(s.id); if sb=0 then raise exception using message='use_void',errcode='P0009'; end if;
   d:=coalesce((p->>'discount')::numeric,s.discount); if d<0 or d>sb then raise exception using message='bad_discount',errcode='P0009'; end if;
   tot:=greatest(0,round((sb-d)*(1+s.tax_pct/100))); ps:=case when coalesce((p->>'unpaid')::boolean,false) then '[]' else p->'pays' end;
   if not coalesce((p->>'unpaid')::boolean,false) and (not app.pays_ok(ps) or app.pays_sum(ps)<>tot) then raise exception using message='bad_split',errcode='P0009'; end if; ps:=app.pays_add(ps,'[]');
   update public.sessions set discount=d,total=tot,pays=ps,paid=least(paid,tot),pay_method=case when coalesce((p->>'unpaid')::boolean,false) then 'unpaid' else app.pays_kind(ps,'cash') end,fixes=fixes+1 where id=s.id;
   if app.snap(s.id)=a then raise exception using message='no_change',errcode='P0009'; end if;
  end if;
 exception when sqlstate 'P0009' then return jsonb_build_object('error',sqlerrm); end;
 z:=app.snap(s.id); gb:=greatest(0,app.pays_sum(a->'pays')-app.pays_sum(z->'pays'));
 insert into public.bill_changes(session_id,by_name,kind,reason,before,after,back) values(s.id,st.name,case when z->>'method'='void' then 'void' else 'fix' end,r,a,z,gb);
 perform app.log('table',case when z->>'method'='void' then 'cancelled bill ' else 'corrected bill ' end||(select bill_no from public.sessions where id=s.id)||case when a->'total'<>z->'total' then ' from '||app.rs((a->>'total')::numeric)||' to '||app.rs((z->>'total')::numeric) else '' end||case when a->'pays'<>z->'pays' and z->>'method' not in('void') then ', now '||case when z->>'method'='unpaid' then 'unpaid' else coalesce(app.pays_text(z->'pays'),'nothing to pay') end else '' end||case when gb>0 then ', '||app.rs(gb)||' to give back' else '' end||'. Reason: '||r,s.id,p_flag=>true);
 perform app.ping('s-'||s.id); perform app.ping('staff'); return public.staff_bill(p_tok,s.id); end $$;
create function public.staff_reopen(p_tok text,p_session uuid,p_reason text) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; s public.sessions; r text:=left(trim(coalesce(p_reason,'')),120); a jsonb; begin st:=app.staff(p_tok); select * into s from public.sessions where id=p_session for update;
 if s.id is null or s.status<>'closed' or s.solo or coalesce(s.pay_method,'') in('void','empty') then return '{"error":"gone"}'; end if; if s.closed_at<now()-interval '24 hours' then return '{"error":"old_bill"}'; end if; if length(r)<3 then return '{"error":"no_reason"}'; end if;
 perform 1 from public.tables where id=s.table_id for update; if exists(select 1 from public.sessions where table_id=s.table_id and status='open' and not solo) then return '{"error":"busy"}'; end if;
 a:=app.snap(s.id); update public.sessions set status='open',closed_at=null,closed_by=null,pay_method=null,total=null,pays='[]',last_at=now(),fixes=fixes+1 where id=s.id;
 insert into public.bill_changes(session_id,by_name,kind,reason,before,after) values(s.id,st.name,'reopen',r,a,app.snap(s.id));
 perform app.log('table','opened the table again after it was closed at '||app.rs((a->>'total')::numeric)||'. Reason: '||r,s.id,p_flag=>true); perform app.ping('s-'||s.id); perform app.ping('staff'); return public.staff_state(p_tok); end $$;
-- Staff see the last 24 hours, admins any dates.
create function public.staff_bills(p_tok text,p_from date default null,p_to date default null) returns jsonb language plpgsql stable security definer set search_path='' as $$
declare st public.staff; begin st:=app.staff(p_tok);
 return jsonb_build_object('bills',(select coalesce(jsonb_agg(jsonb_build_object('id',q.id,'no',q.bill_no,'label',app.place(q.id),'at',q.closed_at,'total',q.total,'pays',q.pays,'method',q.pay_method,'by',q.closed_by,'fixes',q.fixes,'discount',q.discount) order by q.closed_at desc),'[]') from(select * from public.sessions where status='closed' and coalesce(pay_method,'empty')<>'empty' and closed_by<>'auto'
  and case when st.role='admin' and p_from is not null then ((closed_at at time zone 'Asia/Kolkata')-interval '4 hours')::date between p_from and p_to else closed_at>now()-interval '24 hours' end order by closed_at desc limit 1000) q)); end $$;

create or replace function pg_temp.patch(f regproc,a text,b text) returns void language plpgsql as $$ declare d text:=pg_get_functiondef(f); begin
 if (length(d)-length(replace(d,a,'')))<>length(a) then raise exception 'cannot patch %: %',f,a; end if; execute replace(d,a,b); end $$;
do $$ begin
 perform pg_temp.patch('public.staff_paid','public.staff_close(p_tok,s.id,''upi'',0)','public.staff_close(p_tok,s.id,''upi'',s.discount)');
 perform pg_temp.patch('app.order_json','''status'',o.status,','''status'',o.status,''kot'',o.kots,');
 perform pg_temp.patch('public.staff_state','''late_mins'',app.late_mins(),','''late_mins'',app.late_mins(),''mm'',coalesce(app.cfg(''paper_mm''),''80''),');
 perform pg_temp.patch('public.guest_state','''pay'',s.pay_method,','''pay'',s.pay_method,''pays'',s.pays,''no'',s.bill_no,');
 perform pg_temp.patch('public.admin_orders','''pay'',(select pay_method from public.sessions where id=o.session_id),','''pay'',(select pay_method from public.sessions where id=o.session_id),''bno'',(select bill_no from public.sessions where id=o.session_id),''pays'',(select pays from public.sessions where id=o.session_id),');
 perform pg_temp.patch('public.admin_stats','select coalesce(sum(total),0) from public.sessions where status=''closed'' and pay_method<>''unpaid'' and','select coalesce(sum(app.pays_sum(pays)),0) from public.sessions where status=''closed'' and');
 perform pg_temp.patch('public.admin_stats','select v.m pay_method,sum(v.a) t from public.sessions se, lateral(values(se.pay_method,se.total-least(se.paid,se.total)),(''upi'',least(se.paid,se.total))) v(m,a) where v.a<>0 and status=''closed'' and pay_method is not null and pay_method<>''empty'' and','select v.m pay_method,sum(v.a) t from public.sessions se, lateral(select x->>''m'' m,(x->>''a'')::numeric a from jsonb_array_elements(se.pays) x union all select ''unpaid'',se.total-app.pays_sum(se.pays) where se.pay_method=''unpaid'') v where v.a<>0 and status=''closed'' and');
 perform pg_temp.patch('app.log_settings','"log_days":[','"address":["address on the bill","show"],"fssai":["FSSAI number","show"],"gst_type":["GST type","show"],"gstin":["GSTIN","show"],"bill_foot":["last line of the bill","show"],"paper_mm":["paper width","show"],"log_days":[');
end $$;
do $$ declare f text; begin
 for f in select p.oid::regprocedure::text from pg_proc p where p.pronamespace='public'::regnamespace and p.proname in('staff_close','staff_bill','staff_bill_print','staff_kot','staff_edit','staff_fix','staff_reopen','staff_bills') loop execute 'revoke all on function '||f||' from public, authenticated'; execute 'grant execute on function '||f||' to anon, service_role'; end loop;
 for f in select p.oid::regprocedure::text from pg_proc p where p.pronamespace='app'::regnamespace and p.proname in('pays_sum','pays_add','pays_ok','pays_text','pays_kind','number','sub','snap','edit_lines') loop execute 'revoke all on function '||f||' from public'; end loop; end $$;
