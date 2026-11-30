"""Taps each link on the test page in Safari on an iPhone simulator, as a finger would,
then follows whatever the phone shows. Saves a picture and the on-screen labels at every step,
and reads the simulator's calendar afterwards to see which made-up events really landed."""
import json
import os
import pathlib
import sqlite3
import subprocess
import time
import xml.etree.ElementTree as ET

from appium import webdriver
from appium.options.ios import XCUITestOptions

OUT = pathlib.Path("out")
OUT.mkdir(exist_ok=True)
UDID = os.environ["SIM_UDID"]
PAGE = os.environ["PAGE_URL"]
SAFARI = "com.apple.mobilesafari"
LINKS = ["Link A data download", "Link B data plain", "Link C address plain", "Link D address download", "Link E Google"]
# What to tap next if the phone shows it, most final first. A trailing * means "starts with".
TOP = ["Add to Calendar", "Add All", "Add"]
REST = ["Allow", "Open", "Downloads", "test-drop-off*", "OK"]
ORDERS = {
    "view": TOP + ["View", "Download"] + REST,
    "download": TOP + ["Download", "View"] + REST,
}
DONE = {"Add to Calendar", "Add All", "Add"}
EARLY = ["Continue", "Not Now", "Close", "OK"]
KEEP = ("Button", "Link", "StaticText", "Alert", "Sheet", "Cell", "TextField", "Other", "NavigationBar")
TAPPABLE = ("Button", "Cell", "StaticText")

opts = XCUITestOptions()
opts.udid = UDID
opts.bundle_id = SAFARI
opts.no_reset = True
opts.new_command_timeout = 600
opts.set_capability("appium:wdaLaunchTimeout", 900000)
opts.set_capability("appium:wdaConnectionTimeout", 900000)
opts.set_capability("appium:simulatorStartupTimeout", 600000)
opts.set_capability("appium:showXcodeLog", False)
driver = webdriver.Remote("http://127.0.0.1:4723", options=opts)
driver.update_settings({"snapshotMaxDepth": 70, "customSnapshotTimeout": 40})


def seen():
    """Visible labels, by kind, in screen order, each with the middle of its box."""
    try:
        root = ET.fromstring(driver.page_source)
    except Exception as err:  # noqa: BLE001
        print("source failed:", err)
        return []
    rows, had = [], set()
    for el in root.iter():
        kind = el.tag.replace("XCUIElementType", "")
        label = (el.get("label") or el.get("name") or "").strip()
        if not label or el.get("visible") != "true" or kind not in KEEP:
            continue
        if kind == "Other" and len(label) > 60:
            continue
        key = f"{kind}: {label[:120]}"
        if key in had:
            continue
        had.add(key)
        try:
            x, y, w, h = (float(el.get(k)) for k in ("x", "y", "width", "height"))
            mid = (x + w / 2, y + h / 2)
        except Exception:  # noqa: BLE001
            mid = None
        rows.append({"kind": kind, "label": label[:120], "mid": mid, "key": key})
    return rows


def front_app():
    try:
        return driver.execute_script("mobile: activeAppInfo").get("bundleId")
    except Exception:  # noqa: BLE001
        return "?"


def alert_buttons():
    """Buttons of a pop-up the phone itself owns (a permission ask), which the page list can miss."""
    try:
        return driver.execute_script("mobile: alert", {"action": "getButtons"}) or []
    except Exception:  # noqa: BLE001
        return []


def snap(tag, log):
    try:
        driver.get_screenshot_as_file(str(OUT / f"{tag}.png"))
    except Exception as err:  # noqa: BLE001
        print("screenshot failed:", err)
    rows = seen()
    log.append({"step": tag, "app": front_app(), "on_screen": [r["key"] for r in rows]})
    return rows


def matches(label, pattern):
    label, pattern = label.lower(), pattern.lower()
    return label.startswith(pattern[:-1]) if pattern.endswith("*") else label == pattern


def pick(rows, order, taps, kinds=TAPPABLE):
    for pattern in order:
        if pattern in taps:
            continue
        for r in rows:
            if r["kind"] in kinds and r["mid"] and matches(r["label"], pattern):
                return pattern, r
    return None, None


def tap_at(row):
    driver.execute_script("mobile: tap", {"x": row["mid"][0], "y": row["mid"][1]})


def in_calendar():
    db = pathlib.Path.home() / "Library/Developer/CoreSimulator/Devices" / UDID / "data/Library/Calendar/Calendar.sqlitedb"
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
        rows = sorted(r[0] for r in con.execute("select summary from CalendarItem where summary like 'Test drop-off%'"))
        con.close()
        return rows
    except Exception as err:  # noqa: BLE001
        return [f"could not read the calendar: {err!r}"[:200]]


