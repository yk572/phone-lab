"""Taps each link on the test page in Chrome on an Android emulator, with plain adb,
then follows whatever the phone shows. Saves a picture and the on-screen words at every step."""
import json
import os
import pathlib
import re
import subprocess
import time
import xml.etree.ElementTree as ET

OUT = pathlib.Path("out")
OUT.mkdir(exist_ok=True)
PAGE = os.environ["PAGE_URL"]
CHROME = "com.android.chrome"
LINKS = ["Link A data download", "Link B data plain", "Link C address plain", "Link D address download", "Link E Google"]
EARLY = ["Accept & continue", "No thanks", "No, thanks", "Got it", "Use without an account", "Not now"]
FOLLOW = ["Add to calendar", "Save", "Add", "Download", "Download anyway", "Open", "Continue", "Allow", "Calendar", "Just once", "Always"]
DONE = {"Save", "Add to calendar", "Add"}


def adb(*args, binary=False):
    out = subprocess.run(["adb", *args], capture_output=True, timeout=120).stdout
    return out if binary else out.decode("utf-8", "replace")


def nodes():
    adb("shell", "uiautomator", "dump", "/sdcard/ui.xml")
    xml = adb("shell", "cat", "/sdcard/ui.xml")
    try:
        root = ET.fromstring(xml[xml.index("<?xml"):])
    except Exception:  # noqa: BLE001
        return []
    rows = []
    for el in root.iter("node"):
        words = (el.get("text") or el.get("content-desc") or "").strip()
        m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", el.get("bounds") or "")
        if words and m:
            x1, y1, x2, y2 = map(int, m.groups())
            rows.append((words, (x1 + x2) // 2, (y1 + y2) // 2))
    return rows


def snap(tag, log):
    (OUT / f"{tag}.png").write_bytes(adb("exec-out", "screencap", "-p", binary=True))
    rows = nodes()
    words = []
    for w, _, _ in rows:
        if w[:120] not in words:
            words.append(w[:120])
    log.append({"step": tag, "on_screen": words})
    return rows


def tap(rows, label):
    for words, x, y in rows:
        if words == label:
            adb("shell", "input", "tap", str(x), str(y))
            return True
    return False


def open_page(log, tag):
    adb("shell", "am", "force-stop", CHROME)
    adb("shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", PAGE, CHROME)
    time.sleep(10)
    rows = snap(f"{tag}-0-page", log)
    for _ in range(4):  # Chrome's first-run screens
        hit = next((e for e in EARLY if any(w == e for w, _, _ in rows)), None)
        if hit is None:
            break
        tap(rows, hit)
        log.append({"tapped": hit})
        time.sleep(5)
        rows = snap(f"{tag}-0-page-after-{hit.split()[0]}", log)
    return rows


def run(link, n):
    log = []
    tag = f"{n}-{link.split()[1]}"
    rows = open_page(log, tag)
    if not tap(rows, link):
        return {"link": link, "result": "link not found on screen", "log": log}
    log.append({"tapped": link})
    time.sleep(7)
    taps = []
    for step in range(1, 8):
        rows = snap(f"{tag}-{step}", log)
        nxt = next((f for f in FOLLOW if f not in taps and any(w == f for w, _, _ in rows)), None)
        if nxt is None:
            break
        tap(rows, nxt)
        log.append({"tapped": nxt})
        taps.append(nxt)
        time.sleep(6)
        if nxt in DONE:
            snap(f"{tag}-{step}-after-{nxt.replace(' ', '-')}", log)
            break
    return {"link": link, "taps_after_the_link": taps, "reached_add": bool(DONE & set(taps)), "log": log}


adb("shell", "echo 'chrome --disable-fre --no-default-browser-check --no-first-run' > /data/local/tmp/chrome-command-line")
adb("shell", "am", "set-debug-app", "--persistent", CHROME)
packages = adb("shell", "pm", "list", "packages")
results = []
for n, link in enumerate(LINKS, 1):
    try:
        results.append(run(link, n))
    except Exception as err:  # noqa: BLE001
        results.append({"link": link, "error": repr(err)[:500]})
    (OUT / "results.json").write_text(json.dumps(results, indent=1))

with open(OUT / "summary.txt", "w") as f:
    f.write("device: Android emulator, " + adb("shell", "getprop", "ro.build.version.release").strip() + "\n")
    f.write("chrome: " + "; ".join(l.strip() for l in adb("shell", "dumpsys", "package", CHROME).splitlines() if "versionName" in l) + "\n")
    f.write("calendar apps: " + ", ".join(p.strip() for p in packages.splitlines() if "calendar" in p) + "\n")
    for r in results:
        f.write(f"\n== {r['link']}\n")
        if "error" in r:
            f.write(f"ERROR {r['error']}\n")
            continue
        if "result" in r:
            f.write(r["result"] + "\n")
        f.write(f"taps after the link: {r.get('taps_after_the_link')}; reached an Add button: {r.get('reached_add')}\n")
        for row in r["log"]:
            if "tapped" in row:
                f.write(f"  -> TAP {row['tapped']}\n")
            else:
                f.write(f"  [{row['step']}] " + " | ".join(row["on_screen"][:40]) + "\n")
print(open(OUT / "summary.txt").read())
