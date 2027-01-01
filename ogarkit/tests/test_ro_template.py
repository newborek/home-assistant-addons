"""Run with python -m unittest discover -s tests -p test_ro_template.py from ogarkit."""
import datetime
import sqlite3
import unittest

from modules.serwisownik import ro_template as ro


class ROTemplateTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript("""
            CREATE TABLE svc_device(id INTEGER PRIMARY KEY);
            CREATE TABLE svc_task(id INTEGER PRIMARY KEY,device INTEGER REFERENCES svc_device(id) ON DELETE CASCADE,
                name TEXT NOT NULL,months INTEGER DEFAULT 0,days INTEGER DEFAULT 0,usage REAL DEFAULT 0,last TEXT,
                baseline REAL,part TEXT,notes TEXT);
            CREATE TABLE svc_history(id INTEGER PRIMARY KEY,task INTEGER REFERENCES svc_task(id) ON DELETE CASCADE,date TEXT);
            CREATE TABLE svc_material(task INTEGER REFERENCES svc_task(id) ON DELETE CASCADE, name TEXT);
            INSERT INTO svc_device VALUES (1),(2);
        """)
        ro.migrate(self.db)

    def tearDown(self):
        self.db.close()

    def rows(self, device=1):
        return {r['ro_template_key']: r for r in self.db.execute('SELECT * FROM svc_task WHERE device=?', (device,))}

    def apply(self, pre=3, inline=2, tank=True, last='2026-12-01', device=1):
        ro.apply_template(self.db, device, pre, inline, tank, last)

    def test_default_and_extension_preserve_history(self):
        self.apply()
        rows = self.rows()
        self.assertEqual(len(rows), 13)
        self.assertEqual(rows['pre:3']['months'], 6)
        self.assertEqual(rows['inline:2']['months'], 12)
        self.assertEqual(rows['membrane']['months'], 24)
        self.assertEqual(ro.current_options([(t, None) for t in rows.values()]), (3, 2, True))
        first = rows['inline:1']['id']
        self.db.execute("UPDATE svc_task SET name='Węgiel',months=9,last='2026-12-20',notes='własne',part='ABC' WHERE id=?", (first,))
        self.db.execute("INSERT INTO svc_history(task,date) VALUES (?,'2026-12-20')", (first,))
        self.db.execute("INSERT INTO svc_material VALUES (?,'wkład')", (first,))
        self.apply(inline=3, last='2027-01-01')
        self.apply(inline=3, last=None)
        rows = self.rows()
        self.assertEqual(len(rows), 14)
        self.assertEqual(rows['inline:3']['last'], '2027-01-01')
        self.assertEqual(tuple(rows['inline:1'][k] for k in ('id','name','months','last','notes','part')),
                         (first,'Węgiel',9,'2026-12-20','własne','ABC'))
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM svc_history').fetchone()[0], 1)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM svc_material').fetchone()[0], 1)
        self.assertEqual(ro.current_options([(t, None) for t in rows.values()]), (3, 3, True))
        self.apply(pre=0, inline=0, tank=False)
        self.assertEqual(len(self.rows()), 14)

    def test_optional_tank_no_date_and_independent_devices(self):
        self.apply(pre=0, inline=1, tank=False, last=None, device=2)
        rows = self.rows(2)
        self.assertNotIn('tank_pressure', rows)
        self.assertNotIn('pre:1', rows)
        self.assertEqual(len(rows), 8)
        self.assertTrue(all(t['last'] is None for t in rows.values()))
        self.assertEqual(ro.current_options([(t, None) for t in rows.values()]), (0, 1, False))
        self.assertFalse(self.rows())
        self.db.execute('DELETE FROM svc_device WHERE id=2')
        self.assertFalse(self.rows(2))

    def test_migration_adopts_identical_existing_task(self):
        ro.migrate(self.db)
        task = self.db.execute("INSERT INTO svc_task(device,name,months,last) VALUES (1,'Wymiana filtra liniowego nr 1',8,'2026-12-10')").lastrowid
        self.apply()
        self.assertEqual(self.rows()['inline:1']['id'], task)
        self.assertEqual(self.rows()['inline:1']['months'], 8)
        self.assertEqual(self.rows()['inline:1']['last'], '2026-12-10')

    def test_validation(self):
        today = datetime.date(2027, 1, 1)
        valid = dict(pre_filters='3', inline_filters='12', tank='1', last='2026-12-01')
        self.assertEqual(ro.read_options(valid, today), (3, 12, True, '2026-12-01'))
        for invalid in ({'pre_filters':'-1'}, {'inline_filters':'13'}, {'inline_filters':'1.5'},
                        {'last':'2027-01-02'}, {'last':'wrong'}):
            with self.assertRaises(ValueError):
                ro.read_options(dict(valid, **invalid), today)


if __name__ == '__main__':
    unittest.main()
