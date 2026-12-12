#!/usr/bin/env python3
"""adb-phone-cli: read/control an Android phone as text, not screenshots.

Built for AI agents (and humans) driving a phone over ADB: instead of
screencapping every step and guessing coordinates, dump the UI tree,
device state, packages and settings as compact text, then tap by
text / resource-id / index.

Two transports:
  local (default)   adb is on this machine:      ./adb_phone_cli.py info
  ssh               adb is on another machine:   ADB_PHONE_SSH=user@host ./adb_phone_cli.py info
                    (e.g. phone plugged into a Windows desktop, agent on a VM;
                     optional ADB_PHONE_PROXY_CMD="cmd %h %p" and ADB_PHONE_SSH_KEY=path)

Many adb commands are batched into ONE shell round-trip and parsed locally,
which matters when each SSH connection costs seconds.

Usage:
  adb_phone_cli.py info                 # model/battery/RAM/storage/current app
  adb_phone_cli.py current              # foreground app/activity, screen, lock
  adb_phone_cli.py ui [pattern]         # parsed UI tree (text/desc/id/center), cached
  adb_phone_cli.py find <text>          # UI nodes matching text/desc/id
  adb_phone_cli.py tap-text <text>      # find + tap center (no screenshot)
  adb_phone_cli.py tap-id <resource-id>
  adb_phone_cli.py tap-index <n>        # tap n-th node from last ui dump
  adb_phone_cli.py apps [pattern] [--all]
  adb_phone_cli.py app <package>        # version/installer/permissions summary
  adb_phone_cli.py props [pattern]      # getprop, filtered
  adb_phone_cli.py settings [system|secure|global] [pattern]
  adb_phone_cli.py battery|storage|mem|net|procs|services
  adb_phone_cli.py dump-all [outdir]    # everything above to files (no screenshot)
  adb_phone_cli.py shell <args...>      # raw adb shell
  adb_phone_cli.py tap X Y | swipe X1 Y1 X2 Y2 [ms] | text "hi" | key KEYCODE
  adb_phone_cli.py launch <package> | shot [out.png]   # shot = last resort
"""
import json, os, re, subprocess, sys, time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))


def run_remote(remote, capture=False):
    """Run a shell string where adb lives (local shell, or SSH remote shell)."""
    ssh_target = os.environ.get("ADB_PHONE_SSH")
    if ssh_target:
        cmd = ["ssh", "-o", "StrictHostKeyChecking=no",
               "-o", "UserKnownHostsFile=/dev/null", "-o", "ConnectTimeout=20"]
        if os.environ.get("ADB_PHONE_SSH_KEY"):
            cmd += ["-i", os.path.expanduser(os.environ["ADB_PHONE_SSH_KEY"])]
        if os.environ.get("ADB_PHONE_PROXY_CMD"):
            cmd += ["-o", "ProxyCommand=" + os.environ["ADB_PHONE_PROXY_CMD"]]
        cmd += [ssh_target, remote]
    else:
        cmd = remote  # local shell; adb must be on PATH
    r = subprocess.run(cmd, shell=not ssh_target, capture_output=capture)
    return r.stdout if capture else r.returncode


CACHE = os.path.join(HERE, "ui_cache.json")


def batch(sections):
    """sections: list of (name, remote_cmd). One ssh, returns {name: text}."""
    remote = "; ".join(
        [f'echo ==={name}===; {cmd}' for name, cmd in sections] + ["echo ===END==="]
    )
    out = run_remote(remote, capture=True).decode("utf-8", "replace")
    result, cur = {}, None
    for line in out.splitlines():
        m = re.match(r"^===([A-Z_]+)===$", line.strip())
        if m:
            cur = m.group(1)
            if cur != "END":
                result[cur] = []
            continue
        if cur and cur != "END":
            result[cur].append(line)
    return {k: "\n".join(v).strip().removesuffix("===END===").strip() for k, v in result.items()}


def first(pattern, text, default="-"):
    m = re.search(pattern, text, re.M)
    return m.group(1).strip() if m else default


