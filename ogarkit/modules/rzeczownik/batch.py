"""Bulk inventory operations and resumable, reviewed AI photo batches."""
import base64
import io
import json
import math
import os
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path

from flask import abort, jsonify, render_template, request, send_from_directory
from PIL import Image, ImageOps

from core.ai import AIError, config, generate
from .routes import app, db, DATA, paths, qty, split_tags, recordloan, loanloc, log, ai_matches

SOURCE = Path(DATA) / 'batch'
SOURCE.mkdir(exist_ok=True)
LIMIT = 60
with closing(db()) as c, c:
    c.execute("""CREATE TABLE IF NOT EXISTS rz_batch(
        id TEXT PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP,
        draft TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0,
        committed INTEGER NOT NULL DEFAULT 0, receipt TEXT)""")


def integer(value):
    if isinstance(value, bool):
        raise ValueError('Nieprawidłowy identyfikator')
    n = int(value)
    if n <= 0 or str(n) != str(value):
        raise ValueError('Nieprawidłowy identyfikator')
    return n


def string(value, limit=500):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError('Nieprawidłowy tekst lub zbyt długi wpis')
    return value.strip()


def location(c, value):
    n = integer(value)
    if not c.execute('SELECT 1 FROM loc WHERE id=?', (n,)).fetchone():
        raise ValueError('Lokalizacja już nie istnieje')
    return n


def item(c, value):
    n = integer(value)
    row = c.execute('SELECT * FROM item WHERE id=?', (n,)).fetchone()
    if not row:
        raise ValueError('Przedmiot już nie istnieje')
    return row


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError('Nieprawidłowe dane')
    return data


def failure(e):
    return jsonify(error=str(e) if not isinstance(e, sqlite3.Error)
                   else 'Błąd bazy danych. Nie zapisano żadnych zmian.'), 400


@app.get('/bulk')
def bulk():
    with closing(db()) as c:
        locs = paths(c)
        items = [dict(r) for r in c.execute('SELECT id,name,category,unit,tags,service_shared FROM item ORDER BY name,id')]
        stocks = [dict(r) for r in c.execute('SELECT item,loc,qty FROM stock WHERE qty>0')]
        cats = [r[0] for r in c.execute('SELECT name FROM category ORDER BY name')]
        tags = [r[0] for r in c.execute('SELECT name FROM tag ORDER BY name')]
    source = request.args.get('loc', type=int)
    current = next((l for l in locs if l['id'] == source), None)
    descendants = {source}
    while True:
        before = len(descendants)
        descendants.update(l['id'] for l in locs if l['parent'] in descendants and l['parent'] is not None)
        if len(descendants) == before:
            break
    return render_template('rz_bulk.html', locs=locs, items=items, stocks=stocks,
                           cats=cats, tags=tags, source=source, current=current,
                           parents=[l for l in locs if l['id'] not in descendants])


@app.post('/bulk/location')
def bulk_location():
    try:
        data = json_body()
        with closing(db()) as c, c:
            c.execute('BEGIN IMMEDIATE')
            lid = location(c, data.get('loc'))
            parent = location(c, data['parent']) if data.get('parent') else None
            row = c.execute('SELECT * FROM loc WHERE id=?', (lid,)).fetchone()
            cur, seen = parent, set()
            while cur:
                if cur == lid or cur in seen:
                    raise ValueError('Nie można przenieść lokalizacji do jej własnego wnętrza')
                seen.add(cur)
                cur = c.execute('SELECT parent FROM loc WHERE id=?', (cur,)).fetchone()[0]
            # Do not silently turn the container's stock into loans or returns.
            if loanloc(c, lid) != (row['icon'] == 'loan' or bool(parent and loanloc(c, parent))):
                raise ValueError('Przez granicę wypożyczeń przenieś same zapasy, nie całe pudełko')
            if c.execute('SELECT 1 FROM loc WHERE parent IS ? AND name=? AND id<>?', (parent,row['name'],lid)).fetchone():
                raise ValueError('W tym miejscu istnieje już lokalizacja o tej nazwie')
            old = {l['id']:l['path'] for l in paths(c)}[lid]
            c.execute('UPDATE loc SET parent=? WHERE id=?', (parent,lid))
            new = {l['id']:l['path'] for l in paths(c)}[lid]
            log(c, f'Przeniesiono całą lokalizację: {old} → {new}')
        return jsonify(path=new)
    except (ValueError, TypeError, OverflowError, sqlite3.Error) as e:
        return failure(e)


