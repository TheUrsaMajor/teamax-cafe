-- Guest names stop at 20 letters, which cut "(staff)" off for anyone whose name is longer than 12, so they were not recognised again.
-- Staff now keep their whole tag. The log and the report also recognise the rows that were cut before.
do $$ declare x record; d text; begin
 for x in select * from (values
  ('app.add_guest','left(trim(p_name),20)','left(trim(p_name),case when p_staff then 30 else 20 end)'),
  ('app.guest','left(st.name,14)||'' (staff)''=g.name','left(left(st.name,14)||'' (staff)'',20)=left(g.name,20)'),
  ('public.admin_report','left(z.name,14)||'' (staff)''=g.name','g.is_staff and left(left(z.name,14)||'' (staff)'',20)=left(g.name,20)')) v(f,a,b) loop
  d:=pg_get_functiondef(x.f::regproc); if length(d)-length(replace(d,x.a,''))<>length(x.a) then raise exception 'cannot patch %',x.f; end if; execute replace(d,x.a,x.b); end loop; end $$;
