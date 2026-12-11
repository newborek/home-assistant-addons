import os,sqlite3,uuid,re,io
from datetime import datetime
import qrcode
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from flask import jsonify,send_file
from flask import Flask,request,redirect,render_template_string,send_from_directory,abort
app=Flask(__name__); app.config['MAX_CONTENT_LENGTH']=12*1024*1024
DATA=os.environ.get('DATA_DIR','/data'); os.makedirs(DATA+'/photos',exist_ok=True)
ICONS={'house':'⌂','garage':'▤','attic':'△','fire':'♨','loan':'♧','box':'□','shelf':'▥','folder':'▱','person':'♙','car':'▰','tools':'⚒'}
def db():
 c=sqlite3.connect(DATA+'/inventory.db');c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON');return c
with db() as c:
 c.executescript('''CREATE TABLE IF NOT EXISTS loc(id INTEGER PRIMARY KEY,name TEXT NOT NULL,parent INTEGER REFERENCES loc(id),icon TEXT); CREATE TABLE IF NOT EXISTS item(id INTEGER PRIMARY KEY,name TEXT,category TEXT,unit TEXT,tags TEXT,note TEXT,photo TEXT); CREATE TABLE IF NOT EXISTS stock(item INTEGER REFERENCES item(id),loc INTEGER REFERENCES loc(id),qty REAL CHECK(qty>=0),PRIMARY KEY(item,loc)); CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY,stamp TEXT DEFAULT CURRENT_TIMESTAMP,description TEXT); CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY);''')
 if not c.execute("SELECT 1 FROM settings WHERE key='seed'").fetchone():
  c.executemany('INSERT INTO loc(name,icon) VALUES (?,?)',[('Dom','house'),('Garaż','garage'),('Strych','attic'),('Kotłownia','fire'),('Pożyczone','loan')]);c.execute("INSERT INTO settings VALUES ('seed')")
with db() as c:
 c.executescript("""CREATE TABLE IF NOT EXISTS category(name TEXT PRIMARY KEY COLLATE NOCASE); CREATE TABLE IF NOT EXISTS tag(name TEXT PRIMARY KEY COLLATE NOCASE); CREATE TABLE IF NOT EXISTS qr(code TEXT PRIMARY KEY,loc INTEGER UNIQUE REFERENCES loc(id)); CREATE TABLE IF NOT EXISTS loan(id INTEGER PRIMARY KEY,item INTEGER,loc INTEGER,src INTEGER,qty REAL,stamp TEXT);""")
 c.execute("INSERT OR IGNORE INTO category SELECT DISTINCT category FROM item WHERE category<>''")
 for r in c.execute('SELECT tags FROM item').fetchall():
  for t in split_tags(r[0]) if False else re.split(r'[,;]',r[0] or ''):
   if t.strip():c.execute('INSERT OR IGNORE INTO tag VALUES (?)',(t.strip(),))
with db() as c:
 if 'service_shared' not in [r['name'] for r in c.execute('PRAGMA table_info(item)')]:c.execute('ALTER TABLE item ADD COLUMN service_shared INTEGER NOT NULL DEFAULT 0')
def split_tags(v):return list(dict.fromkeys(t.strip() for t in re.split(r'[,;]',v or '') if t.strip()))
def loanloc(c,i):
 while i:
  r=c.execute('SELECT parent,icon FROM loc WHERE id=?',(i,)).fetchone()
  if not r:return False
  if r['icon']=='loan':return True
  i=r['parent']
 return False
def recordloan(c,i,src,dest,n):
 if src and loanloc(c,src):
  left=n
  for r in c.execute('SELECT * FROM loan WHERE item=? AND loc=? ORDER BY id',(i,src)).fetchall():
   take=min(left,r['qty']);c.execute('UPDATE loan SET qty=qty-? WHERE id=?',(take,r['id']));left-=take
   if left<=0:break
  c.execute('DELETE FROM loan WHERE qty<=0')
 if dest and loanloc(c,dest):c.execute('INSERT INTO loan(item,loc,src,qty,stamp) VALUES (?,?,?,?,?)',(i,dest,src or None,n,datetime.now().astimezone().isoformat(timespec='seconds')))