@app.post('/bulk')
def bulk_apply():
    try:
        data = json_body()
        action = data.get('action')
        rows = data.get('rows')
        if not isinstance(rows, list) or not 1 <= len(rows) <= 500:
            raise ValueError('Wybierz od 1 do 500 pozycji')
        if not all(isinstance(r, dict) for r in rows):
            raise ValueError('Nieprawidłowe pozycje')
        with closing(db()) as c, c:
            c.execute('BEGIN IMMEDIATE')
            if action == 'move':
                dest = location(c, data.get('dest'))
                loc_names = {r['id']: r['path'] for r in paths(c)}
                seen = set()
                for r in rows:
                    i = item(c, r.get('item'))
                    src = location(c, r.get('src'))
                    n = qty(r.get('qty'))
                    key = (i['id'], src)
                    if key in seen or src == dest:
                        raise ValueError('Powtórzona pozycja lub lokalizacja docelowa jest źródłowa')
                    seen.add(key)
                    old = c.execute('SELECT qty FROM stock WHERE item=? AND loc=?', key).fetchone()
                    if not old or old[0] < n:
                        raise ValueError(f'Za mało zapasu: {i["name"]} ({loc_names[src]})')
                    c.execute('UPDATE stock SET qty=qty-? WHERE item=? AND loc=?', (n, *key))
                    c.execute('DELETE FROM stock WHERE item=? AND loc=? AND qty=0', key)
                    current = c.execute('SELECT qty FROM stock WHERE item=? AND loc=?', (i['id'], dest)).fetchone()
                    if current and not math.isfinite(current[0] + n):
                        raise ValueError('Przekroczono maksymalną ilość')
                    c.execute('INSERT INTO stock VALUES (?,?,?) ON CONFLICT(item,loc) DO UPDATE SET qty=qty+excluded.qty', (i['id'], dest, n))
                    recordloan(c, i['id'], src, dest, n)
                    log(c, f'Zbiorcze przeniesienie: {i["name"]} {n:g} | {loc_names[src]} → {loc_names[dest]}')
                count = len(seen)
            elif action in ('category', 'tag_add', 'tag_remove', 'share', 'unshare'):
                ids = {integer(r.get('item')) for r in rows}
                value = string(data.get('value', ''), 120)
                if action.startswith('tag') and (not value or ',' in value or ';' in value):
                    raise ValueError('Podaj jeden tag bez separatorów')
                if action == 'category' and value:
                    c.execute('INSERT OR IGNORE INTO category VALUES (?)', (value,))
                    value = c.execute('SELECT name FROM category WHERE name=?', (value,)).fetchone()[0]
                if action == 'tag_add':
                    c.execute('INSERT OR IGNORE INTO tag VALUES (?)', (value,))
                    value = c.execute('SELECT name FROM tag WHERE name=?', (value,)).fetchone()[0]
                for iid in sorted(ids):
                    i = item(c, iid)
                    if action == 'category':
                        c.execute('UPDATE item SET category=? WHERE id=?', (value, iid))
                    elif action.startswith('tag'):
                        tags = split_tags(i['tags'])
                        if action == 'tag_add' and not any(t.casefold() == value.casefold() for t in tags):
                            tags.append(value)
                        if action == 'tag_remove':
                            tags = [t for t in tags if t.casefold() != value.casefold()]
                        c.execute('UPDATE item SET tags=? WHERE id=?', (', '.join(tags), iid))
                    else:
                        c.execute('UPDATE item SET service_shared=? WHERE id=?', (int(action == 'share'), iid))
                    log(c, f'Zbiorcza edycja ({action}): {i["name"]} {value}')
                count = len(ids)
            else:
                raise ValueError('Nieznana operacja')
        return jsonify(count=count)
    except (ValueError, TypeError, OverflowError, sqlite3.Error) as e:
        return failure(e)


def box(value):
    """Gemini returns y_min,x_min,y_max,x_max, normalized to 0..1000."""
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError('Nieprawidłowa ramka')
    values = [float(v) for v in value]
    if not all(math.isfinite(v) and 0 <= v <= 1000 for v in values):
        raise ValueError('Ramka poza zdjęciem')
    y1, x1, y2, x2 = values
    if y2-y1 < 5 or x2-x1 < 5:
        raise ValueError('Za mała ramka')
    return [round(v, 2) for v in values]


