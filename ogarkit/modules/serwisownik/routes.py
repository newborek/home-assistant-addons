import sqlite3, os, datetime, calendar, json, urllib.request, threading, time
from flask import Flask, request, redirect, render_template_string, abort, send_file
import io
from core import service_documents
from waitress import serve
from flask import Blueprint
from core.database import DB
from . import ro_template
app=Blueprint('serwisownik',__name__)

def ingress_root():
 prefix=request.headers.get('X-Ingress-Path','').rstrip('/')
 return (prefix if prefix.startswith('/') and not prefix.startswith('//') else '')+'/module/serwisownik/' 

@app.after_request
def log_request(response):
 if request.method=='POST':
  print(f'POST {request.path}: {response.status_code}',flush=True)
 return response

def db():
 c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
with db() as c:
 c.executescript('''CREATE TABLE IF NOT EXISTS svc_device(id INTEGER PRIMARY KEY,name TEXT NOT NULL,unit TEXT NOT NULL DEFAULT '',reading REAL); CREATE TABLE IF NOT EXISTS svc_task(id INTEGER PRIMARY KEY,device INTEGER REFERENCES svc_device(id) ON DELETE CASCADE,name TEXT NOT NULL,months INTEGER DEFAULT 0,days INTEGER DEFAULT 0,usage REAL DEFAULT 0,last TEXT,baseline REAL,part TEXT,notes TEXT); CREATE TABLE IF NOT EXISTS svc_history(id INTEGER PRIMARY KEY,task INTEGER REFERENCES svc_task(id) ON DELETE CASCADE,date TEXT,reading REAL,cost REAL,notes TEXT); CREATE TABLE IF NOT EXISTS svc_notices(task INTEGER,stage TEXT,date TEXT,PRIMARY KEY(task,stage,date));''')
with db() as c:
 ro_template.migrate(c)
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS svc_category(id INTEGER PRIMARY KEY,name TEXT NOT NULL,color TEXT NOT NULL,icon TEXT NOT NULL DEFAULT "📁")')
 if 'category' not in [r['name'] for r in c.execute('PRAGMA table_info(svc_device)')]:
  c.execute('ALTER TABLE svc_device ADD COLUMN category INTEGER REFERENCES svc_category(id) ON DELETE SET NULL')
  c.executemany('INSERT INTO svc_category(name,color,icon) VALUES(?,?,?)',[('Motoryzacja','#2563eb','car'),('Uzdatnianie wody','#0891b2','water'),('Instalacje domowe','#9333ea','home')])
with db() as c:
 if 'icon' not in [r['name'] for r in c.execute('PRAGMA table_info(svc_device)')]:
  c.execute("ALTER TABLE svc_device ADD COLUMN icon TEXT NOT NULL DEFAULT ''")
with db() as c:
 c.execute("CREATE TABLE IF NOT EXISTS svc_todo(id INTEGER PRIMARY KEY,device INTEGER NOT NULL REFERENCES svc_device(id) ON DELETE CASCADE,name TEXT NOT NULL,notes TEXT,due TEXT,priority TEXT NOT NULL DEFAULT 'normal',done TEXT)")
with db() as c:
 c.executescript("""CREATE TABLE IF NOT EXISTS svc_product(id INTEGER PRIMARY KEY,name TEXT NOT NULL,qty REAL NOT NULL DEFAULT 0,unit TEXT NOT NULL DEFAULT 'szt.',minimum REAL NOT NULL DEFAULT 0,location TEXT,part TEXT,link TEXT); CREATE TABLE IF NOT EXISTS svc_material(task INTEGER REFERENCES svc_task(id) ON DELETE CASCADE,product INTEGER REFERENCES svc_product(id) ON DELETE RESTRICT,qty REAL NOT NULL CHECK(qty>0),PRIMARY KEY(task,product));""")
