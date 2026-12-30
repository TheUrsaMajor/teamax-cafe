-- Paid extras per menu section, section groups for the browse menu, and the time a visit ended.
alter table public.categories add column grp text not null default '', add column addons jsonb not null default '[]';
alter table public.items add column no_addons boolean not null default false;
alter table public.cart_items add column addons text[] not null default '{}';
alter table public.order_items add column addons text[] not null default '{}';
alter table public.cart_items drop constraint cart_items_session_id_guest_id_item_id_variant_note_key;
alter table public.cart_items add constraint cart_line_unique unique(session_id,guest_id,item_id,variant,note,addons);

-- Price of one unit with its option and extras. Null means the choice is not valid.
create function app.unit(i public.items,v text,a text[]) returns numeric language sql stable security definer set search_path='' as $$
 select case when cardinality(a)=0 then app.price(i,v) when i.no_addons or (select count(*) from unnest(a))<>(select count(distinct x) from unnest(a) x) then null
 else (select case when count(*)=cardinality(a) then app.price(i,v)+sum((e->>'p')::numeric) end from public.categories c, jsonb_array_elements(c.addons) e where c.id=i.category_id and e->>'n'=any(a)) end $$;
revoke all on function app.unit(public.items,text,text[]) from public;

create or replace function app.order_json(o public.orders) returns jsonb language sql stable security definer set search_path='' as $$
 select jsonb_build_object('id',o.id,'n',o.number,'table',o.table_label,'session',o.session_id,'status',o.status,'note',o.note,'sub',o.subtotal,'by',o.placed_by,'at',o.created_at,'accepted',o.accepted_at,'ready',o.ready_at,'served',o.served_at,'cancelled',o.cancelled_at,'reason',o.cancel_reason,'staff',o.handled_by,
 'items',(select coalesce(jsonb_agg(jsonb_build_object('id',i.id,'item',i.item_id,'name',i.name,'v',i.variant,'a',i.addons,'note',i.note,'p',i.price,'q',i.qty,'s',i.status,'g',i.guest_id,'who',i.guest_name) order by i.id),'[]') from public.order_items i where i.order_id=o.id)) $$;

create or replace function public.get_menu() returns jsonb language sql stable security definer set search_path='' as $$
 select jsonb_build_object('v',s.menu_version,'open',app.is_open(),
 'cafe',(select jsonb_object_agg(k,s.data->k) from unnest(array['name','phone','instagram','facebook','whatsapp','zomato','swiggy','review_url','maps_url','upi_id','upi_name','open','close','paused','announcement','tax_pct','tax_label','geo_on']) k),
 'cats',(select coalesce(jsonb_agg(jsonb_build_object('id',c.id,'name',c.name,'color',c.color,'img',c.image_url,'note',c.note,'g',c.grp,'a',c.addons) order by c.sort,c.id),'[]') from public.categories c where c.active),
 'items',(select coalesce(jsonb_agg(jsonb_strip_nulls(jsonb_build_object('id',i.id,'c',i.category_id,'n',i.name,'d',i.description,'p',i.price,'t',i.diet,'v',case when jsonb_array_length(i.variants)>0 then i.variants end,'na',case when i.no_addons then true end,'img',case when i.is_special then i.image_url end,'off',case when not i.available then true end,'sp',case when i.is_special then true end,'spn',nullif(i.special_note,''),'tag',nullif(i.tag,''))) order by i.sort,i.id),'[]') from public.items i join public.categories c on c.id=i.category_id and c.active where app.live(i)))
 from public.settings s where s.id=1 $$;

create or replace function public.guest_state(p_token text) returns jsonb language plpgsql stable security definer set search_path='' as $$
declare g public.guests; begin g:=app.guest(p_token);
 return (select jsonb_build_object('sid',s.id,'me',g.id,'label',t.label,'tcode',t.code,'code',s.join_code,'closed',s.status='closed','stale',s.status='closed' and s.closed_at<now()-interval '3 hours','pay',s.pay_method,'v',(select menu_version from public.settings where id=1),'open',app.is_open(),
  'guests',(select jsonb_agg(jsonb_build_object('id',x.id,'n',x.name,'h',x.hue,'s',x.is_staff) order by x.id) from public.guests x where x.session_id=s.id),
  'cart',(select coalesce(jsonb_agg(jsonb_build_object('id',c.id,'g',c.guest_id,'item',c.item_id,'v',c.variant,'a',c.addons,'note',c.note,'q',c.qty) order by c.id),'[]') from public.cart_items c where c.session_id=s.id),
  'orders',(select coalesce(jsonb_agg(app.order_json(o) order by o.id desc),'[]') from public.orders o where o.session_id=s.id),
  'reqs',(select coalesce(jsonb_agg(jsonb_build_object('id',r.id,'type',r.type,'note',r.note,'at',r.created_at)),'[]') from public.requests r where r.session_id=s.id and r.status='open'),
  'bill',app.bill(s.id),'rated',exists(select 1 from public.feedback f where f.guest_id=g.id))
  from public.sessions s join public.tables t on t.id=s.table_id where s.id=g.session_id); end $$;