def format_draft(value):
    if not isinstance(value, list) or len(value) > LIMIT:
        raise ValueError('Za dużo pozycji')
    result = []
    for r in value:
        if not isinstance(r, dict):
            raise ValueError('Nieprawidłowa pozycja')
        state = r.get('state', 'pending')
        if state not in ('pending', 'ok', 'skip'):
            raise ValueError('Nieprawidłowy status')
        boxes = r.get('boxes', [])
        if not isinstance(boxes, list) or not 1 <= len(boxes) <= LIMIT:
            raise ValueError('Dodaj przynajmniej jedną ramkę')
        boxes = [box(b) for b in boxes]
        representative = int(r.get('representative', 0))
        if not 0 <= representative < len(boxes):
            raise ValueError('Nieprawidłowe zdjęcie')
        quantity = r.get('qty', 1)
        if state == 'ok':
            quantity = qty(quantity)
            if not string(r.get('name', ''), 200) and not r.get('existing'):
                raise ValueError('Podaj nazwę przedmiotu')
            integer(r.get('loc'))
        else:
            quantity = string(str(quantity), 30)
        existing = r.get('existing')
        loc = r.get('loc')
        result.append(dict(name=string(r.get('name', ''), 200),
                           category=string(r.get('category', ''), 120),
                           unit=string(r.get('unit', 'szt.'), 30) or 'szt.',
                           tags=string(r.get('tags', ''), 1000),
                           note=string(r.get('note', ''), 3000),
                           qty=quantity, loc=integer(loc) if loc else None,
                           existing=integer(existing) if existing else None,
                           shared=bool(r.get('shared')), boxes=boxes,
                           representative=representative, state=state,
                           warning=string(r.get('warning', ''), 300)))
    if sum(len(r['boxes']) for r in result) > LIMIT:
        raise ValueError(f'Maksymalnie {LIMIT} ramek w jednej sesji')
    return result


def source_path(sid):
    if not isinstance(sid, str) or not len(sid) == 32 or any(ch not in '0123456789abcdef' for ch in sid):
        abort(404)
    return SOURCE / (sid + '.jpg')


def session(c, sid):
    source_path(sid)
    row = c.execute('SELECT * FROM rz_batch WHERE id=?', (sid,)).fetchone()
    if not row:
        abort(404)
    return row


@app.get('/batch')
def batch():
    sid = request.args.get('session')
    with closing(db()) as c:
        drafts = [dict(r) for r in c.execute('SELECT id,created,committed,receipt FROM rz_batch ORDER BY created DESC,id DESC LIMIT 100')]
        selected = dict(session(c, sid)) if sid else None
        locs = paths(c)
        items = [dict(r) for r in c.execute('SELECT id,name,category,unit FROM item ORDER BY name,id')]
        cats = [r[0] for r in c.execute('SELECT name FROM category ORDER BY name')]
        tags = [r[0] for r in c.execute('SELECT name FROM tag ORDER BY name')]
    if selected:
        selected['draft'] = json.loads(selected['draft'])
    return render_template('rz_batch.html', sessions=drafts, selected=selected, locs=locs,
                           items=items, cats=cats, tags=tags, source=request.args.get('loc', type=int),
                           ai_enabled=bool(config().get('ai_enabled')))


@app.get('/batch/image/<sid>')
def batch_image(sid):
    source_path(sid)
    with closing(db()) as c:
        session(c, sid)
    return send_from_directory(SOURCE, sid+'.jpg', mimetype='image/jpeg')


