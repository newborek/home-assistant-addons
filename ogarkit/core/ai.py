import json, re, threading, urllib.request, urllib.error, time
from datetime import datetime
from zoneinfo import ZoneInfo
from core.database import connection

LOCK=threading.Lock()
class AIError(Exception):
 def __init__(self,message,status=400):
  super().__init__(message);self.status=status

def init():
 with connection() as c:
  c.execute('CREATE TABLE IF NOT EXISTS ai_config(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
  c.execute('CREATE TABLE IF NOT EXISTS ai_requests(id INTEGER PRIMARY KEY,day TEXT,month TEXT,module TEXT,kind TEXT,success INTEGER DEFAULT 0,tokens INTEGER DEFAULT 0,error TEXT DEFAULT "")')
  c.execute('CREATE INDEX IF NOT EXISTS ai_requests_day ON ai_requests(day)')
  if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_usage'").fetchone() and not c.execute("SELECT 1 FROM ai_config WHERE key='legacy_imported'").fetchone():
   c.execute("INSERT INTO ai_requests(day,month,module,kind,success,tokens) SELECT day,month,'rzeczownik',kind,success,tokens FROM ai_usage")
   c.execute("INSERT INTO ai_config VALUES ('legacy_imported','true')")

def config():
 cfg={'ai_enabled':False,'gemini_api_key':'','gemini_model':'gemini-3.1-flash-lite','ai_daily_limit':450}
 try:
  with open('/data/options.json') as f:cfg.update(json.load(f))
 except (OSError,ValueError):pass
 with connection() as c:
  for k,v in c.execute("SELECT key,value FROM ai_config WHERE key<>'legacy_imported'"):cfg[k]=json.loads(v)
 return cfg

def save(form):
 cfg=config(); model=form.get('model','').strip()
 if not re.fullmatch(r'gemini-[a-zA-Z0-9.-]+',model):raise AIError('Nieprawidłowa nazwa modelu')
 try:limit=int(form.get('limit',''))
 except ValueError:raise AIError('Nieprawidłowy limit')
 if not 1<=limit<=450:raise AIError('Limit musi wynosić 1–450')
 key=form.get('key','').strip()
 if len(key)>512:raise AIError('Nieprawidłowy klucz')
 values={'ai_enabled':form.get('enabled')=='on','gemini_model':model,'ai_daily_limit':limit}
 if form.get('clear_key')=='on':values['gemini_api_key']=''
 elif key:values['gemini_api_key']=key
 with connection() as c:c.executemany('INSERT INTO ai_config VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',[(k,json.dumps(v)) for k,v in values.items()])

def dates():
 d=datetime.now(ZoneInfo('Europe/Warsaw'));return d.strftime('%Y-%m-%d'),d.strftime('%Y-%m')

def stats(module=None):
 day,month=dates()
 with connection() as c:
  c.row_factory=__import__('sqlite3').Row
  result=dict(c.execute("""SELECT COUNT(CASE WHEN day=? THEN 1 END) calls,COUNT(*) monthly_calls,COALESCE(SUM(CASE WHEN day=? THEN tokens END),0) daily_tokens,COALESCE(SUM(tokens),0) monthly_tokens,COUNT(CASE WHEN day=? AND kind IN ('photo','search','batch_photo','location_photo') AND success=1 THEN 1 END) photos,COUNT(CASE WHEN kind IN ('photo','search','batch_photo','location_photo') AND success=1 THEN 1 END) monthly_photos,COUNT(CASE WHEN success=0 THEN 1 END) failures FROM ai_requests WHERE month=? AND (? IS NULL OR module=?)""",(day,day,day,month,module,module)).fetchone())
  result['modules']=[dict(x) for x in c.execute('SELECT module,COUNT(*) calls,COALESCE(SUM(tokens),0) tokens FROM ai_requests WHERE month=? GROUP BY module',(month,))]
  result['errors']=[dict(x) for x in c.execute("SELECT day,module,kind,error FROM ai_requests WHERE error<>'' ORDER BY id DESC LIMIT 10")]
 return result

def generate(module,kind,parts,schema):
 cfg=config()
 if not cfg.get('ai_enabled') or not cfg.get('gemini_api_key'):raise AIError('Włącz AI i ustaw klucz w ustawieniach OgarKit')
 model=cfg['gemini_model']
 if not re.fullmatch(r'gemini-[a-zA-Z0-9.-]+',model):raise AIError('Nieprawidłowa nazwa modelu')
 payload=json.dumps({'contents':[{'parts':parts}],'generationConfig':{'responseMimeType':'application/json','responseSchema':schema}}).encode()
 with LOCK:
  for attempt in range(3):
   day,month=dates()
   with connection() as c:
    c.execute('BEGIN IMMEDIATE')
    if c.execute('SELECT COUNT(*) FROM ai_requests WHERE day=?',(day,)).fetchone()[0]>=min(450,max(1,int(cfg['ai_daily_limit']))):raise AIError('Osiągnięto lokalny limit dzienny',429)
    uid=c.execute('INSERT INTO ai_requests(day,month,module,kind) VALUES (?,?,?,?)',(day,month,module,kind)).lastrowid
   tokens=0
   try:
    req=urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent',data=payload,headers={'Content-Type':'application/json','x-goog-api-key':cfg['gemini_api_key']})
    with urllib.request.urlopen(req,timeout=25) as resp:result=json.load(resp)
    tokens=int(result.get('usageMetadata',{}).get('totalTokenCount',0))
    data=json.loads(''.join(p.get('text','') for p in result['candidates'][0]['content']['parts'] if not p.get('thought')))
    if not isinstance(data,dict):raise ValueError()
    with connection() as c:c.execute('UPDATE ai_requests SET success=1,tokens=? WHERE id=?',(tokens,uid))
    return data,tokens
   except urllib.error.HTTPError as e:
    message='Gemini HTTP '+str(e.code)
    with connection() as c:c.execute('UPDATE ai_requests SET error=? WHERE id=?',(message,uid))
    if e.code==503 and attempt<2:time.sleep(2**(attempt+1));continue
    raise AIError(message+' – sprawdź model, klucz lub limit',502)
   except (OSError,ValueError,KeyError,IndexError,TypeError):
    with connection() as c:c.execute('UPDATE ai_requests SET error=?,tokens=? WHERE id=?',('Błąd połączenia lub odpowiedzi',tokens,uid))
    raise AIError('Błąd połączenia lub odpowiedzi Gemini',502)

def test():
 data,tokens=generate('ogarkit','test',[{'text':'Zwróć JSON z polem ok ustawionym na true.'}],{'type':'OBJECT','properties':{'ok':{'type':'BOOLEAN'}},'required':['ok']})
 if data.get('ok') is not True:raise AIError('Test nieudany',502)
 return tokens
