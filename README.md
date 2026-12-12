<div align="center">

# adb-phone-cli

### Your AI agent is driving your phone blind.
### Stop feeding it screenshots.

**Read and control an Android phone as text — UI tree, device state,
packages, settings — then tap by text, not by guessed pixels.**

[![Python](https://img.shields.io/badge/python-3-stdlib_only-blue)](#)
[![Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen)](#)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![ADB](https://img.shields.io/badge/works_over-SSH_too-orange)](#adb-on-another-machine-ssh)

</div>

---

Every agent that touches a real phone does the same dumb loop:

> screenshot → squint at the image → guess coordinates → tap → screenshot again

A screenshot is ~1 MB, costs vision tokens, and still doesn't tell you
what's clickable. Meanwhile the phone already knows everything — it will
happily print it as text if you ask over ADB.

**This tool asks.**

```console
$ ./adb_phone_cli.py ui
[  5] -E (720,1416) TextView   'Allow this app to sign in?'  id=android:id/message
[  7] CE (969,1595) Button     'Cancel'  id=android:id/button2
[  8] CE (1193,1595) Button    'Allow'   id=android:id/button1
-- 9/9 (C=clickable E=enabled, tap-index uses full-list numbers)

$ ./adb_phone_cli.py tap-text Allow
tap (1193,1595) tap-text: 'Allow'
```

No picture. No coordinate guessing. The button's own text is the address.

## Screenshot loop vs. text loop

| | Screenshot agent | adb-phone-cli |
|---|---|---|
| Per step | ~1 MB image + vision tokens | 2–5 KB of text |
| Click target | guessed pixel | exact bounds center from the UI tree |
| What's clickable? | inferred from pixels | `clickable=true`, printed |
| Battery / RAM / storage / current app | invisible | one `info` command |
| Installed apps & permissions | invisible | `apps`, `app <package>` |
| Phone on another machine | stream the screen | one SSH round-trip, batched |

## 30-second start

```sh
git clone https://github.com/mobiuslabhq/adb-phone-cli
cd adb-phone-cli
./adb_phone_cli.py info      # model, Android, battery, RAM, storage, current app
./adb_phone_cli.py ui        # what's on screen, as text
./adb_phone_cli.py tap-text "Allow"
```

Requirements: Python 3 (stdlib only, zero dependencies) and `adb` on PATH
with a USB-debugging-authorized phone. Nothing is installed on the phone.

### Give it to your agent

Paste this into Claude Code / Codex / your agent of choice:

```text
Use adb-phone-cli (https://github.com/mobiuslabhq/adb-phone-cli) to control
the Android phone. Never screenshot to find UI: run `adb_phone_cli.py ui`
to read the screen as text, `tap-text <label>` / `tap-id <id>` to tap,
`current` to see the foreground app, and `info` for device state.
Screenshot (`shot`) is a last resort only.
```

### ADB on another machine? (SSH)

The phone is plugged into a desktop, your agent runs on a VM/server?
That's exactly how this was born. Commands are batched into **one SSH
round-trip** and parsed locally, because each connection costs seconds:

```sh
ADB_PHONE_SSH=user@desktop ./adb_phone_cli.py info
# optional: ADB_PHONE_SSH_KEY=~/.ssh/id_ed25519
#           ADB_PHONE_PROXY_CMD="my-proxy %h %p"   # ssh ProxyCommand (e.g. Tailscale)
```

## Everything it can read

```console
$ ./adb_phone_cli.py info
model     SM-XXXXX (device)  maker samsung
android   12 (SDK 31, patch 2023-08-01)
battery   100%  status 5  temp 30.7°C  usb true
RAM       total 11288MB  available 4744MB
current   com.example.app/.MainActivity
focus     com.example.app/com.example.app.MainActivity
```

| Command | What you get |
|---|---|
| `info` | model, Android, battery, RAM, storage, display, current app, Wi-Fi IP |
| `current` | foreground app/activity, screen on/off, lock state |
| `ui [pattern]` / `find <text>` | parsed UI tree: text, desc, resource-id, center, clickable |
| `tap-text` / `tap-id` / `tap-index` | tap by label, id, or list number |
| `apps [pattern] [--all]` | installed packages + version codes |
| `app <package>` | version, installer, install/update times, granted permissions |
| `props [pattern]` | `getprop`, filtered |
| `settings [system\|secure\|global] [pattern]` | all Android settings |
| `battery` `storage` `mem` `net` `procs` `services` | the dumpsys classics, trimmed |
| `dump-all [outdir]` | everything above to files in one shot (no screenshot) |
| `shell <args...>` | raw `adb shell` escape hatch |
| `tap` `swipe` `text` `key` `launch` | input, when you do need coordinates |
| `shot [out.png]` | screenshot — last resort, on purpose |

## Field notes (learned the hard way, so you don't have to)

- SSH remote shell is Windows PowerShell? `>/dev/null` breaks the command.
  This tool sends no redirections.
- `uiautomator dump --compressed` returns empty on some Samsung builds.
  Plain dump works.
- `dumpsys window windows` has no `mCurrentFocus`. `dumpsys window` does.
- Output without a trailing newline glues the next marker onto the same
  line — the parser cuts the UI XML at `</hierarchy>`.
- UI bounds follow the display override size/density if one is set, so
  prefer `tap-text` / `tap-index` (bounds centers) over hand-picked pixels.

## Prior art

Checked GitHub first, as one should:
[AndroidForensics](https://github.com/codeshamzah/AndroidForensics),
[android_triage](https://github.com/RealityNet/android_triage),
[uiautomator2](https://github.com/openatx/uiautomator2), adbutils.
They assume adb runs on the same machine as the code. This one also works
when adb lives behind SSH on another machine — and it's one file.

## 한국어

사진 찍어서 눈으로 보고 좌표 찍는 방식 대신, 폰 화면과 상태를 텍스트로
뽑아서 글자 그대로 탭하는 CLI입니다. AI 에이전트가 폰을 조종할 때
스크린샷 루프를 끊으라고 만들었습니다. 의존성 없고, 폰에 설치하는 것도
없습니다. 데스크탑에 폰이 꽂혀 있고 에이전트는 다른 곳에서 돌아도
SSH로 됩니다.

---

<div align="center">

Built by **뫼비우스랩 (MobiusLab)** — an AI agent studio.
If this killed your screenshot loop, a ⭐ helps other agents find it.

</div>
