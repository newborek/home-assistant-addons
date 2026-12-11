import os,sqlite3,uuid,re,io
from datetime import datetime
import qrcode
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from flask import jsonify,send_file
from flask import Flask,request,redirect,render_template_string,send_from_directory,abort
from flask import Blueprint, render_template
from core.database import DB
app=Blueprint('rzeczownik',__name__)
DATA=os.path.join(os.path.dirname(DB),'rzeczownik'); os.makedirs(DATA+'/photos',exist_ok=True)
ICONS={'house':'⌂','garage':'▤','attic':'△','fire':'♨','loan':'♧','box':'□','shelf':'▥','folder':'▱','person':'♙','car':'▰','tools':'⚒'}
def db():
 c=sqlite3.connect(DB,timeout=15);c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON');return c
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
 pdf.save();b.seek(0);return send_file(b,mimetype='application/pdf',download_name='Rzeczownik-etykiety.pdf')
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
     from PIL import Image, ImageOps
     try:
      with Image.open(upload.stream) as im:
       if im.width*im.height>40000000:raise ValueError('Zdjęcie jest za duże')
       im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((1200,1200))
       p=uuid.uuid4().hex+'.jpg';im.save(DATA+'/photos/'+p,format='JPEG',quality=85)
     except OSError:raise ValueError('Nieobsługiwane zdjęcie')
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
 return render_template('rzeczownik.html',cats=cats,tags=tags,qrs=qrs,loans=loans,code=code,qrrow=qrrow,descendants=descendants,locs=locs,items=items,stocks=stocks,hist=hist,icons=ICONS,tab=tab,lid=lid,iid=iid,error=error,form=f if error else {},ai_enabled=bool(ai_config().get('ai_enabled')),ai_model=ai_config().get('gemini_model','gemini-3.1-flash-lite'),ai_limit=ai_config().get('ai_daily_limit',450),ai_usage=ai_stats())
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


@app.before_request
def check_enabled():
 with db() as c:
  row=c.execute("SELECT enabled FROM modules WHERE slug='rzeczownik'").fetchone()
 if not row or not row[0]:abort(404)
