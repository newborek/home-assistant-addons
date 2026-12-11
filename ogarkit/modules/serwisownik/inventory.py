import math, urllib.parse
from modules.rzeczownik.routes import paths, loanloc, log

def enabled(c):
 return bool(c.execute("SELECT enabled FROM modules WHERE slug='rzeczownik'").fetchone()[0])

def catalog(c):
 return {'locations':[{'id':l['id'],'path':l['path']} for l in paths(c) if not loanloc(c,l['id'])], 'categories':[r[0] for r in c.execute('SELECT name FROM category ORDER BY name')]}

def items(c):
 result=[]; locs={l['id']:l['path'] for l in paths(c)}
 for p in c.execute('SELECT item.*,integration_ids.uid FROM item JOIN integration_ids ON item.id=integration_ids.item WHERE service_shared=1 ORDER BY name'):
  locations=[{'id':s['loc'],'path':locs[s['loc']],'quantity':s['qty'],'loaned':loanloc(c,s['loc'])} for s in c.execute('SELECT loc,qty FROM stock WHERE item=? AND qty>0 ORDER BY loc',(p['id'],))]
  result.append({'id':p['uid'],'name':p['name'],'unit':p['unit'],'tags':p['tags'],'quantity':sum(l['quantity'] for l in locations),'available_quantity':sum(l['quantity'] for l in locations if not l['loaned']),'locations':locations})
 return result

def call(c,path,payload=None):
 if not enabled(c):raise RuntimeError('Rzeczownik wyłączony')
 if path=='health':return {'api_version':'wewnętrzne 1'}
 if path=='catalog':return catalog(c)
 if path.startswith('items/'):
  p=next((p for p in items(c) if p['id']==path[6:]),None)
  if not p:raise RuntimeError('Część niedostępna lub nieudostępniona')
  return p
 if path.startswith('items?'):
  q=urllib.parse.parse_qs(path.partition('?')[2]); term=q.get('q',[''])[0].casefold(); offset=max(0,int(q.get('offset',['0'])[0])); limit=min(200,max(1,int(q.get('limit',['100'])[0])))
  rows=[p for p in items(c) if term in (p['name']+' '+(p['tags'] or '')).casefold()]
  return {'items':rows[offset:offset+limit],'total':len(rows)}
 if path=='items' and payload:
  p=payload; name=p['name'].strip(); unit=p['unit'].strip(); n=float(p['quantity']); loc=int(p['location']); cat=p.get('category','').strip()
  if not name or not unit or not math.isfinite(n) or n<0 or loc not in {l['id'] for l in catalog(c)['locations']}:raise RuntimeError('Nieprawidłowe dane części')
  if cat:c.execute('INSERT OR IGNORE INTO category VALUES (?)',(cat,))
  i=c.execute('INSERT INTO item(name,unit,category,note,tags,service_shared) VALUES (?,?,?,?,?,1)',(name,unit,cat,p.get('note',''),p.get('tags',''))).lastrowid
  if n:c.execute('INSERT INTO stock VALUES (?,?,?)',(i,loc,n))
  log(c,'Serwisownik: dodano '+name)
  return {'id':c.execute('SELECT uid FROM integration_ids WHERE item=?',(i,)).fetchone()[0],'name':name,'unit':unit}
 if path=='consume' and payload:
  for p in payload['items']:
   row=c.execute('SELECT item.id,item.name,item.unit FROM item JOIN integration_ids ON item.id=integration_ids.item WHERE uid=? AND service_shared=1',(p['id'],)).fetchone()
   n=float(p['quantity'])
   if not row or row['unit']!=p['unit'] or not math.isfinite(n) or n<=0:raise RuntimeError('Nieprawidłowa lub niedostępna część')
   stocks=[s for s in c.execute('SELECT loc,qty FROM stock WHERE item=? AND qty>0 ORDER BY loc',(row['id'],)) if not loanloc(c,s['loc'])]
   if sum(s['qty'] for s in stocks)<n:raise RuntimeError('Brak części: '+row['name'])
   for s in stocks:
    take=min(n,s['qty']);c.execute('UPDATE stock SET qty=qty-? WHERE item=? AND loc=?',(take,row['id'],s['loc']));n-=take
    log(c,'Serwisownik: zużyto '+row['name']+' '+str(take)+' '+row['unit'])
    if n<=0:break
   c.execute('DELETE FROM stock WHERE item=? AND qty=0',(row['id'],))
  return {'ok':True}
 raise RuntimeError('Nieznana operacja')
