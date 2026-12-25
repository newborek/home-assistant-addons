"""One photographic contents record per location, independent of inventory stock."""
import base64
import io
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import abort, jsonify, redirect, render_template, request, send_from_directory
from PIL import Image, ImageOps

from core.ai import AIError, config, generate
from .routes import app, DATA, db, paths, split_tags, log, words, similarity

PHOTOS = Path(DATA) / 'location_photos'
PHOTOS.mkdir(exist_ok=True)
PROMPT = Path(__file__).resolve().parents[2] / 'prompts' / 'rzeczownik_location.txt'

with closing(db()) as c, c:
    c.execute("""CREATE TABLE IF NOT EXISTS rz_location_content(
        loc INTEGER PRIMARY KEY REFERENCES loc(id) ON DELETE CASCADE,
        photo TEXT, description TEXT NOT NULL DEFAULT '',
        tags TEXT NOT NULL DEFAULT '', photo_at TEXT,
        updated_at TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0)""")


def content_records(c):
    return {r['loc']: dict(r) for r in c.execute('SELECT * FROM rz_location_content')}


def now():
    return datetime.now(ZoneInfo('Europe/Warsaw')).isoformat(timespec='seconds')


def safe_filename(name):
    return isinstance(name, str) and re.fullmatch(r'[0-9a-f]{32}\.jpg', name)


def remove_file(name):
    if safe_filename(name):
        try:
            (PHOTOS / name).unlink(missing_ok=True)
        except OSError:
            # The database has already committed; an orphaned file must not
            # turn a successful update into a failed response.
            pass


def read_image(stream, size):
    with Image.open(stream) as im:
        if im.width * im.height > 40000000:
            raise ValueError('Zdjęcie jest za duże (maks. 40 MP)')
        im = ImageOps.exif_transpose(im).convert('RGB')
        im.thumbnail((size, size))
        return im


def text_value(value, limit):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError('Wpis jest zbyt długi lub nieprawidłowy')
    return value.strip()


def normalize_tags(value):
    tags = split_tags(text_value(value, 1500))
    result, seen = [], set()
    for tag in tags:
        key = tag.casefold()
        if len(tag) > 80:
            raise ValueError('Tag może mieć maks. 80 znaków')
        if key not in seen:
            result.append(tag)
            seen.add(key)
    if len(result) > 30:
        raise ValueError('Maksymalnie 30 tagów')
    return ', '.join(result)


def load_location(c, lid):
    loc = next((l for l in paths(c) if l['id'] == lid), None)
    if not loc:
        abort(404)
    return loc


@app.get('/location-photo/<name>')
def location_photo(name):
    if not safe_filename(name):
        abort(404)
    with closing(db()) as c:
        if not c.execute('SELECT 1 FROM rz_location_content WHERE photo=?', (name,)).fetchone():
            abort(404)
    return send_from_directory(PHOTOS, name, mimetype='image/jpeg')


