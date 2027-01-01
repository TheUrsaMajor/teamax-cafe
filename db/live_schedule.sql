-- Live project only (not the test copy): the 30 second timer, and the address of the sender (fn/missed-alert.ts).
create extension if not exists pg_cron; create extension if not exists pg_net;
update app.push_cfg set url='https://babhrflowlfhlktdyvbh.supabase.co/functions/v1/missed-alert' where id=1;
select cron.schedule('missed-orders','30 seconds','select app.escalate()');
select cron.schedule('tidy-timer-history','15 22 * * *','delete from cron.job_run_details where end_time<now()-interval ''1 day''');
-- Daily backup at 5:00 in the morning, India time (23:30 UTC), into one private file (fn/backup.ts).
insert into storage.buckets(id,name,public,file_size_limit) values('backups','backups',false,52428800) on conflict(id) do nothing;
update app.backup set url='https://babhrflowlfhlktdyvbh.supabase.co/functions/v1/backup' where id=1;
select cron.schedule('daily-backup','30 23 * * *','select app.backup_start()');
