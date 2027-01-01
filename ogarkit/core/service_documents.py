"""Explicit local sharing of documents with individual service tasks."""
from core import ro_guide

SHARED = 'd.service_shared=1 AND d.private=0 AND d.masked=0'


def init(c, normalize):
    # The Dokumentator initializes its document and OCR tables first.
    if 'service_shared' not in [r[1] for r in c.execute('PRAGMA table_info(doc_document)')]:
        c.execute('ALTER TABLE doc_document ADD COLUMN service_shared INTEGER NOT NULL DEFAULT 0 CHECK(service_shared IN (0,1))')
    c.execute('CREATE TABLE IF NOT EXISTS svc_document(task INTEGER NOT NULL REFERENCES svc_task(id) ON DELETE CASCADE, document TEXT NOT NULL REFERENCES doc_document(id) ON DELETE CASCADE, PRIMARY KEY(task,document))')
    c.execute('CREATE TABLE IF NOT EXISTS doc_builtin_seed(id TEXT PRIMARY KEY)')
    # Only seed once. Never resurrect a user's deleted or unshared document.
    if not c.execute('SELECT 1 FROM doc_builtin_seed WHERE id=?', (ro_guide.DOC_ID,)).fetchone():
        c.execute("INSERT OR IGNORE INTO doc_category VALUES ('Instrukcje')")
        c.execute("""INSERT OR IGNORE INTO doc_document(id,title,category,tags,note,doc_date,filename,mime,content,private,masked,service_shared)
                     VALUES (?,?,'Instrukcje','RO, TDS, osmoza, membrana',?,'','instrukcja-pomiaru-tds-ro.pdf','application/pdf',?,0,0,1)""",
                  (ro_guide.DOC_ID, ro_guide.TITLE, ro_guide.NOTE, ro_guide.pdf()))
        c.execute("INSERT OR IGNORE INTO doc_ocr(id,status,text,normalized,message) VALUES (?,'done',?,?,'')",
                  (ro_guide.DOC_ID, ro_guide.TEXT, normalize(ro_guide.TEXT)))
        c.execute('INSERT INTO doc_builtin_seed VALUES (?)', (ro_guide.DOC_ID,))


def available(c):
    return [dict(id=r[0], title=r[1]) for r in c.execute(
        'SELECT d.id,d.title FROM doc_document d WHERE '+SHARED+' ORDER BY d.title COLLATE NOCASE')]


def links(c):
    # A built-in guide follows its stable template key, including older RO tasks.
    result = {}
    for task, ident, title in c.execute(
            'SELECT l.task,d.id,d.title FROM svc_document l JOIN doc_document d ON d.id=l.document WHERE '+SHARED+' ORDER BY d.title COLLATE NOCASE'):
        result.setdefault(task, {})[ident] = dict(id=ident, title=title, automatic=False)
    for task, ident, title in c.execute(
            "SELECT t.id,d.id,d.title FROM svc_task t JOIN doc_document d ON d.id=? WHERE t.ro_template_key='tds' AND "+SHARED, (ro_guide.DOC_ID,)):
        result.setdefault(task, {})[ident] = dict(id=ident, title=title, automatic=True)
    return {t: list(docs.values()) for t,docs in result.items()}


def link(c, task, ident):
    if not c.execute('SELECT 1 FROM svc_task WHERE id=?', (task,)).fetchone():
        return False
    if not c.execute('SELECT 1 FROM doc_document d WHERE d.id=? AND '+SHARED, (ident,)).fetchone():
        return False
    c.execute('INSERT OR IGNORE INTO svc_document(task,document) VALUES (?,?)', (task,ident))
    return True


def unlink(c, task, ident):
    c.execute('DELETE FROM svc_document WHERE task=? AND document=?', (task,ident))


def revoke(c, ident):
    c.execute('DELETE FROM svc_document WHERE document=?', (ident,))


def file(c, task, ident):
    return c.execute("""SELECT d.content,d.mime,d.filename FROM doc_document d JOIN svc_task t ON t.id=?
                       WHERE d.id=? AND """+SHARED+"""
                       AND (EXISTS (SELECT 1 FROM svc_document l WHERE l.task=t.id AND l.document=d.id)
                       OR (d.id=? AND t.ro_template_key='tds'))""",
                     (task,ident,ro_guide.DOC_ID)).fetchone()
