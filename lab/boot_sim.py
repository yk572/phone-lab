"""Picks the newest iPhone simulator on this machine, boots it, and hands its id to the next steps."""
import json
import os
import re
import subprocess

data = json.loads(subprocess.check_output(["xcrun", "simctl", "list", "devices", "available", "-j"]))
want = os.environ.get("IOS_RUNTIME", "").strip()  # e.g. "18" to pick an iOS 18 runtime; empty = newest
picks = []
for runtime, devices in data["devices"].items():
    m = re.search(r"iOS-(\d+)-(\d+)", runtime)
    if not m:
        continue
    version = (int(m.group(1)), int(m.group(2)))
    if want and str(version[0]) != want:
        continue
    for d in devices:
        if d["name"].startswith("iPhone") and "SE" not in d["name"]:
            plain = 0 if re.search(r"Pro|Plus|Max|Air|e$", d["name"]) else 1
            picks.append((version, plain, d["name"], d["udid"]))
if not picks:
    raise SystemExit("no iPhone simulator found")
picks.sort()
version, _, name, udid = picks[-1]
print("picked", name, version, udid)
subprocess.run(["xcrun", "simctl", "boot", udid], check=False)
subprocess.run(["xcrun", "simctl", "bootstatus", udid, "-b"], check=True)
with open(os.environ["GITHUB_ENV"], "a") as f:
    f.write(f"SIM_UDID={udid}\nSIM_NAME={name}\nSIM_RUNTIME=iOS {version[0]}.{version[1]}\n")
