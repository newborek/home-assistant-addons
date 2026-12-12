from flask import Flask, render_template, request, redirect, url_for, abort
from waitress import serve
from core.database import init, connection
from modules import MODULES
from core import ai

app = Flask(__name__)
init()
from modules.rzeczownik.routes import app as inventory
app.register_blueprint(inventory, url_prefix='/module/rzeczownik')
from modules.serwisownik.routes import app as service, worker
app.register_blueprint(service, url_prefix='/module/serwisownik')
from modules.mrozownik.routes import app as freezer, init as freezer_init, worker as freezer_worker
freezer_init()
app.register_blueprint(freezer, url_prefix='/module/mrozownik')
from modules.dokumentator.routes import app as documents, init as documents_init
documents_init()
app.register_blueprint(documents, url_prefix='/module/dokumentator')
ai.init()
app.url_map.redirect_defaults=False
app.config['MAX_CONTENT_LENGTH']=20*1024*1024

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
    if slug in ("rzeczownik","serwisownik","mrozownik","dokumentator"):
        return redirect("./"+slug+"/")
    return render_template("module.html", module=MODULES[slug])

@app.route("/ai-settings",methods=["GET","POST"])
def ai_settings():
    message=""
    if request.method=="POST":
        try:
            if request.form.get("action")=="test":
                message="Połączenie działa. Tokeny: "+str(ai.test())
            else:
                ai.save(request.form)
                return redirect("./ai-settings?saved=1",code=303)
        except ai.AIError as e:message=str(e)
    cfg=ai.config()
    public={k:v for k,v in cfg.items() if k in ("ai_enabled","gemini_model","ai_daily_limit")}
    return render_template("ai.html",cfg=public,has_key=bool(cfg.get("gemini_api_key")),stats=ai.stats(),message=message or ("Zapisano ustawienia" if request.args.get("saved") else ""),modules=MODULES)

@app.get("/health")
def health():
    with connection() as db:
        db.execute("SELECT 1").fetchone()
    return {"status": "ok", "version": "0.7.4.12"}

if __name__ == "__main__":
    import threading
    threading.Thread(target=worker,daemon=True).start()
    threading.Thread(target=freezer_worker,daemon=True).start()
    from modules.mrozownik.routes import door_worker, door_action_worker
    threading.Thread(target=door_worker,daemon=True).start()
    threading.Thread(target=door_action_worker,daemon=True).start()
    from modules.dokumentator.ocr import worker as ocr_worker
    threading.Thread(target=ocr_worker,daemon=True).start()
    serve(app, host="0.0.0.0", port=8099)
