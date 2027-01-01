"""Local document sharing and the built-in RO guide."""
import sqlite3
import unittest
from unittest.mock import patch
from core import ro_guide, service_documents as sd


class ServiceDocumentTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.c.execute('PRAGMA foreign_keys=ON')
        self.c.executescript("""
            CREATE TABLE svc_task(id INTEGER PRIMARY KEY,ro_template_key TEXT);
            INSERT INTO svc_task VALUES (1,'tds'),(2,'membrane'),(3,NULL);
            CREATE TABLE doc_document(id TEXT PRIMARY KEY,title TEXT,category TEXT,tags TEXT,note TEXT,doc_date TEXT,
              filename TEXT,mime TEXT,content BLOB,private INTEGER DEFAULT 0,masked INTEGER DEFAULT 0);
            CREATE TABLE doc_category(name TEXT PRIMARY KEY COLLATE NOCASE);
            CREATE TABLE doc_ocr(id TEXT PRIMARY KEY REFERENCES doc_document(id) ON DELETE CASCADE,status TEXT,
              text TEXT,normalized TEXT,message TEXT);
        """)
        with patch.object(ro_guide,'pdf',return_value=b'%PDF-fixture'):
            sd.init(self.c,str.lower)

    def tearDown(self):
        self.c.close()

    def add_doc(self, ident, private=0, masked=0, shared=1):
        self.c.execute('INSERT INTO doc_document(id,title,mime,filename,content,private,masked,service_shared) VALUES (?,?,?,?,?,?,?,?)',
                       (ident,ident,'application/pdf',ident+'.pdf',b'%PDF-test',private,masked,shared))

    def test_seed_and_automatic_link_for_old_and_new_tasks(self):
        self.assertEqual(len(sd.available(self.c)),1)
        self.assertEqual(sd.links(self.c)[1][0]['id'],ro_guide.DOC_ID)
        self.assertTrue(sd.links(self.c)[1][0]['automatic'])
        self.assertIsNotNone(sd.file(self.c,1,ro_guide.DOC_ID))
        self.assertIsNone(sd.file(self.c,2,ro_guide.DOC_ID))
        self.c.execute("INSERT INTO svc_task VALUES (4,'tds')")
        self.assertIsNotNone(sd.file(self.c,4,ro_guide.DOC_ID))
        self.c.execute("UPDATE doc_document SET service_shared=0 WHERE id=?",(ro_guide.DOC_ID,))
        sd.init(self.c,str.lower)
        self.assertIsNone(sd.file(self.c,1,ro_guide.DOC_ID))
        self.c.execute("DELETE FROM doc_document WHERE id=?",(ro_guide.DOC_ID,))
        sd.init(self.c,str.lower)
        self.assertFalse(sd.available(self.c))

    def test_explicit_links_permissions_and_revocation(self):
        self.add_doc('standard')
        self.add_doc('private',private=1)
        self.add_doc('masked',masked=1)
        self.add_doc('hidden',shared=0)
        self.assertEqual({x['id'] for x in sd.available(self.c)},{ro_guide.DOC_ID,'standard'})
        self.assertFalse(sd.link(self.c,3,'private'))
        self.assertFalse(sd.link(self.c,3,'masked'))
        self.assertFalse(sd.link(self.c,3,'hidden'))
        self.assertFalse(sd.link(self.c,999,'standard'))
        self.assertIsNone(sd.file(self.c,3,'standard'))
        self.assertTrue(sd.link(self.c,3,'standard'))
        self.assertTrue(sd.link(self.c,3,'standard'))
        self.assertEqual(len(sd.links(self.c)[3]),1)
        self.assertIsNotNone(sd.file(self.c,3,'standard'))
        self.c.execute("UPDATE doc_document SET private=1 WHERE id='standard'")
        self.assertIsNone(sd.file(self.c,3,'standard'))
        sd.revoke(self.c,'standard')
        self.c.execute("UPDATE doc_document SET private=0 WHERE id='standard'")
        self.assertIsNone(sd.file(self.c,3,'standard'))
        self.assertTrue(sd.link(self.c,3,'standard'))
        sd.unlink(self.c,3,'standard')
        self.assertIsNone(sd.file(self.c,3,'standard'))
        self.assertTrue(sd.link(self.c,3,'standard'))
        self.c.execute("DELETE FROM svc_task WHERE id=3")
        self.assertEqual(self.c.execute('SELECT count(*) FROM svc_document').fetchone()[0],0)


if __name__ == '__main__':
    unittest.main()
