import os, sqlite3, threading, time, calendar, json, signal
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from flask import Flask, request, redirect, render_template_string, abort
import requests
import io
from PIL import Image, ImageOps, UnidentifiedImageError
from flask import Response
from waitress import create_server
from flask import Blueprint
from core.database import DB
app=Blueprint('mrozownik',__name__)
Image.MAX_IMAGE_PIXELS=40_000_000
TZ=ZoneInfo('Europe/Warsaw')
ICONS={'steak': 'M4 13C4 3 17 1 27 7S46 20 43 32 29 47 17 42 3 29 4 13Z M11 14C8 24 15 37 25 36S39 29 35 20 17 7 11 14Z', 'pig': 'M8 16L5 5 18 11Q24 8 30 11L43 5 40 17Q48 29 36 39Q24 48 12 39Q0 29 8 16Z M14 20A2 2 0 1 0 18 20A2 2 0 1 0 14 20Z M30 20A2 2 0 1 0 34 20A2 2 0 1 0 30 20Z M15 30Q24 23 33 30V35Q24 40 15 35Z', 'chicken': 'M28 7Q36 3 40 12L47 16 40 20Q42 35 29 39V45H25V39H18V45H14V38Q2 33 4 20L14 26Q20 24 20 16Q20 9 28 7Z M33 12A2 2 0 1 0 37 12A2 2 0 1 0 33 12Z', 'turkey': 'M23 30C-5 24 0 2 12 12C8 -2 23 -2 24 12C29 -3 42 3 35 15C48 4 53 24 33 31L35 39H28V45H24V39H18V45H14V36Q14 29 23 30Z M28 28Q24 15 34 16Q42 16 39 23L45 25 38 28Z', 'fish': 'M3 24Q16 3 34 18L46 8V40L34 30Q16 45 3 24Z M13 19A3 3 0 1 0 19 19A3 3 0 1 0 13 19Z', 'fruit': 'M24 13Q10 3 5 18Q0 32 15 44Q21 47 24 41Q30 47 36 42Q49 29 42 16Q36 5 24 13Z M24 10Q23 0 36 1Q36 10 24 10Z', 'veg': 'M18 28C-1 29 -1 12 9 10C7 -2 24 -3 27 7C41 0 48 15 39 21Q42 32 29 29L32 44H16Z', 'mushroom': 'M2 25C2 -3 46 -3 46 25Q34 31 29 27L32 43Q24 48 16 43L19 27Q10 31 2 25Z', 'bread': 'M5 22Q0 15 9 8Q24 -2 39 8Q48 15 43 22V42H5Z M13 10L18 21 22 19 17 8Z M26 7L31 18 35 16 30 6Z', 'meal': 'M3 24H45Q42 40 29 42H19Q6 40 3 24Z M11 20Q6 13 12 7L16 9Q11 14 16 20Z M23 20Q18 11 24 3L28 5Q23 13 28 20Z', 'shrimp': 'M39 5Q5 -4 5 22Q5 44 31 39L41 46 45 35 33 32Q12 38 13 22Q13 10 28 12L23 22 37 19 44 9Z', 'box': 'M3 12L24 2 45 12 24 23Z M3 16L22 26V46L3 36Z M26 26L45 16V36L26 46Z'}
ICON_NAMES={'steak': 'Stek', 'pig': 'Świnka', 'chicken': 'Kurczak', 'turkey': 'Indyk', 'fish': 'Ryba', 'fruit': 'Owoc', 'veg': 'Warzywo', 'mushroom': 'Grzyb', 'bread': 'Chleb', 'meal': 'Danie', 'shrimp': 'Krewetka', 'box': 'Pudełko'}
def today(): return datetime.now(TZ).date()
def db():
    c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def init():
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS frz_freezer(id INTEGER PRIMARY KEY,name TEXT NOT NULL); CREATE TABLE IF NOT EXISTS frz_location(id INTEGER PRIMARY KEY,freezer INTEGER REFERENCES frz_freezer(id),name TEXT NOT NULL); CREATE TABLE IF NOT EXISTS frz_category(id INTEGER PRIMARY KEY,name TEXT UNIQUE,months INTEGER NOT NULL, icon TEXT NOT NULL, color TEXT NOT NULL); CREATE TABLE IF NOT EXISTS frz_product(id INTEGER PRIMARY KEY,name TEXT NOT NULL,qty REAL NOT NULL,unit TEXT NOT NULL,location INTEGER REFERENCES frz_location(id),category INTEGER REFERENCES frz_category(id),frozen TEXT NOT NULL,due TEXT NOT NULL,notes TEXT,used TEXT,photo BLOB); CREATE TABLE IF NOT EXISTS frz_settings(key TEXT PRIMARY KEY,value TEXT);''')
        for name,definition in [('door_entity',"TEXT NOT NULL DEFAULT ''"),('door_enabled','INTEGER NOT NULL DEFAULT 0'),('door_delay','INTEGER NOT NULL DEFAULT 30'),('door_min','INTEGER NOT NULL DEFAULT 3'),('door_alarm','INTEGER NOT NULL DEFAULT 0'),('door_alarm_seconds','INTEGER NOT NULL DEFAULT 120'),('door_notify',"TEXT NOT NULL DEFAULT ''")]:
            if name not in [r[1] for r in c.execute('PRAGMA table_info(frz_freezer)')]:
                c.execute('ALTER TABLE frz_freezer ADD COLUMN '+name+' '+definition)
        if 'layout' not in [r[1] for r in c.execute('PRAGMA table_info(frz_freezer)')]:
            c.execute("ALTER TABLE frz_freezer ADD COLUMN layout TEXT NOT NULL DEFAULT 'standard'")
        if not c.execute("SELECT 1 FROM frz_settings WHERE key='initialized'").fetchone():
            f=c.execute("INSERT INTO frz_freezer(name) VALUES ('Zamrażarka 1')").lastrowid
            c.executemany('INSERT INTO frz_location(freezer,name) VALUES (?,?)',[(f,f'Półka {i}') for i in range(1,6)]+[(f,f'Szuflada {i}') for i in range(1,4)])
            c.executemany('INSERT INTO frz_category(name,months,icon,color) VALUES (?,?,?,?)',[('Wołowina', 6, 'steak', '#ef5350'), ('Wieprzowina', 4, 'pig', '#f48fb1'), ('Kurczak', 9, 'chicken', '#fdd835'), ('Indyk', 9, 'turkey', '#a1887f'), ('Ryby', 3, 'fish', '#42a5f5'), ('Ryby tłuste', 2, 'fish', '#42a5f5'), ('Owoce', 8, 'fruit', '#ff9800'), ('Warzywa', 8, 'veg', '#66bb6a'), ('Grzyby', 6, 'mushroom', '#bcaaa4'), ('Pieczywo', 3, 'bread', '#d4a373'), ('Gotowe dania', 2, 'meal', '#ab47bc'), ('Owoce morza', 3, 'shrimp', '#26a69a'), ('Mielone wołowe', 3, 'steak', '#ef5350'), ('Mielone wieprzowe', 3, 'pig', '#f48fb1'), ('Mielone drobiowe', 3, 'chicken', '#fdd835'), ('Pierogi', 3, 'meal', '#ab47bc'), ('Inne', 3, 'box', '#90a4ae')])
            c.executemany('INSERT INTO frz_settings VALUES (?,?)',[('initialized','1'),('notify','notify.notify'),('weekday','0'),('hour','08:00'),('days','7'),('last',''),('click_path','/hassio/dashboard')])
def settings(c): return dict(c.execute('SELECT key,value FROM frz_settings').fetchall())
def rows(c): return c.execute('SELECT p.id,p.name,p.qty,p.unit,p.location,p.category,p.frozen,p.due,p.notes,p.used,p.photo IS NOT NULL AS has_photo,l.name AS loc,f.name AS freezer,c.name AS cat,c.icon,c.color FROM frz_product p JOIN frz_location l ON p.location=l.id JOIN frz_freezer f ON l.freezer=f.id JOIN frz_category c ON p.category=c.id ORDER BY p.due,p.id').fetchall()
def ha(path,data):
    r=requests.post('http://supervisor/core/api/'+path,json=data,headers={'Authorization':'Bearer '+os.environ['SUPERVISOR_TOKEN']},timeout=15); r.raise_for_status()
def notify(c,s,force=False):
    now=datetime.now(TZ); end=now.date()+timedelta(days=int(s['days'])-1)
    active=[p for p in rows(c) if not p['used']]; upcoming=[p for p in active if p['due']<=end.isoformat()]
    if not force and (now.weekday()!=int(s['weekday']) or now.strftime('%H:%M')<s['hour'] or s['last']==now.date().isoformat()): return
    if upcoming or force:
        msg='\n'.join(f"• {p['name']} – {p['qty']:g} {p['unit']} – {p['freezer']}, {p['loc']} (do {p['due']})" for p in upcoming) or 'Brak produktów wymagających uwagi.'
        ha('services/notify/'+s['notify'].split('.',1)[1],{'title':'Mrozownik – produkty do zużycia','message':msg,'data':{'clickAction':urgent_path(s),'url':urgent_path(s)}})
    if not force: c.execute("UPDATE frz_settings SET value=? WHERE key='last'",(now.date().isoformat(),))
stop_event=threading.Event()
def worker():
    while not stop_event.is_set():
        try:
            with db() as c:
                if not c.execute("SELECT enabled FROM modules WHERE slug='mrozownik'").fetchone()[0]:
                    stop_event.wait(60)
                    continue
                s=settings(c); active=[p for p in rows(c) if not p['used']]; t=today().isoformat(); end=(today()+timedelta(days=6)).isoformat(); soon=[p for p in active if t<=p['due']<=end]; expired=[p for p in active if p['due']<t]
                try: notify(c,s)
                except Exception as e: print('Powiadomienie:',e,flush=True)
                for key,val,attrs in [('products',len(active),{}),('expiring_week',len(soon),{}),('expired',len(expired),{}),('next_expiry',active[0]['due'] if active else 'unknown',{}),('expiring_list',len(soon),{'products':[p['name'] for p in soon]})]:
                    ha('states/sensor.ogarkit_mrozownik_'+key,{'state':val,'attributes':{'friendly_name':'Mrozownik '+key,'icon':'mdi:snowflake',**attrs}})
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
        p=c.execute('SELECT photo FROM frz_product WHERE id=?',(pid,)).fetchone()
        if not p or not p['photo']: abort(404)
        return Response(p['photo'],mimetype='image/webp',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
@app.errorhandler(413)
def too_large(e):
    return redirect('./?error=Zdjecie+przekracza+limit+20+MB')
@app.get('/')
def index():
    with db() as c:
        return render_template_string(HTML,contacts=[],products=rows(c),locations=c.execute('SELECT l.id,l.name,l.freezer AS freezer_id,f.name AS freezer FROM frz_location l JOIN frz_freezer f ON l.freezer=f.id ORDER BY f.id,l.id').fetchall(),freezers=c.execute('SELECT * FROM frz_freezer').fetchall(),cats=c.execute('SELECT * FROM frz_category ORDER BY name').fetchall(),s=settings(c),today=today().isoformat(),date=date,now=today(),edit=request.args.get('edit',type=int),adding=request.args.get('add')=='1',error=request.args.get('error',''),icons=ICONS,icon_names=ICON_NAMES)
@app.post('/action')
def action():
    f=request.form; a=f.get('action')
    try:
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            if a=='save':
                qty=float(f['qty']); assert 0<qty<1e9
                frozen=date.fromisoformat(f['frozen']); cat=c.execute('SELECT months FROM frz_category WHERE id=?',(f['category'],)).fetchone(); assert cat
                m=frozen.month-1+cat['months']; y=frozen.year+m//12; m=m%12+1
                due=date.fromisoformat(f['due']) if f['due'] else date(y,m,min(frozen.day,calendar.monthrange(y,m)[1])); assert due>=frozen
                assert f['name'].strip() and f['unit'].strip()
                values=(f['name'].strip(),qty,f['unit'],f['location'],f['category'],str(frozen),str(due),f.get('notes',''))
                upload=request.files.get('photo_camera') or request.files.get('photo_file')
                image=read_photo(upload) if upload and upload.filename else None
                if f.get('id'): c.execute('UPDATE frz_product SET name=?,qty=?,unit=?,location=?,category=?,frozen=?,due=?,notes=? WHERE id=? AND used IS NULL',values+(f['id'],))
                else: pid=c.execute('INSERT INTO frz_product(name,qty,unit,location,category,frozen,due,notes) VALUES (?,?,?,?,?,?,?,?)',values).lastrowid
                if f.get('id'): pid=int(f['id'])
                if image is not None or f.get('remove_photo'):
                    c.execute('UPDATE frz_product SET photo=? WHERE id=? AND used IS NULL',(image,pid))
                elif f.get('reuse_photo') and not f.get('id'):
                    match=c.execute('SELECT photo FROM frz_product WHERE id!=? AND lower(name)=lower(?) AND photo IS NOT NULL ORDER BY id DESC LIMIT 1',(pid,f['name'].strip())).fetchone()
                    if match: c.execute('UPDATE frz_product SET photo=? WHERE id=?',(match['photo'],pid))
            elif a=='consume':
                p=c.execute('SELECT * FROM frz_product WHERE id=? AND used IS NULL',(f['id'],)).fetchone(); assert p
                q=float(f['qty'].replace(',','.')); assert 0<q<=p['qty']
                if q==p['qty']: c.execute('UPDATE frz_product SET used=? WHERE id=?',(str(today()),p['id']))
                else:
                    c.execute('UPDATE frz_product SET qty=qty-? WHERE id=?',(q,p['id']))
                    c.execute('INSERT INTO frz_product(name,qty,unit,location,category,frozen,due,notes,used,photo) VALUES (?,?,?,?,?,?,?,?,?,?)',(p['name'],q,p['unit'],p['location'],p['category'],p['frozen'],p['due'],p['notes'],str(today()),p['photo']))
            elif a=='delete': c.execute('DELETE FROM frz_product WHERE id=?',(f['id'],))
            elif a=='freezer': c.execute('INSERT INTO frz_freezer(name) VALUES (?)',(f['name'].strip(),))
            elif a=='freezer_layout':
                assert f['layout'] in ('standard','door')
                c.execute('UPDATE frz_freezer SET layout=? WHERE id=?',(f['layout'],f['id']))
                if f['layout']=='door':
                    for name in ['Półka '+str(i) for i in range(1,5)]+['Szuflada '+str(i) for i in range(1,3)]+['Kieszeń '+str(i) for i in range(1,4)]:
                        if not c.execute('SELECT 1 FROM frz_location WHERE freezer=? AND name=? COLLATE NOCASE',(f['id'],name)).fetchone():
                            c.execute('INSERT INTO frz_location(freezer,name) VALUES (?,?)',(f['id'],name))
            elif a=='door_settings':
                import re
                entity=f.get('door_entity',''); service=f.get('door_notify','').strip()
                enabled=int('door_enabled' in f); delay=int(f['door_delay']); minimum=int(f['door_min']); alarm=int('door_alarm' in f); seconds=int(f['door_alarm_seconds'])
                assert (not entity or re.fullmatch(r'binary_sensor\.[a-z0-9_]+',entity)) and (not enabled or entity)
                assert not service or re.fullmatch(r'notify\.[a-z0-9_]+',service)
                assert 0<=delay<=600 and 0<=minimum<=120 and 10<=seconds<=3600
                c.execute('UPDATE frz_freezer SET door_entity=?,door_enabled=?,door_delay=?,door_min=?,door_alarm=?,door_alarm_seconds=?,door_notify=? WHERE id=?',(entity,enabled,delay,minimum,alarm,seconds,service,f['id']))
            elif a=='rename_freezer':
                assert f['name'].strip()
                c.execute('UPDATE frz_freezer SET name=? WHERE id=?',(f['name'].strip(),f['id']))
            elif a=='remove_freezer':
                if c.execute('SELECT 1 FROM frz_location WHERE freezer=?',(f['id'],)).fetchone(): raise ValueError('Najpierw usuń lub przenieś lokalizacje')
                c.execute('DELETE FROM frz_freezer WHERE id=?',(f['id'],))
            elif a=='location': c.execute('INSERT INTO frz_location(freezer,name) VALUES (?,?)',(f['freezer'],f['name'].strip()))
            elif a=='rename': c.execute('UPDATE frz_location SET name=? WHERE id=?',(f['name'].strip(),f['id']))
            elif a=='remove_location':
                if c.execute('SELECT 1 FROM frz_product WHERE location=?',(f['id'],)).fetchone(): raise ValueError('Lokalizacja zawiera produkty lub historię. Najpierw przenieś aktywne produkty; historia musi pozostać.')
                c.execute('DELETE FROM frz_location WHERE id=?',(f['id'],))
            elif a=='transfer_location':
                assert f['id']!=f['target']
                assert c.execute('SELECT 1 FROM frz_location WHERE id=?',(f['target'],)).fetchone()
                c.execute('UPDATE frz_product SET location=? WHERE location=? AND used IS NULL',(f['target'],f['id']))
            elif a=='category':
                n=int(f['months']); assert 1<=n<=60
                import re
                assert f['icon'] in ICONS and re.fullmatch(r'#[0-9a-fA-F]{6}',f['color'])
                c.execute('INSERT INTO frz_category(name,months,icon,color) VALUES (?,?,?,?) ON CONFLICT(name) DO UPDATE SET months=excluded.months,icon=excluded.icon,color=excluded.color',(f['name'].strip(),n,f['icon'],f['color']))
            elif a=='settings':
                assert f['notify'].startswith('notify.') and f['notify'][7:].replace('_','').isalnum(); assert 0<=int(f['weekday'])<=6 and 1<=int(f['days'])<=30; datetime.strptime(f['hour'],'%H:%M')
                import re
                if not re.fullmatch(r'/[a-zA-Z0-9_/-]+',f['click_path']) or '//' in f['click_path']: raise ValueError('Podaj względną ścieżkę panelu HA, np. /8f5be36b_ogarkit')
                for k in ['notify','weekday','hour','days','click_path']: c.execute('UPDATE frz_settings SET value=? WHERE key=?',(f[k],k))
            elif a=='door_test':
                freezer=c.execute('SELECT * FROM frz_freezer WHERE id=?',(f['id'],)).fetchone(); assert freezer
                s=settings(c);door_reminder(freezer,s,freezer['door_notify'] or s['notify'])
            elif a=='test': notify(c,settings(c),True)
            else: abort(400)
    except (ValueError,AssertionError,KeyError,sqlite3.Error,requests.RequestException) as e:
        from urllib.parse import urlencode
        params={'error':'Nie zapisano: '+(str(e) or 'sprawdź dane')}
        if a=='save': params.update({'edit':f['id']} if f.get('id') else {'add':'1'})
        if a in ('location','rename','remove_location','transfer_location'): params['sub']=2
        if a in ('freezer','rename_freezer','remove_freezer','freezer_layout','door_settings','door_test'): params['sub']=1
        return redirect('./?'+urlencode(params)+('#settings' if a in ('settings','test') or 'sub' in params else '#freezers' if f.get('return_view')=='freezers' else ''))
    if a in ('settings','test'): return redirect('./?success='+('test' if a=='test' else 'settings')+'#settings')
    if a in ('freezer','rename_freezer','remove_freezer','freezer_layout','door_settings','door_test'): return redirect('./?sub=1#settings')
    if a in ('location','rename','remove_location','transfer_location'): return redirect('./?sub=2#settings')
    if a=='consume' and f.get('return_view')=='freezers': return redirect('./#freezers')
    return redirect('./')

from .templates import HTML

@app.before_request
def check_enabled():
    with db() as c:
        row=c.execute("SELECT enabled FROM modules WHERE slug='mrozownik'").fetchone()
    if not row or not row[0]:abort(404)

@app.get('/contacts')
def contacts():
    from flask import jsonify
    try:
        return jsonify([{'id':x['entity_id'],'name':x.get('attributes',{}).get('friendly_name') or x['entity_id']} for x in ha_states() if x['entity_id'].startswith('binary_sensor.') and x.get('attributes',{}).get('device_class') in ('door','opening','window','garage_door')])
    except Exception:
        return jsonify(error='Nie udało się pobrać kontaktronów.'),503

def ha_states():
    r=requests.get('http://supervisor/core/api/states',headers={'Authorization':'Bearer '+os.environ['SUPERVISOR_TOKEN']},timeout=10)
    r.raise_for_status()
    return r.json()

def door_worker():
    tracked={}
    while not stop_event.is_set():
        try:
            with db() as c:
                enabled=c.execute("SELECT enabled FROM modules WHERE slug='mrozownik'").fetchone()
                freezers=c.execute('SELECT * FROM frz_freezer WHERE door_enabled=1 AND door_entity!=\'\'').fetchall() if enabled and enabled[0] else []
                s=settings(c)
            if not freezers:
                tracked.clear();stop_event.wait(5);continue
            states={x['entity_id']:x['state'] for x in ha_states()}
            now=time.monotonic()
            tracked={k:v for k,v in tracked.items() if k in {f['id'] for f in freezers}}
            for f in freezers:
                key=f['id']; entity=f['door_entity']; state=states.get(entity)
                if state not in ('on','off'):
                    tracked.pop(key,None);continue
                t=tracked.get(key)
                if not t or t['entity']!=entity:
                    tracked[key]={'entity':entity,'state':state,'opened':now if state=='on' else None,'due':None,'alarm':False};continue
                if state=='on' and t['state']=='off':
                    t.update(opened=now,due=None,alarm=False)
                if state=='off' and t['state']=='on':
                    if t['opened'] is not None and now-t['opened']>=f['door_min']:t['due']=now+f['door_delay']
                    t['opened']=None
                t['state']=state
                service=f['door_notify'] or s['notify']
                if not service.startswith('notify.'):continue
                path=door_path(s,key)
                if state=='on' and f['door_alarm'] and not t['alarm'] and t['opened'] is not None and now-t['opened']>=f['door_alarm_seconds']:
                    ha('services/notify/'+service.split('.',1)[1],{'title':'Mrozownik – otwarte drzwi','message':f['name']+': sprawdź drzwi.','data':{'clickAction':path,'url':path}})
                    t['alarm']=True
                if state=='off' and t['due'] is not None and now>=t['due']:
                    door_reminder(f,s,service)
                    t['due']=None
        except Exception as e:
            print('Mrozownik kontaktron:',type(e).__name__,flush=True)
        stop_event.wait(2)

def urgent_path(s):
    panel=s['click_path'].rstrip('/')
    if panel=='/hassio/dashboard':panel='/8f5be36b_ogarkit'
    return panel+'#/module/mrozownik/?urgent=1'

def door_path(s,key):
    # HA frontend panel path; ingress subroute is encoded in the fragment.
    panel=s['click_path'].rstrip('/')
    if panel=='/hassio/dashboard':panel='/8f5be36b_ogarkit'
    return panel+'#/module/mrozownik/?freezer='+str(key)

def door_reminder(f,s,service):
    import re
    if not re.fullmatch(r'notify\.[a-z0-9_]+',service):raise ValueError('Nieprawidłowa usługa powiadomień')
    key=str(f['id']);path=door_path(s,key)
    ha('services/notify/'+service.split('.',1)[1],{'title':'Mrozownik – '+f['name'],'message':'Czy zmieniłeś zawartość zamrażarki?','data':{'tag':'ogarkit_freezer_'+key,'clickAction':path,'url':path,'actions':[{'action':'URI','title':'TAK','uri':path},{'action':'OGARKIT_FREEZER_NO_'+key,'title':'NIE'}]}})

def door_action_worker():
    import websocket
    import re
    while not stop_event.is_set():
        ws=None
        try:
            ws=websocket.create_connection('ws://supervisor/core/websocket',header=['Authorization: Bearer '+os.environ['SUPERVISOR_TOKEN']],timeout=15)
            first=json.loads(ws.recv())
            if first.get('type')=='auth_required':
                ws.send(json.dumps({'type':'auth','access_token':os.environ['SUPERVISOR_TOKEN']}))
                first=json.loads(ws.recv())
            if first.get('type')!='auth_ok':raise RuntimeError('HA websocket auth')
            ws.send(json.dumps({'id':1,'type':'subscribe_events','event_type':'mobile_app_notification_action'}))
            result=json.loads(ws.recv())
            if not result.get('success'):raise RuntimeError('HA websocket subscribe')
            while not stop_event.is_set():
                try: event=json.loads(ws.recv())
                except websocket.WebSocketTimeoutException:
                    ws.ping();continue
                if event.get('type')!='event':continue
                data=event.get('event',{}).get('data',{})
                match=re.fullmatch(r'OGARKIT_FREEZER_NO_(\d+)',str(data.get('action','')))
                if not match:continue
                key=int(match[1])
                with db() as c:
                    enabled=c.execute("SELECT enabled FROM modules WHERE slug='mrozownik'").fetchone()
                    f=c.execute('SELECT * FROM frz_freezer WHERE id=?',(key,)).fetchone()
                    s=settings(c)
                if not enabled or not enabled[0] or not f:continue
                service=f['door_notify'] or s['notify']
                if re.fullmatch(r'notify\.[a-z0-9_]+',service):
                    ha('services/notify/'+service.split('.',1)[1],{'message':'clear_notification','data':{'tag':'ogarkit_freezer_'+str(key)}})
        except Exception as e:
            print('Mrozownik akcje powiadomień:',type(e).__name__,flush=True)
        finally:
            if ws:
                try:ws.close()
                except Exception:pass
        stop_event.wait(5)
