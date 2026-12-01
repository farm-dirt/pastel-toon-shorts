#!/usr/bin/env python3
# run_step.py: scripted steps, so Claude spends no tokens on routine work.
import json, os, re, shutil, subprocess, sys, time
from pathlib import Path
H = Path.home()
TAG = {"pds": "-tinylore", "pts": "-min-min-light-MythMini_1"}
REPO = {"pds": "paper-diorama-shorts", "pts": "pastel-toon-shorts"}

def sh(c, **k):
    return subprocess.run(c, capture_output=True, text=True, **k)

def nenv():
    return dict(os.environ, NODE_PATH=sh(["npm", "root", "-g"]).stdout.strip())

def steps(eng, slug, step):
    e = H / eng; d = H / "shorts" / slug
    py = lambda t, *a: ["python3", str(e / "tools" / t), *map(str, a)]
    nd = lambda t, *a: ["node", str(e / "tools" / t), *map(str, a)]
    mp4 = d / "final" / f"{slug}.mp4"
    table = {
      "pts": {"check": [py("audio.py", d), py("build_preview.py", d), nd("lint.js", d)],
              "final": [nd("render.js", d)], "qa": [py("qa.py", d, mp4)]},
      "pds": {"check": [py("lint.py", d), py("audio.py", d)],
              "preview": [py("build_preview.py", d)], "final": [py("render.py", d)],
              "qa": [py("qa.py", d, mp4)]}}
    return table[eng][step]

def status(slug, step, state, code=0):
    out = H / "shorts" / slug / ".run"; out.mkdir(parents=True, exist_ok=True)
    (out / f"{step}.json").write_text(json.dumps({"state": state, "code": code}))
    return out

def banned(slug):
    bad = []
    for p in (H / "shorts" / slug).rglob("project.json"):
        for m in re.finditer(r'"name"\s*:\s*"(wind|dark_click)"', p.read_text(errors="replace")):
            bad.append(f"{p.name}: banned sound {m.group(1)}")
    return bad

def run(eng, slug, step):
    out = status(slug, step, "running"); code = 0; log = out / f"{step}.log"
    with open(log, "w") as f:
        if step == "check":
            for b in banned(slug):
                f.write("FAIL " + b + "\n"); code = 1
        for c in ([] if code else steps(eng, slug, step)):
            f.write("$ " + " ".join(c) + "\n"); f.flush()
            code = subprocess.run(c, stdout=f, stderr=subprocess.STDOUT, env=nenv()).returncode
            if code: break
    if step == "qa" and re.search(r"\bFAIL", log.read_text(errors="replace")): code = 1
    status(slug, step, "done" if code == 0 else "failed", code)

def wait(slug, step):
    out = H / "shorts" / slug / ".run"; t0 = time.time(); s = "running"
    while time.time() - t0 < 540 and s == "running":
        time.sleep(5)
        try: s = json.loads((out / f"{step}.json").read_text())["state"]
        except Exception: s = "running"
    print(s.upper())
    log = out / f"{step}.log"
    if log.exists(): print("\n".join(log.read_text(errors="replace").splitlines()[-12:]))

def setup(eng):
    e = H / eng
    r = sh(["git", "-C", str(e), "pull", "-q"]) if e.exists() else sh(
        ["git", "clone", "--depth", "1", f"https://github.com/farm-dirt/{REPO[eng]}", str(e)])
    miss = [t for t in ("ffmpeg", "node") if not shutil.which(t) and (t == "ffmpeg" or eng == "pts")]
    mods = "numpy, cv2, PIL" if eng == "pds" else "numpy"
    if sh(["python3", "-c", f"import {mods}"]).returncode: miss.append("python: " + mods)
    if eng == "pts" and sh(["node", "-e", "require('playwright')"], env=nenv()).returncode:
        miss.append("playwright")
    if eng == "pds":
        if sh(["python3", "-c", "import kokoro_onnx, soundfile"]).returncode:
            sh(["pip", "install", "--break-system-packages", "kokoro-onnx", "soundfile"])
        if sh(["python3", str(e / "tools" / "voice.py"), "--check"]).returncode: miss.append("narrator model")
    print("engine:", "ok" if r.returncode == 0 else "FAILED " + r.stderr[-200:])
    print("missing:", ", ".join(miss) or "none")

