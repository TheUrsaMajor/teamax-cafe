-- Two or more waiters working at once: a tap on a screen that hasn't caught up can no longer move an order backwards,
-- and an order that was already served can't be cancelled by accident.
create or replace function public.staff_order(p_tok text,p_order bigint,p_status text,p_reason text default '') returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; o public.orders; begin st:=app.staff(p_tok); select * into o from public.orders where id=p_order for update; if o.id is null then return '{"error":"gone"}'; end if;
 if o.status=p_status or (p_status='accepted' and o.status in('ready','served')) or (p_status='ready' and o.status='served' and p_reason<>'undo') then return public.staff_state(p_tok); end if;
 if p_status not in('accepted','ready','served','cancelled') or o.status='cancelled' or (p_status='cancelled' and o.status='served') or (select status from public.sessions where id=o.session_id)='closed' then return '{"error":"too_late"}'; end if;
 update public.orders set status=p_status,handled_by=st.name,accepted_at=case when p_status<>'cancelled' then coalesce(accepted_at,now()) else accepted_at end,
  ready_at=case when p_status in('ready','served') then coalesce(ready_at,now()) else ready_at end,
  served_at=case when p_status='served' then now() end, cancelled_at=case when p_status='cancelled' then now() end, cancel_reason=case when p_status='cancelled' then coalesce(nullif(left(trim(p_reason),200),''),'Cancelled by cafe') end where id=p_order;
 if p_status='served' then update public.order_items set status='done' where order_id=p_order and status='open'; end if;
 insert into public.order_events(order_id,what,by_name) values(p_order,p_status,st.name);
 perform app.ping('s-'||o.session_id); perform app.ping('staff'); return public.staff_state(p_tok); end $$;
