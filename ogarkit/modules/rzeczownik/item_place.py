"""Marked, uncropped photographs of an item's physical place within a location."""
import json
import math
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import abort, redirect, render_template, request, send_from_directory
from PIL import Image, ImageOps

from .routes import app, DATA, db, paths, log

PHOTOS = Path(DATA) / 'item_places'
PHOTOS.mkdir(exist_ok=True)

with closing(db()) as c, c:
    # Not a stock FK: a known place survives temporary absence or a loan.
    # A moved item never inherits the photograph in its new location.
    c.execute("""CREATE TABLE IF NOT EXISTS rz_item_place(
        item INTEGER NOT NULL REFERENCES item(id) ON DELETE CASCADE,
        loc INTEGER NOT NULL REFERENCES loc(id) ON DELETE CASCADE,
        photo TEXT NOT NULL, box TEXT, updated_at TEXT NOT NULL,
        revision INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(item,loc))""")


def safe_filename(name):
    return isinstance(name, str) and re.fullmatch(r'[0-9a-f]{32}\.jpg', name)


def remove_files(names):
    for name in names:
        if safe_filename(name):
            try:
                (PHOTOS / name).unlink(missing_ok=True)
            except OSError:
                # The committed database state remains authoritative.
                pass


def parse_box(value):
    """Optional rectangle [y_min, x_min, y_max, x_max], in 0..1000 units."""
    if value is None or value == '':
        return None
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, list) or len(value) != 4 or any(
        isinstance(v, bool) or not isinstance(v, (int, float)) for v in value
    ):
        raise ValueError('Nieprawidłowa ramka')
    if not all(math.isfinite(v) and 0 <= v <= 1000 for v in value):
        raise ValueError('Ramka poza zdjęciem')
    y1, x1, y2, x2 = value
    if y2-y1 < 5 or x2-x1 < 5:
        raise ValueError('Ramka jest za mała')
    return [round(v, 2) for v in value]


def record_dict(row):
    if not row:
        return None
    result = dict(row)
    result['box'] = parse_box(result['box'])
    return result


def records(c):
    return {(r['item'], r['loc']): record_dict(r) for r in c.execute('SELECT * FROM rz_item_place')}


def read_photo(upload):
    with Image.open(upload.stream) as im:
        if im.width * im.height > 40000000:
            raise ValueError('Zdjęcie jest za duże (maks. 40 MP)')
        im = ImageOps.exif_transpose(im).convert('RGB')
        # Preserve the entire aspect ratio and frame, never crop.
        im.thumbnail((2560, 2560))
        return im


def get_context(c, iid, lid):
    item = c.execute('SELECT id,name FROM item WHERE id=?', (iid,)).fetchone()
    loc = next((l for l in paths(c) if l['id'] == lid), None)
    if not item or not loc:
        abort(404)
    stock = c.execute('SELECT qty FROM stock WHERE item=? AND loc=? AND qty>0', (iid,lid)).fetchone()
    record = c.execute('SELECT * FROM rz_item_place WHERE item=? AND loc=?', (iid,lid)).fetchone()
    if not stock and not record:
        abort(404)
    return dict(item), loc, bool(stock), record_dict(record)


@app.get('/place-photo/<name>')
def place_photo(name):
    if not safe_filename(name):
        abort(404)
    with closing(db()) as c:
        if not c.execute('SELECT 1 FROM rz_item_place WHERE photo=?', (name,)).fetchone():
            abort(404)
    return send_from_directory(PHOTOS, name, mimetype='image/jpeg')


@app.route('/item-place/<int:iid>/<int:lid>', methods=['GET', 'POST'])
def edit_item_place(iid, lid):
    error = ''
    status = 200
    written = old = None
    draft_box = None
    use_draft_box = False
    if request.method == 'POST':
        try:
            f = request.form
            action = f.get('action', 'save')
            if action not in ('save','remove'):
                raise ValueError('Nieznana operacja')
            revision = int(f.get('revision','-2'))
            upload = request.files.get('photo')
            if action == 'save':
                draft_box = parse_box(f.get('box',''))
                # If a replacement is rejected, the original coordinates must
                # not be overwritten with a box drawn on a different image.
                use_draft_box = not (upload and upload.filename)
                new_image = read_photo(upload) if upload and upload.filename else None
            else:
                new_image = None
            with closing(db()) as c, c:
                c.execute('BEGIN IMMEDIATE')
                item, loc, stock, existing = get_context(c,iid,lid)
                if revision != (existing['revision'] if existing else -1):
                    use_draft_box = False
                    raise ValueError('Zdjęcie zmieniło się w innej karcie. Sprawdź bieżący stan przed zapisem.')
                old = existing['photo'] if existing else None
                if action == 'remove':
                    c.execute('DELETE FROM rz_item_place WHERE item=? AND loc=?',(iid,lid))
                    log(c, 'Usunięto zdjęcie miejsca: '+item['name']+' | '+loc['path'])
                else:
                    photo = old
                    if new_image is not None:
                        written = uuid.uuid4().hex+'.jpg'
                        new_image.save(PHOTOS/written, format='JPEG', quality=92)
                        photo = written
                    if not photo:
                        raise ValueError('Wybierz zdjęcie miejsca')
                    c.execute("""INSERT INTO rz_item_place(item,loc,photo,box,updated_at,revision)
                        VALUES (?,?,?,?,?,0) ON CONFLICT(item,loc) DO UPDATE SET
                        photo=excluded.photo,box=excluded.box,updated_at=excluded.updated_at,
                        revision=rz_item_place.revision+1""",
                        (iid,lid,photo,json.dumps(draft_box) if draft_box is not None else None,
                         datetime.now(ZoneInfo('Europe/Warsaw')).isoformat(timespec='seconds')))
                    log(c, 'Zapisano zdjęcie miejsca: '+item['name']+' | '+loc['path'])
            if written or action == 'remove':
                remove_files([old])
            return redirect('../../?item='+str(iid), code=303)
        except (ValueError,TypeError,OverflowError,OSError,Image.DecompressionBombError,sqlite3.Error) as e:
            remove_files([written])
            error = str(e) if not isinstance(e,(OSError,sqlite3.Error)) else 'Nie udało się zapisać zdjęcia. Sprawdź plik i połączenie.'
            status = 400
    with closing(db()) as c:
        current_item, current_loc, stock, record = get_context(c,iid,lid)
    box = draft_box if use_draft_box else (record['box'] if record else None)
    return render_template('rz_item_place.html', item=current_item, loc=current_loc,
                           stock=stock, record=record, box=box, error=error), status
