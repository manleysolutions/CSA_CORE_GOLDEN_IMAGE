#!/usr/bin/env python3
import os, json, subprocess, secrets, time
from functools import wraps
from flask import Flask, render_template, request, jsonify, redirect, url_for, session, abort

ROOT = f"/home/{os.getenv('USER','pi')}/csav1-core"
CONFIG = f"{ROOT}/config.json"
USERS  = f"{ROOT}/users.json"
LOCS   = f"{ROOT}/locations.json"

SPEAK      = f"{ROOT}/scripts/speak.py"
HEALTH     = f"{ROOT}/scripts/health.py"
COMMISSION = f"{ROOT}/scripts/commission.py"
CONTACTID  = f"{ROOT}/scripts/contact_id.py"

LOG_INSEEGO = f"{ROOT}/logs/inseego_status.json"
LOG_ATA     = f"{ROOT}/logs/ata_status.json"
EVENT_LOG   = f"{ROOT}/logs/event_log.jsonl"
SECRET_PATH = f"{ROOT}/secret.key"

app = Flask(__name__)

def ensure_secret():
    if not os.path.exists(SECRET_PATH):
        with open(SECRET_PATH, "wb") as f:
            f.write(secrets.token_bytes(32))
    with open(SECRET_PATH, "rb") as f:
        app.secret_key = f.read()
ensure_secret()

# ---------- helpers ----------
def load_json(path, default):
    try:
        with open(path, "r") as f:
            return json.load(f)
    except Exception:
        return default

def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)

def load_config():
    return load_json(CONFIG, {})

def tail_events(n=50):
    rows = []
    try:
        with open(EVENT_LOG, "r") as f:
            for line in f: rows.append(line)
        rows = rows[-n:]
        return [json.loads(x) for x in rows]
    except Exception:
        return []

# ---------- auth ----------
from werkzeug.security import check_password_hash
USERS_DB = lambda: load_json(USERS, {})

def current_user():
    u = session.get("user")
    if not u: return None
    rec = USERS_DB().get(u)
    if not rec: return None
    return {"username": u, "role": rec.get("role")}

def login_required(f):
    @wraps(f)
    def wrap(*a, **k):
        if not current_user():
            return redirect(url_for("login", next=request.path))
        return f(*a, **k)
    return wrap

def role_required(*roles):
    def deco(f):
        @wraps(f)
        def wrap(*a, **k):
            cu = current_user()
            if not cu:
                return redirect(url_for("login", next=request.path))
            if cu["role"] not in roles:
                abort(403)
            return f(*a, **k)
        return wrap
    return deco

# ---------- routes: auth ----------
@app.get("/login")
def login():
    return render_template("login.html", error=None, next=request.args.get("next","/"))

@app.post("/login")
def login_post():
    db = USERS_DB()
    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    nxt = request.form.get("next") or "/"
    rec = db.get(username)
    if not rec or not check_password_hash(rec.get("pw_hash",""), password):
        return render_template("login.html", error="Invalid username or password.", next=nxt), 401
    session["user"] = username
    return redirect(nxt)

@app.post("/logout")
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))

# ---------- routes: UI ----------
@app.get("/")
@login_required
def index():
    cu = current_user()
    cfg = load_config()
    modem = load_json(LOG_INSEEGO, {})
    ata = load_json(LOG_ATA, {})
    events = tail_events(25)
    locs = load_json(LOCS, {"locations": []})
    return render_template("index.html",
                           cfg=cfg, modem=modem, ata=ata, events=events, user=cu, locs=locs)

# ---------- API: shared reads ----------
@app.get("/api/health")
@login_required
def api_health():
    out = subprocess.run(["python3", HEALTH], capture_output=True, text=True)
    try:
        data = json.loads(out.stdout.strip())
    except Exception:
        data = {"raw": out.stdout, "err": out.stderr}
    return jsonify(data)

@app.get("/api/modem")
@login_required
def api_modem():
    return jsonify(load_json(LOG_INSEEGO, {}))

@app.get("/api/ata")
@login_required
def api_ata():
    return jsonify(load_json(LOG_ATA, {}))

@app.get("/api/events")
@login_required
def api_events():
    n = int(request.args.get("n", 50))
    return jsonify(tail_events(n))

