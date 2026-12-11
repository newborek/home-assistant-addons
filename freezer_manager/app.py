import os, sqlite3, threading, time, calendar, json, signal
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from flask import Flask, request, redirect, render_template_string, abort
import requests
import io
from PIL import Image, ImageOps, UnidentifiedImageError
from flask import Response
from waitress import create_server
app=Flask(__name__)
app.config["MAX_CONTENT_LENGTH"]=20*1024*1024
Image.MAX_IMAGE_PIXELS=40_000_000
DB=os.environ.get('FREEZER_DB','/data/freezer_v12.db')
TZ=ZoneInfo('Europe/Warsaw')
ICONS={'steak': 'M4 13C4 3 17 1 27 7S46 20 43 32 29 47 17 42 3 29 4 13Z M11 14C8 24 15 37 25 36S39 29 35 20 17 7 11 14Z', 'pig': 'M8 16L5 5 18 11Q24 8 30 11L43 5 40 17Q48 29 36 39Q24 48 12 39Q0 29 8 16Z M14 20A2 2 0 1 0 18 20A2 2 0 1 0 14 20Z M30 20A2 2 0 1 0 34 20A2 2 0 1 0 30 20Z M15 30Q24 23 33 30V35Q24 40 15 35Z', 'chicken': 'M28 7Q36 3 40 12L47 16 40 20Q42 35 29 39V45H25V39H18V45H14V38Q2 33 4 20L14 26Q20 24 20 16Q20 9 28 7Z M33 12A2 2 0 1 0 37 12A2 2 0 1 0 33 12Z', 'turkey': 'M23 30C-5 24 0 2 12 12C8 -2 23 -2 24 12C29 -3 42 3 35 15C48 4 53 24 33 31L35 39H28V45H24V39H18V45H14V36Q14 29 23 30Z M28 28Q24 15 34 16Q42 16 39 23L45 25 38 28Z', 'fish': 'M3 24Q16 3 34 18L46 8V40L34 30Q16 45 3 24Z M13 19A3 3 0 1 0 19 19A3 3 0 1 0 13 19Z', 'fruit': 'M24 13Q10 3 5 18Q0 32 15 44Q21 47 24 41Q30 47 36 42Q49 29 42 16Q36 5 24 13Z M24 10Q23 0 36 1Q36 10 24 10Z', 'veg': 'M18 28C-1 29 -1 12 9 10C7 -2 24 -3 27 7C41 0 48 15 39 21Q42 32 29 29L32 44H16Z', 'mushroom': 'M2 25C2 -3 46 -3 46 25Q34 31 29 27L32 43Q24 48 16 43L19 27Q10 31 2 25Z', 'bread': 'M5 22Q0 15 9 8Q24 -2 39 8Q48 15 43 22V42H5Z M13 10L18 21 22 19 17 8Z M26 7L31 18 35 16 30 6Z', 'meal': 'M3 24H45Q42 40 29 42H19Q6 40 3 24Z M11 20Q6 13 12 7L16 9Q11 14 16 20Z M23 20Q18 11 24 3L28 5Q23 13 28 20Z', 'shrimp': 'M39 5Q5 -4 5 22Q5 44 31 39L41 46 45 35 33 32Q12 38 13 22Q13 10 28 12L23 22 37 19 44 9Z', 'box': 'M3 12L24 2 45 12 24 23Z M3 16L22 26V46L3 36Z M26 26L45 16V36L26 46Z'}
ICON_NAMES={'steak': 'Stek', 'pig': 'Świnka', 'chicken': 'Kurczak', 'turkey': 'Indyk', 'fish': 'Ryba', 'fruit': 'Owoc', 'veg': 'Warzywo', 'mushroom': 'Grzyb', 'bread': 'Chleb', 'meal': 'Danie', 'shrimp': 'Krewetka', 'box': 'Pudełko'}
def today(): return datetime.now(TZ).date()
def db():
    c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def init():
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS freezer(id INTEGER PRIMARY KEY,name TEXT NOT NULL); CREATE TABLE IF NOT EXISTS location(id INTEGER PRIMARY KEY,freezer INTEGER REFERENCES freezer(id),name TEXT NOT NULL); CREATE TABLE IF NOT EXISTS category(id INTEGER PRIMARY KEY,name TEXT UNIQUE,months INTEGER NOT NULL, icon TEXT NOT NULL, color TEXT NOT NULL); CREATE TABLE IF NOT EXISTS product(id INTEGER PRIMARY KEY,name TEXT NOT NULL,qty REAL NOT NULL,unit TEXT NOT NULL,location INTEGER REFERENCES location(id),category INTEGER REFERENCES category(id),frozen TEXT NOT NULL,due TEXT NOT NULL,notes TEXT,used TEXT,photo BLOB); CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);''')
        if not c.execute("SELECT 1 FROM settings WHERE key='initialized'").fetchone():
            f=c.execute("INSERT INTO freezer(name) VALUES ('Zamrażarka 1')").lastrowid
            c.executemany('INSERT INTO location(freezer,name) VALUES (?,?)',[(f,f'Półka {i}') for i in range(1,6)]+[(f,f'Szuflada {i}') for i in range(1,4)])
            c.executemany('INSERT INTO category(name,months,icon,color) VALUES (?,?,?,?)',[('Wołowina', 6, 'steak', '#ef5350'), ('Wieprzowina', 4, 'pig', '#f48fb1'), ('Kurczak', 9, 'chicken', '#fdd835'), ('Indyk', 9, 'turkey', '#a1887f'), ('Ryby', 3, 'fish', '#42a5f5'), ('Ryby tłuste', 2, 'fish', '#42a5f5'), ('Owoce', 8, 'fruit', '#ff9800'), ('Warzywa', 8, 'veg', '#66bb6a'), ('Grzyby', 6, 'mushroom', '#bcaaa4'), ('Pieczywo', 3, 'bread', '#d4a373'), ('Gotowe dania', 2, 'meal', '#ab47bc'), ('Owoce morza', 3, 'shrimp', '#26a69a'), ('Mielone wołowe', 3, 'steak', '#ef5350'), ('Mielone wieprzowe', 3, 'pig', '#f48fb1'), ('Mielone drobiowe', 3, 'chicken', '#fdd835'), ('Pierogi', 3, 'meal', '#ab47bc'), ('Inne', 3, 'box', '#90a4ae')])
            c.executemany('INSERT INTO settings VALUES (?,?)',[('initialized','1'),('notify','notify.notify'),('weekday','0'),('hour','08:00'),('days','7'),('last',''),('click_path','/hassio/dashboard')])
def settings(c): return dict(c.execute('SELECT key,value FROM settings').fetchall())
def rows(c): return c.execute('SELECT p.id,p.name,p.qty,p.unit,p.location,p.category,p.frozen,p.due,p.notes,p.used,p.photo IS NOT NULL AS has_photo,l.name AS loc,f.name AS freezer,c.name AS cat,c.icon,c.color FROM product p JOIN location l ON p.location=l.id JOIN freezer f ON l.freezer=f.id JOIN category c ON p.category=c.id ORDER BY p.due,p.id').fetchall()
def ha(path,data):
    r=requests.post('http://supervisor/core/api/'+path,json=data,headers={'Authorization':'Bearer '+os.environ['SUPERVISOR_TOKEN']},timeout=15); r.raise_for_status()
def notify(c,s,force=False):
    now=datetime.now(TZ); end=now.date()+timedelta(days=int(s['days'])-1)
    active=[p for p in rows(c) if not p['used']]; upcoming=[p for p in active if p['due']<=end.isoformat()]
    if not force and (now.weekday()!=int(s['weekday']) or now.strftime('%H:%M')<s['hour'] or s['last']==now.date().isoformat()): return
    if upcoming or force:
        msg='\n'.join(f"• {p['name']} – {p['qty']:g} {p['unit']} – {p['freezer']}, {p['loc']} (do {p['due']})" for p in upcoming) or 'Brak produktów wymagających uwagi.'
        ha('services/notify/'+s['notify'].split('.',1)[1],{'title':'Zamrażarka – produkty do zużycia','message':msg,'data':{'clickAction':s['click_path'],'url':s['click_path']}})
    if not force: c.execute("UPDATE settings SET value=? WHERE key='last'",(now.date().isoformat(),))
stop_event=threading.Event()
def worker():
    while not stop_event.is_set():
        try:
            with db() as c:
                s=settings(c); active=[p for p in rows(c) if not p['used']]; t=today().isoformat(); end=(today()+timedelta(days=6)).isoformat(); soon=[p for p in active if t<=p['due']<=end]; expired=[p for p in active if p['due']<t]
                try: notify(c,s)
                except Exception as e: print('Powiadomienie:',e,flush=True)
                for key,val,attrs in [('products',len(active),{}),('expiring_week',len(soon),{}),('expired',len(expired),{}),('next_expiry',active[0]['due'] if active else 'unknown',{}),('expiring_list',len(soon),{'products':[p['name'] for p in soon]})]:
                    ha('states/sensor.freezer_'+key,{'state':val,'attributes':{'friendly_name':'Zamrażarka '+key,'icon':'mdi:snowflake',**attrs}})
        except Exception as e: print('HA:',e,flush=True)
        stop_event.wait(60)
def read_photo(upload):
    try:
        with Image.open(upload.stream) as im:
            if im.width * im.height > 40_000_000: raise ValueError('Zdjęcie jest za duże')
            im=ImageOps.exif_transpose(im).convert('RGB')
            im.thumbnail((800,800),Image.Resampling.LANCZOS)
            out=io.BytesIO(); im.save(out,'WEBP',quality=82); return out.getvalue()
    except (OSError, Image.DecompressionBombError, UnidentifiedImageError) as e:
        raise ValueError('Nieobsługiwane lub uszkodzone zdjęcie. Użyj JPG, PNG lub WebP.') from e
@app.get('/photo/<int:pid>')
def photo(pid):
    with db() as c:
        p=c.execute('SELECT photo FROM product WHERE id=?',(pid,)).fetchone()
        if not p or not p['photo']: abort(404)
        return Response(p['photo'],mimetype='image/webp',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
@app.errorhandler(413)
def too_large(e):
    return redirect('./?error=Zdjecie+przekracza+limit+20+MB')
@app.get('/')
def index():
    with db() as c:
        return render_template_string(HTML,products=rows(c),locations=c.execute('SELECT l.*,l.freezer AS freezer_id,f.name AS freezer FROM location l JOIN freezer f ON l.freezer=f.id ORDER BY f.id,l.id').fetchall(),freezers=c.execute('SELECT * FROM freezer').fetchall(),cats=c.execute('SELECT * FROM category ORDER BY name').fetchall(),s=settings(c),today=today().isoformat(),date=date,now=today(),edit=request.args.get('edit',type=int),adding=request.args.get('add')=='1',error=request.args.get('error',''),icons=ICONS,icon_names=ICON_NAMES)
@app.post('/action')
def action():
    f=request.form; a=f.get('action')
    try:
        with db() as c:
            if a=='save':
                qty=float(f['qty']); assert 0<qty<1e9
                frozen=date.fromisoformat(f['frozen']); cat=c.execute('SELECT months FROM category WHERE id=?',(f['category'],)).fetchone(); assert cat
                m=frozen.month-1+cat['months']; y=frozen.year+m//12; m=m%12+1
                due=date.fromisoformat(f['due']) if f['due'] else date(y,m,min(frozen.day,calendar.monthrange(y,m)[1])); assert due>=frozen
                assert f['name'].strip() and f['unit'].strip()
                values=(f['name'].strip(),qty,f['unit'],f['location'],f['category'],str(frozen),str(due),f.get('notes',''))
                upload=request.files.get('photo_camera') or request.files.get('photo_file')
                image=read_photo(upload) if upload and upload.filename else None
                if f.get('id'): c.execute('UPDATE product SET name=?,qty=?,unit=?,location=?,category=?,frozen=?,due=?,notes=? WHERE id=? AND used IS NULL',values+(f['id'],))
                else: pid=c.execute('INSERT INTO product(name,qty,unit,location,category,frozen,due,notes) VALUES (?,?,?,?,?,?,?,?)',values).lastrowid
                if f.get('id'): pid=int(f['id'])
                if image is not None or f.get('remove_photo'):
                    c.execute('UPDATE product SET photo=? WHERE id=? AND used IS NULL',(image,pid))
                elif f.get('reuse_photo') and not f.get('id'):
                    match=c.execute('SELECT photo FROM product WHERE id!=? AND lower(name)=lower(?) AND photo IS NOT NULL ORDER BY id DESC LIMIT 1',(pid,f['name'].strip())).fetchone()
                    if match: c.execute('UPDATE product SET photo=? WHERE id=?',(match['photo'],pid))
            elif a=='consume':
                p=c.execute('SELECT * FROM product WHERE id=? AND used IS NULL',(f['id'],)).fetchone(); assert p
                q=float(f['qty'].replace(',','.')); assert 0<q<=p['qty']
                if q==p['qty']: c.execute('UPDATE product SET used=? WHERE id=?',(str(today()),p['id']))
                else:
                    c.execute('UPDATE product SET qty=qty-? WHERE id=?',(q,p['id']))
                    c.execute('INSERT INTO product(name,qty,unit,location,category,frozen,due,notes,used,photo) VALUES (?,?,?,?,?,?,?,?,?,?)',(p['name'],q,p['unit'],p['location'],p['category'],p['frozen'],p['due'],p['notes'],str(today()),p['photo']))
            elif a=='delete': c.execute('DELETE FROM product WHERE id=?',(f['id'],))
            elif a=='freezer': c.execute('INSERT INTO freezer(name) VALUES (?)',(f['name'].strip(),))
            elif a=='location': c.execute('INSERT INTO location(freezer,name) VALUES (?,?)',(f['freezer'],f['name'].strip()))
            elif a=='rename': c.execute('UPDATE location SET name=? WHERE id=?',(f['name'].strip(),f['id']))
            elif a=='remove_location': c.execute('DELETE FROM location WHERE id=?',(f['id'],))
            elif a=='category':
                n=int(f['months']); assert 1<=n<=60
                import re
                assert f['icon'] in ICONS and re.fullmatch(r'#[0-9a-fA-F]{6}',f['color'])
                c.execute('INSERT INTO category(name,months,icon,color) VALUES (?,?,?,?) ON CONFLICT(name) DO UPDATE SET months=excluded.months,icon=excluded.icon,color=excluded.color',(f['name'].strip(),n,f['icon'],f['color']))
            elif a=='settings':
                assert f['notify'].startswith('notify.') and f['notify'][7:].replace('_','').isalnum(); assert 0<=int(f['weekday'])<=6 and 1<=int(f['days'])<=30; datetime.strptime(f['hour'],'%H:%M')
                assert f['click_path'].startswith('/hassio/ingress/') and not f['click_path'].startswith('//')
                for k in ['notify','weekday','hour','days','click_path']: c.execute('UPDATE settings SET value=? WHERE key=?',(f[k],k))
            elif a=='test': notify(c,settings(c),True)
            else: abort(400)
    except (ValueError,AssertionError,KeyError,sqlite3.Error,requests.RequestException) as e:
        from urllib.parse import urlencode
        params={'error':'Nie zapisano: '+(str(e) or 'sprawdź dane')}
        if a=='save': params.update({'edit':f['id']} if f.get('id') else {'add':'1'})
        return redirect('./?'+urlencode(params))
    return redirect('./')
HTML='''<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Zamrażarka</title><style>
:root{color-scheme:light dark;font:16px system-ui}body{max-width:1100px;margin:auto;padding:16px}h1{color:#4299e1}section,details,article{border:1px solid #8886;border-radius:12px;padding:14px;margin:12px 0}form{display:flex;flex-wrap:wrap;gap:8px;align-items:end}label{display:grid;gap:4px;font-size:.85rem}input,select,button{font:inherit;padding:9px;border:1px solid #8888;border-radius:7px;max-width:100%;box-sizing:border-box}button{cursor:pointer}button.primary{background:#1769aa;color:white}a{color:#4299e1}article{border-left:6px solid var(--status)}.locations{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px}.locations button{width:100%}.muted{opacity:.75}summary{cursor:pointer;font-weight:bold}.error{color:#e55}small{display:block}nav{display:flex;gap:12px;flex-wrap:wrap}.thumb{width:88px;height:88px;object-fit:cover;border-radius:8px}.photo-button{float:right;padding:0;border:0;background:none;margin:0 0 8px 12px}.product{display:flow-root}.photo-fields{display:flex;flex-wrap:wrap;gap:8px;align-items:center;width:100%}.photo-fields input[type=file]{max-width:250px}#preview{max-width:120px;max-height:120px}dialog{max-width:90vw;max-height:90vh;padding:12px;border-radius:12px}dialog img{display:block;max-width:80vw;max-height:75vh;object-fit:contain}.product[hidden]{display:none!important}.product{padding:10px;margin:8px 0}.product-head{display:flex;align-items:center;gap:10px}.cat-icon{width:42px;height:42px;flex:none}.product-head .info{flex:1;min-width:0}.product .thumb{width:54px;height:54px}.product .photo-button{float:none;margin:0}.product form{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:8px}.product form input[type=number]{width:90px}.product form button,.product form a{font-size:.85rem;padding:7px}.product small{font-size:.8rem}.product .due{font-size:.85rem;margin:3px 0}.filters{display:flex;gap:6px;flex-wrap:wrap}.add-product{display:block;text-align:center;background:#1769aa;color:white;font-weight:bold;text-decoration:none;padding:16px;border-radius:10px;margin:12px 0}.product form input[type=number]{flex:1;min-width:65px;max-width:160px}
:root{--accent:#2563EB;--bg:#f4f7fb;--surface:#fff;--ink:#17243a;--line:#cbd5e1;--muted:#52647a;color-scheme:light} @media(prefers-color-scheme:dark){:root{--bg:#111827;--surface:#1f2937;--ink:#f1f5f9;--line:#475569;--muted:#b7c5d8;color-scheme:dark}} body{background:var(--bg);color:var(--ink);font:15px system-ui,sans-serif;padding:12px}h1{color:var(--ink);font-size:1.55rem;margin:6px 0 16px;display:flex;align-items:center;gap:10px}h1 svg{color:var(--accent);width:32px;height:32px}h2{font-size:1.2rem}section,details,article{background:var(--surface);border-color:var(--line);border-radius:12px}nav{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin-bottom:16px}nav a{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;min-height:64px;border:1px solid var(--line);border-radius:12px;background:var(--surface);color:var(--ink);text-decoration:none;font-weight:650;font-size:.9rem}nav a.active{background:var(--accent);color:white;border-color:var(--accent)}nav svg{width:24px;height:24px}button.primary,.add-product{background:var(--accent);color:white;border:0}.add-product{margin:8px 0 14px}input,select,button{background:var(--surface);color:var(--ink);border-color:var(--line);border-radius:8px}a{color:var(--accent)}@media(prefers-color-scheme:dark){a{color:#93b4ff}}small,.muted{color:var(--muted)}[hidden]{display:none!important}.product{border-left:6px solid var(--status)}.product form button[value=consume]{background:var(--accent);color:white;border-color:var(--accent)}@media(max-width:480px){body{padding:10px}nav a{font-size:.8rem}.filters>*{max-width:100%}.filters input{width:100%}}
:root{--card-head:light-dark(#e5e7eb,#303030)}[hidden]{display:none!important}.card-title{display:flex;align-items:center;justify-content:space-between;gap:8px;background:var(--card-head);padding:12px;border-radius:10px 10px 0 0;font-weight:700;font-size:18px}.card-title b{text-transform:uppercase;overflow-wrap:anywhere}.subtabs{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0}.subtabs button{flex:1 1 auto;border:1px solid var(--accent);background:transparent;color:inherit;padding:9px;border-radius:8px}.subtabs button.active{background:var(--accent);color:white}.danger,button[value=delete],button[value=remove_location]{background:transparent!important;color:#dc4545!important;border:1px solid #dc4545!important}nav a{border-color:var(--accent)}.product .card-title{margin:-10px -10px 10px}.product .card-title span{font-size:15px;white-space:nowrap}.product .thumb,.product .cat-icon{width:65px;height:65px}.product form a{border:1px solid var(--accent);border-radius:8px;text-decoration:none}.filters button.active{background:var(--accent);color:white}.settings-panel{padding-top:4px}.history-card{display:flex;gap:10px;align-items:center}.history-card svg{width:40px;height:40px;flex:none}</style>
<h1><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2v20M3.3 7l17.4 10M3.3 17 20.7 7M9 4l3 3 3-3M9 20l3-3 3 3"/></svg>Zamrażarka</h1><nav aria-label="Nawigacja"><a data-tab="products" href="./"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M4 10h16M8 6v2m0 5v4"/></svg>Produkty</a><a data-tab="history" href="./#history"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 1 1 3 7M3 12V5m0 7h7m2-5v5l3 2"/></svg>Historia</a><a data-tab="settings" href="./#settings"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 2v4m0 12v4M2 12h4m12 0h4M5 5l3 3m8 8 3 3M5 19l3-3m8-8 3-3"/></svg>Ustawienia</a></nav>{% if error %}<p class="error">{{error}}</p>{% endif %}
<div id="productView">{% set active=products|rejectattr('used')|list %}<p>{{active|length}} aktywnych pozycji · {{active|selectattr('due','lt',today)|list|length}} po zalecanym terminie</p>
{% set p=(active|selectattr('id','equalto',edit)|list|first) if edit else none %}
{% if not adding and not p %}<a class="add-product" href="./?add=1">+ Dodaj produkt</a>{% endif %}
{% if adding or p %}
<section><h2>{{'Edytuj produkt' if p else 'Dodaj produkt'}}</h2><form method="post" action="./action" enctype="multipart/form-data"><input type="hidden" name="action" value="save">{% if p %}<input type="hidden" name="id" value="{{p.id}}">{% endif %}
<label>Nazwa<input name="name" list="names" required value="{{p.name if p else ''}}"></label><datalist id="names">{% for x in products %}<option value="{{x.name}}">{% endfor %}</datalist>
<label>Ilość<input name="qty" type="number" min="0.001" step="any" required value="{{p.qty if p else 1}}"></label><label>Jednostka<select name="unit">{% for u in ['kg','g','szt.','opak.','porcja','l'] %}<option {{'selected' if p and p.unit==u}}>{{u}}</option>{% endfor %}</select></label>
<label>Kategoria<select name="category" id="cat">{% for x in cats %}<option value="{{x.id}}" data-months="{{x.months}}" {{'selected' if p and p.category==x.id}}>{{x.name}} ({{x.months}} mies.)</option>{% endfor %}</select></label>
<label>Lokalizacja<select name="location" required>{% for x in locations %}<option value="{{x.id}}" {{'selected' if p and p.location==x.id}}>{{x.freezer}} / {{x.name}}</option>{% endfor %}</select></label>
<label>Zamrożono<input type="date" name="frozen" id="frozen" required value="{{p.frozen if p else today}}"></label><label>Zalecane zużycie do<input type="date" name="due" id="due" value="{{p.due if p else ''}}"></label><label>Uwagi<input name="notes" value="{{p.notes if p else ''}}"></label><div class="photo-fields"><label>Zrób zdjęcie<input type="file" name="photo_camera" accept="image/*" capture="environment"></label><label>Wybierz zdjęcie<input type="file" name="photo_file" accept="image/*"></label><img id="preview" hidden alt="Podgląd zdjęcia">{% if p and p.has_photo %}<a href="./photo/{{p.id}}" target="_blank" rel="noopener"><img class="thumb" src="./photo/{{p.id}}" alt="Obecne zdjęcie"></a><label><input type="checkbox" name="remove_photo" value="1"> Usuń obecne zdjęcie</label>{% elif not p %}<label><input type="checkbox" name="reuse_photo" value="1"> Użyj poprzedniego zdjęcia produktu</label>{% endif %}</div><button class="primary">Zapisz</button><a href="./">Anuluj</a></form>{% if p %}<form method="post" action="./action" onsubmit="return confirm('Usunąć bez historii?')"><input type="hidden" name="id" value="{{p.id}}"><button class="danger" name="action" value="delete">Usuń produkt</button></form>{% endif %}<small class="muted">Terminy orientacyjne dotyczą jakości przy stałej temperaturze −18°C, nie gwarantują bezpieczeństwa żywności.</small></section>
{% else %}
<h2 id="products">Produkty</h2><div class="filters"><input id="search" placeholder="Szukaj produktu" oninput="filter()"><select id="freezerFilter" onchange="filterFreezer()"><option value="">Wszystkie zamrażarki</option>{% for f in freezers %}<option value="{{f.id}}">{{f.name}}</option>{% endfor %}</select><select id="locationFilter" onchange="filterLoc(this.value)" hidden><option value="">Wszystkie półki / szuflady</option>{% for l in locations %}<option value="{{l.id}}" data-freezer="{{l.freezer_id}}">{{l.name}}</option>{% endfor %}</select><select id="categoryFilter" onchange="filter()"><option value="">Wszystkie kategorie</option>{% for c in cats %}<option value="{{c.id}}">{{c.name}}</option>{% endfor %}</select><label><input id="urgent" type="checkbox" onchange="filter()"> Do zużycia ({{s.days}} dni i zaległe)</label></div>
{% for x in active %}{% set days=(date.fromisoformat(x.due)-now).days %}<article class="product" data-loc="{{x.location}}" data-freezer="{% for l in locations if l.id==x.location %}{{l.freezer_id}}{% endfor %}" data-cat="{{x.category}}" data-days="{{days}}" data-name="{{x.name|lower}}" style="--status:{{'#dc2626' if days<0 else '#f97316' if days<=7 else '#eab308' if days<=30 else '#16a34a'}}"><div class="card-title"><b>{{x.name}}</b><span>{{'%g'|format(x.qty)}} {{x.unit}}</span></div><div class="product-head">{% if x.has_photo %}<button type="button" class="photo-button" onclick="showPhoto(this.querySelector('img').src)"><img class="thumb" loading="lazy" src="./photo/{{x.id}}" alt="Zdjęcie: {{x.name}}"></button>{% else %}<svg class="cat-icon" viewBox="0 0 48 48" role="img" aria-label="{{x.cat}}"><path d="{{icons[x.icon]}}" fill="{{x.color}}" fill-rule="evenodd"/></svg>{% endif %}<div class="info"><small>{{x.freezer}} / {{x.loc}} · {{x.cat}}</small><div class="due">Do {{x.due}} · {% if days<0 %}Po terminie: {{-days}} dni{% elif days==0 %}Dzisiaj{% else %}Pozostało {{days}} dni{% endif %}</div>{% if x.notes %}<small>{{x.notes}}</small>{% endif %}</div></div><form method="post" action="./action"><input type="hidden" name="id" value="{{x.id}}"><input aria-label="Wyjęto ({{x.unit}})" name="qty" type="number" step="any" min="0.001" max="{{x.qty}}" value="{{x.qty}}" required><button name="action" value="consume">Zużyto</button><a href="./?edit={{x.id}}" aria-label="Edytuj / przenieś">✎ Edytuj</a></form></article>{% else %}<p>Brak produktów.</p>{% endfor %}

</div><section id="history" hidden><h2>Historia zużycia</h2>{% for day, group in (products|selectattr('used')|list|groupby('used')|reverse) %}<h3>{{day}}</h3>{% for x in group %}<article class="history-card"><svg viewBox="0 0 48 48"><path d="{{icons[x.icon]}}" fill="{{x.color}}"/></svg><div><b>{{x.name}}</b><small>{{'%g'|format(x.qty)}} {{x.unit}} · {{x.freezer}} / {{x.loc}}</small></div></article>{% endfor %}{% else %}<p>Brak historii.</p>{% endfor %}</section>
<section id="settings" hidden><h2>Ustawienia</h2><div class="settings-panel" data-label="Powiadomienia"><h3>Powiadomienia</h3><form method="post" action="./action"><label>Ścieżka panelu HA<input name="click_path" value="{{s.click_path}}" required></label><label>Usługa HA<input name="notify" value="{{s.notify}}" required></label><label>Dzień<select name="weekday">{% for d in ['Poniedziałek','Wtorek','Środa','Czwartek','Piątek','Sobota','Niedziela'] %}<option value="{{loop.index0}}" {{'selected' if s.weekday|int==loop.index0}}>{{d}}</option>{% endfor %}</select></label><label>Godzina<input type="time" name="hour" value="{{s.hour}}" required></label><label>Wyprzedzenie (dni)<input type="number" name="days" min="1" max="30" value="{{s.days}}"></label><button name="action" value="settings">Zapisz</button></form><form method="post" action="./action"><button name="action" value="test">Wyślij test</button></form></div><div class="settings-panel" data-label="Zamrażarki"><h3>Zamrażarki</h3><form method="post" action="./action"><input name="name" required placeholder="Nazwa zamrażarki"><button name="action" value="freezer">Dodaj zamrażarkę</button></form></div><div class="settings-panel" data-label="Lokalizacje"><h3>Lokalizacje</h3><form method="post" action="./action"><select name="freezer">{% for f in freezers %}<option value="{{f.id}}">{{f.name}}</option>{% endfor %}</select><input name="name" required placeholder="Nazwa półki / szuflady"><button name="action" value="location">Dodaj</button></form>{% for l in locations %}<form method="post" action="./action"><input type="hidden" name="id" value="{{l.id}}"><label>{{l.freezer}}<input name="name" value="{{l.name}}" required></label><button name="action" value="rename">Zmień</button><button name="action" value="remove_location" onclick="return confirm('Usunąć pustą lokalizację?')">Usuń</button></form>{% endfor %}</div><div class="settings-panel" data-label="Kategorie"><h3>Kategorie</h3>{% for c in cats %}<form method="post" action="./action"><input name="name" value="{{c.name}}" readonly><label>Miesiące<input name="months" type="number" min="1" max="60" value="{{c.months}}"></label><select name="icon">{% for k,v in icon_names.items() %}<option value="{{k}}" {{'selected' if c.icon==k}}>{{v}}</option>{% endfor %}</select><input aria-label="Kolor" type="color" name="color" value="{{c.color}}"><button name="action" value="category">Zapisz</button></form>{% endfor %}<form method="post" action="./action"><input name="name" required placeholder="Nowa kategoria"><input name="months" type="number" min="1" max="60" required placeholder="Miesiące"><select name="icon">{% for k,v in icon_names.items() %}<option value="{{k}}">{{v}}</option>{% endfor %}</select><input aria-label="Kolor" type="color" name="color" value="#90a4ae"><button name="action" value="category">Dodaj</button></form></div></section>
{% endif %}{% if adding or p %}</div>{% endif %}
<dialog id="photoDialog"><button type="button" onclick="this.parentElement.close()">Zamknij</button><img id="largePhoto" alt="Powiększone zdjęcie produktu"></dialog><script>function showPhoto(src){document.querySelector('#largePhoto').src=src;document.querySelector('#photoDialog').showModal()}let previewUrl;const photoInputs=document.querySelectorAll('input[type=file]');photoInputs.forEach(input=>input.addEventListener('change',()=>{if(!input.files.length)return;photoInputs.forEach(other=>{if(other!==input)other.value=''});if(previewUrl)URL.revokeObjectURL(previewUrl);previewUrl=URL.createObjectURL(input.files[0]);const preview=document.querySelector('#preview');preview.src=previewUrl;preview.hidden=false}));let loc='';function norm(s){return String(s).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/ł/g,'l')}function filterFreezer(){let f=document.querySelector('#freezerFilter').value,l=document.querySelector('#locationFilter');l.value='';loc='';l.hidden=!f;Array.from(l.options).forEach(o=>o.hidden=!!o.value&&o.dataset.freezer!==f);filter()}function filterLoc(v){loc=v;filter()}function filter(){let q=norm(document.querySelector('#search').value),f=document.querySelector('#freezerFilter').value;document.querySelectorAll('.product').forEach(e=>e.hidden=!!((f&&e.dataset.freezer!==f)||(loc&&e.dataset.loc!==loc)||!norm(e.dataset.name).includes(q)||(document.querySelector('#categoryFilter').value&&e.dataset.cat!==document.querySelector('#categoryFilter').value)||(document.querySelector('#urgent').checked&&Number(e.dataset.days)>={{s.days|int}})))}function suggest(){let v=document.querySelector('#frozen').value;if(!v)return;let [y,m,d]=v.split('-').map(Number);let n=Number(document.querySelector('#cat').selectedOptions[0].dataset.months);let t=new Date(Date.UTC(y,m-1+n,1));let last=new Date(Date.UTC(t.getUTCFullYear(),t.getUTCMonth()+1,0)).getUTCDate();t.setUTCDate(Math.min(d,last));document.querySelector('#due').value=t.toISOString().slice(0,10)}if(document.querySelector('#cat')){document.querySelector('#cat').onchange=suggest;document.querySelector('#frozen').onchange=suggest;if(!document.querySelector('#due').value)suggest();}if(document.querySelector('#urgent')&&new URLSearchParams(location.search).get('urgent')==='1'){document.querySelector('#urgent').checked=true;filter();document.querySelector('#products').scrollIntoView();}function setTab(){let t=location.hash.slice(1);if(!['history','settings'].includes(t)||!document.getElementById(t))t='products';document.querySelector('#productView').hidden=t!=='products';for(const id of ['history','settings']){const el=document.getElementById(id);if(el)el.hidden=t!==id;}document.querySelectorAll('nav a').forEach(a=>{a.classList.toggle('active',a.dataset.tab===t);if(a.dataset.tab===t)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')})}window.addEventListener('hashchange',setTab);setTab();function makeTabs(panels,labels){if(!panels.length)return;const bar=document.createElement('div');bar.className='subtabs';panels[0].before(bar);const buttons=panels.map((p,i)=>{const b=document.createElement('button');b.type='button';b.textContent=labels[i];bar.append(b);return b});function show(i){panels.forEach((p,j)=>{p.hidden=i!==j;if(p.tagName==='DETAILS')p.open=i===j;buttons[j].classList.toggle('active',i===j);buttons[j].setAttribute('aria-pressed',String(i===j))})}buttons.forEach((b,i)=>b.onclick=()=>show(i));show(0)};{let p=Array.from(document.querySelectorAll('.settings-panel'));makeTabs(p,p.map(e=>e.dataset.label))}</script></html>'''
if __name__=='__main__':
    init()
    server=create_server(app,host='0.0.0.0',port=8099)
    def shutdown(signum,frame):
        stop_event.set()
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,shutdown)
    signal.signal(signal.SIGINT,shutdown)
    threading.Thread(target=worker,daemon=True).start()
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        server.close()