def cmd_info():
    d = batch([
        ("PROP", "adb shell getprop"),
        ("BATTERY", "adb shell dumpsys battery"),
        ("DF", "adb shell df -h /data /sdcard"),
        ("MEM", "adb shell cat /proc/meminfo"),
        ("WM", "adb shell wm size; adb shell wm density"),
        ("UPTIME", "adb shell uptime; adb shell date"),
        ("FOCUS", "adb shell dumpsys window"),
        ("ACTIVITY", "adb shell dumpsys activity activities"),
        ("POWER", "adb shell dumpsys power"),
        ("IP", "adb shell ip -4 addr show wlan0"),
    ])
    p = dict(re.findall(r"\[(.+?)\]: \[(.*?)\]", d.get("PROP", "")))
    b = d.get("BATTERY", "")
    mem = d.get("MEM", "")
    kb = lambda k: int(first(rf"^{k}:\s+(\d+)", mem, "0"))
    focus = first(r"mCurrentFocus=Window\{[^ ]+ u0 ([^}]+)\}", d.get("FOCUS", ""))
    resumed = first(r"mResumedActivity: ActivityRecord\{[^ ]+ u0 ([^ ]+)", d.get("ACTIVITY", ""))
    print(f"model     {p.get('ro.product.model','-')} ({p.get('ro.product.device','-')})  maker {p.get('ro.product.manufacturer','-')}")
    print(f"android    {p.get('ro.build.version.release','-')} (SDK {p.get('ro.build.version.sdk','-')}, patch {p.get('ro.build.version.security_patch','-')})")
    print(f"build     {p.get('ro.build.display.id','-')}")
    print(f"battery   {first(r'level: (\d+)', b)}%  status {first(r'status: (\d+)', b)}  temp {int(first(r'temperature: (\d+)', b, '0'))/10}°C  usb {first(r'USB powered: (\w+)', b)}")
    print(f"RAM       total {kb('MemTotal')//1024}MB  available {kb('MemAvailable')//1024}MB")
    print("storage\n" + "\n".join("  " + l for l in d.get("DF", "").splitlines()))
    print("display   " + " / ".join(d.get("WM", "").splitlines()))
    print(f"screen    {first(r'mWakefulness=(\w+)', d.get('POWER',''))}  lock {first(r'mShowingLockscreen=(\w+)', d.get('FOCUS',''))}")
    print(f"current   {resumed}")
    print(f"focus     {focus}")
    print(f"WiFi IP   {first(r'inet ([0-9.]+)', d.get('IP',''))}")
    print("time      " + " / ".join(d.get("UPTIME", "").splitlines()))


def cmd_current():
    d = batch([
        ("FOCUS", "adb shell dumpsys window"),
        ("ACTIVITY", "adb shell dumpsys activity activities"),
        ("POWER", "adb shell dumpsys power"),
        ("KEYGUARD", "adb shell dumpsys trust"),
    ])
    print("current  " + first(r"mResumedActivity: ActivityRecord\{[^ ]+ u0 ([^ ]+)", d.get("ACTIVITY", "")))
    print("focus    " + first(r"mCurrentFocus=Window\{[^ ]+ u0 ([^}]+)\}", d.get("FOCUS", "")))
    print("screen   " + first(r"mWakefulness=(\w+)", d.get("POWER", "")))
    print("lock     " + first(r"deviceLocked=(\w+)", d.get("KEYGUARD", "")))


