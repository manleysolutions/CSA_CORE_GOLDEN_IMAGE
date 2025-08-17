#!/usr/bin/env python3
# Downloads '/', finds JS bundles, scans them for likely API paths & auth hints.

import os, re, json, requests
from urllib.parse import urljoin, urlparse
from pathlib import Path

USER = os.getenv("USER","csa")
ROOT = Path(f"/home/{USER}/csav1-core")
CFG  = ROOT / "config.json"
LOGS = ROOT / "logs"
DUMP = LOGS / "inseego_probe"
TIMEOUT = 8

def load_cfg():
    try: return json.load(open(CFG))
    except Exception: return {}

def sess():
    s = requests.Session()
    s.headers.update({"User-Agent":"CSA/FX3100-sniffer"})
    return s

def fetch(s, url):
    try:
        r = s.get(url, timeout=TIMEOUT, allow_redirects=True)
        if r.ok: return r.text
    except Exception:
        pass
    return ""

def main():
    cfg = load_cfg()
    base_url = (cfg.get("providers",{}).get("inseego",{}).get("base_url") or "http://192.168.1.1").rstrip("/")
    s = sess()

    DUMP.mkdir(parents=True, exist_ok=True)
    root = fetch(s, base_url + "/")
    (DUMP/"root.html").write_text(root, encoding="utf-8", errors="ignore")

    js_urls = []
    for m in re.finditer(r'<script[^>]+src=["\']([^"\']+)["\']', root, re.I):
        src = m.group(1).strip()
        js_urls.append(src if src.startswith("http") else urljoin(base_url + "/", src.lstrip("/")))

    blobs = []
    for i,u in enumerate(js_urls):
        try:
            r = s.get(u, timeout=TIMEOUT)
            if r.ok:
                txt = r.text
                (DUMP/f"sniff_{i:02d}.js").write_text(txt, encoding="utf-8", errors="ignore")
                blobs.append(txt)
        except Exception:
            pass

    big = "\n".join(blobs)

    endpoints = sorted(set(re.findall(r'["\'](\/api\/[A-Za-z0-9_\-\/\.]+)["\']', big)))
    goforms   = sorted(set(re.findall(r'["\'](\/goform\/[A-Za-z0-9_\-\/]+)["\']', big)))
    posts     = sorted(set(re.findall(r'\.post\(\s*["\'](\/[A-Za-z0-9_\-\/\.]+)["\']', big)))
    gets      = sorted(set(re.findall(r'\.get\(\s*["\'](\/[A-Za-z0-9_\-\/\.]+)["\']', big)))
    keys      = sorted(set(re.findall(r'\b(csrf|token|X-CSRF|Authorization|Set-Cookie|session)\b', big, re.I)))

    out = {
        "base_url": base_url,
        "api_paths": endpoints,
        "goform_paths": goforms,
        "post_paths": posts,
        "get_paths": gets,
        "auth_tokens_seen": keys[:20]
    }
    print(json.dumps(out, indent=2))
    (LOGS/"inseego_sniff.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