drop function public.cart_add(text,bigint,text,int,text);
create function public.cart_add(p_token text,p_item bigint,p_variant text default '',p_qty int default 1,p_note text default '',p_addons text[] default '{}') returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; i public.items; n int; a text[]; begin g:=app.open_guest(p_token);
 select * into i from public.items where id=p_item; if i.id is null or not app.live(i) or not i.available then return '{"error":"sold_out"}'; end if;
 select coalesce(array_agg(x order by x),'{}') into a from unnest(coalesce(p_addons,'{}')) x;
 if app.unit(i,p_variant,a) is null then return '{"error":"bad_variant"}'; end if;
 select count(*) into n from public.cart_items where session_id=g.session_id; if n>=80 then return '{"error":"cart_full"}'; end if;
 insert into public.cart_items(session_id,guest_id,item_id,variant,note,qty,addons) values(g.session_id,g.id,p_item,p_variant,left(trim(p_note),120),least(20,greatest(1,p_qty)),a)
 on conflict(session_id,guest_id,item_id,variant,note,addons) do update set qty=least(20,cart_items.qty+excluded.qty);
 perform app.ping('s-'||g.session_id); return public.guest_state(p_token); end $$;
revoke all on function public.cart_add(text,bigint,text,int,text,text[]) from public, authenticated;
grant execute on function public.cart_add(text,bigint,text,int,text,text[]) to anon, service_role;

create or replace function public.place_order(p_token text,p_req text,p_note text default '') returns jsonb language plpgsql security definer set search_path='' as $$
declare g public.guests; bad jsonb; oid bigint; num int; tb public.tables; d date:=app.today(); begin g:=app.open_guest(p_token);
 if exists(select 1 from public.orders where session_id=g.session_id and req_id=p_req) then return public.guest_state(p_token); end if;
 if not g.is_staff then
  if not app.is_open() then return '{"error":"shut"}'; end if;
  if app.cfg('paused')='true' then return '{"error":"paused"}'; end if;
  if g.here_at<now()-interval '60 minutes' and app.geo(null,null,null,null) is not null then return '{"error":"geo_again"}'; end if;
  if (select count(*) from public.orders where session_id=g.session_id and status='new')>=5 then return '{"error":"too_many"}'; end if;
 end if;
 if not exists(select 1 from public.cart_items where session_id=g.session_id) then return '{"error":"empty"}'; end if;
 select jsonb_agg(distinct i.name) into bad from public.cart_items c join public.items i on i.id=c.item_id where c.session_id=g.session_id and (not app.live(i) or not i.available or app.unit(i,c.variant,c.addons) is null);
 if bad is not null then return jsonb_build_object('error','sold_out','items',bad); end if;
 select t.* into tb from public.tables t join public.sessions s on s.table_id=t.id where s.id=g.session_id;
 insert into public.day_counter values(d,1) on conflict(day) do update set n=day_counter.n+1 returning n into num;
 insert into public.orders(session_id,table_id,table_label,day,number,note,req_id,placed_by) values(g.session_id,tb.id,tb.label,d,num,left(trim(p_note),300),p_req,g.name) returning id into oid;
 insert into public.order_items(order_id,item_id,guest_id,guest_name,name,variant,note,price,qty,addons) select oid,i.id,c.guest_id,gu.name,i.name,c.variant,c.note,app.unit(i,c.variant,c.addons),c.qty,c.addons from public.cart_items c join public.items i on i.id=c.item_id join public.guests gu on gu.id=c.guest_id where c.session_id=g.session_id order by c.id;
 delete from public.cart_items where session_id=g.session_id; perform app.recalc(oid);
 insert into public.order_events(order_id,what,by_name) values(oid,'new',g.name);
 perform app.ping('s-'||g.session_id); perform app.ping('staff','order'); return public.guest_state(p_token); end $$;