def ui_nodes():
    d = batch([("UI", "adb shell uiautomator dump /data/local/tmp/ui.xml; adb shell cat /data/local/tmp/ui.xml")])
    xml = d.get("UI", "")
    start = xml.find("<?xml")
    if start < 0:
        sys.exit("UI dump failed (screen off/locked?): " + xml[:200])
    xml = xml[start:]
    end = xml.rfind("</hierarchy>")
    root = ET.fromstring(xml[:end + len("</hierarchy>")] if end >= 0 else xml)
    nodes = []
    for n in root.iter("node"):
        text, desc, rid = n.get("text", ""), n.get("content-desc", ""), n.get("resource-id", "")
        if not (text or desc or rid):
            continue
        m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", n.get("bounds", ""))
        if not m:
            continue
        x1, y1, x2, y2 = map(int, m.groups())
        nodes.append({
            "text": text, "desc": desc, "id": rid,
            "class": n.get("class", "").rsplit(".", 1)[-1],
            "clickable": n.get("clickable") == "true",
            "enabled": n.get("enabled") == "true",
            "checked": n.get("checked") == "true",
            "bounds": [x1, y1, x2, y2], "center": [(x1 + x2) // 2, (y1 + y2) // 2],
        })
    with open(CACHE, "w") as f:
        json.dump({"ts": time.time(), "nodes": nodes}, f, ensure_ascii=False)
    return nodes


def show_nodes(nodes, pattern=None):
    shown = 0
    for i, n in enumerate(nodes):
        label = n["text"] or n["desc"] or n["id"]
        if pattern and pattern.lower() not in (n["text"] + n["desc"] + n["id"]).lower():
            continue
        flags = "".join(["C" if n["clickable"] else "-", "E" if n["enabled"] else "-",
                         "✓" if n["checked"] else ""])
        extra = f"  id={n['id']}" if n["id"] and label != n["id"] else ""
        print(f"[{i:3}] {flags} ({n['center'][0]},{n['center'][1]}) {n['class']:<14} {label!r}{extra}")
        shown += 1
    print(f"-- {shown}/{len(nodes)} (C=clickable E=enabled, tap-index uses full-list numbers)")


def tap_node(n, why):
    x, y = n["center"]
    print(f"tap ({x},{y}) {why}: {n['text'] or n['desc'] or n['id']!r}")
    run_remote(f"adb shell input tap {x} {y}")


def cmd_apps(args):
    all_apps = "--all" in args
    pattern = next((a for a in args if not a.startswith("--")), None)
    flag = "" if all_apps else "-3"
    d = batch([("APPS", f"adb shell pm list packages {flag} --show-versioncode")])
    lines = sorted(d.get("APPS", "").splitlines())
    shown = [l for l in lines if not pattern or pattern.lower() in l.lower()]
    for l in shown:
        print(l.replace("package:", ""))
    print(f"-- {len(shown)}/{len(lines)} ({'all' if all_apps else 'third-party'})")


def cmd_app(pkg):
    d = batch([("PKG", f"adb shell dumpsys package {pkg}")])
    t = d.get("PKG", "")
    if "Unable to find" in t or not t:
        sys.exit(f"no such package: {pkg}")
    for label, pat in [
        ("version", r"versionName=(\S+)"), ("versionCode", r"versionCode=(\d+)"),
        ("installer", r"installerPackageName=(\S+)"), ("firstInstall", r"firstInstallTime=(\S+ \S+)"),
        ("lastUpdate", r"lastUpdateTime=(\S+ \S+)"), ("dataDir", r"dataDir=(\S+)"),
        ("codePath", r"codePath=(\S+)"), ("targetSdk", r"targetSdk=(\d+)"),
    ]:
        print(f"{label:<10} {first(pat, t)}")
    granted = sorted(set(re.findall(r"(\S+): granted=true", t)))
    print(f"granted   {len(granted)}: " + ", ".join(g.rsplit('.', 1)[-1] for g in granted))


def simple(name, cmd, limit=60):
    d = batch([(name, cmd)])
    lines = d.get(name, "").splitlines()
    print("\n".join(lines[:limit]))
    if len(lines) > limit:
        print(f"-- more lines omitted {len(lines)-limit}(use dump-all for everything)")


def cmd_dump_all(outdir=None):
    outdir = outdir or os.path.join(HERE, "dumps", time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(outdir, exist_ok=True)
    sections = [
        ("getprop", "adb shell getprop"),
        ("settings_system", "adb shell settings list system"),
        ("settings_secure", "adb shell settings list secure"),
        ("settings_global", "adb shell settings list global"),
        ("battery", "adb shell dumpsys battery"),
        ("display", "adb shell dumpsys display"),
        ("window", "adb shell dumpsys window"),
        ("activity", "adb shell dumpsys activity activities"),
        ("packages_third", "adb shell pm list packages -3 -f --show-versioncode"),
        ("packages_all", "adb shell pm list packages --show-versioncode"),
        ("df", "adb shell df -h"),
        ("meminfo", "adb shell cat /proc/meminfo; adb shell dumpsys meminfo"),
        ("cpuinfo", "adb shell cat /proc/cpuinfo; adb shell dumpsys cpuinfo"),
        ("net", "adb shell ip addr; adb shell dumpsys connectivity"),
        ("services", "adb shell service list"),
        ("procs", "adb shell ps -A"),
        ("ui", "adb shell uiautomator dump /data/local/tmp/ui.xml; adb shell cat /data/local/tmp/ui.xml"),
    ]
    # One ssh per section would be slow; batch all, split by marker.
    d = batch([(name.upper(), cmd) for name, cmd in sections])
    for name, _ in sections:
        text = d.get(name.upper(), "")
        ext = "xml" if name == "ui" else "txt"
        if name == "ui" and "<?xml" in text:
            text = text[text.find("<?xml"):]
        with open(os.path.join(outdir, f"{name}.{ext}"), "w") as f:
            f.write(text)
        print(f"{name}.{ext:<4} {len(text):>8} chars")
    print(f"saved: {outdir}")


def main():
    if len(sys.argv) < 2:
        print(__doc__); return
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "info":
        cmd_info()
    elif cmd == "current":
        cmd_current()
    elif cmd == "ui":
        show_nodes(ui_nodes(), args[0] if args else None)
    elif cmd == "find":
        show_nodes(ui_nodes(), " ".join(args))
    elif cmd in ("tap-text", "tap-id"):
        key = " ".join(args)
        nodes = ui_nodes()
        field = "id" if cmd == "tap-id" else None
        hits = [n for n in nodes if (key == n["id"] if field else
                key.lower() in (n["text"] + n["desc"]).lower())]
        if not hits:
            sys.exit(f"not found: {key!r} (run ui to list)")
        # Prefer clickable exact match, else first clickable, else first.
        hits.sort(key=lambda n: (n["text"] != key, not n["clickable"]))
        tap_node(hits[0], cmd)
    elif cmd == "tap-index":
        nodes = json.load(open(CACHE))["nodes"] if os.path.exists(CACHE) else ui_nodes()
        tap_node(nodes[int(args[0])], "tap-index")
    elif cmd == "apps":
        cmd_apps(args)
    elif cmd == "app":
        cmd_app(args[0])
    elif cmd == "props":
        d = batch([("PROP", "adb shell getprop")])
        pat = args[0].lower() if args else ""
        for l in d.get("PROP", "").splitlines():
            if pat in l.lower():
                print(l)
    elif cmd == "settings":
        ns = args[0] if args and args[0] in ("system", "secure", "global") else "system"
        pat = args[1].lower() if len(args) > 1 else ""
        d = batch([("SET", f"adb shell settings list {ns}")])
        for l in sorted(d.get("SET", "").splitlines()):
            if pat in l.lower():
                print(l)
    elif cmd == "battery":
        simple("BATTERY", "adb shell dumpsys battery")
    elif cmd == "storage":
        simple("DF", "adb shell df -h")
    elif cmd == "mem":
        simple("MEM", "adb shell dumpsys meminfo")
    elif cmd == "net":
        simple("NET", "adb shell ip addr; adb shell dumpsys wifi")
    elif cmd == "procs":
        simple("PROCS", "adb shell ps -A", 200)
    elif cmd == "services":
        simple("SERVICES", "adb shell service list", 200)
    elif cmd == "dump-all":
        cmd_dump_all(args[0] if args else None)
    elif cmd == "tap":
        run_remote(f"adb shell input tap {args[0]} {args[1]}")
    elif cmd == "swipe":
        ms = args[4] if len(args) > 4 else "300"
        run_remote(f"adb shell input swipe {args[0]} {args[1]} {args[2]} {args[3]} {ms}")
    elif cmd == "text":
        t = " ".join(args).replace(" ", "%s").replace("'", "")
        run_remote(f"adb shell input text '{t}'")
    elif cmd == "key":
        run_remote(f"adb shell input keyevent {args[0]}")
    elif cmd == "launch":
        run_remote(f"adb shell monkey -p {args[0]} -c android.intent.category.LAUNCHER 1")
    elif cmd == "shot":
        out_path = args[0] if args else os.path.join(HERE, "shot.png")
        data = run_remote("adb exec-out screencap -p", capture=True)
        with open(out_path, "wb") as f:
            f.write(data)
        print(f"{out_path} ({len(data)} bytes)")
    elif cmd == "shell":
        run_remote("adb shell " + " ".join(args))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