DEFAULTS={'notify':'notify.notify','timezone':'Europe/Warsaw','days':14,'km':500,'hours':10,'mon':True,'fri':True,'sun':True,'instant':True,'mon_day':0,'fri_day':4,'sun_day':6,'mon_time':'17:00','fri_time':'17:00','sun_time':'19:00'}
with db() as c:
 c.executescript("CREATE TABLE IF NOT EXISTS svc_settings(key TEXT PRIMARY KEY,value TEXT); CREATE TABLE IF NOT EXISTS svc_sent(key TEXT PRIMARY KEY); CREATE TABLE IF NOT EXISTS svc_overdue_seen(task INTEGER PRIMARY KEY REFERENCES svc_task(id) ON DELETE CASCADE); CREATE TABLE IF NOT EXISTS svc_snooze(task INTEGER PRIMARY KEY REFERENCES svc_task(id) ON DELETE CASCADE,until_date TEXT);")
 if 'weekend' not in [r['name'] for r in c.execute('PRAGMA table_info(svc_todo)')]:c.execute('ALTER TABLE svc_todo ADD COLUMN weekend INTEGER DEFAULT 0')
def settings(c):
 return {**DEFAULTS,**{r['key']:json.loads(r['value']) for r in c.execute('SELECT * FROM svc_settings')}}
def localnow(cfg):
 from zoneinfo import ZoneInfo
 return datetime.datetime.now(ZoneInfo(cfg['timezone']))
def plan(c,cfg,overdue=False):
 today=localnow(cfg).date(); selected=[]
 for t in c.execute('SELECT svc_task.*,svc_device.name AS device_name,svc_device.reading,svc_device.unit FROM svc_task JOIN svc_device ON svc_device.id=svc_task.device ORDER BY svc_device.id,svc_task.id'):
  limits=[]
  if t['last'] and (t['months'] or t['days']):
   start=datetime.date.fromisoformat(t['last']); m=start.month-1+t['months']; y=start.year+m//12; m=m%12+1
   due=start.replace(year=y,month=m,day=min(start.day,calendar.monthrange(y,m)[1]))+datetime.timedelta(days=t['days']); limits.append(((due-today).days,cfg['days'],'dni'))
  if t['usage'] and t['baseline'] is not None and t['reading'] is not None:limits.append((t['baseline']+t['usage']-t['reading'],cfg['km'] if t['unit']=='km' else cfg['hours'],t['unit']))
  if any(v<=(0 if overdue else threshold) for v,threshold,u in limits):
   if overdue and c.execute('SELECT 1 FROM svc_snooze WHERE task=? AND until_date>?',(t['id'],today.isoformat())).fetchone():continue
   selected.append((t,', '.join(f'{abs(v):g} {u} '+('po terminie' if v<0 else 'pozostało' if v>0 else '— termin') for v,_,u in limits)))
 return selected
def shopping(c,selected):
 if enabled(c):
  needs={}; live={p['id']:p for p in items(c)}
  for t,_ in selected:
   for m in c.execute('SELECT * FROM svc_gtj_material WHERE task=?',(t['id'],)):
    key=m['uid']; old=needs.get(key,(dict(m),0));needs[key]=(old[0],old[1]+m['qty'])
  return [(dict(m,location='Rzeczownik'),n-(live[k]['available_quantity'] if k in live and live[k]['unit']==m['unit'] else 0)) for k,(m,n) in needs.items() if n>(live[k]['available_quantity'] if k in live and live[k]['unit']==m['unit'] else 0)]
 needs={}
 for t,_ in selected:
  for m in c.execute('SELECT svc_product.*,svc_material.qty AS required FROM svc_material JOIN svc_product ON svc_product.id=svc_material.product WHERE task=?',(t['id'],)):
   needs[m['id']]=needs.get(m['id'],0)+m['required']
 result=[]
 for p in c.execute('SELECT * FROM svc_product ORDER BY name'):
  next_need=c.execute('SELECT COALESCE(MAX(qty),0) FROM svc_material WHERE product=?',(p['id'],)).fetchone()[0]
  missing=max(0, max(p['minimum'],next_need,needs.get(p['id'],0))-p['qty'])
  if missing>1e-8:result.append((p,missing))
 return result