# ---------- API: installer actions ----------
@app.post("/api/speak")
@role_required("installer","tech")
def api_speak():
    text = request.json.get("text","Samantha online.")
    subprocess.Popen(["python3", SPEAK, text])
    return jsonify({"ok": True})

@app.post("/api/commission")
@role_required("installer","tech")
def api_commission():
    subprocess.Popen(["python3", COMMISSION])
    return jsonify({"started": True})

@app.post("/api/contactid")
@role_required("installer","tech")
def api_contactid():
    body = request.get_json(silent=True) or {}
    digits = (body.get("digits") or "").strip()
    logit = bool(body.get("log", True))
    if not digits:
        return jsonify({"ok": False, "error": "Missing 'digits'"}), 400
    args = ["python3", CONTACTID, "--digits", digits]
    if logit: args.append("--log")
    out = subprocess.run(args, capture_output=True, text=True)
    try:
        data = json.loads(out.stdout.strip())
    except Exception:
        data = {"ok": False, "error": "Parser output error", "stdout": out.stdout, "stderr": out.stderr}
    return jsonify(data)

# ---------- API: E911 (Installer + Tech) ----------
@app.get("/api/e911")
@login_required
def api_e911_get():
    cfg = load_config()
    d = cfg.get("device", {}) or {}
    return jsonify({
        "device_id": d.get("device_id",""),
        "site_name": d.get("site_name",""),
        "e911_address": d.get("e911_address","")
    })

@app.post("/api/e911")
@role_required("installer","tech")
def api_e911_set():
    body = request.get_json(silent=True) or {}
    site = (body.get("site_name") or "").strip()
    addr = (body.get("e911_address") or "").strip()
    if not addr:
        return jsonify({"ok": False, "error": "e911_address is required"}), 400
    cfg = load_config()
    cfg.setdefault("device", {})
    if site: cfg["device"]["site_name"] = site
    cfg["device"]["e911_address"] = addr
    save_json(CONFIG, cfg)

    # upsert into locations.json
    locs = load_json(LOCS, {"locations": []})
    dev = cfg["device"].get("device_id","")
    found = None
    for row in locs["locations"]:
        if dev and row.get("device_id")==dev: found = row; break
    if not found and site:
        for row in locs["locations"]:
            if row.get("site_name")==site: found = row; break
    if not found:
        found = {}
        locs["locations"].append(found)
    found["device_id"] = dev or found.get("device_id","")
    found["site_name"] = site or found.get("site_name","")
    found["e911_address"] = addr
    found.setdefault("status","pending")
    save_json(LOCS, locs)

    return jsonify({"ok": True, "device": cfg.get("device"), "locations": locs})

# ---------- API: Installer Contact ----------
@app.get("/api/installer_contact")
@login_required
def api_installer_contact_get():
    cfg = load_config()
    inst = cfg.get("installer", {}) or {}
    return jsonify({"sms": inst.get("sms",""), "email": inst.get("email","")})

@app.post("/api/installer_contact")
@role_required("installer","tech")
def api_installer_contact_set():
    body = request.get_json(silent=True) or {}
    sms = (body.get("sms") or "").strip()
    email = (body.get("email") or "").strip()
    if not (sms or email):
        return jsonify({"ok": False, "error": "Provide sms and/or email"}), 400
    cfg = load_config()
    cfg.setdefault("installer", {})
    if sms: cfg["installer"]["sms"] = sms
    if email: cfg["installer"]["email"] = email
    save_json(CONFIG, cfg)
    return jsonify({"ok": True, "installer": cfg["installer"]})

# ---------- API: Wi-Fi ----------
@app.get("/api/wifi")
@login_required
def api_wifi_get():
    cfg = load_config()
    wf = (cfg.get("network") or {}).get("wifi", {}) or {}
    return jsonify({"ssid": wf.get("ssid",""), "password": wf.get("password","")})

@app.post("/api/wifi")
@role_required("installer","tech")
def api_wifi_set():
    body = request.get_json(silent=True) or {}
    ssid = (body.get("ssid") or "").strip()
    pwd  = (body.get("password") or "").strip()
    if not ssid:
        return jsonify({"ok": False, "error": "ssid is required"}), 400
    cfg = load_config()
    cfg.setdefault("network", {}).setdefault("wifi", {})
    cfg["network"]["wifi"]["ssid"] = ssid
    cfg["network"]["wifi"]["password"] = pwd
    save_json(CONFIG, cfg)
    return jsonify({"ok": True, "wifi": cfg["network"]["wifi"]})

