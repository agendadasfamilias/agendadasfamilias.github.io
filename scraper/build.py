import json,sys,datetime
t=open(sys.argv[1],encoding='utf-8').read()
d=json.load(open(sys.argv[2],encoding='utf-8'))
s=json.dumps(d,ensure_ascii=False).replace('</','<\\/')
t=t.replace('/*DATA*/[]',s).replace('/*UPDATED*/',datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
open(sys.argv[3],'w',encoding='utf-8').write(t)
