import sqlite3, os, datetime, calendar, json, urllib.request, threading, time
from flask import Flask, request, redirect, render_template_string, abort
from waitress import serve
app=Flask(__name__)
app.url_map.redirect_defaults=False

def ingress_root():
 prefix=request.headers.get('X-Ingress-Path','').rstrip('/')
 return prefix+'/' if prefix.startswith('/') and not prefix.startswith('//') else '/' 

@app.after_request
def log_request(response):
 if request.method=='POST':
  print(f'POST {request.path}: {response.status_code}',flush=True)
 return response

DB=os.environ.get('SERWIS_DB','/data/service.db')
def db():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
with db() as c:
 c.executescript('''CREATE TABLE IF NOT EXISTS device(id INTEGER PRIMARY KEY,name TEXT NOT NULL,unit TEXT NOT NULL DEFAULT '',reading REAL); CREATE TABLE IF NOT EXISTS task(id INTEGER PRIMARY KEY,device INTEGER REFERENCES device(id) ON DELETE CASCADE,name TEXT NOT NULL,months INTEGER DEFAULT 0,days INTEGER DEFAULT 0,usage REAL DEFAULT 0,last TEXT,baseline REAL,part TEXT,notes TEXT); CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY,task INTEGER REFERENCES task(id) ON DELETE CASCADE,date TEXT,reading REAL,cost REAL,notes TEXT); CREATE TABLE IF NOT EXISTS notices(task INTEGER,stage TEXT,date TEXT,PRIMARY KEY(task,stage,date));''')
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS category(id INTEGER PRIMARY KEY,name TEXT NOT NULL,color TEXT NOT NULL,icon TEXT NOT NULL DEFAULT "📁")')
 if 'category' not in [r['name'] for r in c.execute('PRAGMA table_info(device)')]:
  c.execute('ALTER TABLE device ADD COLUMN category INTEGER REFERENCES category(id) ON DELETE SET NULL')
  c.executemany('INSERT INTO category(name,color,icon) VALUES(?,?,?)',[('Motoryzacja','#2563eb','car'),('Uzdatnianie wody','#0891b2','water'),('Instalacje domowe','#9333ea','home')])
with db() as c:
 if 'icon' not in [r['name'] for r in c.execute('PRAGMA table_info(device)')]:
  c.execute("ALTER TABLE device ADD COLUMN icon TEXT NOT NULL DEFAULT ''")
with db() as c:
 c.execute("CREATE TABLE IF NOT EXISTS todo(id INTEGER PRIMARY KEY,device INTEGER NOT NULL REFERENCES device(id) ON DELETE CASCADE,name TEXT NOT NULL,notes TEXT,due TEXT,priority TEXT NOT NULL DEFAULT 'normal',done TEXT)")
with db() as c:
 c.executescript("""CREATE TABLE IF NOT EXISTS product(id INTEGER PRIMARY KEY,name TEXT NOT NULL,qty REAL NOT NULL DEFAULT 0,unit TEXT NOT NULL DEFAULT 'szt.',minimum REAL NOT NULL DEFAULT 0,location TEXT,part TEXT,link TEXT); CREATE TABLE IF NOT EXISTS material(task INTEGER REFERENCES task(id) ON DELETE CASCADE,product INTEGER REFERENCES product(id) ON DELETE RESTRICT,qty REAL NOT NULL CHECK(qty>0),PRIMARY KEY(task,product));""")
DEFAULTS={'notify':'notify.notify','timezone':'Europe/Warsaw','days':14,'km':500,'hours':10,'mon':True,'fri':True,'sun':True,'instant':True,'mon_day':0,'fri_day':4,'sun_day':6,'mon_time':'17:00','fri_time':'17:00','sun_time':'19:00'}
with db() as c:
 c.executescript("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT); CREATE TABLE IF NOT EXISTS sent(key TEXT PRIMARY KEY); CREATE TABLE IF NOT EXISTS overdue_seen(task INTEGER PRIMARY KEY REFERENCES task(id) ON DELETE CASCADE); CREATE TABLE IF NOT EXISTS snooze(task INTEGER PRIMARY KEY REFERENCES task(id) ON DELETE CASCADE,until_date TEXT);")
 if 'weekend' not in [r['name'] for r in c.execute('PRAGMA table_info(todo)')]:c.execute('ALTER TABLE todo ADD COLUMN weekend INTEGER DEFAULT 0')
def settings(c):
 return {**DEFAULTS,**{r['key']:json.loads(r['value']) for r in c.execute('SELECT * FROM settings')}}
def localnow(cfg):
 from zoneinfo import ZoneInfo
 return datetime.datetime.now(ZoneInfo(cfg['timezone']))
def plan(c,cfg,overdue=False):
 today=localnow(cfg).date(); selected=[]
 for t in c.execute('SELECT task.*,device.name AS device_name,device.reading,device.unit FROM task JOIN device ON device.id=task.device ORDER BY device.id,task.id'):
  limits=[]
  if t['last'] and (t['months'] or t['days']):
   start=datetime.date.fromisoformat(t['last']); m=start.month-1+t['months']; y=start.year+m//12; m=m%12+1
   due=start.replace(year=y,month=m,day=min(start.day,calendar.monthrange(y,m)[1]))+datetime.timedelta(days=t['days']); limits.append(((due-today).days,cfg['days'],'dni'))
  if t['usage'] and t['baseline'] is not None and t['reading'] is not None:limits.append((t['baseline']+t['usage']-t['reading'],cfg['km'] if t['unit']=='km' else cfg['hours'],t['unit']))
  if any(v<=(0 if overdue else threshold) for v,threshold,u in limits):
   if overdue and c.execute('SELECT 1 FROM snooze WHERE task=? AND until_date>?',(t['id'],today.isoformat())).fetchone():continue
   selected.append((t,', '.join(f'{abs(v):g} {u} '+('po terminie' if v<0 else 'pozostało' if v>0 else '— termin') for v,_,u in limits)))
 return selected