# ---------- API: Commissioning Checklist ----------
def _ping_ok(host):
    try:
        out = subprocess.run(["ping","-c","1","-W","2",host],
                             capture_output=True, text=True, timeout=4)
        return out.returncode == 0
    except Exception:
        return False

def _modem_ok():
    js = load_json(LOG_INSEEGO, {})
    return bool(js.get("ok"))

def _ata_ok():
    js = load_json(LOG_ATA, {})
    return bool(js.get("ok"))

def _tts_ready(cfg):
    t = (cfg.get("tts") or {})
    return bool((t.get("eleven_api_key") and t.get("eleven_voice_id")) or t.get("mode")=="local")

@app.get("/api/checklist")
@login_required
def api_checklist():
    cfg = load_config()
    internet = _ping_ok("8.8.8.8")
    modem    = _modem_ok()
    ata      = _ata_ok()
    tts      = _tts_ready(cfg)
    now = int(time.time())
    return jsonify({
        "ts": now,
        "internet_ok": internet,
        "modem_ok": modem,
        "ata_ok": ata,
        "tts_ready": tts,
        "pass": internet and modem and ata and tts
    })

# ---------- API: Finalize Install ----------
@app.post("/api/install/finalize")
@role_required("installer","tech")
def api_finalize_install():
    cfg = load_config()
    dev = ((cfg.get("device") or {}).get("device_id")) or ""
    site = ((cfg.get("device") or {}).get("site_name")) or ""
    locs = load_json(LOCS, {"locations": []})
    found = None
    for row in locs["locations"]:
        if dev and row.get("device_id")==dev: found = row; break
    if not found and site:
        for row in locs["locations"]:
            if row.get("site_name")==site: found = row; break
    if not found:
        found = {"device_id": dev, "site_name": site}
        locs["locations"].append(found)
    found["status"] = "online"
    found["last_finalized_ts"] = int(time.time())
    save_json(LOCS, locs)
    return jsonify({"ok": True, "location": found})

# ---------- API: locations (Auditor + Tech) ----------
@app.get("/api/locations")
@login_required
def api_locations():
    return jsonify(load_json(LOCS, {"locations": []}))

@app.post("/api/locations/upsert")
@role_required("auditor","tech")
def api_locations_upsert():
    body = request.get_json(silent=True) or {}
    dev = (body.get("device_id") or "").strip()
    site = (body.get("site_name") or "").strip()
    addr = (body.get("e911_address") or "").strip()
    lat = body.get("lat", None)
    lng = body.get("lng", None)
    status = (body.get("status") or "pending").strip()
    if not site and not dev:
        return jsonify({"ok": False, "error": "device_id or site_name required"}), 400
    locs = load_json(LOCS, {"locations": []})
    found = None
    for row in locs["locations"]:
        if dev and row.get("device_id")==dev: found = row; break
    if not found and site:
        for row in locs["locations"]:
            if row.get("site_name")==site: found = row; break
    if not found:
        found = {}
        locs["locations"].append(found)
    if dev:  found["device_id"] = dev
    if site: found["site_name"] = site
    if addr: found["e911_address"] = addr
    if lat is not None: found["lat"] = float(lat)
    if lng is not None: found["lng"] = float(lng)
    if status: found["status"] = status
    save_json(LOCS, locs)
    return jsonify({"ok": True, "locations": locs})

# ---------- tech stubs ----------
@app.post("/api/config/update")
@role_required("tech")
def api_config_update():
    patch = request.get_json(silent=True) or {}
    cfg = load_config()
    for k,v in patch.items(): cfg[k]=v
    save_json(CONFIG, cfg)
    return jsonify({"ok": True, "msg": "config updated"})

@app.post("/api/upgrade")
@role_required("tech")
def api_upgrade():
    return jsonify({"ok": True, "msg": "upgrade hook invoked"})

@app.errorhandler(403)
def forbidden(e):
    return jsonify({"ok": False, "error": "forbidden"}), 403

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
