# Puts a backup into an EMPTY TeaMax database (all db/*.sql files already loaded, seed rows are replaced).
#   python3 dev/restore.py TeaMax-backup.ndjson.gz | psql "<connection string>"
# Passwords are not in the backup. Afterwards set a new one for the admin:
#   update staff set secret_hash=extensions.crypt('<new password>',extensions.gen_salt('bf',10)) where name='<name>';
import gzip,json,sys
rows={};head=None
for l in gzip.open(sys.argv[1],'rt',encoding='utf-8'):
    j=json.loads(l)
    if head is None: head=j;assert j.get('teamax')==1,'not a TeaMax backup';continue
    rows.setdefault(j['t'],[]).append(j['r'])
q=lambda s:"'"+s.replace("'","''")+"'"
T=[t for t in reversed(head['tables']) if t!='public.settings']
out=sys.stdout.write
out("\\set ON_ERROR_STOP on\nbegin;\nset local session_replication_role=replica;\n")
out('truncate '+','.join(T)+',public.cart_items,public.staff_sessions,public.push_subs cascade;\n')
for t in T:
    R=rows.get(t,[])
    for k in range(0,len(R),500):
        part=[dict(r,secret_hash='!') if t=='public.staff' else r for r in R[k:k+500]]
        c=','.join('"'+x+'"' for x in part[0]);over='' if t in('public.sessions','public.day_close','public.day_counter','public.item_costs','app.bill_seq') else ' overriding system value'
        out(f"insert into {t}({c}){over} select {c} from jsonb_populate_recordset(null::{t},{q(json.dumps(part,ensure_ascii=False))}::jsonb);\n")
    if 'overriding' in (' overriding' if R and isinstance(R[0].get('id'),int) and t!='app.bill_seq' else ''): out(f"select setval(pg_get_serial_sequence('{t}','id'),(select max(id) from {t}));\n")
for r in rows.get('public.settings',[]): out(f"update public.settings set data={q(json.dumps(r['data'],ensure_ascii=False))}::jsonb,menu_version={int(r['menu_version'])}+1 where id=1;\n")
out("commit;\n")
