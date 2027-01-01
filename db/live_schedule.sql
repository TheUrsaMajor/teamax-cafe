-- Live project only (not the test copy): the 30 second timer, and the address of the sender (fn/missed-alert.ts).
create extension if not exists pg_cron; create extension if not exists pg_net;
update app.push_cfg set url='https://babhrflowlfhlktdyvbh.supabase.co/functions/v1/missed-alert' where id=1;
select cron.schedule('missed-orders','30 seconds','select app.escalate()');
select cron.schedule('tidy-timer-history','15 22 * * *','delete from cron.job_run_details where end_time<now()-interval ''1 day''');
