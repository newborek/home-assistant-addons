"""Local, single-worker document extraction."""
import io, time, subprocess, tempfile, unicodedata, re, logging
from pathlib import Path
from PIL import Image, ImageOps
from core.database import connection

MAX_PAGES=50
MAX_TEXT=500000
log=logging.getLogger(__name__)

def normalize(s):
 return ''.join(c for c in unicodedata.normalize('NFD',s.lower().replace('ł','l')) if not unicodedata.combining(c))

def init():
 with connection() as c:
  c.execute("""CREATE TABLE IF NOT EXISTS doc_ocr(id TEXT PRIMARY KEY REFERENCES doc_document(id) ON DELETE CASCADE,status TEXT NOT NULL DEFAULT 'pending',text TEXT NOT NULL DEFAULT '',normalized TEXT NOT NULL DEFAULT '',message TEXT NOT NULL DEFAULT '')""")
  c.execute("INSERT OR IGNORE INTO doc_ocr(id) SELECT id FROM doc_document")
  c.execute("UPDATE doc_ocr SET status='pending' WHERE status='processing'")
  c.execute("INSERT OR IGNORE INTO schema_version VALUES (4)")

def run(args,timeout=45):
 p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=True)
 return p.stdout.decode('utf-8',errors='replace')

def recognize(path):
 return run(['tesseract',str(path),'stdout','-l','pol+eng'],60)

def extract(raw,mime):
 with tempfile.TemporaryDirectory(prefix='ogarkit-ocr-') as tmp:
  p=Path(tmp)
  if mime!='application/pdf':
   with Image.open(io.BytesIO(raw)) as im:
    im=ImageOps.exif_transpose(im).convert('RGB')
    im.thumbnail((3000,3000))
    im.save(p/'image.png')
   return recognize(p/'image.png')[:MAX_TEXT],''
  pdf=p/'input.pdf';pdf.write_bytes(raw)
  info=run(['pdfinfo',str(pdf)])
  match=re.search(r'^Pages:\s+(\d+)',info,re.M)
  if not match:raise ValueError('Nie można odczytać liczby stron PDF.')
  pages=int(match.group(1));parts=[];size=0;message=''
  for n in range(1,min(pages,MAX_PAGES)+1):
   t=run(['pdftotext','-f',str(n),'-l',str(n),'-layout',str(pdf),'-'])
   if len(re.sub(r'\W','',t))<20:
    run(['pdftoppm','-f',str(n),'-l',str(n),'-scale-to','2500','-singlefile','-png',str(pdf),str(p/'page')])
    t=recognize(p/'page.png')
   part=f'\n--- Strona {n} ---\n'+t
   parts.append(part);size+=len(part)
   if size>=MAX_TEXT:
    message='Osiągnięto limit tekstu.';break
  if pages>MAX_PAGES:message+=' Przetworzono maksymalnie 50 stron.'
  return ''.join(parts)[:MAX_TEXT],message.strip()

def worker():
 while True:
  try:
   with connection() as c:
    c.execute('BEGIN IMMEDIATE')
    enabled=c.execute("SELECT enabled FROM modules WHERE slug='dokumentator'").fetchone()
    row=c.execute("SELECT d.id,d.content,d.mime FROM doc_document d JOIN doc_ocr o ON o.id=d.id WHERE o.status='pending' ORDER BY d.created LIMIT 1").fetchone() if enabled and enabled[0] else None
    if row:c.execute("UPDATE doc_ocr SET status='processing' WHERE id=?",(row[0],))
   if not row:time.sleep(3);continue
   ident,raw,mime=row
   try:
    value,message=extract(raw,mime)
    if not re.search(r'\w',re.sub(r'--- Strona \d+ ---','',value)):message=(message+' Nie rozpoznano tekstu.').strip()
    status='done'
   except Exception as e:
    log.warning('OCR %s: %s',ident,type(e).__name__)
    value='';status='error'
    if isinstance(e,subprocess.TimeoutExpired):message='Przekroczono czas OCR. Ponów próbę.'
    elif isinstance(e,FileNotFoundError):message='Brak programu OCR w kontenerze.'
    elif isinstance(e,subprocess.CalledProcessError):message='Błąd programu '+str(e.cmd[0])+' (kod '+str(e.returncode)+').'
    else:message='Nie udało się odczytać dokumentu ('+type(e).__name__+').'
   with connection() as c:
    c.execute("UPDATE doc_ocr SET status=?,text=?,normalized=?,message=? WHERE id=? AND status='processing'",(status,value,normalize(value),message,ident))
    if status=='done':
     match=re.search(r'(?im)^\s*(?:pacjent(?:ka)?|imię i nazwisko(?: pacjenta)?)\s*:\s*([^\n]{3,100})',value)
     if match:
      candidate=match.group(1).strip()
      if re.fullmatch(r"[^\W\d_]+(?:[- ][^\W\d_]+){1,3}",candidate):
       c.execute("UPDATE doc_document SET person=? WHERE id=? AND person='' AND category='Badania lekarskie'",(candidate,ident))
  except Exception:
   log.exception('Document OCR worker')
   time.sleep(5)
