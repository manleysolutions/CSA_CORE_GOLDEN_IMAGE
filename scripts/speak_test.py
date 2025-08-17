#!/usr/bin/env python3
import os, json, subprocess

ROOT = f"/home/{os.getenv('USER','pi')}/csav1-core"
CFG  = f"{ROOT}/config.json"

def cfg():
    try: return json.load(open(CFG))
    except: return {}

tts = (cfg().get("tts") or {})
api = tts.get("eleven_api_key") or os.getenv("ELEVEN_API_KEY") or "(none)"
voice = tts.get("eleven_voice_id") or "dMyQqiVXTU80dDl2eNK8"
mode  = (tts.get("mode") or "eleven").lower()
print(f"Mode: {mode} | eleven_voice_id: {voice} | api: {'set' if api not in ('', '(none)') else 'missing'}")
subprocess.run(["python3","/home/csa/csav1-core/scripts/speak.py", "Hello. This is Samantha, cloud voice enabled."])