@app.post('/batch/analyze')
def batch_analyze():
    path = None
    try:
        upload = request.files.get('photo')
        if not upload:
            raise ValueError('Wybierz zdjęcie')
        with closing(db()) as c:
            loc = location(c, request.form.get('loc'))
            cats = [r[0] for r in c.execute('SELECT name FROM category ORDER BY name LIMIT 200')]
            tags = [r[0] for r in c.execute('SELECT name FROM tag ORDER BY name LIMIT 300')]
        with Image.open(upload.stream) as image:
            if image.width * image.height > 40000000:
                raise ValueError('Zdjęcie jest za duże (maks. 40 MP)')
            image = ImageOps.exif_transpose(image).convert('RGB')
        ai_image = image.copy()
        ai_image.thumbnail((2048, 2048))
        buf = io.BytesIO()
        ai_image.save(buf, format='JPEG', quality=90)
        prompt = (Path(__file__).resolve().parents[2] / 'prompts' / 'rzeczownik_batch.txt').read_text(encoding='utf-8')
        prompt += '\nKategorie i tagi: ' + json.dumps(dict(categories=cats, tags=tags), ensure_ascii=False)
        schema = {'type': 'OBJECT', 'properties': {'groups': {'type': 'ARRAY', 'items': {
            'type': 'OBJECT', 'properties': {
                **{k: {'type': 'STRING'} for k in ('name', 'category', 'note', 'unit')},
                'tags': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
                'boxes': {'type': 'ARRAY', 'items': {'type': 'ARRAY', 'items': {'type': 'NUMBER'}}}},
            'required': ['name', 'category', 'note', 'unit', 'tags', 'boxes']}}},
            'required': ['groups']}
        data, tokens = generate('rzeczownik', 'batch_photo', [
            {'text': prompt}, {'inline_data': {'mime_type': 'image/jpeg',
                                              'data': base64.b64encode(buf.getvalue()).decode()}}], schema)
        raw = data['groups']
        if not isinstance(raw, list) or len(raw) > LIMIT:
            raise ValueError('Zbyt wiele grup; podziel zdjęcie na mniejsze partie')
        draft = []
        invalid = 0
        for g in raw:
            if not isinstance(g, dict):
                raise ValueError('Nieprawidłowa odpowiedź AI')
            boxes = []
            bad = 0
            for b in g.get('boxes', []):
                try:
                    valid = box(b)
                    if valid not in boxes:
                        boxes.append(valid)
                except (ValueError, TypeError, OverflowError):
                    invalid += 1
                    bad += 1
            if not boxes:
                # A detected group without valid coordinates can still be corrected manually.
                boxes = [[0, 0, 1000, 1000]]
                invalid += 1
                bad += 1
            draft.append(dict(name=str(g.get('name', ''))[:200], category=str(g.get('category', ''))[:120],
                              note=str(g.get('note', ''))[:3000], unit=str(g.get('unit', 'szt.'))[:30],
                              tags=', '.join(str(t)[:80] for t in g.get('tags', [])[:8])[:1000],
                              qty=str(len(boxes)), boxes=boxes, loc=loc,
                              warning='AI podało nieprawidłowe ramki. Sprawdź ilość i popraw zdjęcie.' if bad else ''))
        draft = format_draft(draft)
        sid = uuid.uuid4().hex
        path = source_path(sid)
        image.save(path, format='JPEG', quality=95)
        with closing(db()) as c, c:
            c.execute('INSERT INTO rz_batch(id,draft) VALUES (?,?)', (sid, json.dumps(draft, ensure_ascii=False)))
        return jsonify(session=sid, tokens=tokens, count=len(draft), invalid=invalid)
    except AIError as e:
        return jsonify(error=str(e)), e.status
    except (ValueError, TypeError, KeyError, OSError, OverflowError, sqlite3.Error, Image.DecompressionBombError) as e:
        if path:
            path.unlink(missing_ok=True)
        return failure(e)


@app.post('/batch/save/<sid>')
def batch_save(sid):
    try:
        data = json_body()
        draft = format_draft(data.get('draft'))
        with closing(db()) as c, c:
            c.execute('BEGIN IMMEDIATE')
            s = session(c, sid)
            if s['committed']:
                return jsonify(error='Sesja została już zapisana do magazynu'), 409
            if s['revision'] != data.get('revision'):
                return jsonify(error='Sesja zmieniła się w innej karcie. Odśwież stronę.'), 409
            revision = s['revision'] + 1
            c.execute('UPDATE rz_batch SET draft=?,revision=? WHERE id=?',
                      (json.dumps(draft, ensure_ascii=False), revision, sid))
        return jsonify(revision=revision)
    except (ValueError, TypeError, OverflowError, sqlite3.Error) as e:
        return failure(e)


@app.post('/batch/discard/<sid>')
def batch_discard(sid):
    try:
        data = json_body()
        with closing(db()) as c, c:
            c.execute('BEGIN IMMEDIATE')
            s = session(c, sid)
            if s['committed'] or s['revision'] != data.get('revision'):
                return jsonify(error='Sesja została zapisana lub zmieniła się. Odśwież stronę.'), 409
            c.execute('DELETE FROM rz_batch WHERE id=?', (sid,))
        # The source is not referenced by any inventory item.
        try:
            source_path(sid).unlink(missing_ok=True)
        except OSError:
            return jsonify(ok=True, warning='Sesja odrzucona, ale nie udało się usunąć pliku źródłowego.')
        return jsonify(ok=True)
    except (ValueError, TypeError, sqlite3.Error) as e:
        return failure(e)