def open_page(url):
    try:
        driver.terminate_app(SAFARI)
    except Exception:  # noqa: BLE001
        pass
    time.sleep(1)
    subprocess.run(["xcrun", "simctl", "openurl", UDID, url], check=False)
    time.sleep(8)


def run(link, n, way, url):
    log = []
    tag = f"{n}-{link.split()[1]}-{way}"
    open_page(url)
    rows = snap(f"{tag}-0-page", log)
    for turn in range(6):  # first-run tips Safari may show before or over the page
        _, early = pick(rows, EARLY, [], ("Button",))
        if early is None and any(r["label"] == link for r in rows):
            break
        if early:
            tap_at(early)
            log.append({"tapped": early["label"], "as": "early"})
        elif turn in (1, 3):  # Safari opened on its own start page: ask for the test page again
            subprocess.run(["xcrun", "simctl", "openurl", UDID, url], check=False)
            log.append({"tapped": "(the test page opened again)", "as": "early"})
        time.sleep(5)
        rows = snap(f"{tag}-0-page-again{turn}", log)
    _, target = pick(rows, [link], [], ("Link", "StaticText"))
    if target is None:
        return {"link": link, "way": way, "result": "link not found on screen", "log": log}
    before = {r["key"] for r in rows}
    tap_at(target)
    log.append({"tapped": link, "as": target["kind"]})
    time.sleep(4)
    taps, choice_seen = [], False
    for step in range(1, 11):
        rows = snap(f"{tag}-{step}", log)
        for wait in range(3):  # give a slow phone up to about 15 more seconds to show something new
            if step > 1 or {r["key"] for r in rows} - before:
                break
            time.sleep(5)
            rows = snap(f"{tag}-{step}-wait{wait}", log)
        labels = {r["label"] for r in rows if r["kind"] in TAPPABLE}
        choice_seen = choice_seen or {"View", "Download"} <= labels
        pattern, row = pick(rows, ORDERS[way], taps)
        if row is not None:
            tap_at(row)
            log.append({"tapped": row["label"], "as": row["kind"]})
            taps.append(pattern)
        else:
            buttons = alert_buttons()
            if not buttons:
                break
            log.append({"step": f"{tag}-{step}-phone-pop-up", "app": front_app(), "on_screen": [f"AlertButton: {b}" for b in buttons]})
            hit = next((p for p in ORDERS[way] if p in buttons and p not in taps), None)
            if hit is None:
                break
            driver.execute_script("mobile: alert", {"action": "accept", "buttonLabel": hit})
            log.append({"tapped": hit, "as": "phone pop-up"})
            taps.append(hit)
        time.sleep(4)
    snap(f"{tag}-end", log)
    time.sleep(3)
    return {"link": link, "way": way, "taps_after_the_link": taps, "reached_add": bool(DONE & set(taps)),
            "choice_seen": choice_seen, "in_calendar_after": in_calendar(), "log": log}


results = []
for n, link in enumerate(LINKS, 1):
    for way, url in (("view", PAGE), ("download", PAGE + "p2.html")):
        if way == "download" and not (results and results[-1].get("choice_seen")):
            continue  # the second way only matters where the phone offered View or Download
        try:
            results.append(run(link, n, way, url))
        except Exception as err:  # noqa: BLE001
            results.append({"link": link, "way": way, "error": repr(err)[:500]})
        (OUT / "results.json").write_text(json.dumps(results, indent=1))

with open(OUT / "summary.txt", "w") as f:
    f.write(f"device: {os.environ.get('SIM_NAME')} / {os.environ.get('SIM_RUNTIME')}\n")
    for r in results:
        f.write(f"\n== {r['link']} (preferring {r['way']})\n")
        if "error" in r:
            f.write(f"ERROR {r['error']}\n")
            continue
        if "result" in r:
            f.write(r["result"] + "\n")
        f.write(f"taps after the link: {r.get('taps_after_the_link')}; reached an Add button: {r.get('reached_add')}; "
                f"in the calendar afterwards: {r.get('in_calendar_after')}\n")
        for row in r["log"]:
            if "tapped" in row:
                f.write(f"  -> TAP {row['tapped']} ({row['as']})\n")
            else:
                f.write(f"  [{row['step']}] app {row['app']}: " + " | ".join(row["on_screen"][:60]) + "\n")
print(open(OUT / "summary.txt").read())
driver.quit()
