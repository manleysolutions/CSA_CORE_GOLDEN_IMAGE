#!/usr/bin/env python3
import os, sys, json, tempfile, subprocess, time
from pathlib import Path

USER = os.getenv("USER","csa")
ROOT = Path(f"/home/{USER}/csav1-core")
CFG  = ROOT / "config.json"

def load_cfg():
    try: return json.load(open(CFG))
    except Exception: return {}

def resolve_voice_id(cfg):
    vid = os.getenv("ELEVEN_VOICE_ID") or os.getenv("VOICE_ID")
    if vid: return vid.strip()
    return ((cfg.get("tts") or {}).get("eleven_voice_id")
         or (cfg.get("samantha") or {}).get("voice_id")
         or "21m00Tcm4TlvDq8ikWAM")  # Rachel fallback

def resolve_api_key(cfg):
    for k in ("XI_API_KEY","ELEVEN_API_KEY","ELEVENLABS_API_KEY"):
        v = os.getenv(k)
        if v: return v.strip()
    return ((cfg.get("samantha") or {}).get("eleven_api_key")
         or (cfg.get("tts") or {}).get("eleven_api_key")
         or "")

def speak_local(text, rate=175, volume=1.0):
    safe = text.replace('"','').replace("'","")
    os.system(f'espeak-ng -s {int(rate)} -a {int(volume*200)} "{safe}" >/dev/null 2>&1')

def speak_eleven(text, voice_id, api_key):
    import requests, pygame
    model = os.getenv("ELEVEN_MODEL_ID", "eleven_turbo_v2")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "accept": "audio/mpeg",
        "xi-api-key": api_key,
        "content-type": "application/json",
    }
    payload = {"text": text, "model_id": model}
    r = requests.post(url, json=payload, headers=headers, timeout=20)
    if not r.ok:
        try:
            err = r.json()
        except Exception:
            err = {"detail": r.text}
        raise RuntimeError(f"{r.status_code} {err}")
    import tempfile, pygame
    pygame.mixer.pre_init(44100, -16, 1, 2048)
    pygame.init()
    fd, tmp_path = tempfile.mkstemp(suffix=".mp3"); os.close(fd)
    with open(tmp_path,"wb") as f: f.write(r.content)
    try:
        pygame.mixer.music.load(tmp_path)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            time.sleep(0.05)
    finally:
        try: os.remove(tmp_path)
        except: pass
        try: pygame.mixer.quit()
        except: pass

def main():
    text = " ".join(sys.argv[1:]).strip() or "Hello. Samantha is online."
    if len(text) > 220:  # keep requests cheap
        text = text[:220]

    cfg = load_cfg()
    voice_id = resolve_voice_id(cfg)
    api_key  = resolve_api_key(cfg)

    mode = "eleven" if api_key else "local"
    print(f"Mode: {mode} | eleven_voice_id: {voice_id}{' | api: set' if api_key else ' | api: missing'}")

    if api_key:
        try:
            speak_eleven(text, voice_id, api_key)
            return
        except Exception as e:
            msg = str(e)
            if "quota_exceeded" in msg or "401" in msg:
                warn = "Cloud TTS quota exhausted. Using local voice."
                print("[WARN]", warn)
                speak_local(warn)
                speak_local(text)
                return
            print(f"[ERR] ElevenLabs TTS failed: {e}")

    # fallback
    rate  = (cfg.get("tts") or {}).get("rate", 175)
    vol   = (cfg.get("tts") or {}).get("volume", 1.0)
    speak_local(text, rate=rate, volume=vol)

if __name__ == "__main__":
    main()