@app.route('/location-content/<int:lid>', methods=['GET', 'POST'])
def location_content(lid):
    error = ''
    status = 200
    written = old = None
    if request.method == 'POST':
        try:
            f = request.form
            action = f.get('action', 'save')
            if action not in ('save', 'remove'):
                raise ValueError('Nieznana operacja')
            revision = int(f.get('revision', '-1'))
            description = text_value(f.get('description', ''), 4000)
            tags = normalize_tags(f.get('tags', ''))
            upload = request.files.get('photo')
            if action == 'save' and upload and upload.filename:
                image = read_image(upload.stream, 2560)
            else:
                image = None
            with closing(db()) as c, c:
                c.execute('BEGIN IMMEDIATE')
                loc = load_location(c, lid)
                existing = c.execute('SELECT * FROM rz_location_content WHERE loc=?', (lid,)).fetchone()
                if revision != (existing['revision'] if existing else -1):
                    raise ValueError('Zawartość zmieniła się w innej karcie. Odśwież stronę przed zapisem.')
                old = existing['photo'] if existing else None
                if action == 'remove':
                    c.execute('DELETE FROM rz_location_content WHERE loc=?', (lid,))
                    log(c, 'Usunięto opis fotograficzny: ' + loc['path'])
                else:
                    photo = old
                    photo_at = existing['photo_at'] if existing else None
                    if image is not None:
                        written = uuid.uuid4().hex + '.jpg'
                        image.save(PHOTOS / written, format='JPEG', quality=92)
                        photo, photo_at = written, now()
                    elif f.get('remove_photo') == '1':
                        photo, photo_at = None, None
                    c.execute("""INSERT INTO rz_location_content
                        (loc,photo,description,tags,photo_at,updated_at,revision)
                        VALUES (?,?,?,?,?,?,0) ON CONFLICT(loc) DO UPDATE SET
                        photo=excluded.photo,description=excluded.description,tags=excluded.tags,
                        photo_at=excluded.photo_at,updated_at=excluded.updated_at,
                        revision=rz_location_content.revision+1""",
                        (lid, photo, description, tags, photo_at, now()))
                    log(c, 'Zaktualizowano zawartość fotograficzną: ' + loc['path'])
            if action == 'remove' or written or f.get('remove_photo') == '1':
                remove_file(old)
            return redirect('../?tab=locations&loc='+str(lid), code=303)
        except (ValueError, TypeError, OSError, Image.DecompressionBombError, sqlite3.Error) as e:
            remove_file(written)
            error = str(e) if not isinstance(e, (sqlite3.Error, OSError)) else 'Nie udało się zapisać zawartości. Sprawdź zdjęcie i spróbuj ponownie.'
            status = 400
    with closing(db()) as c:
        loc = load_location(c, lid)
        record = content_records(c).get(lid)
    return render_template('rz_location_content.html', loc=loc, record=record, error=error,
                           form=request.form if error else None,
                           ai_enabled=bool(config().get('ai_enabled'))), status


@app.post('/location-content/<int:lid>/ai')
def location_content_ai(lid):
    try:
        # The user explicitly invokes this endpoint; a manual save never calls AI.
        with closing(db()) as c:
            load_location(c, lid)
            record = c.execute('SELECT photo FROM rz_location_content WHERE loc=?', (lid,)).fetchone()
        upload = request.files.get('photo')
        if upload and upload.filename:
            image = read_image(upload.stream, 2048)
        elif record and safe_filename(record['photo']):
            image = read_image(PHOTOS / record['photo'], 2048)
        else:
            raise ValueError('Najpierw wybierz zdjęcie')
        buf = io.BytesIO()
        image.save(buf, format='JPEG', quality=90)
        schema = {'type':'OBJECT','properties':{
            'description':{'type':'STRING'},
            'tags':{'type':'ARRAY','items':{'type':'STRING'}}},
            'required':['description','tags']}
        data, tokens = generate('rzeczownik', 'location_photo',
            [{'text':PROMPT.read_text(encoding='utf-8')},
             {'inline_data':{'mime_type':'image/jpeg','data':base64.b64encode(buf.getvalue()).decode()}}],
            schema)
        description = text_value(data.get('description', ''), 4000)
        if not isinstance(data.get('tags'), list):
            raise ValueError('Nieprawidłowa odpowiedź AI')
        raw_tags = [t.strip()[:80] for t in data['tags'][:30] if isinstance(t,str) and t.strip()]
        # A model may accidentally put a separator inside a tag.
        tags = normalize_tags(', '.join(raw_tags)[:1500])
        return jsonify(description=description, tags=tags, tokens=tokens)
    except AIError as e:
        return jsonify(error=str(e)), e.status
    except (ValueError, TypeError, KeyError, OSError, Image.DecompressionBombError, sqlite3.Error):
        return jsonify(error='Nie udało się rozpoznać zdjęcia lub odpowiedzi AI. Sprawdź plik i połączenie.'), 400


def matching_locations(data):
    """Match AI-extracted names/tags locally, never send inventory photos to AI."""
    name = words(data.get('name'))
    tags = words(' '.join(t for t in data.get('tags', []) if isinstance(t, str)))
    if not name and not tags:
        return []
    with closing(db()) as c:
        records = content_records(c)
        results = []
        for loc in paths(c):
            record = records.get(loc['id'])
            if not record:
                continue
            content = words(record['description'] + ' ' + record['tags'] + ' ' + loc['path'])
            score = max(similarity(name, content), .8 * similarity(tags, content))
            if score < .45:
                continue
            results.append(dict(id=loc['id'], path=loc['path'], description=record['description'],
                                tags=record['tags'], photo=record['photo'], score=round(100*score)))
    return sorted(results, key=lambda x:(-x['score'], x['path'].casefold()))[:30]
