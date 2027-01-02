#!/bin/bash
# fresh local test database
B=/usr/lib/postgresql/16/bin; D=/tmp/tmpg
if [ ! -d $D/data ]; then mkdir -p $D; chown postgres $D; su postgres -c "$B/initdb -D $D/data -A trust >/dev/null"; fi
su postgres -c "$B/pg_ctl -D $D/data status >/dev/null || $B/pg_ctl -D $D/data -o '-p 5544 -k $D -c listen_addresses=' -l $D/log -w start" >/dev/null
P="psql -h $D -p 5544 -U postgres -v ON_ERROR_STOP=1 -q"
$P -c "drop database if exists teamax with (force)" -c "create database teamax"
$P -d postgres -c "drop role if exists anon" -c "drop role if exists authenticated" -c "drop role if exists service_role" 
cd "$(dirname "$0")/.."; $P -d teamax -f dev/stub.sql -f db/01_schema.sql -f db/02_seed.sql -f db/03_extras_and_groups.sql -f db/04_many_tables.sql -f db/05_pickup.sql -f db/06_log.sql -f db/07_payments_addons.sql -f db/08_guest_details.sql -f db/09_missed_orders.sql -f db/10_item_options.sql -f db/12_billing.sql -f db/13_reports.sql -f db/14_staff_orders.sql -f db/15_long_staff_names.sql -f db/16_hardening.sql -f db/17_backup.sql -f db/18_bill_control.sql -f db/19_till.sql -f db/20_discount_limit.sql $([ "$OLDMENU" = 1 ] || echo "-f db/11_combos.sql")
$P -d teamax -c "update settings set setup_hash=extensions.crypt('LOCAL-TEST',extensions.gen_salt('bf',4)), data=data||'{\"enforce_hours\":\"false\"}'"
[ "$TABLES" = 6 ] || $P -d teamax -c "insert into tables(label,sort) select 'Table '||g,g from generate_series(7,10) g"
