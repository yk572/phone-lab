"""Taps each link on the test page in Safari on an iPhone simulator, as a finger would,
then follows whatever the phone shows. Saves a picture and the on-screen labels at every step."""
import json
import os
import pathlib
import subprocess
import time
import xml.etree.ElementTree as ET

from appium import webdriver
from appium.options.ios import XCUITestOptions
from appium.webdriver.common.appiumby import AppiumBy

OUT = pathlib.Path("out")
OUT.mkdir(exist_ok=True)
UDID = os.environ["SIM_UDID"]
PAGE = os.environ["PAGE_URL"]
SAFARI = "com.apple.mobilesafari"
LINKS = ["Link A data download", "Link B data plain", "Link C address plain", "Link D address download", "Link E Google"]
# What to tap next if the phone shows it, most final first.
FOLLOW = ["Add to Calendar", "Add All", "Add", "Download", "View", "Allow", "Open", "Downloads", "test-drop-off", "test-drop-off.ics", "event", "event.ics"]
DONE = {"Add to Calendar", "Add All", "Add"}
KEEP = ("Button", "Link", "StaticText", "Alert", "Sheet", "Cell", "TextField", "Other")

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


def tree():
    try:
        return ET.fromstring(driver.page_source)
    except Exception as err:  # noqa: BLE001
        print("source failed:", err)
        return None


def seen(root):
    """Visible labels, by kind, in screen order."""
    rows = []
    if root is None:
        return rows
    for el in root.iter():
        kind = el.tag.replace("XCUIElementType", "")
        label = (el.get("label") or el.get("name") or "").strip()
        if not label or el.get("visible") != "true" or kind not in KEEP:
            continue
        if kind == "Other" and len(label) > 60:
            continue
        row = f"{kind}: {label[:120]}"
        if row not in rows:
            rows.append(row)
    return rows


def snap(tag, log):
    try:
        driver.get_screenshot_as_file(str(OUT / f"{tag}.png"))
    except Exception as err:  # noqa: BLE001
        print("screenshot failed:", err)
    rows = seen(tree())
    log.append({"step": tag, "on_screen": rows})
    return rows


def tap(label, kinds=("Link", "Button", "Cell", "StaticText")):
    for kind in kinds:
        found = driver.find_elements(AppiumBy.IOS_PREDICATE, f'type == "XCUIElementType{kind}" AND label == "{label}" AND visible == 1')
        if found:
            found[0].click()
            return kind
    return None


def open_page():
    try:
        driver.terminate_app(SAFARI)
    except Exception:  # noqa: BLE001
        pass
    time.sleep(1)
    subprocess.run(["xcrun", "simctl", "openurl", UDID, PAGE], check=False)
    time.sleep(8)


def run(link, n):
    log = []
    tag = f"{n}-{link.split()[1]}"
    open_page()
    rows = snap(f"{tag}-0-page", log)
    # First run tips or pop-ups Safari may show before the page.
    for early in ("Continue", "Not Now", "Close", "OK"):
        if f"Button: {early}" in rows and not any(link in r for r in rows):
            tap(early, ("Button",))
            time.sleep(2)
            rows = snap(f"{tag}-0-page-after-{early}", log)
    how = tap(link, ("Link", "StaticText"))
    log.append({"tapped": link, "as": how})
    if how is None:
        return {"link": link, "result": "link not found on screen", "log": log}
    time.sleep(6)
    taps = []
    for step in range(1, 8):
        rows = snap(f"{tag}-{step}", log)
        labels = {r.split(": ", 1)[1] for r in rows if r.split(": ", 1)[0] in ("Button", "Cell", "StaticText")}
        nxt = next((f for f in FOLLOW if f in labels and f not in taps), None)
        if nxt is None:
            break
        kind = tap(nxt, ("Button", "Cell", "StaticText"))
        log.append({"tapped": nxt, "as": kind})
        if kind is None:
            break
        taps.append(nxt)
        time.sleep(5)
        if nxt in DONE:
            snap(f"{tag}-{step}-after-{nxt.replace(' ', '-')}", log)
            break
    return {"link": link, "taps_after_the_link": taps, "reached_add": bool(DONE & set(taps)), "log": log}


results = []
for n, link in enumerate(LINKS, 1):
    try:
        results.append(run(link, n))
    except Exception as err:  # noqa: BLE001
        results.append({"link": link, "error": repr(err)[:500]})
    (OUT / "results.json").write_text(json.dumps(results, indent=1))

with open(OUT / "summary.txt", "w") as f:
    f.write(f"device: {os.environ.get('SIM_NAME')} / {os.environ.get('SIM_RUNTIME')}\n")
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
                f.write(f"  -> TAP {row['tapped']} ({row['as']})\n")
            else:
                f.write(f"  [{row['step']}] " + " | ".join(row["on_screen"][:40]) + "\n")
print(open(OUT / "summary.txt").read())
driver.quit()
