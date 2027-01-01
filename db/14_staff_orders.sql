-- Waiters take orders on the waiter screen itself. The whole order arrives in one call: nothing is opened until it is sent,
-- and the guests' own cart is never touched. p_req makes a second try after a lost connection harmless.
create function public.staff_take(p_tok text,p_table bigint,p_session uuid,p_req text,p_lines jsonb,p_note text default '',p_accept boolean default false,p_print boolean default false) returns jsonb language plpgsql security definer set search_path='' as $$
declare st public.staff; tb public.tables; s public.sessions; o public.orders; g public.guests; x jsonb; i public.items; bad text[]:='{}'; a text[]; u numeric; q int; n int; num int; lb text; d date:=app.today(); begin st:=app.staff(p_tok);
 if coalesce(length(p_req),0) not between 8 and 60 or coalesce(jsonb_typeof(p_lines),'')<>'array' then return '{"error":"bad"}'; end if;
 perform pg_advisory_xact_lock(hashtextextended(p_req,7));
 select * into o from public.orders where req_id=p_req and created_at>now()-interval '1 day' limit 1;
 if o.id is not null then return jsonb_build_object('ok',true,'dup',true,'order',o.id,'n',o.number,'label',o.table_label,'state',public.staff_state(p_tok)); end if;
 n:=jsonb_array_length(p_lines); if n=0 then return '{"error":"empty"}'; end if; if n>80 then return '{"error":"bad"}'; end if;
 if p_session is not null then -- the visit decides, so an order still lands right after the guests moved to another table
  select * into s from public.sessions where id=p_session for update; if s.id is null or s.status<>'open' then return '{"error":"table_changed"}'; end if; select * into tb from public.tables where id=s.table_id;
 else select * into tb from public.tables where id=p_table and active for update; if tb.id is null then return '{"error":"gone"}'; end if;
  if tb.kind<>'pickup' then select * into s from public.sessions where table_id=tb.id and status='open' and not solo for update; end if; end if;
 for x in select value from jsonb_array_elements(p_lines) loop i:=null; select * into i from public.items where id=(x->>'i')::bigint; q:=(x->>'q')::int; if q is null or q<1 or q>20 then return '{"error":"bad"}'; end if;
  select coalesce(array_agg(e order by e),'{}') into a from jsonb_array_elements_text(coalesce(x->'a','[]')) e;
  if i.id is null or not app.live(i) or not i.available or app.unit(i,coalesce(x->>'v',''),a) is null then bad:=array_append(bad,coalesce(i.name,'An item')); end if; end loop;
 if cardinality(bad)>0 then return jsonb_build_object('error','sold_out','items',(select jsonb_agg(distinct b) from unnest(bad) b)); end if;
 if s.id is null then insert into public.sessions(table_id,join_code,solo) values(tb.id,lpad((floor(random()*9000)+1000)::int::text,4,'0'),tb.kind='pickup') returning * into s; end if;
 select * into g from public.guests where session_id=s.id and is_staff and name=left(st.name,14)||' (staff)' order by id limit 1;
 if g.id is null then perform app.add_guest(s.id,left(st.name,14)||' (staff)',true); select * into g from public.guests where session_id=s.id and is_staff and name=left(st.name,14)||' (staff)' order by id limit 1; end if;
 insert into public.day_counter values(d,1) on conflict(day) do update set n=day_counter.n+1 returning day_counter.n into num;
 update public.sessions set label=tb.label||' '||num where id=s.id and solo and label is null; update public.sessions set last_at=now() where id=s.id; lb:=app.place(s.id);
 insert into public.orders(session_id,table_id,table_label,day,number,note,req_id,placed_by) values(s.id,tb.id,lb,d,num,left(trim(coalesce(p_note,'')),300),p_req,g.name) returning * into o;
 for x in select value from jsonb_array_elements(p_lines) loop select * into i from public.items where id=(x->>'i')::bigint; select coalesce(array_agg(e order by e),'{}') into a from jsonb_array_elements_text(coalesce(x->'a','[]')) e;
  insert into public.order_items(order_id,item_id,guest_id,guest_name,name,variant,note,price,qty,addons) values(o.id,i.id,g.id,g.name,i.name,coalesce(x->>'v',''),left(trim(coalesce(x->>'n','')),120),app.unit(i,coalesce(x->>'v',''),a),(x->>'q')::int,a); end loop;
 perform app.recalc(o.id); insert into public.order_events(order_id,what,by_name) values(o.id,'new',g.name);
 if p_accept then update public.orders set status='accepted',handled_by=st.name,accepted_at=now(),kots=case when p_print then 1 else 0 end where id=o.id; insert into public.order_events(order_id,what,by_name) values(o.id,'accepted',st.name); end if;
 perform app.ping('s-'||s.id); perform app.ping('staff','order'); return jsonb_build_object('ok',true,'dup',false,'order',o.id,'n',num,'label',lb,'state',public.staff_state(p_tok)); end $$;
-- The slip was counted when the order was sent, so no other device prints it too. If the printer then fails, the count is taken back.
create function public.staff_kot_failed(p_tok text,p_order bigint) returns jsonb language plpgsql security definer set search_path='' as $$
declare o public.orders; begin perform app.staff(p_tok); update public.orders set kots=0 where id=p_order and kots=1 returning * into o; if o.id is not null then perform app.log('order','could not print the kitchen slip for order '||o.number,o.session_id,p_flag=>true); perform app.ping('staff'); end if; return '{"ok":true}'; end $$;
-- Orders a waiter entered are kept under "Name (staff)". The staff report now adds them to that person's own row.
do $$ declare d text:=pg_get_functiondef('public.admin_report'::regproc); a text:='k as(select g.name w,'; b text:='k as(select coalesce((select z.name from public.staff z where left(z.name,14)||'' (staff)''=g.name order by z.active desc,z.id limit 1),g.name) w,'; begin
 if (length(d)-length(replace(d,a,'')))<>length(a) then raise exception 'cannot patch'; end if; execute replace(d,a,b); end $$;
do $$ declare f text; begin for f in select p.oid::regprocedure::text from pg_proc p where p.pronamespace='public'::regnamespace and p.proname in('staff_take','staff_kot_failed') loop execute 'revoke all on function '||f||' from public, authenticated'; execute 'grant execute on function '||f||' to anon, service_role'; end loop; end $$;
