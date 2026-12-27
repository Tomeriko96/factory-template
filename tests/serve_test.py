"""Checks for .factory/serve status.

  python3 -I tests/serve_test.py

run/ also holds other JSON files (heavy --background tickets are run/heavy-*.json):
status lists only the servers, which are the files named after a port.
"""
import json, os, shutil, subprocess, sys, tempfile

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

with tempfile.TemporaryDirectory() as tmp:
    serve = shutil.copy(os.path.join(ROOT, "template", ".factory", "serve"), tmp)
    run = os.path.join(tmp, "run")
    os.mkdir(run)
    with open(os.path.join(run, "heavy-1-abc.json"), "w") as f:
        json.dump({"note": "a heavy ticket"}, f)
    with open(os.path.join(run, "5999.json"), "w") as f:
        json.dump({"pgid": os.getpgrp(), "cwd": "/w", "cmd": ["srv"]}, f)
    r = subprocess.run([sys.executable, serve, "status"], capture_output=True, text=True, timeout=60)

ok = r.returncode == 0 and r.stdout.split() == ["5999", "up", "/w", "srv"]
if not ok:
    print(f"FAIL: serve status: exit {r.returncode}\n{r.stdout}{r.stderr}")
print(f"serve_test: {int(ok)}/1 ok")
sys.exit(0 if ok else 1)