def shopping(c,selected):
 needs={}
 for t,_ in selected:
  for m in c.execute('SELECT product.*,material.qty AS required FROM material JOIN product ON product.id=material.product WHERE task=?',(t['id'],)):
   needs[m['id']]=needs.get(m['id'],0)+m['required']
 result=[]
 for p in c.execute('SELECT * FROM product ORDER BY name'):
  next_need=c.execute('SELECT COALESCE(MAX(qty),0) FROM material WHERE product=?',(p['id'],)).fetchone()[0]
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
  cfg=settings(c); now=localnow(cfg); today=now.date().isoformat(); due=plan(c,cfg,True); upcoming=plan(c,cfg); buys=shopping(c,upcoming)
  todos=c.execute('SELECT todo.name,device.name AS device_name FROM todo JOIN device ON device.id=todo.device WHERE done IS NULL AND weekend=1').fetchall()
  for key,title,items in [('mon','Plan i zakupy',upcoming),('fri','Plan na weekend',upcoming),('sun','Zaległości serwisowe',due)]:
   stamp=key+today
   if not cfg[key] or now.weekday()!=cfg[key+'_day'] or now.strftime('%H:%M')<cfg[key+'_time'] or c.execute('SELECT 1 FROM sent WHERE key=?',(stamp,)).fetchone():continue
   lines=[f"• {t['device_name']} – {t['name']} ({label})" for t,label in items]
   if key!='sun':
    lines += [f"• {q['device_name']} – {q['name']}" for q in todos]
    if buys:lines+=['Do kupienia:']+[f"• {n:g} {p['unit']} – {p['name']}" for p,n in buys]
    if key=='fri':
     for t,_ in items:
      mats=c.execute('SELECT product.*,material.qty AS required FROM material JOIN product ON product.id=material.product WHERE task=?',(t['id'],)).fetchall()
      lines += [f"  {t['name']}: {m['name']} – "+('brak' if m['qty']<m['required'] else m['location'] or 'lokalizacja nieznana') for m in mats]
   if lines:notify(cfg,'Serwisownik – '+title,'\n'.join(lines))
   c.execute('INSERT INTO sent VALUES(?)',(stamp,));c.commit()
  active={t['id'] for t,_ in plan(c,cfg,True)}
  # Keep seen entries during snooze; reset only when task is no longer due.
  for r in c.execute('SELECT task FROM overdue_seen').fetchall():
   if r['task'] not in active and not c.execute('SELECT 1 FROM snooze WHERE task=? AND until_date>?',(r['task'],today)).fetchone():c.execute('DELETE FROM overdue_seen WHERE task=?',(r['task'],))
  fresh=[(t,l) for t,l in due if not c.execute('SELECT 1 FROM overdue_seen WHERE task=?',(t['id'],)).fetchone()]
  if cfg['instant'] and fresh:
   notify(cfg,'Serwisownik – przekroczony termin','\n'.join(f"• {t['device_name']} – {t['name']} ({l})" for t,l in fresh));c.executemany('INSERT OR IGNORE INTO overdue_seen VALUES(?)',[(t['id'],) for t,l in fresh])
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
HTML='''<!doctype html><html lang="pl"><meta charset="utf-8"><base href="{{ ingress_root }}"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Serwisownik</title><style>:root{color-scheme:light dark}body{font:16px system-ui;max-width:900px;margin:auto;padding:16px}button,input,select,textarea{font:inherit;padding:9px;border:1px solid #8886;border-radius:8px;max-width:100%;box-sizing:border-box}button{cursor:pointer}a{color:#168ac0}article,section{border:1px solid #8885;border-radius:12px;padding:14px;margin:12px 0}summary{cursor:pointer;font-weight:600}form{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0;align-items:end}label{display:grid;gap:4px;font-size:13px}h1,h2,h3{margin:8px 0}.bar{height:7px;background:#8883;border-radius:8px;overflow:hidden}.bar i{display:block;height:100%}.red{color:#dc2626}.amber{color:#b77900}.green{color:#16934b}.gray{color:#888}.primary{background:#168ac0;color:white;border:0}small{opacity:.8}.device>summary{display:flex;align-items:center;gap:12px;list-style:none;padding:4px 0}.device>summary::-webkit-details-marker{display:none}.device>summary .info{flex:1}.device>summary small{display:block;font-weight:400}.dot{width:12px;height:12px;border-radius:50%;background:currentColor}.arrow{transition:transform .15s}.device[open]>summary .arrow{transform:rotate(180deg)}.device[open]>summary{border-bottom:1px solid #8885;padding-bottom:12px;margin-bottom:12px}.group>summary{padding:10px;border-left:5px solid var(--cat);border-radius:6px}.group>article{border-left:4px solid var(--cat)}.filters{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0;align-items:end} [hidden]{display:none!important} .mono{width:24px;height:24px;vertical-align:middle;flex-shrink:0;margin-right:5px}.group>summary .mono{color:inherit}.todoitem{border-bottom:1px solid #8885;padding:10px 0}.todoitem p{white-space:pre-wrap}.todo,.todo h3,.todo summary,.todo label,.todo input,.todo button{font-size:16px}.todo h3{font-weight:600}.checkrow{display:flex;align-items:center;gap:8px;justify-content:space-between;padding:4px 0}.checkrow>form{flex:1;margin:0}.checkrow label{display:flex;align-items:center;gap:10px;cursor:pointer;font-weight:400}.checkrow input[type=checkbox]{width:19px;height:19px;flex-shrink:0;accent-color:#168ac0}.checkrow span,.checkrow s{white-space:pre-wrap;overflow-wrap:anywhere;min-width:0}.checkrow details summary{list-style:none;padding:4px 8px}.todoadd{flex-wrap:nowrap}.todoadd input{flex:1;min-width:0}.completed{margin-top:12px}.completed .checkrow>form{flex:0 0 auto}.completed s{opacity:.7}.todo button{padding:5px 9px}.primary{background:#C27824;color:#111}.nav{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:16px 0}.nav button{display:grid;justify-items:center;gap:6px;background:#8883;color:inherit;font-weight:600}.nav button.active{background:#C27824;color:#111}.nav .mono{margin:0}.device>summary{background:#e5e5e5;margin:-14px;padding:14px;border-radius:11px}.device[open]>summary{margin:-14px -14px 14px;padding:14px;border-radius:11px 11px 0 0}.checkrow input[type=checkbox]{accent-color:#C27824}@media(prefers-color-scheme:dark){.device>summary{background:#303030}} .addbutton{display:block;background:#C27824;color:#111;text-align:center;padding:13px;border-radius:8px;font-weight:700;margin:10px 0;list-style:none}.addbutton::-webkit-details-marker{display:none}.sortrow,.deviceactions{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}.deviceactions form{margin:0}.deviceactions details{flex:1}.reading,.servicecard{background:#8881;border-radius:10px;padding:12px}.reading strong{display:block;font-size:24px;margin-top:5px}.servicecard>details>summary{display:flex;align-items:center;gap:10px;list-style:none}.servicecard summary small{display:block;font-weight:400}.servicecard summary .arrow{margin-left:auto}.filterbox{margin:12px 0}.todo>details>summary{padding:5px 0}.dot{display:inline-block;flex-shrink:0}@media(prefers-color-scheme:dark){.red{color:#f87171}.amber{color:#fbbf24}.green{color:#4ade80}}  .deviceactions{position:relative;display:grid;grid-template-columns:1fr auto auto;gap:6px;margin:0 0 12px}.deviceactions>small{font-size:14px}.deviceactions>details{display:contents}.deviceactions>details>form{grid-column:1/-1;grid-row:2}.deviceactions>form{grid-column:3;grid-row:1}.deviceactions>details>summary{grid-column:2;grid-row:1}.iconbtn{display:inline-flex;align-items:center;justify-content:center;list-style:none;background:transparent;border:0;color:inherit;opacity:.8;padding:6px;min-width:32px;min-height:32px;box-sizing:border-box;cursor:pointer}.iconbtn::-webkit-details-marker{display:none}.reading{background:#eaeaea;padding:14px;border:0;border-radius:9px}.readingrow{display:flex;align-items:center;justify-content:space-between;gap:8px}.reading strong{font-size:28px;line-height:1.2;font-weight:700}.meteredit{border:1px solid #8884;border-radius:8px}.serviceheading{display:grid;grid-template-columns:1fr auto;align-items:center;gap:8px;margin:14px 0 10px}.serviceheading h3{font-size:16px;margin:0}.serviceadd{display:contents}.serviceadd>summary{grid-column:2;grid-row:1;margin:0;padding:10px 12px;white-space:nowrap}.serviceadd>form{grid-column:1/-1;grid-row:2}.servicecard{border:0;background:#eaeaea;margin:10px 0;padding:14px 12px;border-radius:9px}.servicecard>details>summary{gap:10px;font-size:16px;line-height:1.35}.servicecard>details>summary>span:nth-child(2){flex:1;min-width:0}.servicecard summary small{font-size:14px;margin-top:5px;opacity:1}.servicecard>details>summary .dot{width:10px;height:10px}.servicecard>details>summary .arrow,.device>summary .arrow{font-size:0;width:8px;height:8px;border-right:2px solid currentColor;border-bottom:2px solid currentColor;transform:rotate(45deg);margin:0 4px 4px 0}.servicecard>details[open]>summary .arrow,.device[open]>summary .arrow{transform:rotate(225deg);margin-bottom:0}.servicecard>details[open]>.bar{margin-top:12px}.todo{border:0;border-top:1px solid #8884;border-radius:0;padding:14px 0 0;margin:20px 0 0}.todo>details>summary{display:flex;align-items:center;gap:8px;list-style:none;font-weight:700}.todo>details>summary::-webkit-details-marker{display:none}.todo>details>summary:after{content:'';width:7px;height:7px;border-right:2px solid currentColor;border-bottom:2px solid currentColor;transform:rotate(45deg);margin-left:auto}.todo>details[open]>summary:after{transform:rotate(225deg)}.todoadd{flex-wrap:wrap}.todoadd input{flex:1 1 100%}.todoadd button{width:100%;background:transparent;color:#a76518;border:1px solid #C27824;padding:9px}.completed>summary{font-size:14px;opacity:.8}.device>summary .info{font-size:18px}.device>summary small{font-size:13px;margin-top:3px}@media(prefers-color-scheme:dark){.reading,.servicecard{background:#242424}.todoadd button{color:#e0a455}.red{color:#ef6666}.amber{color:#e5a33b}.green{color:#36a269}} .serviceadd>summary.addbutton{background:transparent;color:#a76518;border:1px solid #C27824;font-weight:600}@media(prefers-color-scheme:dark){.serviceadd>summary.addbutton{color:#e0a455}} .gtj-panel{margin:12px 0}.gtj-card{border:1px solid #23854D;padding:10px;margin:8px 0;border-radius:8px}.gtj-card p{margin:6px 0}.gtj-panel form{align-items:end} :root{--card-head:light-dark(#e5e7eb,#303030)}[hidden]{display:none!important}.card-title{display:flex;align-items:center;justify-content:space-between;gap:8px;background:var(--card-head);padding:12px;border-radius:10px 10px 0 0;font-weight:700;font-size:18px}.card-title b{text-transform:uppercase;overflow-wrap:anywhere}.subtabs{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0}.subtabs button{flex:1 1 auto;border:1px solid var(--accent);background:transparent;color:inherit;padding:9px;border-radius:8px}.subtabs button.active{background:var(--accent);color:white}.danger,button[value=delete],button[value=remove_location]{background:transparent!important;color:#dc4545!important;border:1px solid #dc4545!important}:root{--accent:#C27824}.nav button{background:transparent;border:1px solid var(--accent)}.nav button.active{background:var(--accent);color:#111}.servicecard{border:1px solid #8886;background:transparent}.servicecard>details>summary{background:var(--card-head);margin:-14px -12px 0;padding:14px 12px;border-radius:9px}.servicecard>details[open]>summary{border-radius:9px 9px 0 0}.servicecard>details>summary>span:nth-child(2){font-size:20px;font-weight:700;text-transform:uppercase}.servicecard summary small{text-transform:none}.servicecard>details>details>summary{display:none}.device>summary>span:first-child .mono{width:55px;height:55px}.servicecard .subtabs button.active{color:#111}.servicecard .subtabs button{font-size:14px}</style><h1>{{icon_svg("wrench")}} Serwisownik</h1><nav class="nav">{% for key,label,ico in [('devices','Urządzenia','car'),('stock','Magazyn','folder'),('settings','Ustawienia','wrench')] %}<button type="button" data-tab="{{key}}">{{icon_svg(ico)}}{{label}}</button>{% endfor %}</nav><div data-panel="stock" hidden><h2>Magazyn części ({{products|length}})</h2><details><summary>Lista zakupów ({{buys|length}})</summary>{% for p,n in buys %}<p>{{'%g'|format(n)}} {{p.unit}} – {{p.name}} · {{p.location or ''}}</p>{% else %}<p>Brak zakupów.</p>{% endfor %}</details><input id="stocksearch" placeholder="Szukaj części lub lokalizacji…" oninput="document.querySelectorAll('[data-stock]').forEach(e=>e.hidden=!e.dataset.stock.toLowerCase().includes(this.value.toLowerCase()))"><details><summary class="addbutton">＋ Dodaj produkt</summary><form method="post" action="product"><label>Nazwa<input name="name" required></label><label>Ilość<input name="qty" type="number" min="0" step="any" value="0" required></label><label>Jednostka<input name="unit" value="szt." required></label><label>Minimalny zapas<input name="minimum" type="number" min="0" step="any" value="0"></label><label>Lokalizacja<input name="location" list="locations"></label><label>Numer katalogowy<input name="part"></label><label>Link do zakupu<input name="link"></label><button class="primary">Dodaj produkt</button></form></details><datalist id="locations">{% for loc in locations %}<option value="{{loc}}">{% endfor %}</datalist>{% for p in products %}<section data-stock="{{p.name}} {{p.location or ''}} {{p.part or ''}}"><div class="checkrow"><span>{{p.name}}<br><small>{{p.location or 'Brak lokalizacji'}}</small></span><strong class="{{'red' if p.qty==0 else 'amber' if p.qty<p.minimum else 'green'}}">{{'%g'|format(p.qty)}} {{p.unit}}</strong></div><form method="post" action="stock/{{p.id}}"><label>Zmień stan o<input name="delta" type="number" step="any" required placeholder="np. 3 lub -1"></label><button>Zapisz</button></form><details><summary>Edytuj</summary><form method="post" action="product/{{p.id}}">{% for k,l in [('name','Nazwa'),('qty','Ilość'),('unit','Jednostka'),('minimum','Minimalny zapas'),('location','Lokalizacja'),('part','Numer katalogowy'),('link','Link do zakupu')] %}<label>{{l}}<input name="{{k}}" value="{{p[k] if p[k] is not none else ''}}" {% if k in ['qty','minimum'] %}type="number" min="0" step="any"{% endif %}></label>{% endfor %}<button>Zapisz</button><button formaction="product/delete/{{p.id}}" onclick="return confirm('Usunąć produkt?')">Usuń</button></form></details></section>{% endfor %}</div><div data-panel="devices"><p>{{ counts[0] }} po terminie · {{ counts[1] }} wkrótce</p><details><summary class="addbutton">＋ Dodaj urządzenie</summary><form method="post" action="device"><label>Nazwa<input name="name" required></label><label>Licznik<select name="unit"><option value="">Brak</option><option>km</option><option>mth</option></select></label><label>Stan licznika<input name="reading" type="number" min="0" step="any"></label><label>Kategoria<select name="category"><option value="">Bez kategorii</option>{% for cat in categories %}<option value="{{cat.id}}" {% if d is defined and d.category==cat.id %}selected{% endif %}>{{cat.name}}</option>{% endfor %}</select></label><label>Ikona urządzenia<select name="icon"><option value="">Domyślna kategorii</option>{% for key,label in icon_labels.items() %}<option value="{{key}}" {% if d is defined and d.icon==key %}selected{% endif %}>{{label}}</option>{% endfor %}</select></label><button class="primary">Dodaj</button></form></details></div><div data-panel="settings" hidden><details><summary>＋ Dodaj kategorię / zarządzaj</summary><form method="post" action="category"><label>Nazwa<input name="name" required></label><label>Kolor<input type="color" name="color" value="#2563eb"></label><label>Ikona<select name="icon">{% for key,label in icon_labels.items() %}<option value="{{key}}">{{label}}</option>{% endfor %}</select></label><button>Dodaj</button></form>{% for cat in categories %}<form method="post" action="category/{{cat.id}}"><label>Nazwa<input name="name" value="{{cat.name}}" required></label><label>Kolor<input type="color" name="color" value="{{cat.color}}"></label><label>Ikona<select name="icon">{% for key,label in icon_labels.items() %}<option value="{{key}}" {% if key==icon_key(cat.icon) %}selected{% endif %}>{{label}}</option>{% endfor %}</select></label><button>Zapisz</button><button formaction="category/delete/{{cat.id}}" onclick="return confirm('Usunąć kategorię? Urządzenia pozostaną.')">Usuń</button></form>{% endfor %}</details><section><h2>Integracja GTJ</h2><p>{{'Włączona' if gtj_enabled else 'Wyłączona – skonfiguruj opcje dodatku HA'}}</p>{% if gtj_enabled %}<button type="button" onclick="gtjTest(this)">Test połączenia</button><p class="gtj-status" role="status"></p>{% endif %}</section><section><h2>Powiadomienia</h2><form method="post" action="settings"><label>Usługa HA<input name="notify" value="{{cfg.notify}}" required></label><label>Strefa czasowa<input name="timezone" value="{{cfg.timezone}}" required></label>{% for key,label in [('mon','Plan i zakupy'),('fri','Weekend'),('sun','Zaległości')] %}<label><input type="checkbox" name="{{key}}" {% if cfg[key] %}checked{% endif %}>{{label}}</label><label>Dzień<select name="{{key}}_day">{% for day in ['Poniedziałek','Wtorek','Środa','Czwartek','Piątek','Sobota','Niedziela'] %}<option value="{{loop.index0}}" {% if cfg[key+'_day']==loop.index0 %}selected{% endif %}>{{day}}</option>{% endfor %}</select></label><label>Godzina<input type="time" name="{{key}}_time" value="{{cfg[key+'_time']}}" required></label>{% endfor %}<label><input type="checkbox" name="instant" {% if cfg.instant %}checked{% endif %}>Nowe zaległości</label>{% for key,label in [('days','Dni'),('km','Kilometry'),('hours','Motogodziny')] %}<label>{{label}} do terminu<input type="number" min="0" name="{{key}}" value="{{cfg[key]}}" required></label>{% endfor %}<button class="primary">Zapisz</button></form><form method="post" action="testnotify"><button>Test powiadomienia</button></form></section></div><div data-panel="devices"><div class="sortrow"><label>Sortowanie<select id="sortdevices"><option value="urgent">Według pilności</option><option value="name">Alfabetycznie A–Z</option><option value="category">Według kategorii</option><option value="todo">Liczba otwartych zadań</option></select></label><small id="filtercount" aria-live="polite"></small></div><details class="filterbox"><summary>Filtry</summary><div class="filters"><label>Kategoria<select id="catfilter"><option value="all">Wszystkie kategorie</option>{% for cat in groups %}<option value="{{cat.id or 0}}">{{cat.name}}</option>{% endfor %}</select></label><label>Stan serwisu<select id="statefilter"><option value="all">Wszystkie stany</option><option value="red">Po terminie</option><option value="amber">Wkrótce</option><option value="green">W normie</option><option value="gray">Brak danych</option></select></label><label>Zadania<select id="todofilter"><option value="all">Wszystkie</option><option value="open">Ma zadania do zrobienia</option></select></label><button type="button" id="resetfilters">Wyczyść</button></div></details><div id="devicelist">{% for d in devices %}{% set cat=category_map.get(d.category,category_map[none]) %}<article data-name="{{d.name}}" data-catname="{{cat.name}}" data-category="{{d.category or 0}}" data-todo="{{open_counts[d.id]}}"><details class="device" data-device="{{d.id}}"><summary><span style="color:{{cat.color}}">{{icon_svg(d.icon or cat.icon)}}</span><span class="info">{{d.name}}<small>Liczba czynności: {{tasks[d.id]|length}} · Do zrobienia: {{open_counts[d.id]}}</small></span><span class="dot {{ 'red' if 'red' in tasks[d.id]|map(attribute='1.0')|list else 'amber' if 'amber' in tasks[d.id]|map(attribute='1.0')|list else 'gray' if not tasks[d.id] or 'gray' in tasks[d.id]|map(attribute='1.0')|list else 'green' }}"></span><span class="arrow">⌄</span></summary><div class="deviceactions"><small>{{cat.name}}</small><details class="deviceedit"><summary class="iconbtn" aria-label="Edytuj urządzenie" title="Edytuj urządzenie"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m15 5 4 4M4 20l4-1L20 7a2.8 2.8 0 0 0-4-4L4 15z"/></svg></summary><form method="post" action="device/{{d.id}}"><label>Nazwa<input name="name" value="{{d.name}}" required></label><label>Licznik<select name="unit">{% for u in ['', 'km','mth'] %}<option value="{{u}}" {% if u==d.unit %}selected{% endif %}>{{u or 'Brak'}}</option>{% endfor %}</select></label><label>Stan<input name="reading" type="number" min="0" step="any" value="{{d.reading if d.reading is not none else ''}}"></label><label>Kategoria<select name="category"><option value="">Bez kategorii</option>{% for cat in categories %}<option value="{{cat.id}}" {% if d is defined and d.category==cat.id %}selected{% endif %}>{{cat.name}}</option>{% endfor %}</select></label><label>Ikona urządzenia<select name="icon"><option value="">Domyślna kategorii</option>{% for key,label in icon_labels.items() %}<option value="{{key}}" {% if d is defined and d.icon==key %}selected{% endif %}>{{label}}</option>{% endfor %}</select></label><button>Zapisz</button></form></details><form method="post" action="delete/device/{{d.id}}" onsubmit="return confirm('Usunąć urządzenie i całą historię?')"><button aria-label="Usuń urządzenie" title="Usuń urządzenie" class="iconbtn"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7"/></svg></button></form></div>{% if d.unit %}<div class="reading"><small>Aktualny stan licznika</small><div class="readingrow"><strong>{{ ("{:,.12g}".format(d.reading).replace(",", " ").replace(".", ",")) if d.reading is not none else "—" }} {{d.unit}}</strong><button type="button" class="iconbtn meteredit" aria-label="Edytuj stan licznika" onclick="const e=this.closest(\'details.device\').querySelector(\'.deviceedit\');e.open=true;e.querySelector(\'input[name=reading]\').focus()"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m15 5 4 4M4 20l4-1L20 7a2.8 2.8 0 0 0-4-4L4 15z"/></svg></button></div></div>{% endif %}<div class="serviceheading"><h3>Czynności serwisowe</h3><details class="serviceadd"><summary class="addbutton">＋ Dodaj</summary>{{ fields({},d,'add/'+d.id|string) }}</details></div>{% for t,s in tasks[d.id] %}<section class="servicecard"><details><summary><span class="dot {{s[0]}}"></span><span>{{t.name}}<small class="{{s[0]}}">{{s[2]}}</small></span><span class="arrow">⌄</span></summary><div class="bar"><i style="width:{{s[1]}}%;background:{{ {'red':'#dc2626','amber':'#eab308','green':'#16a34a','gray':'#888'}[s[0]] }}"></i></div>{% if s[0]=="red" %}<form method="post" action="snooze/{{t.id}}"><button>Odłóż przypomnienie o 7 dni</button></form>{% endif %}<small>Ostatnio: {{t.last or 'nie podano'}} · {{t.part or ''}}</small><details><summary>Materiały ({{materials[t.id]|length}}{% if materials[t.id]|selectattr('missing')|list %} · braki{% endif %})</summary>{% for m in materials[t.id] %}<div class="checkrow"><span class="{{'red' if m.missing else 'green'}}">{{'✗' if m.missing else '✓'}} {{m.name}}<br><small>Potrzeba {{'%g'|format(m.required)}} {{m.unit}} · Stan {{'%g'|format(m.qty)}} · {{m.location or 'Brak lokalizacji'}}</small></span><form method="post" action="material/delete/{{t.id}}/{{m.id}}"><button>×</button></form></div>{% endfor %}<form method="post" action="material/{{t.id}}"><label>Produkt<select name="product" required>{% for p in products %}<option value="{{p.id}}">{{p.name}} ({{p.unit}})</option>{% endfor %}</select></label><label>Ilość na serwis<input name="qty" type="number" min="0.001" step="any" value="1" required></label><button {% if not products %}disabled{% endif %}>Dodaj / zmień ilość</button></form></details>{% if gtj_enabled or gtj_counts.get(t.id,0) %}<details class="gtj-panel" data-task="{{t.id}}" ontoggle="if(this.open)gtjLoad(this)"><summary>📦 Części z GTJ ({{gtj_counts.get(t.id,0)}})</summary><small>Aktualne stany i lokalizacje, bez automatycznego rozchodu.</small><div class="gtj-linked"></div>{% if gtj_enabled %}<form method="post" action="gtj/link/{{t.id}}"><label>Szukaj części<input class="gtj-query" placeholder="Nazwa lub tag"></label><button type="button" onclick="gtjSearch(this.closest('.gtj-panel'),0)">Szukaj</button><label>Przedmiot<select name="uid" required></select></label><label>Ilość na serwis<input name="qty" type="number" min="0.001" step="any" value="1" required></label><button class="primary" disabled>Przypisz część</button><button type="button" class="gtj-next" hidden>Więcej</button></form>{% endif %}{% if gtj_enabled %}<details><summary>＋ Dodaj nową część do GTJ</summary><form method="post" action="gtj/create/{{t.id}}"><input type="hidden" name="operation_id" value="{{operation_id()}}"><label>Nazwa<input name="name" required></label><label>Jednostka<input name="unit" value="szt." required></label><label>Kategoria<input name="category" list="gtj-categories-{{t.id}}"><datalist id="gtj-categories-{{t.id}}"></datalist></label><label>Numer katalogowy / tagi<input name="tags"></label><label>Notatka<input name="note"></label><label>Stan początkowy<input name="quantity" type="number" min="0" step="any" value="1" required></label><label>Lokalizacja<select name="location" required></select></label><label>Potrzeba na serwis<input name="required" type="number" min="0.001" step="any" value="1" required></label><button type="button" onclick="gtjCatalog(this.form)">Pobierz lokalizacje</button><button class="primary" type="submit">Dodaj i przypisz</button></form></details>{% endif %}<p class="gtj-status" role="status"></p></details>{% endif %}<details><summary>✓ Wykonano</summary><form method="post" action="done/{{t.id}}"><label>Data<input type="date" name="last" value="{{today}}" required></label><label>Stan licznika<input type="number" min="0" step="any" name="baseline" value="{{d.reading if d.reading is not none else ''}}"></label><label>Koszt PLN<input type="number" min="0" step="0.01" name="cost"></label><label>Notatka<input name="notes"></label>{% if materials[t.id] %}<label><input type="checkbox" name="consume" checked> Odejmij materiały z magazynu</label>{% endif %}{% if gtj_enabled and gtj_counts.get(t.id,0) %}<input type="hidden" name="gtj_operation" value="{{operation_id()}}"><label><input type="checkbox" name="gtj_consume"> Odejmij części z GTJ (automatyczny wybór lokalizacji)</label>{% endif %}<button class="primary">Zapisz serwis</button></form></details><details><summary>Historia</summary>{% for h in histories[t.id] %}<p>{{h.date}} · {{h.reading if h.reading is not none else '—'}} · {{h.cost if h.cost is not none else '—'}} PLN · {{h.notes or ''}}</p>{% else %}<p>Brak historii.</p>{% endfor %}</details><details><summary>Edytuj</summary>{{ fields(t,d,'task/'+t.id|string) }}<form method="post" action="delete/task/{{t.id}}" onsubmit="return confirm('Usunąć czynność i historię?')"><button class="danger">Usuń czynność</button></form></details></details></section>{% endfor %}<section class="todo"><details open><summary><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="5" width="14" height="16" rx="2"/><rect x="9" y="2" width="6" height="5" rx="1"/><path d="M9 12h6m-6 4h6"/></svg><span>Do zrobienia ({{open_counts[d.id]}})</span></summary>{% for q in todos[d.id] if not q.done %}<div class="checkrow"><form method="post" action="todo/toggle/{{q.id}}"><label><input type="checkbox" onchange="this.form.submit()"><span>{{q.name}}{% if q.notes %} — {{q.notes}}{% endif %}{% if q.weekend %} · weekend{% endif %}</span></label></form><details><summary aria-label="Edytuj zadanie">⋯</summary><form method="post" action="todo/edit/{{q.id}}"><input name="name" aria-label="Treść" required value="{{q.name}}{% if q.notes %} — {{q.notes}}{% endif %}"><label><input type="checkbox" name="weekend" {% if q.weekend %}checked{% endif %}>Zaplanuj na weekend</label><button>Zapisz</button></form><form method="post" action="todo/delete/{{q.id}}" onsubmit="return confirm('Usunąć zadanie?')"><button>Usuń</button></form></details></div>{% endfor %}<form class="todoadd" method="post" action="todo/add/{{d.id}}"><input name="name" aria-label="Treść zadania" placeholder="Dodaj zadanie…" required><button class="primary" aria-label="Dodaj">＋ Dodaj</button></form><details class="completed"><summary>Wykonane ({{todos[d.id]|length-open_counts[d.id]}})</summary>{% for q in todos[d.id] if q.done %}<div class="checkrow"><s>{{q.name}}{% if q.notes %} — {{q.notes}}{% endif %}</s><form method="post" action="todo/toggle/{{q.id}}"><button aria-label="Przywróć" title="Przywróć">↶</button><button formaction="todo/delete/{{q.id}}" onclick="return confirm('Usunąć zadanie?')" aria-label="Usuń">×</button></form></div>{% endfor %}</details></details></section></details></article>{% endfor %}</div></div><script>function tab(key){document.querySelectorAll('[data-panel]').forEach(e=>e.hidden=e.dataset.panel!==key);document.querySelectorAll('[data-tab]').forEach(e=>e.classList.toggle('active',e.dataset.tab===key));try{sessionStorage.setItem('serwisownik.tab',key)}catch(e){}}let current='devices';try{current=sessionStorage.getItem('serwisownik.tab')||'devices'}catch(e){}if(!['devices','stock','settings'].includes(current))current='devices';tab(current);document.querySelectorAll('[data-tab]').forEach(e=>e.onclick=()=>tab(e.dataset.tab));document.querySelectorAll('details.device').forEach(el=>{const key='serwisownik.open.'+el.dataset.device;try{el.open=localStorage.getItem(key)==='1'}catch(e){}el.addEventListener('toggle',()=>{try{localStorage.setItem(key,el.open?'1':'0')}catch(e){}})});function filter(){let visible=0;let c=document.getElementById('catfilter').value,s=document.getElementById('statefilter').value,t=document.getElementById('todofilter').value;document.querySelectorAll('article[data-category]').forEach(a=>{a.hidden=!((c==='all'||c===a.dataset.category)&&(s==='all'||a.querySelector('.dot').classList.contains(s))&&(t==='all'||Number(a.dataset.todo)>0));if(!a.hidden)visible++});document.getElementById('filtercount').textContent='Urządzenia: '+visible;try{localStorage.setItem('serwisownik.catfilter',c);localStorage.setItem('serwisownik.statefilter',s);localStorage.setItem('serwisownik.todofilter',t)}catch(e){}}document.getElementById('catfilter').onchange=filter;document.getElementById('statefilter').onchange=filter;document.getElementById('todofilter').onchange=filter;for(const id of ['catfilter','statefilter','todofilter']){const el=document.getElementById(id);try{const v=localStorage.getItem('serwisownik.'+id);if([...el.options].some(o=>o.value===v))el.value=v}catch(e){}}document.getElementById('resetfilters').onclick=()=>{document.getElementById('catfilter').value='all';document.getElementById('statefilter').value='all';document.getElementById('todofilter').value='all';filter()};filter();const sortEl=document.getElementById('sortdevices');try{const v=localStorage.getItem('serwisownik.sort');if([...sortEl.options].some(o=>o.value===v))sortEl.value=v}catch(e){}function sortDevices(){const list=document.getElementById('devicelist');const items=[...list.children];const name=(a,b)=>a.dataset.name.localeCompare(b.dataset.name,'pl',{sensitivity:'base'});const rank=a=>{const d=a.querySelector('.device>summary .dot');return d.classList.contains('red')?0:d.classList.contains('amber')?1:Number(a.dataset.todo)>0?2:d.classList.contains('green')?3:4};items.sort((a,b)=>{switch(sortEl.value){case 'name':return name(a,b);case 'category':return a.dataset.catname.localeCompare(b.dataset.catname,'pl')||name(a,b);case 'todo':return Number(b.dataset.todo)-Number(a.dataset.todo)||name(a,b);default:return rank(a)-rank(b)||name(a,b)}});items.forEach(a=>list.appendChild(a));try{localStorage.setItem('serwisownik.sort',sortEl.value)}catch(e){}}sortEl.onchange=sortDevices;sortDevices();
async function gtjCatalog(f){try{let j=await gtjFetch('gtj/catalog');if(j.error)throw Error(j.error);let sel=f.querySelector('select');sel.replaceChildren();for(let l of j.locations)sel.add(new Option(l.path,l.id));let d=f.querySelector('datalist');d.replaceChildren();for(let n of j.categories){let o=document.createElement('option');o.value=n;d.append(o)}}catch(e){alert(e.message)}}
async function gtjFetch(path){let r=await fetch(path),j=await r.json();return j}
async function gtjTest(b){let s=b.parentElement.querySelector('.gtj-status');b.disabled=true;s.textContent='Sprawdzanie…';try{let j=await gtjFetch('gtj/health');s.textContent=j.error||('Połączenie działa · API '+j.api_version)}catch(e){s.textContent='Błąd połączenia'}finally{b.disabled=false}}
async function gtjLoad(p){let out=p.querySelector('.gtj-linked');out.textContent='Pobieranie stanów…';try{let j=await gtjFetch('gtj/linked/'+p.dataset.task);out.replaceChildren();if(j.error){let msg=document.createElement('p');msg.textContent=j.error;out.append(msg)}for(let m of j.items||[]){let card=document.createElement('section');card.className='gtj-card';let title=document.createElement('b');title.textContent=m.live?m.live.name:m.name;card.append(title);let line=document.createElement('p');line.textContent='Potrzeba: '+m.qty+' '+m.unit+(m.live?' · Dostępne: '+m.live.available_quantity+' '+m.live.unit:' · Stan nieznany / brak udostępnienia');if(m.live){line.className=m.live.unit!==m.unit||m.live.available_quantity<m.qty?'red':'green';if(m.live.unit!==m.unit)line.textContent+=' · Zmieniono jednostkę – przypisz ponownie'}card.append(line);for(let l of m.live?.locations||[]){let x=document.createElement('small');x.textContent=l.path+' · '+l.quantity+' '+m.live.unit+(l.loaned?' (wypożyczone)':'');x.style.display='block';card.append(x)}let f=document.createElement('form');f.method='post';f.action='gtj/unlink/'+p.dataset.task+'/'+encodeURIComponent(m.uid);let b=document.createElement('button');b.textContent='Odłącz';f.append(b);card.append(f);out.append(card)}if(!j.error&&!j.items.length)out.textContent='Nie przypisano części.'}catch(e){out.textContent='Nie udało się pobrać stanów GTJ.'}}
async function gtjSearch(p,offset){let s=p.querySelector('.gtj-status'),sel=p.querySelector('select[name=uid]'),save=p.querySelector('button.primary'),next=p.querySelector('.gtj-next');save.disabled=true;next.hidden=true;sel.replaceChildren();s.textContent='Wyszukiwanie…';try{let q=p.querySelector('.gtj-query').value,j=await gtjFetch('gtj/items?q='+encodeURIComponent(q)+'&offset='+offset);if(j.error)throw Error(j.error);for(let x of j.items)sel.add(new Option(x.name+' · '+x.available_quantity+' '+x.unit,x.id));save.disabled=!j.items.length;s.textContent='Wyniki: '+j.total;next.hidden=offset+j.items.length>=j.total;next.onclick=()=>gtjSearch(p,offset+j.items.length)}catch(e){s.textContent=e.message}}
function makeTabs(panels,labels){if(!panels.length)return;const bar=document.createElement('div');bar.className='subtabs';panels[0].before(bar);const buttons=panels.map((p,i)=>{const b=document.createElement('button');b.type='button';b.textContent=labels[i];bar.append(b);return b});function show(i){panels.forEach((p,j)=>{p.hidden=i!==j;if(p.tagName==='DETAILS')p.open=i===j;buttons[j].classList.toggle('active',i===j);buttons[j].setAttribute('aria-pressed',String(i===j))})}buttons.forEach((b,i)=>b.onclick=()=>show(i));show(0)};document.querySelectorAll('.servicecard>details').forEach(w=>{let p=Array.from(w.children).filter(e=>e.tagName==='DETAILS');p.sort((a,b)=>Number(b.classList.contains('gtj-panel'))-Number(a.classList.contains('gtj-panel')));if(p[0]&&p[0].classList.contains('gtj-panel'))w.insertBefore(p[0],Array.from(w.children).find(e=>e.tagName==='DETAILS'));let initialized=false;w.addEventListener('toggle',()=>{if(w.open&&!initialized){initialized=true;makeTabs(p,p.map(e=>e.querySelector('summary').textContent))}})});</script></html>'''
FIELDS='''<form method="post" action="{{action}}"><label>Czynność<input name="name" required value="{{t.name or ''}}"></label><label>Co ile miesięcy<input type="number" min="0" max="1200" name="months" value="{{t.months or 0}}"></label><label>Dodatkowe dni<input type="number" min="0" max="36500" name="days" value="{{t.days or 0}}"></label><label>Interwał {{d.unit or 'licznika'}}<input type="number" min="0" step="any" name="usage" value="{{t.usage or 0}}"></label><label>Ostatni serwis<input type="date" name="last" value="{{t.last or ''}}"></label><label>Licznik przy serwisie<input type="number" min="0" step="any" name="baseline" value="{{t.baseline if t.baseline is defined and t.baseline is not none else ''}}"></label><label>Numer części<input name="part" value="{{t.part or ''}}"></label><label>Notatki<textarea name="notes">{{t.notes or ''}}</textarea></label><button class="primary">Zapisz</button></form>'''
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
 c.execute('CREATE TABLE IF NOT EXISTS gtj_material(task INTEGER NOT NULL REFERENCES task(id) ON DELETE CASCADE,uid TEXT NOT NULL,name TEXT NOT NULL,unit TEXT NOT NULL,qty REAL NOT NULL CHECK(qty>0),PRIMARY KEY(task,uid))')