def voice(slug, title, script):
    e = H / "pds"; d = H / "shorts" / slug
    if not d.exists(): sh(["python3", str(e / "tools" / "new_project.py"), str(H / "shorts"), slug, title])
    for sub in ("script", "voice-over", "project-files"): (d / sub).mkdir(parents=True, exist_ok=True)
    shutil.copy(script, d / "script" / "script.txt")
    r = sh(["python3", str(e / "tools" / "voice.py"), str(d / "script/script.txt"),
            str(d / "voice-over/voice.wav"), "--voice", "am_michael", "--speed", "1.1"])
    t = sh(["python3", str(e / "tools" / "timing.py"), str(d / "voice-over/voice.wav"),
            str(d / "project-files/timing.json"), "--script", str(d / "script/script.txt")])
    dur = sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
              str(d / "voice-over/voice.wav")]).stdout.strip()
    print("voice:", "ok" if r.returncode == 0 else "FAILED " + (r.stdout + r.stderr)[-500:])
    print("duration s:", dur)
    print("timing:", "ok" if t.returncode == 0 else "FAILED")
    print("\n".join((t.stdout + t.stderr).splitlines()[-8:]))
    print("mp3 to send:", d / "voice-over/voice.mp3")

def scriptcheck(path, secs):
    t = Path(path).read_text(); secs = float(secs)
    n = len(re.findall(r"[\w'’-]+", t)); lo, hi = secs * 2.15, secs * 2.4
    sents = [s for s in re.split(r"(?<=[.!?])\s+", t.strip()) if s]
    first = len(re.findall(r"[\w'’-]+", sents[0])) if sents else 0
    longs = [s[:50] for s in sents if len(re.findall(r"[\w'’-]+", s)) > 15]
    res = [(lo <= n <= hi, f"words {n} (want {lo:.0f}-{hi:.0f} for {secs:.0f}s)"),
           (first <= 10, f"line 1 has {first} words (max 10)"),
           (not re.search(r"\band then\b", t, re.I), "no 'and then'"),
           (len(longs) <= 2, f"{len(longs)} sentences over 15 words" + (": " + " | ".join(longs[:3]) if longs else ""))]
    for ok, m in res: print("PASS" if ok else "FAIL", m)

def stills(eng, slug, times):
    d = H / "shorts" / slug; out = f"/tmp/{slug}_check.jpg"
    r = sh(["python3", str(H / eng / "tools" / "stills.py"), str(d), *times[:4], "--out", out])
    print("stills:", out if r.returncode == 0 else "FAILED " + (r.stdout + r.stderr)[-300:])

def deliver(eng, slug):
    d = H / "shorts" / slug; src = d / "final" / f"{slug}.mp4"; dst = d / "final" / f"{slug}{TAG[eng]}.mp4"
    try: ok = json.loads((d / ".run" / "qa.json").read_text())["state"] == "done"
    except Exception: ok = False
    if not ok: print("QA has not passed: run the qa step first"); return
    if src.exists(): src.replace(dst)
    print(dst if dst.exists() else "no final mp4 found")

def main():
    a = sys.argv[1:]
    if a[0] == "start":
        status(a[2], a[3], "running")
        subprocess.Popen([sys.executable, __file__, "run", *a[1:4]], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("started")
    elif a[0] == "run": run(*a[1:4])
    elif a[0] == "wait": wait(a[1], a[2])
    elif a[0] == "setup": setup(a[1])
    elif a[0] == "voice": voice(*a[1:4])
    elif a[0] == "scriptcheck": scriptcheck(*a[1:3])
    elif a[0] == "stills": stills(a[1], a[2], a[3:])
    elif a[0] == "deliver": deliver(a[1], a[2])
main()