@app.route('/labels.pdf')
def labels():
 with db() as c: codes=[r[0] for r in c.execute('SELECT code FROM qr WHERE loc IS NULL ORDER BY code')]
 b=io.BytesIO();pdf=canvas.Canvas(b,pagesize=(595.28,841.89))
 for j,code in enumerate(codes):
  k=j%24;x=25+(k%4)*140;y=840-35-(k//4)*130
  img=qrcode.make(code).get_image();pdf.drawImage(ImageReader(img),x+22,y-100,90,90);pdf.setFont('Helvetica',10);pdf.drawCentredString(x+67,y-112,code)
  if k==23:pdf.showPage()
 pdf.save();b.seek(0);return send_file(b,mimetype='application/pdf',download_name='GTJ-etykiety.pdf')
@app.route('/inline',methods=['POST'])
def inline():
 with db() as c:
  f=request.form;kind=f.get('kind');name=f.get('name','').strip()
  if not name:return jsonify(error='Podaj nazwę'),400
  if kind=='loc':
   i=addloc(c,{'newloc':name,'parent':f.get('parent'),'icon':f.get('icon','folder')});return jsonify(id=i,name=next(l['path'] for l in paths(c) if l['id']==i))
  if kind not in ('category','tag'):return jsonify(error='Nieznany typ'),400
  c.execute('INSERT OR IGNORE INTO '+kind+' VALUES (?)',(name,));return jsonify(name=c.execute('SELECT name FROM '+kind+' WHERE name=?',(name,)).fetchone()[0])
def paths(c):
 rows={r['id']:dict(r) for r in c.execute('SELECT * FROM loc')}
 def path(i):
  r=rows[i];return (path(r['parent'])+' → ' if r['parent'] else '')+r['name']
 return [dict(r,path=path(i),symbol=ICONS.get(r['icon'],'□')) for i,r in rows.items()]
def log(c,s):c.execute('INSERT INTO history(description) VALUES (?)',(s,))
def addloc(c,f):
 name=f.get('newloc','').strip();parent=f.get('parent') or None
 if not name:raise ValueError('Podaj nazwę lokalizacji')
 old=c.execute('SELECT id FROM loc WHERE name=? AND parent IS ?',(name,parent)).fetchone()
 if old:return old[0]
 return c.execute('INSERT INTO loc(name,parent,icon) VALUES (?,?,?)',(name,parent,f.get('icon','folder'))).lastrowid
def qty(v):
 import math
 n=float(v)
 if not math.isfinite(n) or n<=0:raise ValueError('Nieprawidłowa ilość')
 return n
@app.route('/photo/<name>')
def photo(name):return send_from_directory(DATA+'/photos',name)
@app.route('/',methods=['GET','POST'])
def index():
 c=db();f=request.form;error=''; tab=request.args.get('tab','items'); lid=request.args.get('loc',type=int);iid=request.args.get('item',type=int)
 if request.method=='POST':
  try:
   action=f['action'];c.execute('BEGIN IMMEDIATE')
   if action=='qrgen':
    n=int(f.get('count',24));assert 1<=n<=240
    start=c.execute('SELECT COALESCE(MAX(CAST(substr(code,5) AS INTEGER)),0) FROM qr').fetchone()[0]
    c.executemany('INSERT INTO qr(code) VALUES (?)',[(f'GTJ-{j:04d}',) for j in range(start+1,start+n+1)]);tab='qr'
   elif action=='qrassign':
    code=f['code'];dest=int(f['dest']) if f['dest']!='new' else addloc(c,f)
    if not c.execute('UPDATE qr SET loc=? WHERE code=? AND loc IS NULL',(dest,code)).rowcount:raise ValueError('Kod niedostępny')
    lid=dest;tab='locations'
   elif action=='qrunlink':c.execute('UPDATE qr SET loc=NULL WHERE code=?',(f['code'],));tab='qr'
   elif action in ('category','tag'):
    name=f['name'].strip();old=f.get('old','');op=f.get('op','add')
    if not name and op!='delete':raise ValueError('Podaj nazwę')
    if op=='add':c.execute('INSERT OR IGNORE INTO '+action+' VALUES (?)',(name,))
    else:
     if action=='category':c.execute('UPDATE item SET category=? WHERE category=? COLLATE NOCASE',(name if op=='rename' else '',old))
     else:
      for r in c.execute('SELECT id,tags FROM item').fetchall():
       ts=[name if t.casefold()==old.casefold() else t for t in split_tags(r['tags']) if op!='delete' or t.casefold()!=old.casefold()];c.execute('UPDATE item SET tags=? WHERE id=?',(', '.join(dict.fromkeys(ts)),r['id']))
     c.execute('DELETE FROM '+action+' WHERE name=?',(old,))
     if op=='rename':c.execute('INSERT OR IGNORE INTO '+action+' VALUES (?)',(name,))
    tab='categories' if action=='category' else 'tags'
   elif action=='location':addloc(c,f);log(c,'Dodano lokalizację '+f['newloc']);tab='locations'
   elif action in ('new','edit'):
    name=f['name'].strip()
    if not name:raise ValueError('Podaj nazwę')
    p=None; upload=request.files.get('photo')
    if upload and upload.filename:
     from imghdr import what
     kind=what(None,upload.read(64));upload.seek(0)
     if kind not in ('jpeg','png','gif','webp'):raise ValueError('Nieobsługiwane zdjęcie')
     p=uuid.uuid4().hex+'.'+kind;upload.save(DATA+'/photos/'+p)
    c.execute("INSERT OR IGNORE INTO category SELECT ? WHERE ?<>''",(f.get('category',''),f.get('category','')))
    for t in split_tags(f.get('tags')):c.execute('INSERT OR IGNORE INTO tag VALUES (?)',(t,))
    values=(name,f.get('category',''),f.get('unit','szt.'),f.get('tags',''),f.get('note',''))
    if action=='new':
     dest=addloc(c,f) if f['dest']=='new' else int(f['dest']);n=qty(f['qty']);iid=c.execute('INSERT INTO item(name,category,unit,tags,note,photo) VALUES (?,?,?,?,?,?)',values+(p,)).lastrowid;c.execute('INSERT INTO stock VALUES (?,?,?)',(iid,dest,n));log(c,'Dodano '+name);recordloan(c,iid,0,dest,n)
    else:
     iid=int(f['iid']);c.execute('UPDATE item SET name=?,category=?,unit=?,tags=?,note=?,photo=COALESCE(?,photo) WHERE id=?',values+(p,iid));log(c,'Edycja '+name)
    c.execute('UPDATE item SET service_shared=? WHERE id=?',(int(bool(f.get('service_shared'))),iid))
    tab='locations' if lid and action=='new' else 'items'
   elif action in ('move','increase','decrease'):
    iid=int(f['iid']);n=qty(f['qty']);src=int(f.get('src') or 0);dest=int(f.get('dest') or 0)
    if action!='increase':
     r=c.execute('SELECT qty FROM stock WHERE item=? AND loc=?',(iid,src)).fetchone()
     if not r or r[0]<n:raise ValueError('Za mało sztuk w lokalizacji')
     c.execute('UPDATE stock SET qty=qty-? WHERE item=? AND loc=?',(n,iid,src));c.execute('DELETE FROM stock WHERE qty=0')
    if action!='decrease':c.execute('INSERT INTO stock VALUES (?,?,?) ON CONFLICT(item,loc) DO UPDATE SET qty=qty+excluded.qty',(iid,dest,n))
    recordloan(c,iid,src if action!='increase' else 0,dest if action!='decrease' else 0,n)
    ps={r['id']:r['path'] for r in paths(c)};name=c.execute('SELECT name FROM item WHERE id=?',(iid,)).fetchone()[0];log(c,f'{action}: {name} {n:g} | {ps.get(src,"—")} → {ps.get(dest,"—")}')
   elif action=='editloc':
    lid=int(f['lid']);parent=int(f['parent']) if f.get('parent') else None;cur=parent
    while cur:
     if cur==lid:raise ValueError('Nie można przenieść lokalizacji do jej wnętrza')
     cur=c.execute('SELECT parent FROM loc WHERE id=?',(cur,)).fetchone()[0]
    c.execute('UPDATE loc SET name=?,parent=?,icon=? WHERE id=?',(f['newloc'].strip(),parent,f['icon'],lid));log(c,'Zmieniono lokalizację '+f['newloc']);tab='locations'
   elif action=='delete':
    iid=int(f['iid']);c.execute('DELETE FROM loan WHERE item=?',(iid,));c.execute('DELETE FROM stock WHERE item=?',(iid,));c.execute('DELETE FROM item WHERE id=?',(iid,));log(c,'Usunięto przedmiot');iid=None
   c.commit();return redirect('./?tab='+tab+('&loc='+str(lid) if lid else '')+('&item='+str(iid) if iid and tab=='items' else ''))
  except (ValueError,KeyError,sqlite3.Error,AssertionError) as e:c.rollback();error=str(e)
 locs=paths(c);items=[dict(r) for r in c.execute('SELECT * FROM item ORDER BY name')];stocks=[dict(r) for r in c.execute('SELECT * FROM stock WHERE qty>0')];hist=c.execute('SELECT * FROM history ORDER BY id DESC LIMIT 300').fetchall();cats=[r[0] for r in c.execute('SELECT name FROM category ORDER BY name')];tags=[r[0] for r in c.execute('SELECT name FROM tag ORDER BY name')];qrs=[dict(r) for r in c.execute('SELECT * FROM qr ORDER BY code')];loans=[dict(r) for r in c.execute('SELECT * FROM loan')];c.close()
 code=request.args.get('code','').strip().upper();qrrow=next((r for r in qrs if r['code']==code),None)
 if tab=='scan' and qrrow and qrrow['loc']:return redirect('./?tab=locations&loc='+str(qrrow['loc']))
 descendants={lid};changed=True
 while changed:
  before=len(descendants);descendants.update(l['id'] for l in locs if l['parent'] in descendants and l['parent'] is not None);changed=len(descendants)!=before
 return render_template_string(T,cats=cats,tags=tags,qrs=qrs,loans=loans,code=code,qrrow=qrrow,descendants=descendants,locs=locs,items=items,stocks=stocks,hist=hist,icons=ICONS,tab=tab,lid=lid,iid=iid,error=error,form=f if error else {},ai_enabled=bool(ai_config().get('ai_enabled')),ai_model=ai_config().get('gemini_model','gemini-3.1-flash-lite'),ai_limit=ai_config().get('ai_daily_limit',450),ai_usage=ai_stats())
import json,base64,time,urllib.request,urllib.error,threading
from PIL import Image,ImageOps
from zoneinfo import ZoneInfo
AI_LOCK=threading.Lock()
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS ai_usage(id INTEGER PRIMARY KEY,day TEXT,month TEXT,kind TEXT,success INTEGER DEFAULT 0,tokens INTEGER DEFAULT 0)')
import unicodedata
from difflib import SequenceMatcher
def words(value):
 s=unicodedata.normalize('NFKD',str(value or '').casefold().replace('ł','l'))
 return set(re.findall(r'[a-z0-9]+',''.join(ch for ch in s if not unicodedata.combining(ch))))-{'i','w','z','do','na','od','oraz','the','szt'}
def similarity(q,t):
 if not q or not t:return 0
 return sum(max((1 if x==y else .85 if min(len(x),len(y))>=4 and (x.startswith(y) or y.startswith(x)) else .7 if min(len(x),len(y))>=5 and SequenceMatcher(None,x,y).ratio()>=.8 else 0 for y in t),default=0) for x in q)/len(q)
def ai_matches(data):
 name=words(data.get('name'));tags=words(' '.join(str(t) for t in data.get('tags',[]) if isinstance(t,str)));brand=words(str(data.get('manufacturer',''))+' '+str(data.get('model','')));cat=words(data.get('category'));desc=words(data.get('description'))
 with db() as c:
  locs={l['id']:l['path'] for l in paths(c)}
  stocks={}
  for s in c.execute('SELECT * FROM stock WHERE qty>0'):
   stocks.setdefault(s['item'],[]).append({'path':locs.get(s['loc'],'?'),'qty':s['qty']})
  results=[]
  for i in c.execute('SELECT * FROM item'):
   if i['id'] not in stocks:continue
   n=words(i['name']);t=words(i['tags']);note=words(i['note']);category=words(i['category'])
   ns=max(similarity(name,n),.75*similarity(name,t),.65*similarity(tags,n))
   ts=max(similarity(tags,t),.8*similarity(tags,n),.8*similarity(name,t))
   bs=similarity(brand,n|t|note);cs=similarity(cat,category);ds=max(similarity(desc,note),similarity(name,note))
   if max(ns,ts,bs,ds)<.25:continue
   score=round(35*ns+30*ts+20*bs+10*cs+5*ds)
   if score<8:continue
   results.append({'id':i['id'],'name':i['name'],'category':i['category'],'photo':i['photo'],'unit':i['unit'],'locations':stocks[i['id']],'score':score})
 return sorted(results,key=lambda x:(-x['score'],x['name'].casefold()))[:30]
def ai_config():
 try:
  with open('/data/options.json') as f: return json.load(f)
 except (OSError,ValueError):return {}
# Read-only integration API. No browser UI or write routes exposed here.
import hmac
from flask import Blueprint
api=Blueprint('integration_api',__name__,url_prefix='/api/v1')
@api.before_request
def api_auth():
 cfg=ai_config()
 if not cfg.get('integration_enabled'):return jsonify(error='API disabled'),404
 secret=str(cfg.get('integration_token',''))
 supplied=request.headers.get('Authorization','')
 if len(secret)<32 or not hmac.compare_digest(supplied.encode(),('Bearer '+secret).encode()):return jsonify(error='Unauthorized'),401
@api.after_request
def api_headers(response):
 response.headers['Cache-Control']='no-store'
 return response
def api_inventory(item_uid=None):
 with db() as c:
  c.execute('BEGIN')
  locs={l['id']:l for l in paths(c)}
  stocks={}
  for s in c.execute('SELECT * FROM stock WHERE qty>0'):
   l=locs[s['loc']]
   stocks.setdefault(s['item'],[]).append({'id':l['id'],'path':l['path'],'quantity':s['qty'],'loaned':loanloc(c,l['id'])})
  rows=c.execute('SELECT i.*,u.uid FROM item i JOIN integration_ids u ON u.item=i.id WHERE i.service_shared=1 AND (? IS NULL OR u.uid=?) ORDER BY i.name COLLATE NOCASE',(item_uid,item_uid))
  return [{'id':i['uid'],'name':i['name'],'category':i['category'],'unit':i['unit'],'tags':split_tags(i['tags']),'quantity':sum(s['quantity'] for s in stocks.get(i['id'],[])),'available_quantity':sum(s['quantity'] for s in stocks.get(i['id'],[]) if not s['loaned']),'locations':stocks.get(i['id'],[])} for i in rows]
@api.route('/health')
def api_health():return jsonify(api_version=1,service='gtj',read_only=not (ai_config().get('integration_create') or ai_config().get('integration_consume')),create=bool(ai_config().get('integration_create')),consume=bool(ai_config().get('integration_consume')))
@api.route('/items')
def api_items():
 q=words(request.args.get('q','')[:200])
 items=api_inventory()
 if q:items=[i for i in items if all(any(x in y for y in words(i['name']+' '+(i['category'] or '')+' '+' '.join(i['tags']))) for x in q)]
 offset=max(0,request.args.get('offset',0,type=int));limit=min(200,max(1,request.args.get('limit',100,type=int)))
 return jsonify(items=items[offset:offset+limit],total=len(items),offset=offset,limit=limit)
@api.route('/items/<uid>')
def api_item(uid):
 items=api_inventory(uid)
 return jsonify(items[0]) if items else (jsonify(error='Item not found'),404)
def write_permission(key):
 if not ai_config().get(key):abort(403)
@api.route('/catalog')
def api_catalog():
 with db() as c:return jsonify(locations=[l for l in paths(c) if not loanloc(c,l['id'])],categories=[r[0] for r in c.execute('SELECT name FROM category ORDER BY name')])
def operation(c,key,payload):
 import json
 if not isinstance(key,str) or not re.fullmatch(r'[a-f0-9]{32}',key):raise ValueError('Invalid operation ID')
 signature=json.dumps(payload,sort_keys=True,ensure_ascii=False)
 row=c.execute('SELECT payload,result FROM integration_operations WHERE id=?',(key,)).fetchone()
 if row and row['payload']!=signature:raise ValueError('Operation ID already used')
 return signature,json.loads(row['result']) if row else None
@api.post('/items')
def api_create():
 import json,math
 write_permission('integration_create')
 p=request.get_json(silent=True) or {}
 try:
  name=str(p['name']).strip();unit=str(p['unit']).strip();category=str(p.get('category','')).strip();note=str(p.get('note',''));tags=str(p.get('tags',''));n=float(p['quantity']);loc=int(p['location'])
  if not name or not unit or not math.isfinite(n) or n<0 or len(name)>250:raise ValueError('Invalid item')
  with db() as c:
   c.execute('BEGIN IMMEDIATE');sig,old=operation(c,p.get('operation_id'),p)
   if old:return jsonify(old)
   if not c.execute('SELECT 1 FROM loc WHERE id=?',(loc,)).fetchone() or loanloc(c,loc):raise ValueError('Invalid location')
   c.execute("INSERT OR IGNORE INTO category SELECT ? WHERE ?<>''",(category,category))
   for t in split_tags(tags):c.execute('INSERT OR IGNORE INTO tag VALUES (?)',(t,))
   iid=c.execute('INSERT INTO item(name,category,unit,tags,note,service_shared) VALUES (?,?,?,?,?,1)',(name,category,unit,tags,note)).lastrowid
   if n:c.execute('INSERT INTO stock VALUES (?,?,?)',(iid,loc,n))
   result={'id':c.execute('SELECT uid FROM integration_ids WHERE item=?',(iid,)).fetchone()[0],'name':name,'unit':unit}
   log(c,'Serwisownik: dodano '+name);c.execute('INSERT INTO integration_operations VALUES (?,?,?)',(p['operation_id'],sig,json.dumps(result)))
  return jsonify(result),201
 except (ValueError,TypeError,KeyError):return jsonify(error='Nieprawidłowe dane części lub operacji'),400
@api.post('/consume')
def api_consume():
 import json,math
 write_permission('integration_consume')
 p=request.get_json(silent=True) or {}
 try:
  with db() as c:
   c.execute('BEGIN IMMEDIATE');sig,old=operation(c,p.get('operation_id'),p)
   if old:return jsonify(old)
   seen=set()
   for m in p['items']:
    uid=m['id'];n=float(m['quantity'])
    if uid in seen or not math.isfinite(n) or n<=0:raise ValueError()
    seen.add(uid)
    item=c.execute('SELECT i.* FROM item i JOIN integration_ids u ON u.item=i.id WHERE u.uid=? AND i.service_shared=1',(uid,)).fetchone()
    if not item or item['unit']!=m['unit']:raise ValueError('Item unavailable or unit changed')
    rows=[x for x in c.execute('SELECT * FROM stock WHERE item=? AND qty>0 ORDER BY loc',(item['id'],)) if not loanloc(c,x['loc'])]
    if sum(x['qty'] for x in rows)<n:raise ValueError('Insufficient stock')
    left=n
    for x in rows:
     take=min(left,x['qty']);c.execute('UPDATE stock SET qty=qty-? WHERE item=? AND loc=?',(take,item['id'],x['loc']));left-=take
     if left<=0:break
    log(c,f"Serwisownik: rozchód {item['name']} {n:g} {item['unit']}")
   c.execute('DELETE FROM stock WHERE qty=0');result={'ok':True};c.execute('INSERT INTO integration_operations VALUES (?,?,?)',(p['operation_id'],sig,json.dumps(result)))
  return jsonify(result)
 except (ValueError,TypeError,KeyError):return jsonify(error='Brak zapasu, zmiana jednostki lub nieprawidłowa operacja'),409
with db() as c:c.execute('CREATE TABLE IF NOT EXISTS integration_operations(id TEXT PRIMARY KEY,payload TEXT NOT NULL,result TEXT NOT NULL)')
app.register_blueprint(api)
with db() as c:
 c.executescript("""
 CREATE TABLE IF NOT EXISTS integration_ids(item INTEGER PRIMARY KEY REFERENCES item(id) ON DELETE CASCADE,uid TEXT NOT NULL UNIQUE);
 INSERT OR IGNORE INTO integration_ids SELECT id,lower(hex(randomblob(16))) FROM item;
 CREATE TRIGGER IF NOT EXISTS integration_item_insert AFTER INSERT ON item BEGIN INSERT INTO integration_ids VALUES (NEW.id,lower(hex(randomblob(16)))); END;
 """)
def ai_dates():
 d=datetime.now(ZoneInfo('Europe/Warsaw'))
 return d.strftime('%Y-%m-%d'),d.strftime('%Y-%m')
def ai_stats():
 day,month=ai_dates()
 with db() as c:
  return dict(c.execute("SELECT COUNT(CASE WHEN day=? THEN 1 END) AS calls,COALESCE(SUM(CASE WHEN day=? THEN tokens END),0) AS daily_tokens,COALESCE(SUM(tokens),0) AS monthly_tokens,COUNT(CASE WHEN day=? AND kind IN ('photo','search') AND success=1 THEN 1 END) AS photos,COUNT(CASE WHEN kind IN ('photo','search') AND success=1 THEN 1 END) AS monthly_photos FROM ai_usage WHERE month=?",(day,day,day,month)).fetchone())
@app.route('/ai',methods=['POST'])
def ai():
 cfg=ai_config()
 if not cfg.get('ai_enabled') or not cfg.get('gemini_api_key'):return jsonify(error='Włącz AI i ustaw klucz w konfiguracji dodatku HA.'),400
 model=cfg.get('gemini_model','gemini-3.1-flash-lite')
 if not re.fullmatch(r'gemini-[a-zA-Z0-9.-]+',model):return jsonify(error='Nieprawidłowa nazwa modelu'),400
 test=request.form.get('test')=='1'
 search=not test and request.form.get('search')=='1'
 try:
  parts=[{'text':'Zwróć JSON z polem ok ustawionym na true.'}]
  schema={'type':'OBJECT','properties':{'ok':{'type':'BOOLEAN'}},'required':['ok']}
  if not test:
   upload=request.files.get('photo')
   if not upload:raise ValueError('Wybierz zdjęcie')
   with Image.open(upload.stream) as im:
    if im.width*im.height>40000000:raise ValueError('Zdjęcie jest za duże')
    im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((1280,1280))
    buf=io.BytesIO();im.save(buf,format='JPEG',quality=85)
   with db() as c: cats=[r[0] for r in c.execute('SELECT name FROM category ORDER BY name LIMIT 200')]
   parts=[{'text':'Rozpoznaj jeden główny przedmiot. Odpowiedz po polsku, krótko. Nie zgaduj producenta ani modelu; nieznane pola pozostaw puste. Ilość dodatnia, domyślnie 1. Podaj także synonimy nazwy jako tagi. Preferuj istniejące kategorie: '+json.dumps(cats,ensure_ascii=False)}, {'inline_data':{'mime_type':'image/jpeg','data':base64.b64encode(buf.getvalue()).decode()}}]
   schema={'type':'OBJECT','properties':{**{k:{'type':'STRING'} for k in ('name','category','description','manufacturer','model')},'quantity':{'type':'NUMBER'},'tags':{'type':'ARRAY','items':{'type':'STRING'}}},'required':['name','category','description','manufacturer','model','quantity','tags']}
  payload=json.dumps({'contents':[{'parts':parts}],'generationConfig':{'responseMimeType':'application/json','responseSchema':schema}}).encode()
  with AI_LOCK:
   for attempt in range(3):
    day,month=ai_dates()
    with db() as c:
     c.execute('BEGIN IMMEDIATE')
     if c.execute('SELECT COUNT(*) FROM ai_usage WHERE day=?',(day,)).fetchone()[0]>=min(450,max(1,int(cfg.get('ai_daily_limit',450)))):return jsonify(error='Osiągnięto lokalny limit dzienny'),429
     uid=c.execute('INSERT INTO ai_usage(day,month,kind) VALUES (?,?,?)',(day,month,'test' if test else 'search' if search else 'photo')).lastrowid
    req=urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent',data=payload,headers={'Content-Type':'application/json','x-goog-api-key':cfg['gemini_api_key']})
    try:
     with urllib.request.urlopen(req,timeout=25) as resp: result=json.load(resp)
     break
    except urllib.error.HTTPError as e:
     if e.code==503 and attempt<2:time.sleep(2**(attempt+1));continue
     return jsonify(error='Gemini HTTP '+str(e.code)+'. Sprawdź model, klucz lub limit.'),502
   tokens=int(result.get('usageMetadata',{}).get('totalTokenCount',0))
   with db() as c:c.execute('UPDATE ai_usage SET tokens=? WHERE id=?',(tokens,uid))
   raw=''.join(p.get('text','') for p in result['candidates'][0]['content']['parts'] if not p.get('thought'))
   data=json.loads(raw)
   if not isinstance(data,dict):raise ValueError('Nieprawidłowa odpowiedź AI')
   if test and data.get('ok') is not True:raise ValueError('Test nieudany')
   if not test:
    if not isinstance(data.get('name'),str) or not data['name'].strip():raise ValueError('Nie rozpoznano przedmiotu')
    data['quantity']=qty(data.get('quantity',1))
   with db() as c:c.execute('UPDATE ai_usage SET success=1 WHERE id=?',(uid,))
   return jsonify(data=data,tokens=tokens,matches=ai_matches(data) if search else [])
 except (ValueError,KeyError,IndexError,TypeError,OSError) as e:
  return jsonify(error='Nie udało się przetworzyć zdjęcia lub odpowiedzi AI. Sprawdź plik i połączenie.'),400

T='''<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Gdzie to jest?</title><style>
:root{color-scheme:light dark;--accent:#23854D}*{box-sizing:border-box}body{font:16px system-ui;margin:auto;max-width:900px;padding:16px}nav{display:flex;gap:8px;flex-wrap:wrap;margin:15px 0}a{color:inherit;text-decoration:none}button:disabled{opacity:.45;cursor:not-allowed}button,.btn{display:inline-block;background:var(--accent);color:white;border:0;border-radius:8px;padding:12px;cursor:pointer;font:inherit}input,select,textarea{width:100%;padding:10px;border:1px solid #8887;border-radius:7px;font:inherit;margin:5px 0 12px}article,details,.panel{border:1px solid #8885;border-radius:12px;padding:14px;margin:10px 0}summary{cursor:pointer}small{opacity:.75}img{width:65px;height:65px;object-fit:cover;border-radius:8px;float:left;margin-right:12px}.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.row>*{flex:1}.error{color:#d44}h1{font-size:25px}h2{font-size:20px}.wide{width:100%;text-align:center}.symbol{font-size:22px;margin-right:8px}label{display:block} nav .btn{flex:1;text-align:center;background:#65717d;color:white;font-weight:650}nav .active{background:var(--accent)}article{display:flow-root}body{background:light-dark(#f4f6f8,#111827);color:light-dark(#17212b,#e5e7eb)}article,details,.panel{background:light-dark(white,#1f2937)}.chip{padding:5px 9px;border-radius:20px;margin:3px;background:transparent;color:inherit;border:1px solid #8887}.icon{width:22px;height:22px;vertical-align:middle;stroke:currentColor;fill:none;stroke-width:1.7} .item-head{display:flex;align-items:center;gap:12px;margin:16px 0}.item-head img{float:none;flex:none;margin:0;width:80px;height:80px}.item-head h2{margin:0 0 4px}.item-head p{margin:4px 0;overflow-wrap:anywhere}.stock-card,.ai-match{border:1px solid var(--accent);padding:10px;clear:both}.stock-card details{margin:8px 0 0;padding:8px}.stock-card .row{flex-wrap:nowrap}.stock-card .row>*{flex:initial}.stock-card .row strong{margin-left:auto}.outline{background:transparent;color:inherit;border:1px solid var(--accent)}.danger{background:transparent;color:#e55;border:1px solid #e55}nav .btn{flex:1 1 27%;display:flex;align-items:center;justify-content:center;padding:10px 6px;font-size:15px}.ai-match{display:flow-root}.ai-match small{display:block}.ai-match a{display:block}  .searchable[hidden]{display:none!important}.text-search-status{display:block;margin-bottom:8px} :root{--card-head:light-dark(#e5e7eb,#303030)}[hidden]{display:none!important}.card-title{display:flex;align-items:center;justify-content:space-between;gap:8px;background:var(--card-head);padding:12px;border-radius:10px 10px 0 0;font-weight:700;font-size:18px}.card-title b{text-transform:uppercase;overflow-wrap:anywhere}.subtabs{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0}.subtabs button{flex:1 1 auto;border:1px solid var(--accent);background:transparent;color:inherit;padding:9px;border-radius:8px}.subtabs button.active{background:var(--accent);color:white}.danger,button[value=delete],button[value=remove_location]{background:transparent!important;color:#dc4545!important;border:1px solid #dc4545!important}nav .btn{background:transparent;border:1px solid var(--accent);color:inherit}nav .active{background:var(--accent);color:white}.inventory-card .card-title{margin:-14px -14px 12px}.inventory-card .card-title span{white-space:nowrap;font-size:15px}.fallback-icon{display:grid;place-items:center;float:left;width:65px;height:65px;margin-right:12px;border-radius:8px;background:#23854D22;color:var(--accent);font-size:36px}.item-head{background:var(--card-head);padding:12px;border-radius:10px}.item-head h2{text-transform:uppercase}.item-head .fallback-icon{float:none;flex:none;width:80px;height:80px;margin:0}.item-tabs>details>summary{display:none}.inventory-card .shared{color:var(--accent)}</style>
{% macro options(selected=None) %}{% for l in locs %}<option value="{{l.id}}" {% if selected==l.id %}selected{% endif %}>{{l.symbol}} {{l.path}}</option>{% endfor %}{% endmacro %}
{% macro locfields(l=None) %}<label>Nazwa lokalizacji<input name="newloc" value="{{l.name if l else ''}}"></label><label>Nadrzędna<select name="parent"><option value="">Brak</option>{{options(l.parent if l else None)}}</select></label><label>Ikona<select name="icon">{% for k,v in icons.items() %}<option value="{{k}}" {% if l and l.icon==k %}selected{% endif %}>{{v}} {{ {'house':'Dom','garage':'Garaż','attic':'Strych','fire':'Kotłownia','loan':'Pożyczone','box':'Pudełko','shelf':'Regał','folder':'Inna','person':'Osoba','car':'Samochód','tools':'Warsztat'}[k] }}</option>{% endfor %}</select></label>{% endmacro %}
{% macro itemform(i=None) %}<form method="post" enctype="multipart/form-data"><input type="hidden" name="action" value="{{'edit' if i else 'new'}}">{% if i %}<input type="hidden" name="iid" value="{{i.id}}">{% endif %}<label>Nazwa<input required name="name" value="{{i.name if i else form.get('name','')}}"></label><label>Zdjęcie<input type="file" name="photo" accept="image/*"></label>{% if ai_enabled and not i %}<button type="button" class="wide" onclick="recognize(this)">✦ Rozpoznaj zdjęcie AI</button><small>Kliknięcie oznacza zgodę na wysłanie zdjęcia do Google.</small><p class="ai-status" role="status"></p>{% endif %}<label>Kategoria<select name="category" onchange="if(this.value==='__new')inlineName(this,'category')"><option value="">Bez kategorii</option>{% for cat in cats %}<option {% if i and i.category==cat %}selected{% endif %}>{{cat}}</option>{% endfor %}<option value="__new">＋ Dodaj kategorię</option></select></label><datalist id="cats">{% for cat in cats %}<option>{{cat}}</option>{% endfor %}</datalist><label>Jednostka<input name="unit" value="{{i.unit if i else 'szt.'}}" list="units"></label><datalist id="units"><option>szt.</option><option>m</option><option>kg</option><option>kpl.</option></datalist>{% if not i %}<label>Ilość<input name="qty" type="number" step="any" min="0.000001" value="1" required></label><label>Lokalizacja<select name="dest" onchange="this.form.querySelector('.newloc').hidden=this.value!=='new'">{{options(lid)}}<option value="new">＋ Dodaj nową lokalizację</option></select></label><div class="newloc" hidden>{{locfields()}}<button type="button" onclick="inlineLoc(this)">Dodaj i wybierz</button></div>{% endif %}<label>Tagi<input name="tags" value="{{i.tags if i else ''}}" placeholder="Tagi oddzielone przecinkiem"></label><input list="taglist" placeholder="Wyszukaj lub wpisz nowy tag" class="tagentry"><datalist id="taglist">{% for t in tags %}<option value="{{t}}">{% endfor %}</datalist><button type="button" onclick="addTag(this)">＋ Dodaj tag</button><label>Notatki<textarea name="note">{{i.note if i else ''}}</textarea></label><label style="display:flex;align-items:center;gap:8px"><input type="checkbox" name="service_shared" value="1" {% if i and i.service_shared %}checked{% endif %}> Udostępnij w Serwisowniku</label><small>Udostępnia nazwę, stan i lokalizacje przez API GTJ.</small><button class="wide">Zapisz</button></form>{% endmacro %}
{% macro operation(i,action,src=None,dest=None) %}<form method="post"><input type="hidden" name="action" value="{{action}}"><input type="hidden" name="iid" value="{{i.id}}">{% if action!='increase' %}<label>Z lokalizacji<select name="src">{% for s in stocks if s.item==i.id %}{% for l in locs if l.id==s.loc %}<option value="{{l.id}}" {% if src==l.id %}selected{% endif %}>{{l.path}} ({{'%g'|format(s.qty)}})</option>{% endfor %}{% endfor %}</select></label>{% endif %}{% if action!='decrease' %}<label>Do lokalizacji<select name="dest">{{options(dest)}}</select></label>{% endif %}<label>Ilość<input type="number" name="qty" min="0.000001" step="any" value="1" required></label><button>{{ {'move':'Przenieś','increase':'Zwiększ zapas','decrease':'Zmniejsz zapas'}[action] }}</button></form>{% endmacro %}
<h1>Gdzie to jest?</h1><nav>{% for k,n in [('items','Przedmioty'),('locations','Lokalizacje'),('categories','Kategorie'),('history','Historia'),('qr','Etykiety QR'),('tags','Tagi'),('ai','AI')] %}<a class="btn {{'active' if tab==k else ''}}" href="./?tab={{k}}">{{n}}</a>{% endfor %}</nav><a class="btn wide" href="./?tab=scan">Skanuj QR</a>{% if error %}<p class="error">{{error}}</p>{% endif %}
{% if tab=='items' and not iid %}<details {% if error %}open{% endif %}><summary class="btn wide">＋ Dodaj przedmiot</summary>{{itemform()}}</details><input placeholder="Szukaj przedmiotu, miejsca, tagu…" class="text-search"><small class="text-search-status" role="status"></small>{% if ai_enabled %}<details><summary class="btn outline wide">📷 Szukaj ze zdjęcia AI</summary><label>Zdjęcie<input id="searchphoto" type="file" accept="image/*"></label><small>Zdjęcie zostanie wysłane do Google po kliknięciu. Dopasowanie odbywa się lokalnie.</small><button type="button" class="wide" onclick="searchAI(this)">Znajdź podobne</button><p id="searchstatus" role="status"></p><div id="searchresults"></div></details>{% endif %}{% for i in items %}<article class="searchable inventory-card" data-search="{{i.name}} {{i.category}} {{i.tags}} {{i.note}} {% for s in stocks if s.item==i.id %}{% for l in locs if l.id==s.loc %}{{l.path}} {% endfor %}{% endfor %}"><a href="./?item={{i.id}}"><div class="card-title"><b>{{i.name}}</b><span>{{'%g'|format(stocks|selectattr('item','equalto',i.id)|sum(attribute='qty'))}} {{i.unit}}</span></div>{% if i.photo %}<img src="photo/{{i.photo}}">{% else %}<span class="fallback-icon" aria-hidden="true">▣</span>{% endif %}<small>{{i.category}}</small>{% if i.service_shared %}<small class="shared"> · Serwisownik</small>{% endif %}<br>{% for s in stocks if s.item==i.id %}{% for l in locs if l.id==s.loc %}<div><small>{{l.symbol}} {{l.path}} · {{'%g'|format(s.qty)}}</small></div>{% endfor %}{% endfor %}</a></article>{% endfor %}
{% elif tab=='items' %}{% for i in items if i.id==iid %}<div class="item-head">{% if i.photo %}<img src="photo/{{i.photo}}">{% else %}<span class="fallback-icon">▣</span>{% endif %}<div><h2>{{i.name}}</h2><small>{{i.category}}</small><p><b>Łącznie: {{'%g'|format(stocks|selectattr('item','equalto',i.id)|sum(attribute='qty'))}} {{i.unit}}</b></p></div></div>{% if i.note %}<p>{{i.note}}</p>{% endif %}<div class="item-tabs"><div data-item-panel="Lokalizacje"><b>Lokalizacje</b>{% for s in stocks if s.item==iid %}{% for l in locs if l.id==s.loc %}<article class="stock-card"><div class="row"><a href="./?tab=locations&loc={{l.id}}">{{l.symbol}} {{l.path}}</a><strong>{{'%g'|format(s.qty)}} {{i.unit}}</strong></div><details><summary>↔ Przenieś</summary>{{operation(i,'move',l.id)}}</details></article>{% endfor %}{% endfor %}</div>{% for a,t in [('increase','Dodaj zapas'),('decrease','Rozchód')] %}<details><summary>{{t}}</summary>{{operation(i,a)}}</details>{% endfor %}<details><summary>Przenieś</summary>{{operation(i,'move')}}</details><details><summary>Edytuj</summary>{{itemform(i)}}<form method="post" onsubmit="return confirm('Usunąć przedmiot i jego zapas?')"><input type="hidden" name="action" value="delete"><input type="hidden" name="iid" value="{{i.id}}"><button class="danger" title="Usuń przedmiot">🗑 Usuń</button></form></details></div>{% endfor %}
{% elif tab=='locations' %}{% for l in locs if l.id==lid %}<h2>{{l.symbol}} {{l.path}}</h2>{% for r in qrs if r.loc==l.id %}<p>{{r.code}}</p>{% endfor %}<details><summary>Wszystkie przedmioty w podlokalizacjach</summary><input placeholder="Szukaj tutaj" class="text-search"><small class="text-search-status" role="status"></small>{% for s in stocks if s.loc in descendants %}{% for i in items if i.id==s.item %}<article class="searchable" data-search="{{i.name}} {{i.tags}}"><a href="./?item={{i.id}}">{{i.name}} · {{s.qty}} {{i.unit}}</a>{% for l in locs if l.id==s.loc %}<div>{{l.path}}</div>{% endfor %}</article>{% endfor %}{% endfor %}</details><a href="./?tab=locations{% if l.parent %}&loc={{l.parent}}{% endif %}">← Wyżej</a><details><summary>Edytuj / przenieś lokalizację</summary><form method="post"><input type="hidden" name="action" value="editloc"><input type="hidden" name="lid" value="{{l.id}}">{{locfields(l)}}<button>Zapisz</button></form></details><details><summary class="btn wide">＋ Dodaj nowy przedmiot</summary>{{itemform()}}</details><details><summary class="btn wide">＋ Dodaj istniejący</summary><input placeholder="Szukaj…" class="text-search"><small class="text-search-status" role="status"></small>{% for i in items %}<details class="searchable" data-search="{{i.name}} {{i.tags}}"><summary>{{i.name}}</summary>{{operation(i,'move',None,lid)}}{{operation(i,'increase',None,lid)}}</details>{% endfor %}</details>{% endfor %}<details><summary>＋ Dodaj lokalizację</summary><form method="post"><input type="hidden" name="action" value="location">{{locfields()}}<button>Dodaj</button></form></details>{% for l in locs if l.parent==lid %}<article><a href="./?tab=locations&loc={{l.id}}"><span class="symbol">{{l.symbol}}</span>{{l.name}} →</a></article>{% endfor %}{% for s in stocks if s.loc==lid %}{% for i in items if i.id==s.item %}<article><a href="./?item={{i.id}}">{{i.name}} · {{'%g'|format(s.qty)}} {{i.unit}}</a>{% for loan in loans if loan.item==i.id and loan.loc==s.loc %}<p>Pożyczono: {{loan.stamp[:10]}} · {{loan.qty}} {{i.unit}}</p>{% endfor %}</article>{% endfor %}{% endfor %}
{% elif tab=='qr' %}<h2>Etykiety QR</h2><form method="post"><input type="hidden" name="action" value="qrgen"><label>Liczba etykiet<input type="number" name="count" value="24" min="1" max="240"></label><button>Generuj</button></form><a class="btn" href="labels.pdf">Drukuj wolne etykiety A4</a>{% for r in qrs %}<article><b>{{r.code}}</b> {% for l in locs if l.id==r.loc %}{{l.path}}{% endfor %}{% if r.loc %}<form method="post"><input type="hidden" name="action" value="qrunlink"><input type="hidden" name="code" value="{{r.code}}"><button>Odepnij</button></form>{% else %}<a href="./?tab=scan&code={{r.code}}">Przypisz</a>{% endif %}</article>{% endfor %}
{% elif tab=='scan' %}<h2>Skanuj QR</h2><form method="get"><input type="hidden" name="tab" value="scan"><input name="code" placeholder="GTJ-0001" value="{{code}}"><button>Otwórz</button></form><button onclick="scanQR()">Włącz aparat</button><video id="camera" playsinline hidden style="width:100%"></video><p id="scanstatus"></p>{% if qrrow %}<form method="post"><input type="hidden" name="action" value="qrassign"><input type="hidden" name="code" value="{{code}}"><select name="dest" onchange="this.form.querySelector('.newloc').hidden=this.value!=='new'">{{options()}}<option value="new">Utwórz lokalizację</option></select><div class="newloc" hidden>{{locfields()}}</div><button>Przypisz {{code}}</button></form>{% elif code %}<p>Kod nierozpoznany</p>{% endif %}
{% elif tab=='ai' %}<h2>Rozpoznawanie AI</h2><article><b>{{'Włączone' if ai_enabled else 'Wyłączone'}}</b><p>Model: {{ai_model}}</p><p>Zapytania dzisiaj: {{ai_usage.calls}} / {{ai_limit}}</p><p>Zdjęcia dzisiaj: {{ai_usage.photos}} · miesiąc: {{ai_usage.monthly_photos}}</p><p>Tokeny dzisiaj: {{ai_usage.daily_tokens}} · miesiąc: {{ai_usage.monthly_tokens}}</p><small>Liczniki lokalne GTJ, nie obejmują innych klientów API. Nieudane próby również liczą się do limitu zapytań.</small><p>Klucz, model i limit ustaw w konfiguracji dodatku Home Assistant. Zdjęcia są wysyłane do Google tylko na żądanie.</p><button type="button" onclick="testAI(this)" {% if not ai_enabled %}disabled{% endif %}>Testuj połączenie</button><p class="ai-status" role="status"></p></article>{% elif tab=='tags' %}<h2>Tagi</h2><form method="post"><input type="hidden" name="action" value="tag"><input name="name" required><button>Dodaj tag</button></form>{% for t in tags %}<article><a href="./?tab=items&q={{t|urlencode}}">{{t}}</a><form method="post"><input type="hidden" name="action" value="tag"><input type="hidden" name="old" value="{{t}}"><input name="name" value="{{t}}"><button name="op" value="rename">Zmień</button> <button class="danger" name="op" value="delete" onclick="return confirm('Usunąć kategorię?')">Usuń</button></form></article>{% endfor %}
{% elif tab=='categories' %}<form method="post"><input type="hidden" name="action" value="category"><input name="name" required placeholder="Nowa kategoria"><button>Dodaj kategorię</button></form>{% for cat in cats %}<details><summary>{{cat}} · {{items|selectattr('category','equalto',cat)|list|length}}</summary><form method="post"><input type="hidden" name="action" value="category"><input type="hidden" name="old" value="{{cat}}"><input name="name" value="{{cat}}"><button name="op" value="rename">Zmień</button> <button name="op" value="delete">Usuń</button></form>{% for i in items if i.category==cat %}<article><a href="./?item={{i.id}}">{{i.name}}</a></article>{% endfor %}</details>{% endfor %}{% else %}{% for h in hist %}<article><small>{{h.stamp}} UTC</small><br>{{h.description}}</article>{% endfor %}{% endif %}<script>function normalizeSearch(s){return String(s||'').toLocaleLowerCase('pl').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/ł/g,'l')}
function filterItems(input){let scope=input.closest('details')||document;let words=normalizeSearch(input.value).trim().split(/\s+/).filter(Boolean);let count=0;scope.querySelectorAll('.searchable').forEach(e=>{let hay=normalizeSearch(e.dataset.search);let match=words.every(w=>hay.includes(w));e.hidden=!match;if(match)count++});let status=input.nextElementSibling;if(status&&status.classList.contains('text-search-status'))status.textContent=words.length?'Wyniki: '+count:''}
document.addEventListener('input',e=>{if(e.target.matches('.text-search'))filterItems(e.target)});
async function postInline(data){let r=await fetch('inline',{method:'POST',body:new URLSearchParams(data)});if(!r.ok)throw Error('Nie udało się zapisać');return r.json()}
async function inlineName(el,kind){let n=prompt('Nazwa');if(!n){el.value='';return}try{let r=await postInline({kind,name:n});el.add(new Option(r.name,r.name,true,true),el.options.length-1)}catch(e){alert(e.message);el.value=''}}
async function inlineLoc(b){let f=b.form;try{let r=await postInline({kind:'loc',name:f.newloc.value,parent:f.parent.value,icon:f.icon.value});f.dest.add(new Option(r.name,r.id,true,true),f.dest.options.length-1);b.closest('.newloc').hidden=true}catch(e){alert(e.message)}}
async function addTag(b){let f=b.form,e=f.querySelector('.tagentry'),n=e.value.trim();if(!n)return;try{let r=await postInline({kind:'tag',name:n});let a=f.tags.value.split(',').map(x=>x.trim()).filter(Boolean);if(!a.some(x=>x.toLowerCase()===r.name.toLowerCase()))a.push(r.name);f.tags.value=a.join(', ');e.value='';let dl=f.querySelector('#taglist');dl.append(new Option(r.name,r.name))}catch(e){alert(e.message)}}
async function scanQR(){let status=document.getElementById('scanstatus');try{if(!window.BarcodeDetector)throw Error('Skaner niedostępny w tej przeglądarce. Wpisz numer etykiety.');let v=document.getElementById('camera');v.srcObject=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment'}});v.hidden=false;await v.play();let d=new BarcodeDetector({formats:['qr_code']});let timer=setInterval(async()=>{try{let a=await d.detect(v);if(a.length){clearInterval(timer);v.srcObject.getTracks().forEach(t=>t.stop());location.href='./?tab=scan&code='+encodeURIComponent(a[0].rawValue)}}catch(e){}},350)}catch(e){status.textContent=e.message}}
async function callAI(fd){let r=await fetch('ai',{method:'POST',body:fd});let j;try{j=await r.json()}catch(e){throw Error('Nieprawidłowa odpowiedź serwera HTTP '+r.status)}if(!r.ok)throw Error(j.error||'Błąd AI');return j}
async function testAI(b){let s=b.parentElement.querySelector('.ai-status');b.disabled=true;s.textContent='Testowanie…';try{let fd=new FormData();fd.append('test','1');let j=await callAI(fd);s.textContent='Połączenie działa. Tokeny: '+j.tokens}catch(e){s.textContent=e.message}finally{b.disabled=false}}
async function recognize(b){let f=b.form,s=f.querySelector('.ai-status'),file=f.elements.namedItem('photo').files[0];if(!file){s.textContent='Najpierw wybierz zdjęcie.';return}b.disabled=true;s.textContent='Rozpoznawanie…';try{let fd=new FormData();fd.append('photo',file);let j=await callAI(fd),d=j.data;if(f.elements.photo.files[0]!==file)throw Error('Zdjęcie zmieniono. Ponów rozpoznawanie.');f.elements.namedItem('name').value=d.name;let c=f.elements.category,n=d.category||'';if(n){let o=Array.from(c.options).find(x=>x.value.toLowerCase()===n.toLowerCase());if(!o){o=new Option(n,n);c.add(o,c.options.length-1)}c.value=o.value}f.elements.qty.value=d.quantity;f.elements.tags.value=(Array.isArray(d.tags)?d.tags:[]).join(', ');f.elements.note.value=[d.description,d.manufacturer?'Producent: '+d.manufacturer:'',d.model?'Model: '+d.model:''].filter(Boolean).join('\\n');s.textContent='Rozpoznano. Sprawdź dane i wybierz lokalizację przed zapisem. Tokeny: '+j.tokens}catch(e){s.textContent=e.message}finally{b.disabled=false}}
async function searchAI(b){let f=document.getElementById('searchphoto').files[0],s=document.getElementById('searchstatus'),out=document.getElementById('searchresults');if(!f){s.textContent='Wybierz zdjęcie.';return}b.disabled=true;s.textContent='Rozpoznawanie i wyszukiwanie…';out.replaceChildren();try{let fd=new FormData();fd.append('photo',f);fd.append('search','1');let j=await callAI(fd);s.textContent='Rozpoznano: '+j.data.name+' · Wyniki: '+j.matches.length+' · Tokeny: '+j.tokens;if(!j.matches.length){out.textContent='Brak podobnych przedmiotów w bazie.';return}for(let m of j.matches){let card=document.createElement('article');card.className='ai-match';let link=document.createElement('a');link.href='./?item='+encodeURIComponent(m.id);if(m.photo){let img=document.createElement('img');img.src='photo/'+encodeURIComponent(m.photo);link.append(img)}let title=document.createElement('b');title.textContent=m.name;link.append(title);let score=document.createElement('small');score.textContent='Dopasowanie: '+m.score+' pkt / 100';link.append(score);for(let l of m.locations){let line=document.createElement('small');line.textContent='⌖ '+l.path+' · '+l.qty+' '+m.unit;link.append(line)}card.append(link);out.append(card)}}catch(e){s.textContent=e.message}finally{b.disabled=false}}
let query=new URLSearchParams(location.search).get('q');if(query){let input=document.querySelector('.text-search');if(input){input.value=query;filterItems(input)}}
function makeTabs(panels,labels){if(!panels.length)return;const bar=document.createElement('div');bar.className='subtabs';panels[0].before(bar);const buttons=panels.map((p,i)=>{const b=document.createElement('button');b.type='button';b.textContent=labels[i];bar.append(b);return b});function show(i){panels.forEach((p,j)=>{p.hidden=i!==j;if(p.tagName==='DETAILS')p.open=i===j;buttons[j].classList.toggle('active',i===j);buttons[j].setAttribute('aria-pressed',String(i===j))})}buttons.forEach((b,i)=>b.onclick=()=>show(i));show(0)};document.querySelectorAll('.item-tabs').forEach(w=>{let p=Array.from(w.children);makeTabs(p,p.map(e=>e.dataset.itemPanel||e.querySelector('summary').textContent))});</script></html>'''
