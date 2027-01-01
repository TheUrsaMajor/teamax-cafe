-- Combos: an item can have its own add-ons (instead of its section's) and "pick one" choices, like fries or chips.
-- addons null: use the section's. choices: [{"l":"Fries or chips","o":["French fries","Chips"],"for":["Veg"]}], "for" limits a choice to some options.
-- What a guest picks is kept with the option: "Veg, Chips". So it shows everywhere the option already does.
alter table public.items add column addons jsonb, add column choices jsonb not null default '[]';

create or replace function app.price(i public.items,v text) returns numeric language plpgsql immutable set search_path='' as $$
declare p text[]; b text:=''; r text[]; g jsonb; k int:=0; x numeric; begin
 if jsonb_array_length(i.choices)=0 then return case when jsonb_array_length(i.variants)=0 then case when v='' then i.price end else (select (e->>'p')::numeric from jsonb_array_elements(i.variants) e where e->>'n'=v limit 1) end; end if;
 p:=string_to_array(coalesce(v,''),', ');
 if jsonb_array_length(i.variants)>0 then b:=p[1]; r:=p[2:]; select (e->>'p')::numeric into x from jsonb_array_elements(i.variants) e where e->>'n'=b limit 1; else r:=p; x:=i.price; end if;
 if x is null then return null; end if;
 for g in select value from jsonb_array_elements(i.choices) where value->'for' is null or (value->'for') ? b loop k:=k+1; if r[k] is null or not ((g->'o') ? r[k]) then return null; end if; end loop;
 return case when coalesce(cardinality(r),0)=k then x end; end $$;
create or replace function app.unit(i public.items,v text,a text[]) returns numeric language sql stable security definer set search_path='' as $$
 select case when cardinality(a)=0 then app.price(i,v) when i.no_addons or (select count(*) from unnest(a))<>(select count(distinct x) from unnest(a) x) then null
 else (select case when count(*)=cardinality(a) then app.price(i,v)+sum((e->>'p')::numeric) end from public.categories c, jsonb_array_elements(coalesce(i.addons,c.addons)) e where c.id=i.category_id and e->>'n'=any(a)) end $$;

create function app.addons_ok(j jsonb) returns boolean language sql immutable set search_path='' as $$
 select coalesce(jsonb_typeof(j),'')='array' and jsonb_array_length(j)<=20 and not exists(select 1 from jsonb_array_elements(j) x where trim(coalesce(x->>'n',''))='' or length(x->>'n')>40 or coalesce((x->>'p')::numeric,-1)<0) and (select count(*)=count(distinct lower(trim(x->>'n'))) from jsonb_array_elements(j) x) $$;
create function app.choices_ok(j jsonb,v jsonb) returns boolean language sql immutable set search_path='' as $$
 select coalesce(jsonb_typeof(j),'')='array' and jsonb_array_length(j)<=5 and not exists(select 1 from jsonb_array_elements(j) x where trim(coalesce(x->>'l',''))='' or length(x->>'l')>40 or jsonb_typeof(x->'o')<>'array' or jsonb_array_length(x->'o') not between 2 and 10
   or exists(select 1 from jsonb_array_elements_text(x->'o') o where trim(o)='' or o<>trim(o) or length(o)>40 or o like '%,%') or (select count(*)<>count(distinct o) from jsonb_array_elements_text(x->'o') o)
   or exists(select 1 from jsonb_array_elements_text(coalesce(x->'for','[]')) f where not exists(select 1 from jsonb_array_elements(v) e where e->>'n'=f)))
  and (jsonb_array_length(j)=0 or not exists(select 1 from jsonb_array_elements(v) e where e->>'n' like '%,%')) $$;

create or replace function pg_temp.patch(f regproc,a text,b text) returns void language plpgsql as $$ declare d text:=pg_get_functiondef(f); begin
 if (length(d)-length(replace(d,a,'')))<>length(a) then raise exception 'cannot patch %: %',f,a; end if; execute replace(d,a,b); end $$;
do $$ begin
 perform pg_temp.patch('public.get_menu','''na'',case when i.no_addons then true end,','''na'',case when i.no_addons then true end,''a'',i.addons,''ch'',case when jsonb_array_length(i.choices)>0 then i.choices end,');
 perform pg_temp.patch('public.admin_save_item',' if i is null then insert',' if jsonb_typeof(p->''addons'')=''array'' and not app.addons_ok(p->''addons'') then return ''{"error":"bad_addon"}''; end if; if p ? ''choices'' and not app.choices_ok(p->''choices'',v) then return ''{"error":"bad_choice"}''; end if;'||chr(10)||' if i is null then insert');
 perform pg_temp.patch('public.admin_save_item','no_addons=coalesce((p->>''no_addons'')::boolean,no_addons),','no_addons=coalesce((p->>''no_addons'')::boolean,no_addons),addons=case when p ? ''addons'' then case when jsonb_typeof(p->''addons'')=''array'' and jsonb_array_length(p->''addons'')>0 then p->''addons'' end else addons end,choices=coalesce(p->''choices'',choices),');
 perform pg_temp.patch('app.log_item','"no_addons":["no paid extras","show"]','"no_addons":["no paid extras","show"],"addons":["its own add-ons"],"choices":["its choices"]');
end $$;
do $$ declare f text; begin for f in select p.oid::regprocedure::text from pg_proc p where p.pronamespace='app'::regnamespace and p.proname in('addons_ok','choices_ok','price','unit') loop execute 'revoke all on function '||f||' from public'; end loop; end $$;