def notify(cfg,title,message):
 import re
 service=cfg['notify']
 if not re.fullmatch(r'notify\.[a-zA-Z0-9_]+',service):raise ValueError('Nieprawidłowa usługa notify')
 token=os.environ.get('SUPERVISOR_TOKEN')
 if not token:raise RuntimeError('Brak SUPERVISOR_TOKEN')
 req=urllib.request.Request('http://supervisor/core/api/services/notify/'+service.split('.')[1],data=json.dumps({'title':title,'message':message}).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'},method='POST')
 with urllib.request.urlopen(req,timeout=15) as response:response.read()
def tick():
 with db() as c:
  if not c.execute("SELECT enabled FROM modules WHERE slug='serwisownik'").fetchone()[0]:return
  cfg=settings(c); now=localnow(cfg); today=now.date().isoformat(); due=plan(c,cfg,True); upcoming=plan(c,cfg); buys=shopping(c,upcoming)
  todos=c.execute('SELECT svc_todo.name,svc_device.name AS device_name FROM svc_todo JOIN svc_device ON svc_device.id=svc_todo.device WHERE done IS NULL AND weekend=1').fetchall()
  for key,title,items in [('mon','Plan i zakupy',upcoming),('fri','Plan na weekend',upcoming),('sun','Zaległości serwisowe',due)]:
   stamp=key+today
   if not cfg[key] or now.weekday()!=cfg[key+'_day'] or now.strftime('%H:%M')<cfg[key+'_time'] or c.execute('SELECT 1 FROM svc_sent WHERE key=?',(stamp,)).fetchone():continue
   lines=[f"• {t['device_name']} – {t['name']} ({label})" for t,label in items]
   if key!='sun':
    lines += [f"• {q['device_name']} – {q['name']}" for q in todos]
    if buys:lines+=['Do kupienia:']+[f"• {n:g} {p['unit']} – {p['name']}" for p,n in buys]
    if key=='fri':
     for t,_ in items:
      mats=c.execute('SELECT svc_product.*,svc_material.qty AS required FROM svc_material JOIN svc_product ON svc_product.id=svc_material.product WHERE task=?',(t['id'],)).fetchall()
      lines += [f"  {t['name']}: {m['name']} – "+('brak' if m['qty']<m['required'] else m['location'] or 'lokalizacja nieznana') for m in mats]
   if lines:notify(cfg,'Serwisownik – '+title,'\n'.join(lines))
   c.execute('INSERT INTO svc_sent VALUES(?)',(stamp,));c.commit()
  active={t['id'] for t,_ in plan(c,cfg,True)}
  # Keep seen entries during snooze; reset only when task is no longer due.
  for r in c.execute('SELECT task FROM svc_overdue_seen').fetchall():
   if r['task'] not in active and not c.execute('SELECT 1 FROM svc_snooze WHERE task=? AND until_date>?',(r['task'],today)).fetchone():c.execute('DELETE FROM svc_overdue_seen WHERE task=?',(r['task'],))
  fresh=[(t,l) for t,l in due if not c.execute('SELECT 1 FROM svc_overdue_seen WHERE task=?',(t['id'],)).fetchone()]
  if cfg['instant'] and fresh:
   notify(cfg,'Serwisownik – przekroczony termin','\n'.join(f"• {t['device_name']} – {t['name']} ({l})" for t,l in fresh));c.executemany('INSERT OR IGNORE INTO svc_overdue_seen VALUES(?)',[(t['id'],) for t,l in fresh])
def worker():
 while True:
  try:tick()
  except Exception as e:print('Powiadomienia:',e,flush=True)
  time.sleep(60)
def status(t):
 today=datetime.date.today(); ratios=[]; labels=[]; overdue=False; soon=False
 if t['last'] and (t['months'] or t['days']):
  start=datetime.date.fromisoformat(t['last']); m=start.month-1+t['months']; y=start.year+m//12; m=m%12+1
  due=start.replace(year=y,month=m,day=min(start.day,calendar.monthrange(y,m)[1]))+datetime.timedelta(days=t['days']); left=(due-today).days; ratios.append((today-start).days/max(1,(due-start).days)); labels.append(f'{due:%d.%m.%Y} ({left} dni)'); overdue|=left<=0; soon|=left<=7
 if t['usage'] and t['baseline'] is not None and t['reading'] is not None:
  left=t['baseline']+t['usage']-t['reading']; ratios.append(1-left/t['usage']); labels.append(f'{left:g} {t["unit"]} do serwisu'); overdue|=left<=0; soon|=left<=t['usage']*.1
 return ('red' if overdue else 'amber' if soon else 'green' if ratios else 'gray',max(0,min(100,round(max(ratios,default=0)*100))), ' · '.join(labels) or 'Brak danych do wyznaczenia terminu')
from .templates import HTML, FIELDS
from markupsafe import Markup

ICONS={'folder': '<path d="M3 7V5h6l2 2h10v13H3z"/>', 'car': '<path d="m5 11 2-6h10l2 6M3 11h18v7H3zM5 18v2m14-2v2M6 14h2m8 0h2"/>', 'water': '<path d="M12 3C9 8 5 12 5 15a7 7 0 0 0 14 0c0-3-4-7-7-12z"/>', 'home': '<path d="m3 11 9-8 9 8M5 10v11h14V10M10 21v-7h4v7"/>', 'tractor': '<circle cx="7" cy="17" r="4"/><circle cx="19" cy="18" r="2"/><path d="M4 13V4h8v9h7v3M12 8h4l3 5M3 4h10M11 17h6"/>', 'fan': '<circle cx="12" cy="12" r="2"/><path d="M12 10C5 9 5 2 10 3c4 0 5 4 2 7M14 12c1-7 8-7 7-2 0 4-4 5-7 2M12 14c7 1 7 8 2 7-4 0-5-4-2-7M10 12c-1 7-8 7-7 2 0-4 4-5 7-2"/>', 'wrench': '<path d="M21 5a6 6 0 0 1-8 8l-8 8-3-3 8-8a6 6 0 0 1 8-8l-4 4 4 4z"/>', 'filter': '<path d="M3 4h18l-7 9v7l-4-2v-5z"/>', 'sun': '<circle cx="12" cy="12" r="4"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/>', 'bolt': '<path d="m13 2-9 12h7l-1 8 10-12h-7z"/>'}
ICON_LABELS={'folder': 'Folder', 'car': 'Samochód', 'water': 'Woda', 'home': 'Dom', 'tractor': 'Traktor', 'fan': 'Wentylacja', 'wrench': 'Narzędzia', 'filter': 'Filtr', 'sun': 'Słońce', 'bolt': 'Energia'}
LEGACY_ICONS={'🚗': 'car', '💧': 'water', '🏠': 'home', '📁': 'folder', '🚜': 'tractor', '🔧': 'wrench', '☀️': 'sun', '⚡': 'bolt', '💨': 'fan'}
def icon_key(value): return value if value in ICONS else LEGACY_ICONS.get(value,"folder")
def icon_svg(value): return Markup('<svg class="mono" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+ICONS[icon_key(value)]+'</svg>')

# GTJ integration: existing product/material tables are retained as a safe legacy archive.
import re, urllib.parse, urllib.error
from flask import jsonify
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS svc_gtj_material(task INTEGER NOT NULL REFERENCES svc_task(id) ON DELETE CASCADE,uid TEXT NOT NULL,name TEXT NOT NULL,unit TEXT NOT NULL,qty REAL NOT NULL CHECK(qty>0),PRIMARY KEY(task,uid))')
from .inventory import call, enabled, items
def gtj_config():
 with db() as c:return {'gtj_enabled':enabled(c)}
def gtj_get(path,payload=None,c=None):
 if c is not None:return call(c,path,payload)
 with db() as conn:return call(conn,path,payload)
@app.get('/gtj/health')
def gtj_health():
 try:return jsonify(gtj_get('health'))
 except RuntimeError as e:return jsonify(error=str(e)),503
@app.get('/gtj/items')
def gtj_items():
 try:return jsonify(gtj_get('items?'+urllib.parse.urlencode({'q':request.args.get('q','')[:200],'limit':100,'offset':max(0,request.args.get('offset',0,type=int))})))
 except RuntimeError as e:return jsonify(error=str(e)),503
@app.get('/gtj/linked/<int:id>')
def gtj_linked(id):
 with db() as c:links=[dict(x) for x in c.execute('SELECT * FROM svc_gtj_material WHERE task=?',(id,))]
 if not links:return jsonify(items=[])
 try:
  items={};offset=0
  while True:
   page=gtj_get('items?limit=200&offset='+str(offset))
   batch=page['items'];items.update({x['id']:x for x in batch});offset+=len(batch)
   if not batch or offset>=page['total'] or all(x['uid'] in items for x in links):break
  return jsonify(items=[dict(x,live=items.get(x['uid'])) for x in links])
 except RuntimeError as e:return jsonify(error=str(e),items=links),503
@app.post('/gtj/link/<int:id>')
def gtj_link(id):
 uid=request.form.get('uid','')
 if not re.fullmatch(r'[a-f0-9]{32}',uid):abort(400)
 qty=nonnegative('qty')
 if qty<=0:abort(400)
 try:p=gtj_get('items/'+uid)
 except RuntimeError as e:abort(503,str(e))
 with db() as c:
  if not c.execute('SELECT 1 FROM svc_task WHERE id=?',(id,)).fetchone():abort(404)
  c.execute('INSERT INTO svc_gtj_material VALUES(?,?,?,?,?) ON CONFLICT(task,uid) DO UPDATE SET name=excluded.name,unit=excluded.unit,qty=excluded.qty',(id,uid,p['name'],p['unit'],qty))
 return home()
@app.post('/gtj/unlink/<int:id>/<uid>')
def gtj_unlink(id,uid):
 with db() as c:c.execute('DELETE FROM svc_gtj_material WHERE task=? AND uid=?',(id,uid))
 return home()
import uuid
@app.app_context_processor
def operation_context():return {'operation_id':lambda:uuid.uuid4().hex}
with db() as c:c.execute('CREATE TABLE IF NOT EXISTS svc_gtj_completed(id TEXT PRIMARY KEY)')
@app.get('/gtj/catalog')
def gtj_catalog():
 try:return jsonify(gtj_get('catalog'))
 except RuntimeError as e:return jsonify(error=str(e)),503
@app.post('/gtj/create/<int:id>')
def gtj_create(id):
 f=request.form;required=nonnegative('required')
 if required<=0:abort(400)
 with db() as c:
  if not c.execute('SELECT 1 FROM svc_task WHERE id=?',(id,)).fetchone():abort(404)
  c.execute('BEGIN IMMEDIATE')
  try:p=gtj_get('items',{'operation_id':f['operation_id'],'name':f['name'],'unit':f['unit'],'category':f.get('category',''),'note':f.get('note',''),'tags':f.get('tags',''),'quantity':nonnegative('quantity'),'location':f['location']},c=c)
  except RuntimeError as e:abort(503,str(e))
  c.execute('INSERT INTO svc_gtj_material VALUES(?,?,?,?,?) ON CONFLICT(task,uid) DO UPDATE SET qty=excluded.qty',(id,p['id'],p['name'],p['unit'],required))
 return home()
def fields(t,d,action): return Markup(render_template_string(FIELDS,t=dict(t),d=d,action=action))
@app.get('/')
def index():
 with db() as c:
  categories=c.execute('SELECT * FROM svc_category ORDER BY id').fetchall(); groups=[*categories,dict(id=None,name='Bez kategorii',color='#888888',icon='📁')]; devices=c.execute('SELECT * FROM svc_device ORDER BY id').fetchall(); tasks={}; histories={}; counts=[0,0]; todos={}; open_counts={}
  products=c.execute("SELECT * FROM svc_product ORDER BY name COLLATE NOCASE").fetchall(); locations=sorted({p["location"] for p in products if p["location"]}); materials={}
  for d in devices:
   todos[d['id']]=c.execute("SELECT * FROM svc_todo WHERE device=? ORDER BY id",(d['id'],)).fetchall(); open_counts[d['id']]=sum(not q['done'] for q in todos[d['id']]); tasks[d['id']]=[]
   for t in c.execute('SELECT svc_task.*,svc_device.reading,svc_device.unit FROM svc_task JOIN svc_device ON svc_device.id=svc_task.device WHERE svc_device.id=?',(d['id'],)):
    materials[t["id"]]=c.execute("SELECT svc_product.*,svc_material.qty AS required,svc_product.qty<svc_material.qty AS missing FROM svc_material JOIN svc_product ON svc_product.id=svc_material.product WHERE task=?",(t["id"],)).fetchall()
    s=status(t); tasks[d['id']].append((t,s)); histories[t['id']]=c.execute('SELECT * FROM svc_history WHERE task=? ORDER BY date DESC,id DESC',(t['id'],)).fetchall(); counts[0]+=s[0]=='red'; counts[1]+=s[0]=='amber'
  gtj_counts={r['task']:r['n'] for r in c.execute('SELECT task,COUNT(*) AS n FROM svc_gtj_material GROUP BY task')}
  cfg=settings(c); buys=shopping(c,plan(c,cfg)); shared_parts=items(c) if enabled(c) else []
  shared_docs=service_documents.available(c); task_docs=service_documents.links(c)
 return render_template_string(HTML,ingress_root=ingress_root(),gtj_enabled=bool(gtj_config().get('gtj_enabled')),shared_parts=shared_parts,gtj_counts=gtj_counts,cfg=cfg,buys=buys,products=products,locations=locations,materials=materials,todos=todos,open_counts=open_counts,categories=categories,groups=groups,category_map={g["id"]:g for g in groups},devices=devices,tasks=tasks,histories=histories,counts=counts,fields=fields,today=datetime.date.today().isoformat(),icon_svg=icon_svg,icon_key=icon_key,icon_labels=ICON_LABELS,ro_options={d['id']:ro_template.current_options(tasks[d['id']]) for d in devices},ro_max=ro_template.MAX_FILTERS,shared_docs=shared_docs,task_docs=task_docs)
def num(k,default=None):
 v=request.form.get(k,''); return float(v) if v else default
def date(k):
 v=request.form.get(k,''); return datetime.date.fromisoformat(v).isoformat() if v else None
@app.post('/device',defaults={'id':None})
@app.post('/device/<int:id>')
def device(id):
 vals=(request.form['name'],request.form['unit'],num('reading'),request.form.get('category') or None,icon_key(request.form['icon']) if request.form.get('icon') else '')
 with db() as c:
  if id is None:c.execute('INSERT INTO svc_device(name,unit,reading,category,icon) VALUES(?,?,?,?,?)',vals)
  else:c.execute('UPDATE svc_device SET name=?,unit=?,reading=?,category=?,icon=? WHERE id=?',(*vals,id))
 return redirect(ingress_root(),code=303)
@app.post('/ro-template',defaults={'id':None})
@app.post('/ro-template/<int:id>')
def add_ro_template(id):
 with db() as c:
  try:
   pre,inline,tank,last=ro_template.read_options(request.form,localnow(settings(c)).date())
  except ValueError as e:abort(400,str(e))
  c.execute('BEGIN IMMEDIATE')
  if id is None:
   name=request.form.get('name','').strip()
   if not name or len(name)>200:abort(400,'Podaj nazwę urządzenia.')
   category=c.execute('SELECT id FROM svc_category WHERE name=? ORDER BY id LIMIT 1',('Uzdatnianie wody',)).fetchone()
   id=c.execute("INSERT INTO svc_device(name,unit,category,icon) VALUES (?,'',?,'water')",(name,category['id'] if category else None)).lastrowid
  elif not c.execute('SELECT 1 FROM svc_device WHERE id=?',(id,)).fetchone():abort(404)
  ro_template.apply_template(c,id,pre,inline,tank,last)
 return redirect(ingress_root(),code=303)
@app.post('/category',defaults={'id':None})
@app.post('/category/<int:id>')
def category(id):
 import re
 color=request.form.get('color','')
 if not re.fullmatch(r'#[0-9a-fA-F]{6}',color):abort(400)
 vals=(request.form['name'],color,icon_key(request.form.get('icon','folder')))
 with db() as c:
  if id is None:c.execute('INSERT INTO svc_category(name,color,icon) VALUES(?,?,?)',vals)
  else:c.execute('UPDATE svc_category SET name=?,color=?,icon=? WHERE id=?',(*vals,id))
 return redirect(ingress_root(),code=303)
@app.post('/category/delete/<int:id>')
def delete_category(id):
 with db() as c:c.execute('DELETE FROM svc_category WHERE id=?',(id,))
 return redirect(ingress_root(),code=303)
@app.post('/add/<int:id>')
@app.post('/task/<int:id>')
def task(id):
 vals=(request.form['name'],int(num('months',0)),int(num('days',0)),num('usage',0),date('last'),num('baseline'),request.form.get('part'),request.form.get('notes'))
 with db() as c:
  if request.endpoint == 'serwisownik.task' and '/add/' in request.path:c.execute('INSERT INTO svc_task(name,months,days,usage,last,baseline,part,notes,device) VALUES(?,?,?,?,?,?,?,?,?)',(*vals,id))
  else:c.execute('UPDATE svc_task SET name=?,months=?,days=?,usage=?,last=?,baseline=?,part=?,notes=? WHERE id=?',(*vals,id))
 return redirect(ingress_root(),code=303)
@app.post('/done/<int:id>')
def done(id):
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  op=request.form.get('gtj_operation','')
  if op and c.execute('SELECT 1 FROM svc_gtj_completed WHERE id=?',(op,)).fetchone():return home()
  if request.form.get('consume') and not enabled(c):
   for m in c.execute('SELECT product,qty FROM svc_material WHERE task=?',(id,)).fetchall():
    if c.execute('UPDATE svc_product SET qty=qty-? WHERE id=? AND qty>=?',(m['qty'],m['product'],m['qty'])).rowcount!=1:abort(409,'Brak materiałów. Uzupełnij magazyn lub odznacz rozchód, jeśli serwis wykonano z innych części.')
  if request.form.get('gtj_consume'):
   if not re.fullmatch(r'[a-f0-9]{32}',op):abort(400)
   parts=[{'id':m['uid'],'quantity':m['qty'],'unit':m['unit']} for m in c.execute('SELECT * FROM svc_gtj_material WHERE task=?',(id,))]
   if not parts:abort(400)
   try:gtj_get('consume',{'operation_id':op,'items':parts},c=c)
   except RuntimeError as e:abort(503,str(e)+' — ponów ten sam formularz, nie odświeżaj strony.')
   c.execute('INSERT INTO svc_gtj_completed VALUES(?)',(op,))
  c.execute('INSERT INTO svc_history(task,date,reading,cost,notes) VALUES(?,?,?,?,?)',(id,date('last'),num('baseline'),num('cost'),request.form.get('notes'))); c.execute('UPDATE svc_task SET last=?,baseline=? WHERE id=?',(date('last'),num('baseline'),id)); c.execute('DELETE FROM svc_notices WHERE task=?',(id,)); c.execute('DELETE FROM svc_overdue_seen WHERE task=?',(id,)); c.execute('DELETE FROM svc_snooze WHERE task=?',(id,))
 return redirect(ingress_root(),code=303)
@app.post('/documents/<int:id>')
def link_document(id):
 ident=request.form.get('document','')
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if request.form.get('action')=='unlink':
   service_documents.unlink(c,id,ident)
  elif not service_documents.link(c,id,ident):abort(404)
 return redirect(ingress_root(),code=303)
@app.get('/documents/<int:id>/<ident>')
def view_document(id,ident):
 with db() as c:row=service_documents.file(c,id,ident)
 if not row:abort(404)
 response=send_file(io.BytesIO(row[0]),mimetype=row[1],download_name=row[2],as_attachment=request.args.get('download')=='1',max_age=0)
 response.headers['Cache-Control']='no-store'
 response.headers['X-Content-Type-Options']='nosniff'
 return response
@app.post('/delete/<kind>/<int:id>')
def delete(kind,id):
 if kind not in ('task','device'):abort(404)
 with db() as c:c.execute(f'DELETE FROM svc_{kind} WHERE id=?',(id,))
 return redirect(ingress_root(),code=303)
@app.post('/todo/<action>/<int:id>')
def todo(action,id):
 with db() as c:
  if action in ('add','edit'):
   name=request.form.get('name','').strip(); priority=request.form.get('priority','normal')
   if not name or priority not in ('low','normal','high'):abort(400)
   vals=(name,request.form.get('notes',''),date('due'),priority,id)
   if action=='add':c.execute('INSERT INTO svc_todo(name,notes,due,priority,device) VALUES(?,?,?,?,?)',vals)
   else:c.execute('UPDATE svc_todo SET name=?,notes=?,due=?,priority=?,weekend=? WHERE id=?',(*vals[:-1],int(bool(request.form.get('weekend'))),id))
  elif action=='toggle':c.execute('UPDATE svc_todo SET done=CASE WHEN done IS NULL THEN ? ELSE NULL END WHERE id=?',(datetime.date.today().isoformat(),id))
  elif action=='delete':c.execute('DELETE FROM svc_todo WHERE id=?',(id,))
  else:abort(404)
 return redirect(ingress_root(),code=303)
def nonnegative(key,default=0):
 import math
 try: v=num(key,default)
 except ValueError: abort(400)
 if not math.isfinite(v) or v<0:abort(400)
 return v
def home():return redirect(ingress_root(),code=303)
@app.post('/product',defaults={'id':None})
@app.post('/product/<int:id>')
def product(id):
 name=request.form.get('name','').strip(); unit=request.form.get('unit','').strip()
 if not name or not unit:abort(400)
 vals=(name,nonnegative('qty'),unit,nonnegative('minimum'),request.form.get('location','').strip(),request.form.get('part',''),request.form.get('link',''))
 with db() as c:
  if id is None:c.execute('INSERT INTO svc_product(name,qty,unit,minimum,location,part,link) VALUES(?,?,?,?,?,?,?)',vals)
  else:c.execute('UPDATE svc_product SET name=?,qty=?,unit=?,minimum=?,location=?,part=?,link=? WHERE id=?',(*vals,id))
 return home()
@app.post('/stock/<int:id>')
def stock(id):
 import math
 try:v=num('delta',0)
 except ValueError:abort(400)
 if not math.isfinite(v):abort(400)
 with db() as c:
  if c.execute('UPDATE svc_product SET qty=qty+? WHERE id=? AND qty+?>=0',(v,id,v)).rowcount!=1:abort(409,'Stan nie może być ujemny.')
 return home()
@app.post('/product/delete/<int:id>')
def product_delete(id):
 with db() as c:
  if c.execute('SELECT 1 FROM svc_material WHERE product=?',(id,)).fetchone():abort(409,'Najpierw odłącz produkt od czynności.')
  c.execute('DELETE FROM svc_product WHERE id=?',(id,))
 return home()
@app.post('/material/<int:id>')
def material(id):
 qty=nonnegative('qty'); product=request.form.get('product',type=int)
 if not qty or not product:abort(400)
 with db() as c:c.execute('INSERT INTO svc_material(task,product,qty) VALUES(?,?,?) ON CONFLICT(task,product) DO UPDATE SET qty=excluded.qty',(id,product,qty))
 return home()
@app.post('/material/delete/<int:id>/<int:product>')
def material_delete(id,product):
 with db() as c:c.execute('DELETE FROM svc_material WHERE task=? AND product=?',(id,product))
 return home()
@app.post('/settings')
def save_settings():
 import re
 from zoneinfo import ZoneInfo
 cfg={}
 try:
  cfg['notify']=request.form['notify']; cfg['timezone']=request.form['timezone']; ZoneInfo(cfg['timezone'])
  if not re.fullmatch(r'notify\.[a-zA-Z0-9_]+',cfg['notify']):raise ValueError()
  for k in ('mon','fri','sun','instant'):cfg[k]=bool(request.form.get(k))
  for k in ('mon','fri','sun'):
   cfg[k+'_day']=int(request.form[k+'_day']); cfg[k+'_time']=request.form[k+'_time']; datetime.time.fromisoformat(cfg[k+'_time'])
   if not 0<=cfg[k+'_day']<=6:raise ValueError()
  for k in ('days','km','hours'):cfg[k]=int(request.form[k]); assert cfg[k]>=0
 except Exception:abort(400,'Nieprawidłowe ustawienia')
 with db() as c:c.executemany('INSERT OR REPLACE INTO svc_settings VALUES(?,?)',[(k,json.dumps(v)) for k,v in cfg.items()])
 return home()
@app.post('/testnotify')
def testnotify():
 with db() as c:cfg=settings(c)
 try:notify(cfg,'Serwisownik','Test powiadomienia')
 except Exception as e:abort(502,str(e))
 return home()
@app.post('/snooze/<int:id>')
def snooze_task(id):
 with db() as c:c.execute('INSERT OR REPLACE INTO svc_snooze VALUES(?,?)',(id,(localnow(settings(c)).date()+datetime.timedelta(days=7)).isoformat()))
 return home()

@app.before_request
def check_enabled():
 with db() as c:
  row=c.execute("SELECT enabled FROM modules WHERE slug='serwisownik'").fetchone()
 if not row or not row[0]:abort(404)
