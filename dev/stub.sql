create schema extensions; create schema realtime;
create role anon nologin; create role authenticated nologin; create role service_role nologin;
grant usage on schema extensions to public;
create function realtime.send(payload jsonb,event text,topic text,private boolean default true) returns void language sql as $$ select pg_notify('rt',json_build_object('e',event,'t',topic)::text) $$;