@app.post('/batch/suggestions')
def batch_suggestions():
    try:
        data = json_body()
        name = string(data.get('name', ''), 200)
        tags = split_tags(string(data.get('tags', ''), 1000))
        return jsonify(matches=ai_matches(dict(name=name, tags=tags,
                         category=string(data.get('category', ''), 120),
                         description=string(data.get('note', ''), 3000))))
    except (ValueError, TypeError, sqlite3.Error) as e:
        return failure(e)


def crop_photo(image, coords):
    y1, x1, y2, x2 = coords
    w, h = image.size
    xpad, ypad = (x2-x1)*.08, (y2-y1)*.08
    bounds = (math.floor(max(0,x1-xpad)*w/1000),
              math.floor(max(0,y1-ypad)*h/1000),
              math.ceil(min(1000,x2+xpad)*w/1000),
              math.ceil(min(1000,y2+ypad)*h/1000))
    crop = image.crop(bounds)
    crop.thumbnail((1200, 1200))
    name = uuid.uuid4().hex + '.jpg'
    path = Path(DATA) / 'photos' / name
    try:
        crop.save(path, format='JPEG', quality=85)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return name


@app.post('/batch/commit/<sid>')
def batch_commit(sid):
    written = []
    try:
        data = json_body()
        with closing(db()) as c, c:
            c.execute('BEGIN IMMEDIATE')
            s = session(c, sid)
            if s['committed']:
                return jsonify(**json.loads(s['receipt']))
            if s['revision'] != data.get('revision'):
                return jsonify(error='Sesja zmieniła się. Odśwież stronę.'), 409
            draft = format_draft(json.loads(s['draft']))
            if any(r['state'] == 'pending' for r in draft):
                raise ValueError('Zatwierdź lub pomiń wszystkie pozycje')
            accepted = [r for r in draft if r['state'] == 'ok']
            if not accepted:
                raise ValueError('Nie ma zatwierdzonych pozycji')
            with Image.open(source_path(sid)) as image:
                for r in accepted:
                    loc = location(c, r['loc'])
                    n = qty(r['qty'])
                    if r['existing']:
                        i = item(c, r['existing'])
                        iid, name = i['id'], i['name']
                        current = c.execute('SELECT qty FROM stock WHERE item=? AND loc=?', (iid, loc)).fetchone()
                        if current and not math.isfinite(current[0] + n):
                            raise ValueError('Przekroczono maksymalną ilość')
                    else:
                        name = r['name']
                        cat = r['category']
                        if cat:
                            c.execute('INSERT OR IGNORE INTO category VALUES (?)', (cat,))
                            cat = c.execute('SELECT name FROM category WHERE name=?', (cat,)).fetchone()[0]
                        for tag in split_tags(r['tags']):
                            c.execute('INSERT OR IGNORE INTO tag VALUES (?)', (tag,))
                        photo = crop_photo(image, r['boxes'][r['representative']])
                        written.append(Path(DATA) / 'photos' / photo)
                        iid = c.execute('INSERT INTO item(name,category,unit,tags,note,photo,service_shared) VALUES (?,?,?,?,?,?,?)',
                                        (name, cat, r['unit'], r['tags'], r['note'], photo, int(r['shared']))).lastrowid
                    c.execute('INSERT INTO stock VALUES (?,?,?) ON CONFLICT(item,loc) DO UPDATE SET qty=qty+excluded.qty', (iid, loc, n))
                    recordloan(c, iid, 0, loc, n)
                    log(c, f'Dodawanie zbiorcze: {name} +{n:g} | sesja {sid[:8]}')
            receipt = dict(count=len(accepted), skipped=len(draft)-len(accepted))
            c.execute('UPDATE rz_batch SET committed=1,receipt=? WHERE id=?', (json.dumps(receipt), sid))
        return jsonify(**receipt)
    except (ValueError, TypeError, OverflowError, OSError, sqlite3.Error) as e:
        for path in written:
            path.unlink(missing_ok=True)
        return failure(e)