create or replace function public.admin_save_item(p_tok text,p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare i bigint:=(p->>'id')::bigint; v jsonb:=coalesce(p->'variants','[]'); begin perform app.staff(p_tok,true);
 if trim(coalesce(p->>'name',''))='' or (p->>'category_id') is null then return '{"error":"empty"}'; end if;
 if exists(select 1 from jsonb_array_elements(v) x where trim(coalesce(x->>'n',''))='' or coalesce((x->>'p')::numeric,-1)<0) then return '{"error":"bad_variant"}'; end if;
 if i is null then insert into public.items(category_id,name,price,sort) values((p->>'category_id')::bigint,p->>'name',0,(select coalesce(max(sort),0)+1 from public.items where category_id=(p->>'category_id')::bigint)) returning id into i; end if;
 update public.items set category_id=(p->>'category_id')::bigint,name=left(trim(p->>'name'),80),description=left(coalesce(p->>'description',''),240),price=case when jsonb_array_length(v)>0 then (select min((x->>'p')::numeric) from jsonb_array_elements(v) x) else coalesce((p->>'price')::numeric,0) end,
  diet=nullif(p->>'diet',''),variants=v,image_url=nullif(p->>'image_url',''),available=coalesce((p->>'available')::boolean,true),active=coalesce((p->>'active')::boolean,true),is_special=coalesce((p->>'is_special')::boolean,false),special_note=left(coalesce(p->>'special_note',''),60),
  season_from=nullif(p->>'season_from','')::date,season_to=nullif(p->>'season_to','')::date,tag=left(coalesce(p->>'tag',''),20),no_addons=coalesce((p->>'no_addons')::boolean,no_addons),sort=coalesce((p->>'sort')::int,sort),updated_at=now() where id=i;
 return jsonb_build_object('id',i); end $$;

create or replace function public.admin_save_cat(p_tok text,p jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare i bigint:=(p->>'id')::bigint; a jsonb:=p->'addons'; begin perform app.staff(p_tok,true); if trim(coalesce(p->>'name',''))='' then return '{"error":"empty"}'; end if;
 if coalesce(p->>'color','#FFD23F') !~ '^#[0-9A-Fa-f]{6}$' then return '{"error":"bad"}'; end if;
 if a is not null and (exists(select 1 from jsonb_array_elements(a) x where trim(coalesce(x->>'n',''))='' or coalesce((x->>'p')::numeric,-1)<0) or (select count(*)<>count(distinct x->>'n') from jsonb_array_elements(a) x)) then return '{"error":"bad_addon"}'; end if;
 if i is null then insert into public.categories(name,sort) values(p->>'name',(select coalesce(max(sort),0)+1 from public.categories)) returning id into i; end if;
 update public.categories set name=left(trim(p->>'name'),40),color=coalesce(p->>'color',color),image_url=nullif(p->>'image_url',''),active=coalesce((p->>'active')::boolean,true),note=left(coalesce(p->>'note',''),120),grp=left(trim(coalesce(p->>'grp',grp)),40),addons=coalesce(a,addons),sort=coalesce((p->>'sort')::int,sort) where id=i; return jsonb_build_object('id',i); end $$;

update public.categories c set grp=x.g,sort=x.s from (values
 ('Chai','Chai and coffee',1),('Hot Coffee','Chai and coffee',2),('Cold Coffee','Chai and coffee',3),
 ('Milkshakes','Shakes and coolers',4),('Thickshakes','Shakes and coolers',5),('Shakes','Shakes and coolers',6),('Smoothies','Shakes and coolers',7),('Mojitos','Shakes and coolers',8),('Lassi','Shakes and coolers',9),
 ('French Fries','Snacks and fast food',10),('Burgers','Snacks and fast food',11),('Sandwiches','Snacks and fast food',12),('Vada Pav','Snacks and fast food',13),('Maggi','Snacks and fast food',14),('Momos','Snacks and fast food',15),('Snacks','Snacks and fast food',16),('Toast','Snacks and fast food',17),
 ('Eggs & Omelettes','Healthy and eggs',18),('Salads','Healthy and eggs',19),('Healthy Bowls','Healthy and eggs',20)) x(n,g,s) where c.name=x.n;
update public.categories set addons='[{"n":"Extra cheese","p":15}]' where name in('Burgers','Sandwiches');
update public.items set no_addons=true where name='Cheese Corn Bites';
update public.categories set image_url='img/mojito.webp' where name='Mojitos' and image_url is null;
update public.categories set image_url='img/lassi.webp' where name='Lassi' and image_url is null;