def gtj_config():
 try:
  with open('/data/options.json') as f:return json.load(f)
 except (OSError,ValueError):return {}
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None
def gtj_get(path,payload=None):
 cfg=gtj_config()
 if not cfg.get('gtj_enabled'):raise RuntimeError('Integracja GTJ wyłączona')
 host=str(cfg.get('gtj_host',''))
 token=str(cfg.get('gtj_token',''))
 if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9-]{0,62}',host) or len(token)<32:raise RuntimeError('Ustaw host GTJ i token w konfiguracji dodatku')
 req=urllib.request.Request('http://'+host+':8099/api/v1/'+path,headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'},data=json.dumps(payload).encode() if payload is not None else None)
 try:
  with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(req,timeout=4) as resp:return json.load(resp)
 except urllib.error.HTTPError as e:raise RuntimeError('GTJ HTTP '+str(e.code))
 except (OSError,ValueError):raise RuntimeError('GTJ niedostępny lub błędna odpowiedź')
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
 with db() as c:links=[dict(x) for x in c.execute('SELECT * FROM gtj_material WHERE task=?',(id,))]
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
  if not c.execute('SELECT 1 FROM task WHERE id=?',(id,)).fetchone():abort(404)
  c.execute('INSERT INTO gtj_material VALUES(?,?,?,?,?) ON CONFLICT(task,uid) DO UPDATE SET name=excluded.name,unit=excluded.unit,qty=excluded.qty',(id,uid,p['name'],p['unit'],qty))
 return home()
@app.post('/gtj/unlink/<int:id>/<uid>')
def gtj_unlink(id,uid):
 with db() as c:c.execute('DELETE FROM gtj_material WHERE task=? AND uid=?',(id,uid))
 return home()
import uuid
app.jinja_env.globals['operation_id']=lambda:uuid.uuid4().hex
with db() as c:c.execute('CREATE TABLE IF NOT EXISTS gtj_completed(id TEXT PRIMARY KEY)')
@app.get('/gtj/catalog')
def gtj_catalog():
 try:return jsonify(gtj_get('catalog'))
 except RuntimeError as e:return jsonify(error=str(e)),503
@app.post('/gtj/create/<int:id>')
def gtj_create(id):
 f=request.form;required=nonnegative('required')
 if required<=0:abort(400)
 with db() as c:
  if not c.execute('SELECT 1 FROM task WHERE id=?',(id,)).fetchone():abort(404)
  try:p=gtj_get('items',{'operation_id':f['operation_id'],'name':f['name'],'unit':f['unit'],'category':f.get('category',''),'note':f.get('note',''),'tags':f.get('tags',''),'quantity':nonnegative('quantity'),'location':f['location']})
  except RuntimeError as e:abort(503,str(e))
  c.execute('INSERT INTO gtj_material VALUES(?,?,?,?,?) ON CONFLICT(task,uid) DO UPDATE SET qty=excluded.qty',(id,p['id'],p['name'],p['unit'],required))
 return home()
def fields(t,d,action): return Markup(render_template_string(FIELDS,t=dict(t),d=d,action=action))
@app.get('/')
def index():
 with db() as c:
  categories=c.execute('SELECT * FROM category ORDER BY id').fetchall(); groups=[*categories,dict(id=None,name='Bez kategorii',color='#888888',icon='📁')]; devices=c.execute('SELECT * FROM device ORDER BY id').fetchall(); tasks={}; histories={}; counts=[0,0]; todos={}; open_counts={}
  products=c.execute("SELECT * FROM product ORDER BY name COLLATE NOCASE").fetchall(); locations=sorted({p["location"] for p in products if p["location"]}); materials={}
  for d in devices:
   todos[d['id']]=c.execute("SELECT * FROM todo WHERE device=? ORDER BY id",(d['id'],)).fetchall(); open_counts[d['id']]=sum(not q['done'] for q in todos[d['id']]); tasks[d['id']]=[]
   for t in c.execute('SELECT task.*,device.reading,device.unit FROM task JOIN device ON device.id=task.device WHERE device.id=?',(d['id'],)):
    materials[t["id"]]=c.execute("SELECT product.*,material.qty AS required,product.qty<material.qty AS missing FROM material JOIN product ON product.id=material.product WHERE task=?",(t["id"],)).fetchall()
    s=status(t); tasks[d['id']].append((t,s)); histories[t['id']]=c.execute('SELECT * FROM history WHERE task=? ORDER BY date DESC,id DESC',(t['id'],)).fetchall(); counts[0]+=s[0]=='red'; counts[1]+=s[0]=='amber'
  gtj_counts={r['task']:r['n'] for r in c.execute('SELECT task,COUNT(*) AS n FROM gtj_material GROUP BY task')}
  cfg=settings(c); buys=shopping(c,plan(c,cfg))
 return render_template_string(HTML,ingress_root=ingress_root(),gtj_enabled=bool(gtj_config().get('gtj_enabled')),gtj_counts=gtj_counts,cfg=cfg,buys=buys,products=products,locations=locations,materials=materials,todos=todos,open_counts=open_counts,categories=categories,groups=groups,category_map={g["id"]:g for g in groups},devices=devices,tasks=tasks,histories=histories,counts=counts,fields=fields,today=datetime.date.today().isoformat(),icon_svg=icon_svg,icon_key=icon_key,icon_labels=ICON_LABELS)
def num(k,default=None):
 v=request.form.get(k,''); return float(v) if v else default
def date(k):
 v=request.form.get(k,''); return datetime.date.fromisoformat(v).isoformat() if v else None
@app.post('/device',defaults={'id':None})
@app.post('/device/<int:id>')
def device(id):
 vals=(request.form['name'],request.form['unit'],num('reading'),request.form.get('category') or None,icon_key(request.form['icon']) if request.form.get('icon') else '')
 with db() as c:
  if id is None:c.execute('INSERT INTO device(name,unit,reading,category,icon) VALUES(?,?,?,?,?)',vals)
  else:c.execute('UPDATE device SET name=?,unit=?,reading=?,category=?,icon=? WHERE id=?',(*vals,id))
 return redirect(ingress_root(),code=303)
@app.post('/category',defaults={'id':None})
@app.post('/category/<int:id>')
def category(id):
 import re
 color=request.form.get('color','')
 if not re.fullmatch(r'#[0-9a-fA-F]{6}',color):abort(400)
 vals=(request.form['name'],color,icon_key(request.form.get('icon','folder')))
 with db() as c:
  if id is None:c.execute('INSERT INTO category(name,color,icon) VALUES(?,?,?)',vals)
  else:c.execute('UPDATE category SET name=?,color=?,icon=? WHERE id=?',(*vals,id))
 return redirect(ingress_root(),code=303)
@app.post('/category/delete/<int:id>')
def delete_category(id):
 with db() as c:c.execute('DELETE FROM category WHERE id=?',(id,))
 return redirect(ingress_root(),code=303)
@app.post('/add/<int:id>')
@app.post('/task/<int:id>')
def task(id):
 vals=(request.form['name'],int(num('months',0)),int(num('days',0)),num('usage',0),date('last'),num('baseline'),request.form.get('part'),request.form.get('notes'))
 with db() as c:
  if request.path.startswith('/add/'):c.execute('INSERT INTO task(name,months,days,usage,last,baseline,part,notes,device) VALUES(?,?,?,?,?,?,?,?,?)',(*vals,id))
  else:c.execute('UPDATE task SET name=?,months=?,days=?,usage=?,last=?,baseline=?,part=?,notes=? WHERE id=?',(*vals,id))
 return redirect(ingress_root(),code=303)
@app.post('/done/<int:id>')
def done(id):
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  op=request.form.get('gtj_operation','')
  if op and c.execute('SELECT 1 FROM gtj_completed WHERE id=?',(op,)).fetchone():return home()
  if request.form.get('consume'):
   for m in c.execute('SELECT product,qty FROM material WHERE task=?',(id,)).fetchall():
    if c.execute('UPDATE product SET qty=qty-? WHERE id=? AND qty>=?',(m['qty'],m['product'],m['qty'])).rowcount!=1:abort(409,'Brak materiałów. Uzupełnij magazyn lub odznacz rozchód, jeśli serwis wykonano z innych części.')
  if request.form.get('gtj_consume'):
   if not re.fullmatch(r'[a-f0-9]{32}',op):abort(400)
   parts=[{'id':m['uid'],'quantity':m['qty'],'unit':m['unit']} for m in c.execute('SELECT * FROM gtj_material WHERE task=?',(id,))]
   if not parts:abort(400)
   try:gtj_get('consume',{'operation_id':op,'items':parts})
   except RuntimeError as e:abort(503,str(e)+' — ponów ten sam formularz, nie odświeżaj strony.')
   c.execute('INSERT INTO gtj_completed VALUES(?)',(op,))
  c.execute('INSERT INTO history(task,date,reading,cost,notes) VALUES(?,?,?,?,?)',(id,date('last'),num('baseline'),num('cost'),request.form.get('notes'))); c.execute('UPDATE task SET last=?,baseline=? WHERE id=?',(date('last'),num('baseline'),id)); c.execute('DELETE FROM notices WHERE task=?',(id,)); c.execute('DELETE FROM overdue_seen WHERE task=?',(id,)); c.execute('DELETE FROM snooze WHERE task=?',(id,))
 return redirect(ingress_root(),code=303)
@app.post('/delete/<kind>/<int:id>')
def delete(kind,id):
 if kind not in ('task','device'):abort(404)
 with db() as c:c.execute(f'DELETE FROM {kind} WHERE id=?',(id,))
 return redirect(ingress_root(),code=303)
@app.post('/todo/<action>/<int:id>')
def todo(action,id):
 with db() as c:
  if action in ('add','edit'):
   name=request.form.get('name','').strip(); priority=request.form.get('priority','normal')
   if not name or priority not in ('low','normal','high'):abort(400)
   vals=(name,request.form.get('notes',''),date('due'),priority,id)
   if action=='add':c.execute('INSERT INTO todo(name,notes,due,priority,device) VALUES(?,?,?,?,?)',vals)
   else:c.execute('UPDATE todo SET name=?,notes=?,due=?,priority=?,weekend=? WHERE id=?',(*vals[:-1],int(bool(request.form.get('weekend'))),id))
  elif action=='toggle':c.execute('UPDATE todo SET done=CASE WHEN done IS NULL THEN ? ELSE NULL END WHERE id=?',(datetime.date.today().isoformat(),id))
  elif action=='delete':c.execute('DELETE FROM todo WHERE id=?',(id,))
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
  if id is None:c.execute('INSERT INTO product(name,qty,unit,minimum,location,part,link) VALUES(?,?,?,?,?,?,?)',vals)
  else:c.execute('UPDATE product SET name=?,qty=?,unit=?,minimum=?,location=?,part=?,link=? WHERE id=?',(*vals,id))
 return home()
@app.post('/stock/<int:id>')
def stock(id):
 import math
 try:v=num('delta',0)
 except ValueError:abort(400)
 if not math.isfinite(v):abort(400)
 with db() as c:
  if c.execute('UPDATE product SET qty=qty+? WHERE id=? AND qty+?>=0',(v,id,v)).rowcount!=1:abort(409,'Stan nie może być ujemny.')
 return home()
@app.post('/product/delete/<int:id>')
def product_delete(id):
 with db() as c:
  if c.execute('SELECT 1 FROM material WHERE product=?',(id,)).fetchone():abort(409,'Najpierw odłącz produkt od czynności.')
  c.execute('DELETE FROM product WHERE id=?',(id,))
 return home()
@app.post('/material/<int:id>')
def material(id):
 qty=nonnegative('qty'); product=request.form.get('product',type=int)
 if not qty or not product:abort(400)
 with db() as c:c.execute('INSERT INTO material(task,product,qty) VALUES(?,?,?) ON CONFLICT(task,product) DO UPDATE SET qty=excluded.qty',(id,product,qty))
 return home()
@app.post('/material/delete/<int:id>/<int:product>')
def material_delete(id,product):
 with db() as c:c.execute('DELETE FROM material WHERE task=? AND product=?',(id,product))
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
 with db() as c:c.executemany('INSERT OR REPLACE INTO settings VALUES(?,?)',[(k,json.dumps(v)) for k,v in cfg.items()])
 return home()
@app.post('/testnotify')
def testnotify():
 with db() as c:cfg=settings(c)
 try:notify(cfg,'Serwisownik','Test powiadomienia')
 except Exception as e:abort(502,str(e))
 return home()
@app.post('/snooze/<int:id>')
def snooze_task(id):
 with db() as c:c.execute('INSERT OR REPLACE INTO snooze VALUES(?,?)',(id,(localnow(settings(c)).date()+datetime.timedelta(days=7)).isoformat()))
 return home()
if __name__=='__main__':
 threading.Thread(target=worker,daemon=True).start();serve(app,host='0.0.0.0',port=8099)
