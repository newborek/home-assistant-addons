"""Integration tests with temp SQLite DB and a fake Gemini response (no network)."""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urljoin

from flask import Flask
from PIL import Image

temp = tempfile.TemporaryDirectory()
os.environ['OGARKIT_DB'] = str(Path(temp.name) / 'ogarkit.db')
from core import database, ai
database.init()
from modules.rzeczownik import routes, batch
ai.init()

app = Flask(__name__, template_folder=str(Path(__file__).resolve().parents[1] / 'templates'),
            static_folder=str(Path(__file__).resolve().parents[1] / 'static'))
app.register_blueprint(routes.app, url_prefix='/module/rzeczownik')
app.config['TESTING'] = True
BASE = '/module/rzeczownik/'


class InventoryBatchTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        with routes.db() as c:
            c.execute('DELETE FROM loan')
            c.execute('DELETE FROM stock')
            c.execute('DELETE FROM item')
            c.execute('DELETE FROM rz_batch')
            self.a = c.execute("INSERT INTO loc(name,icon) VALUES ('Source','box')").lastrowid
            self.b = c.execute("INSERT INTO loc(name,icon) VALUES ('Target','box')").lastrowid
            self.loan = c.execute("INSERT INTO loc(name,icon) VALUES ('Loan','loan')").lastrowid
            self.i = c.execute("INSERT INTO item(name,category,unit,tags) VALUES ('Mufa','Hydraulika','szt.','ppr')").lastrowid
            self.j = c.execute("INSERT INTO item(name,category,unit) VALUES ('Kolanko','Hydraulika','szt.')").lastrowid
            c.executemany('INSERT INTO stock VALUES (?,?,?)', [(self.i,self.a,12),(self.j,self.a,5),(self.i,self.b,2)])

    def post(self, url, data):
        return self.client.post(BASE+url, json=data)

    def stock(self, i, loc):
        with routes.db() as c:
            r = c.execute('SELECT qty FROM stock WHERE item=? AND loc=?',(i,loc)).fetchone()
            return r[0] if r else 0

    def request_move(self, rows, dest=None):
        return self.post('bulk',dict(action='move',dest=dest or self.b,rows=rows))

    def _location_image(self, color='red'):
        buf=io.BytesIO()
        Image.new('RGB',(800,400),color).save(buf,format='PNG')
        buf.seek(0)
        return buf

    def test_item_place_photo_uncropped_and_independent(self):
        from modules.rzeczownik import item_place as ip
        url=BASE+f'item-place/{self.i}/{self.a}'
        box=[120,210,650,780]
        original=Image.new('RGB',(800,400),'green')
        original.paste('blue',(0,0,50,400));original.paste('yellow',(750,0,800,400))
        buf=io.BytesIO();original.save(buf,format='PNG');buf.seek(0)
        self.assertEqual(self.client.get(url).status_code,200)
        response=self.client.post(url,data={'revision':'-1','box':json.dumps(box),'photo':(buf,'garage.png')})
        self.assertEqual(response.status_code,303,response.data)
        response=self.client.get(urljoin(url,response.location))
        self.assertEqual(response.status_code,200,response.data)
        self.assertIn(b'x="210"',response.data)
        self.assertIn(b'y="120"',response.data)
        self.assertIn(b'width="570"',response.data)
        with routes.db() as c:
            rec=ip.records(c)[self.i,self.a]
            self.assertIsNone(c.execute('SELECT photo FROM item WHERE id=?',(self.i,)).fetchone()[0])
        self.assertEqual(rec['box'],box)
        fp=ip.PHOTOS/rec['photo']
        raw=fp.read_bytes()
        with Image.open(fp) as image:
            self.assertEqual(image.size,(800,400))
            self.assertGreater(image.getpixel((10,200))[2],200)
            self.assertGreater(image.getpixel((790,200))[0],200)
        with self.client.get(BASE+'place-photo/'+rec['photo']) as response:
            self.assertEqual(response.status_code,200)
        self.assertEqual(self.client.get(BASE+f'?tab=locations&loc={self.a}').status_code,200)
        self.assertIn(b'item-place/',self.client.get(BASE+f'?tab=locations&loc={self.a}').data)
        newer=[150,200,600,700]
        self.assertEqual(self.client.post(url,data={'revision':'0','box':json.dumps(newer)}).status_code,303)
        self.assertEqual(fp.read_bytes(),raw)
        with routes.db() as c:
            self.assertEqual(ip.records(c)[self.i,self.a]['box'],newer)
            self.assertNotIn((self.i,self.b),ip.records(c))
        self.assertEqual(self.stock(self.i,self.a),12)
        self.assertEqual(self.stock(self.i,self.b),2)
        for invalid in ('not JSON','[-1,0,100,100]','[10,10,12,100]','[NaN,0,100,100]','[0,true,100,100]'):
            self.assertEqual(self.client.post(url,data={'revision':'1','box':invalid}).status_code,400)
        self.assertEqual(self.client.post(url,data={'revision':'0','box':''}).status_code,400)
        self.assertEqual(self.client.get(BASE+f'item-place/{self.j}/{self.b}').status_code,404)
        self.assertEqual(self.client.post(url,data={'revision':'1','box':''}).status_code,303)
        self.assertEqual(fp.read_bytes(),raw)
        with routes.db() as c:
            self.assertIsNone(ip.records(c)[self.i,self.a]['box'])
        self.assertEqual(self.client.post(url,data={'revision':'2','box':json.dumps(box),'photo':(self._location_image('blue'),'new.png')}).status_code,303)
        with routes.db() as c:
            fresh=ip.records(c)[self.i,self.a]
        self.assertFalse(fp.exists())
        self.assertTrue((ip.PHOTOS/fresh['photo']).exists())
        self.assertEqual(self.client.post(BASE+f'?item={self.i}',data={'action':'move','iid':self.i,'qty':12,'src':self.a,'dest':self.b}).status_code,302)
        page=self.client.get(BASE+f'?item={self.i}')
        self.assertIn('Brak zapasu'.encode(),page.data)
        self.assertIn(fresh['photo'].encode(),page.data)
        with routes.db() as c:
            self.assertNotIn((self.i,self.b),ip.records(c))
        self.assertEqual(self.stock(self.i,self.a),0)
        self.assertEqual(self.stock(self.i,self.b),14)
        self.assertEqual(self.client.post(url,data={'action':'remove','revision':'3'}).status_code,303)
        self.assertFalse((ip.PHOTOS/fresh['photo']).exists())
        self.assertEqual(self.stock(self.i,self.b),14)
        self.assertEqual(self.client.get(url).status_code,404)

    def test_item_place_cleanup_on_delete(self):
        from modules.rzeczownik import item_place as ip
        url=BASE+f'item-place/{self.i}/{self.a}'
        self.assertEqual(self.client.post(url,data={'revision':'-1','photo':(self._location_image(),'garage.png'),'box':'[10,20,300,400]'}).status_code,303)
        with routes.db() as c:
            rec=ip.records(c)[self.i,self.a]
        self.assertEqual(self.client.post(BASE+f'?item={self.i}',data={'action':'delete','iid':self.i}).status_code,302)
        with routes.db() as c:
            self.assertNotIn((self.i,self.a),ip.records(c))
        self.assertFalse((ip.PHOTOS/rec['photo']).exists())
        self.assertEqual(self.client.get(BASE+'place-photo/'+rec['photo']).status_code,404)
        self.assertEqual(self.stock(self.j,self.a),5)

    def test_location_photo_and_search_without_inventory(self):
        from modules.rzeczownik import location_content as lc
        url=BASE+'location-content/'+str(self.a)
        with routes.db() as c:
            count=c.execute('SELECT COUNT(*) FROM item').fetchone()[0]
            c.execute('INSERT INTO qr(code,loc) VALUES (?,?)',('GTJ-TEST-'+str(self.a),self.a))
        with patch.object(lc,'generate') as fake:
            response=self.client.post(url,data={'revision':'-1','description':'Złączki, FASTON i tulejki','tags':'FASTON, RJ45, faston','photo':(self._location_image(),'organizer.png')})
            self.assertEqual(response.status_code,303,response.data)
            fake.assert_not_called()
        with routes.db() as c:
            record=lc.content_records(c)[self.a]
            self.assertEqual(c.execute('SELECT COUNT(*) FROM item').fetchone()[0],count)
            self.assertEqual(record['tags'],'FASTON, RJ45')
        self.assertEqual(self.stock(self.i,self.a),12)
        with Image.open(lc.PHOTOS/record['photo']) as image:
            self.assertEqual(image.size,(800,400))
        with self.client.get(BASE+'location-photo/'+record['photo']) as response:
            self.assertEqual(response.status_code,200)
        page=self.client.get(BASE+'?tab=locations&loc='+str(self.a))
        self.assertIn(b'Zawarto',page.data)
        self.assertIn(record['photo'].encode(),page.data)
        scan=self.client.get(BASE+'?tab=scan&code=GTJ-TEST-'+str(self.a))
        self.assertEqual(scan.status_code,302)
        self.assertIn('loc='+str(self.a),scan.location)
        search=self.client.get(BASE+'?q=FASTON')
        self.assertIn(b'location-match',search.data)
        self.assertIn(b'FASTON',search.data)
        self.assertTrue(any(x['id']==self.a for x in lc.matching_locations({'name':'faston','tags':[]})))
        self.assertEqual(self.client.post(url,data={'revision':'-1','description':'stara karta'}).status_code,400)
        self.assertEqual(self.client.post(url,data={'revision':'0','description':'Nowy opis','tags':'FASTON'}).status_code,303)
        with routes.db() as c:
            updated=lc.content_records(c)[self.a]
        self.assertEqual(updated['photo'],record['photo'])
        self.assertEqual(updated['photo_at'],record['photo_at'])
        self.assertEqual(self.client.post(url,data={'revision':'1','description':'Nowe zdjęcie','photo':(self._location_image('blue'),'new.png')}).status_code,303)
        with routes.db() as c:
            newer=lc.content_records(c)[self.a]
        self.assertFalse((lc.PHOTOS/record['photo']).exists())
        self.assertTrue((lc.PHOTOS/newer['photo']).exists())
        self.assertEqual(self.client.post(url,data={'action':'remove','revision':'2'}).status_code,303)
        self.assertFalse((lc.PHOTOS/newer['photo']).exists())
        self.assertEqual(self.stock(self.i,self.a),12)

    def test_location_ai_only_suggests_description(self):
        from modules.rzeczownik import location_content as lc
        url=BASE+'location-content/'+str(self.a)
        with patch.object(lc,'generate',return_value=({'description':'Moduły i czujniki','tags':['ESP32','czujniki']},42)) as fake:
            r=self.client.post(url+'/ai',data={'photo':(self._location_image(),'organizer.png')})
            self.assertEqual(r.status_code,200,r.json)
            self.assertEqual(r.json['tags'],'ESP32, czujniki')
            self.assertEqual(fake.call_args.args[1],'location_photo')
        with routes.db() as c:
            self.assertNotIn(self.a,lc.content_records(c))
        self.assertEqual(self.client.post(url,data={'revision':'-1','photo':(io.BytesIO(b'invalid'),'bad.png')}).status_code,400)
        with routes.db() as c:
            self.assertNotIn(self.a,lc.content_records(c))

    def test_portrait_crop_not_square(self):
        from modules.rzeczownik import batch
        image=Image.new('RGB',(1200,1200),'white')
        photo=batch.crop_photo(image,[100,450,900,550])
        with Image.open(Path(routes.DATA)/'photos'/photo) as cropped:
            self.assertGreater(cropped.height,cropped.width*5)
        with routes.db() as c:
            c.execute('UPDATE item SET photo=? WHERE id=?',(photo,self.i))
        html=self.client.get(BASE+'?item='+str(self.i)).data.decode()
        self.assertIn('object-fit:contain',html)
        self.assertNotIn('object-fit:cover',html)
        self.assertIn('data-view-photo',html)

    def test_move_partial_full_and_loan(self):
        rows=[dict(item=self.i,src=self.a,qty=3),dict(item=self.j,src=self.a,qty=5)]
        r=self.request_move(rows)
        self.assertEqual(r.status_code,200)
        self.assertEqual((self.stock(self.i,self.a),self.stock(self.i,self.b),self.stock(self.j,self.a),self.stock(self.j,self.b)),(9,5,0,5))
        self.assertEqual(self.request_move([dict(item=self.i,src=self.b,qty=3)],self.loan).status_code,200)
        with routes.db() as c:
            self.assertEqual(c.execute('SELECT qty FROM loan WHERE item=? AND loc=?',(self.i,self.loan)).fetchone()[0],3)
        self.assertEqual(self.request_move([dict(item=self.i,src=self.loan,qty=3)],self.a).status_code,200)
        with routes.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM loan WHERE item=?',(self.i,)).fetchone()[0],0)

    def test_move_rolls_back(self):
        for rows in [
            [dict(item=self.i,src=self.a,qty=3),dict(item=self.j,src=self.a,qty=99)],
            [dict(item=self.i,src=self.a,qty=3),dict(item=self.i,src=self.a,qty=3)],
            [dict(item=self.i,src=self.a,qty=3),dict(item=self.i,src=self.b,qty=1)],
        ]:
            self.assertEqual(self.request_move(rows).status_code,400)
            self.assertEqual(self.stock(self.i,self.a),12)
            self.assertEqual(self.stock(self.i,self.b),2)

    def test_whole_location_keeps_qr_and_stock(self):
        with routes.db() as c:
            child=c.execute("INSERT INTO loc(name,parent,icon) VALUES ('Pudełko',?,'box')",(self.a,)).lastrowid
            c.execute("INSERT INTO qr(code,loc) VALUES (?,?)",('test-'+str(child),child))
            c.execute('INSERT INTO stock VALUES (?,?,?)',(self.i,child,2))
        self.assertEqual(self.post('bulk/location', dict(loc=self.a,parent=child)).status_code,400)
        self.assertEqual(self.post('bulk/location', dict(loc=child,parent=self.loan)).status_code,400)
        r=self.post('bulk/location',dict(loc=child,parent=self.b))
        self.assertEqual(r.status_code,200,r.json)
        self.assertEqual(self.stock(self.i,child),2)
        with routes.db() as c:
            self.assertEqual(c.execute('SELECT loc FROM qr WHERE code=?',('test-'+str(child),)).fetchone()[0],child)
            self.assertEqual(c.execute('SELECT parent FROM loc WHERE id=?',(child,)).fetchone()[0],self.b)

    def test_metadata(self):
        rows=[dict(item=self.i),dict(item=self.j),dict(item=self.i)]
        for action,value in [('category','Nowa'),('tag_add','nowy'),('tag_remove','PPR'),('share','')]:
            self.assertEqual(self.post('bulk',dict(action=action,rows=rows,value=value)).json['count'],2)
        with routes.db() as c:
            self.assertEqual(tuple(c.execute('SELECT category,tags,service_shared FROM item WHERE id=?',(self.i,)).fetchone()),('Nowa','nowy',1))

    def analyze(self, invalid=False):
        img=Image.new('RGB',(800,400),'red')
        img.paste('blue',(400,0,800,400))
        buf=io.BytesIO();img.save(buf,format='PNG');buf.seek(0)
        groups=[dict(name='Trójnik',unit='szt.',category='Hydraulika',note='',tags=['ppr'],
                     boxes=[[0,0,1000,490],[0,510,1000,1000]] if not invalid else [[-1,5,6,7]])]
        with patch.object(batch,'generate',return_value=({'groups':groups},100)) as fake:
            response=self.client.post(BASE+'batch/analyze',data={'photo':(buf,'parts.png'),'loc':str(self.a)})
            self.assertEqual(response.status_code,200,response.json)
            self.assertEqual(fake.call_count,1)
        return response.json

    def test_analyze_resume_crop_and_idempotent_commit(self):
        sid=self.analyze()['session']
        self.assertEqual(self.client.get(BASE+'batch?session='+sid).status_code,200)
        with self.client.get(BASE+'batch/image/'+sid) as response:
            self.assertEqual(response.status_code,200)
        with routes.db() as c:
            draft=json.loads(c.execute('SELECT draft FROM rz_batch WHERE id=?',(sid,)).fetchone()[0])
        self.assertEqual(draft[0]['qty'],'2')
        draft[0].update(state='ok',qty='2')
        draft.append(dict(draft[0],existing=self.i,qty='4'))
        saved=self.post('batch/save/'+sid,dict(draft=draft,revision=0))
        self.assertEqual(saved.status_code,200,saved.json)
        self.assertEqual(self.post('batch/save/'+sid,dict(draft=draft,revision=0)).status_code,409)
        r=self.post('batch/commit/'+sid,dict(revision=1))
        self.assertEqual(r.status_code,200,r.json)
        self.assertEqual(r.json['count'],2)
        self.assertEqual(self.stock(self.i,self.a),16)
        with routes.db() as c:
            row=c.execute("SELECT id,photo FROM item WHERE name='Trójnik'").fetchone()
        self.assertEqual(self.stock(row['id'],self.a),2)
        with Image.open(Path(routes.DATA)/'photos'/row['photo']) as cropped:
            self.assertLess(cropped.width,800)
            px=cropped.getpixel((cropped.width//2,cropped.height//2))
            self.assertGreater(px[0],px[2])
        self.assertEqual(self.post('batch/commit/'+sid,dict(revision=1)).json,r.json)
        self.assertEqual(self.stock(self.i,self.a),16)

    def test_discard_draft_only(self):
        sid=self.analyze()['session']
        self.assertTrue(batch.source_path(sid).exists())
        self.assertEqual(self.post('batch/discard/'+sid,dict(revision=1)).status_code,409)
        self.assertEqual(self.post('batch/discard/'+sid,dict(revision=0)).status_code,200)
        self.assertFalse(batch.source_path(sid).exists())
        self.assertEqual(self.client.get(BASE+'batch?session='+sid).status_code,404)

    def test_batch_rollback_and_invalid_boxes(self):
        a=self.analyze(invalid=True)
        self.assertGreater(a['invalid'],0)
        sid=a['session']
        with routes.db() as c:
            draft=json.loads(c.execute('SELECT draft FROM rz_batch WHERE id=?',(sid,)).fetchone()[0])
        self.assertEqual(self.post('batch/commit/'+sid,dict(revision=0)).status_code,400)
        draft[0]['state']='ok'
        draft.append(dict(draft[0],loc=999999))
        self.assertEqual(self.post('batch/save/'+sid,dict(draft=draft,revision=0)).status_code,200)
        photos=set(Path(routes.DATA,'photos').glob('*.jpg'))
        self.assertEqual(self.post('batch/commit/'+sid,dict(revision=1)).status_code,400)
        self.assertEqual(set(Path(routes.DATA,'photos').glob('*.jpg')),photos)
        with routes.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM item WHERE name='Trójnik'").fetchone()[0],0)

    def test_new_navigation_and_dedicated_add_views(self):
        main=self.client.get(BASE)
        self.assertEqual(main.status_code,200)
        for label in ('Szukaj','Lokalizacje','Dodaj','Więcej'):
            self.assertIn(label.encode(),main.data)
        self.assertIn(b'rz-topnav',main.data)
        self.assertIn(b'rz-filter-category',main.data)
        self.assertIn(b'rz-filter-location',main.data)
        self.assertIn(f'data-item="{self.i}"'.encode(),main.data)
        self.assertIn(f'data-locations="{self.a} {self.b}"'.encode(),main.data)
        self.assertNotIn(b'data-og-form',main.data)
        for tab in ('add','add&kind=item','add&kind=photo','add&kind=location','more','categories','tags','history','qr','ai','scan'):
            self.assertEqual(self.client.get(BASE+'?tab='+tab).status_code,200,tab)
        select=self.client.get(BASE+f'?tab=add&kind=photo&loc={self.a}')
        self.assertEqual(select.status_code,302)
        self.assertEqual(urljoin(BASE,select.location),BASE+f'location-content/{self.a}')
        self.assertIn(b'data-og-form',self.client.get(BASE+f'?tab=add&kind=item&loc={self.a}').data)
        add=self.client.post(BASE+'?tab=add&kind=item',data={'action':'new','name':'Test nowego menu','dest':self.a,'qty':3})
        self.assertEqual(add.status_code,302)
        with routes.db() as c:
            iid=c.execute("SELECT id FROM item WHERE name='Test nowego menu'").fetchone()[0]
        self.assertEqual(self.stock(iid,self.a),3)
        page=self.client.get(BASE+f'?item={iid}')
        self.assertIn(b'rz-item-manage',page.data)
        self.assertIn(f'item-place/{iid}/{self.a}'.encode(),page.data)
        bad=self.client.post(BASE+'?tab=add&kind=item',data={'action':'new','name':'','dest':self.a,'qty':1})
        self.assertIn(b'data-og-form',bad.data)
        self.assertIn('Podaj nazwę'.encode(),bad.data)
        new_loc=self.client.post(BASE+f'?tab=add&kind=location&loc={self.a}',data={'action':'location','newloc':'Nowa podlokalizacja','parent':self.a,'icon':'box'})
        self.assertEqual(new_loc.status_code,302)
        with routes.db() as c:
            self.assertEqual(c.execute("SELECT parent FROM loc WHERE name='Nowa podlokalizacja'").fetchone()[0],self.a)
        for uri in ('batch','bulk',f'location-content/{self.a}',f'item-place/{self.i}/{self.a}'):
            page=self.client.get(BASE+uri)
            self.assertEqual(page.status_code,200,uri)
            self.assertIn(b'rz-topnav',page.data)
            self.assertIn(b'rz_navigation.js',page.data)

    def test_navigation_position_settings_on_all_views(self):
        for uri in ('','?tab=appearance','?tab=more','bulk','batch',
                    f'location-content/{self.a}',f'item-place/{self.i}/{self.a}'):
            page=self.client.get(BASE+uri)
            self.assertEqual(page.status_code,200,uri)
            html=page.data.decode()
            for position in ('top','bottom'):
                self.assertIn(f'data-rz-nav-bar="{position}"',html)
            for menu in ('rz-add-menu','rz-more-menu','rz-add-menu-bottom','rz-more-menu-bottom'):
                self.assertEqual(html.count(f'id="{menu}"'),1)
                self.assertIn(f'aria-controls="{menu}"',html)
            self.assertIn('?tab=appearance',html)
            self.assertIn('ogarkit.rzeczownik.navPosition',html)
        settings=self.client.get(BASE+'?tab=appearance').data.decode()
        self.assertIn('Położenie paska nawigacji',settings)
        for pos in ('top','bottom','both'):
            self.assertIn(f'name="rz-nav-position" value="{pos}"',settings)

    def test_fast_add_and_explicit_duplicate(self):
        from urllib.parse import parse_qs, urlparse
        with routes.db() as c:
            c.execute("UPDATE item SET photo='original.jpg',note='Original' WHERE id=?",(self.i,))
        form=dict(action='new',name='Mufa nowa',qty='3',unit='szt.',dest=self.b,add_method='photo')
        response=self.client.post(BASE+'?tab=add&kind=item&loc='+str(self.a),data=form)
        self.assertEqual(response.status_code,302)
        params=parse_qs(urlparse(response.location).query)
        self.assertEqual(params['method'],['photo'])
        self.assertEqual(params['added_loc'],[str(self.b)])
        self.assertEqual(params['return_loc'],[str(self.a)])
        self.assertIn(b'Dodaj kolejny',self.client.get(urljoin(BASE,response.location)).data)
        fresh=int(params['item'][0])
        self.assertEqual(self.stock(fresh,self.b),3)
        response=self.client.post(BASE+'?tab=add&kind=item',data=dict(form,duplicate_item=self.i,qty=4))
        self.assertEqual(response.status_code,302)
        self.assertEqual(self.stock(self.i,self.b),6)
        with routes.db() as c:
            row=c.execute('SELECT name,note,photo FROM item WHERE id=?',(self.i,)).fetchone()
            self.assertEqual(tuple(row),('Mufa','Original','original.jpg'))
            self.assertEqual(c.execute('SELECT count(*) FROM item').fetchone()[0],3)
        response=self.client.post(BASE+'?tab=add&kind=item',data=dict(form,duplicate_item=self.i,unit='kg'))
        self.assertEqual(response.status_code,200)
        self.assertIn('Jednostka musi odpowiadać'.encode(),response.data)
        self.assertEqual(self.stock(self.i,self.b),6)
        page=self.client.get(BASE+'?tab=add&kind=item&copy='+str(self.i))
        self.assertEqual(page.status_code,200)
        self.assertIn(b'value="Mufa"',page.data)
        self.assertIn(b'Original',page.data)
        self.assertNotIn(b'original.jpg',page.data)
        self.assertIn(b'Duplikuj przedmiot',page.data)
        self.assertIn(b'value="1" required',page.data)
        self.assertIn(b'data-og-entry-mode="manual"',page.data)

    def test_ai_add_matches_empty_stock(self):
        with routes.db() as c:
            c.execute('DELETE FROM stock WHERE item=?',(self.i,))
        fake={'name':'Mufa','unit':'szt.','category':'Hydraulika','tags':['ppr'],'quantity':2,'location_id':0}
        with patch.object(routes,'ai_config',return_value={'ai_enabled':True,'gemini_api_key':'test'}), patch.object(routes,'generate',return_value=(fake,15)):
            r=self.client.post(BASE+'ai',data={'voice':'1','text':'Mufa PPR'})
            self.assertEqual(r.status_code,200,r.json)
            match=next(m for m in r.json['matches'] if m['id']==self.i)
            self.assertEqual(match['locations'],[])
            r=self.client.post(BASE+'ai',data={'voice':'1','text':'Mufa PPR','search':'1'})
            self.assertEqual(r.status_code,200,r.json)
            self.assertFalse(any(m['id']==self.i for m in r.json['matches']))

    def test_location_icons_and_add_settings(self):
        page=self.client.get(BASE+'?tab=add&kind=location')
        for icon in ('box','house','organizer','drawer','toolbox','rack'):
            self.assertIn(('value="'+icon+'"').encode(),page.data)
        response=self.client.post(BASE+'?tab=add&kind=location',data={'action':'location','newloc':'Organizer 012','icon':'organizer','parent':self.a})
        self.assertEqual(response.status_code,302)
        with routes.db() as c:
            self.assertEqual(c.execute("SELECT icon FROM loc WHERE name='Organizer 012'").fetchone()[0],'organizer')
        self.assertIn(b'name="rz-location-view"',self.client.get(BASE+'?tab=appearance').data)
        self.assertIn(b'name="rz-preferred-add"',self.client.get(BASE+'?tab=add-settings').data)

    def test_custom_tag_picker_create_and_edit(self):
        with routes.db() as c:
            c.execute("INSERT OR IGNORE INTO tag VALUES ('Złączki')")
        for uri in ('?tab=add&kind=item', '?item='+str(self.i)):
            page=self.client.get(BASE+uri)
            self.assertEqual(page.status_code,200)
            self.assertIn(b'data-rz-tag-toggle',page.data)
            self.assertIn('data-rz-tag-value="Złączki"'.encode(),page.data)
            self.assertIn(b'data-rz-tag-list',page.data)
            self.assertNotIn(b'list="taglist"',page.data)
            self.assertNotIn(b'<datalist id="taglist"',page.data)
        created=self.client.post(BASE+'?tab=add&kind=item',data={
            'action':'new','name':'Test tagow','qty':1,'dest':self.a,'tags':'Złączki, nowy tag'})
        self.assertEqual(created.status_code,302)
        with routes.db() as c:
            self.assertEqual(c.execute("SELECT tags FROM item WHERE name='Test tagow'").fetchone()[0],'Złączki, nowy tag')
            self.assertIsNotNone(c.execute("SELECT name FROM tag WHERE name='nowy tag'").fetchone())

    def test_pages_and_disabled_module(self):
        for url in ('','bulk','batch','?tab=locations&loc='+str(self.a)):
            self.assertEqual(self.client.get(BASE+url).status_code,200,url)
        with routes.db() as c:
            c.execute("UPDATE modules SET enabled=0 WHERE slug='rzeczownik'")
        try:
            self.assertEqual(self.client.get(BASE+'bulk').status_code,404)
            self.assertEqual(self.client.get(BASE+'batch').status_code,404)
        finally:
            with routes.db() as c:
                c.execute("UPDATE modules SET enabled=1 WHERE slug='rzeczownik'")

if __name__ == '__main__':
    unittest.main()
