"""Taps each link on the test page in Chrome on an Android emulator, with plain adb,
then follows whatever the phone shows. Saves a picture and the on-screen words at every step,
and reads the phone's calendar afterwards to see which made-up events really landed."""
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
EARLY = ["Wait", "Accept & continue", "No thanks", "No, thanks", "Got it", "Use without an account", "Not now"]
# What to tap next if the phone shows it, most final first, and how many times each may be tapped.
FOLLOW = ["Add to calendar", "Add all", "Save", "Add", "Import", "Open", "Download", "Download anyway", "Calendar",
          "Just once", "Always", "Allow", "While using the app", "Got it", "next page", "Done", "Continue", "OK", "Wait", "Skip"]
MANY = {"next page": 4, "Allow": 3, "Continue": 2, "Got it": 2, "Wait": 3}
DONE = {"save", "add to calendar", "add", "add all", "import"}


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


def front_app():
    m = re.search(r"mCurrentFocus=.*?\s([\w.]+)/", adb("shell", "dumpsys", "window"))
    return m.group(1) if m else "?"


def snap(tag, log):
    (OUT / f"{tag}.png").write_bytes(adb("exec-out", "screencap", "-p", binary=True))
    rows = nodes()
    words = []
    for w, _, _ in rows:
        if w[:120] not in words:
            words.append(w[:120])
    log.append({"step": tag, "app": front_app(), "on_screen": words})
    return rows


def find(rows, label):
    return next(((x, y) for words, x, y in rows if words.lower() == label.lower()), None)


def tap(rows, label):
    at = find(rows, label)
    if at:
        adb("shell", "input", "tap", str(at[0]), str(at[1]))
    return bool(at)


def in_calendar():
    out = adb("shell", "content", "query", "--uri", "content://com.android.calendar/events", "--projection", "title")
    return sorted(set(re.findall(r"title=(Test drop-off[^,\n]*)", out))) or [out.strip()[:120] or "nothing"]


def open_page(log, tag, link):
    adb("shell", "am", "force-stop", CHROME)
    adb("shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", PAGE, CHROME)
    time.sleep(8)
    rows = snap(f"{tag}-0-page", log)
    for turn in range(8):  # Chrome's first-run screens, and a page that has not finished drawing
        if find(rows, link):
            break
        hit = next((e for e in EARLY if find(rows, e)), None)
        if hit:
            tap(rows, hit)
            log.append({"tapped": hit})
        time.sleep(4)
        rows = snap(f"{tag}-0-page-again{turn}", log)
    return rows


def run(link, n):
    log = []
    tag = f"{n}-{link.split()[1]}"
    rows = open_page(log, tag, link)
    if not tap(rows, link):
        return {"link": link, "result": "link not found on screen", "log": log}
    log.append({"tapped": link})
    time.sleep(4)
    taps = []
    for step in range(1, 14):
        rows = snap(f"{tag}-{step}", log)
        nxt = next((f for f in FOLLOW if taps.count(f) < MANY.get(f, 1) and find(rows, f)), None)
        if nxt is None:
            break
        tap(rows, nxt)
        log.append({"tapped": nxt})
        taps.append(nxt)
        time.sleep(5)
    snap(f"{tag}-end", log)
    return {"link": link, "taps_after_the_link": taps, "reached_add": bool(DONE & {t.lower() for t in taps}),
            "in_calendar_after": in_calendar(), "log": log}


adb("shell", "echo 'chrome --disable-fre --no-default-browser-check --no-first-run' > /data/local/tmp/chrome-command-line")
adb("shell", "am", "set-debug-app", "--persistent", CHROME)
# A calendar on the phone itself, standing in for the Google account a real phone has.
made = adb("shell", "content", "insert", "--uri",
           "'content://com.android.calendar/calendars?caller_is_syncadapter=true&account_name=phone&account_type=LOCAL'",
           "--bind", "account_name:s:phone", "--bind", "account_type:s:LOCAL", "--bind", "name:s:Phone",
           "--bind", "calendar_displayName:s:Phone", "--bind", "calendar_access_level:i:700", "--bind", "ownerAccount:s:phone",
           "--bind", "visible:i:1", "--bind", "sync_events:i:1")
calendars = adb("shell", "content", "query", "--uri", "content://com.android.calendar/calendars", "--projection", "calendar_displayName:account_type")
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
    f.write("calendars on the phone: " + " ".join(calendars.split()) + " " + made.strip()[:200] + "\n")
    for r in results:
        f.write(f"\n== {r['link']}\n")
        if "error" in r:
            f.write(f"ERROR {r['error']}\n")
            continue
        if "result" in r:
            f.write(r["result"] + "\n")
        f.write(f"taps after the link: {r.get('taps_after_the_link')}; reached an Add button: {r.get('reached_add')}; "
                f"in the calendar afterwards: {r.get('in_calendar_after')}\n")
        for row in r["log"]:
            if "tapped" in row:
                f.write(f"  -> TAP {row['tapped']}\n")
            else:
                f.write(f"  [{row['step']}] app {row['app']}: " + " | ".join(row["on_screen"][:40]) + "\n")
print(open(OUT / "summary.txt").read())
