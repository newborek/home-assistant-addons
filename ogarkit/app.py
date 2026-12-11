from flask import Flask, render_template, request, redirect, url_for, abort
from waitress import serve
from core.database import init, connection
from modules import MODULES

app = Flask(__name__)
init()

@app.get("/")
def index():
    with connection() as db:
        enabled = dict(db.execute("SELECT slug, enabled FROM modules").fetchall())
    return render_template("index.html", modules=MODULES, enabled=enabled)

@app.post("/settings")
def settings():
    # Ingress is the only exposed interface; reject unexpected module names.
    selected = set(request.form.getlist("enabled"))
    if not selected <= set(MODULES):
        abort(400)
    with connection() as db:
        db.executemany("UPDATE modules SET enabled=? WHERE slug=?",
                       [(int(slug in selected), slug) for slug in MODULES])
    return redirect("./#settings", code=303)

@app.get("/module/<slug>")
def module(slug):
    if slug not in MODULES:
        abort(404)
    with connection() as db:
        row = db.execute("SELECT enabled FROM modules WHERE slug=?", (slug,)).fetchone()
    if not row or not row[0]:
        abort(404)
    return render_template("module.html", module=MODULES[slug])

@app.get("/health")
def health():
    with connection() as db:
        db.execute("SELECT 1").fetchone()
    return {"status": "ok", "version": "0.1.0"}

if __name__ == "__main__":
    serve(app, host="0.0.0.0", port=8099)
