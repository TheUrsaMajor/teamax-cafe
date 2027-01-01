# A backup put into an empty database must give back exactly the same data. Run after another test has filled the database.
import subprocess,json,gzip,sys
P=['psql','-h','/tmp/tmpg','-p','5544','-U','postgres','-At']
def sql(q,db='teamax'):
  r=subprocess.run(P+[db,'-c',q],capture_output=True,text=True)
  if r.returncode: raise Exception(r.stderr[:600])
  return r.stdout.strip()
T=json.loads(sql('select to_json(app.backup_tables())'));n=0
with gzip.open('/tmp/b.ndjson.gz','wt',encoding='utf-8') as f:
  f.write(json.dumps({'teamax':1,'tables':T})+'\n')
  for t in T:
    off=0
    while 1:
      R=json.loads(sql(f"select public.backup_page('{t}',{off},7)"));off+=7
      for r in R: f.write(json.dumps({'t':t,'r':r},ensure_ascii=False)+'\n');n+=1
      if len(R)<7: break
txt=gzip.open('/tmp/b.ndjson.gz','rt').read();assert '$2a$' not in txt and 'code_secret' not in txt and 'secret_hash' not in txt;print('PASS no passwords or secrets in the file,',n,'records')
sql("drop database if exists back",'postgres');sql('create database back','postgres')
import re;files=re.findall(r'-f (dev/stub\.sql|db/\S+\.sql)',open('dev/db.sh').read())
r=subprocess.run(P+['back','-q','-v','ON_ERROR_STOP=0']+[x for f in files for x in ('-f',f)],capture_output=True,text=True)
r=subprocess.run(f"python3 dev/restore.py /tmp/b.ndjson.gz | psql -h /tmp/tmpg -p 5544 -U postgres -q back",shell=True,capture_output=True,text=True);print('restore',r.stderr[:500] or 'ok')
bad=[]
for t in T:
  x="-'secret_hash'-'fails'-'locked_until'" if t=='public.staff' else "-'code_secret'-'setup_hash'-'menu_version'" if t=='public.settings' else ''
  a,b=[sorted(json.dumps(x,sort_keys=True) for x in json.loads(sql(f"select coalesce(jsonb_agg(to_jsonb(z){x}),'[]') from {t} z",d),parse_int=float)) for d in ('teamax','back')]
  if a!=b: bad.append((t,len(a),len(b)))
print('PASS' if not bad else 'FAIL',len(T),'tables come back identical',bad)
try:
  i=sql("insert into public.orders(session_id,table_id,table_label,day,number,req_id,placed_by) select id,table_id,'x','2030-01-01',1,'z','z' from public.sessions limit 1 returning id",'back').split('\n')[0];print('PASS' if int(i)>int(sql('select max(id) from public.orders')) else 'FAIL','new orders continue after the restored ones',i)
finally: sql("drop database back",'postgres')
