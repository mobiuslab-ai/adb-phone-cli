# adb-phone-cli

**Read and control an Android phone as text — not screenshots.**

Built for AI agents (and humans) driving a phone over ADB. Instead of
screencapping every step and guessing tap coordinates from a picture,
dump the UI tree, device state, packages and settings as compact text,
then tap by text / resource-id / index.

사진 찍어서 눈으로 보고 좌표 찍는 방식 대신, 폰 화면과 상태를 텍스트로
뽑아서 글자 그대로 탭하는 CLI입니다. AI 에이전트가 폰을 조종할 때 쓰라고
만들었습니다.

## Why

- A screenshot is ~1 MB and still doesn't tell you what's clickable.
  `uiautomator dump` parsed down is a few KB: text, content-desc,
  resource-id, bounds center, clickable/enabled/checked.
- `dumpsys` / `getprop` / `pm` / `settings` already know everything about
  the device. This tool batches many of those commands into **one shell
  round-trip** and parses them locally — which matters when adb lives on
  another machine behind SSH and each connection costs seconds.
- No dependencies. Python 3 stdlib only. Nothing installed on the phone.

## Usage

```sh
# adb on this machine
./adb_phone_cli.py info

# adb on another machine (phone plugged into a desktop, agent elsewhere)
ADB_PHONE_SSH=user@host ./adb_phone_cli.py info
# optional: ADB_PHONE_SSH_KEY=~/.ssh/id_ed25519
#           ADB_PHONE_PROXY_CMD="my-proxy %h %p"   # ssh ProxyCommand
```

```text
$ ./adb_phone_cli.py info
model     SM-XXXXX (device)  maker samsung
android   12 (SDK 31, patch 2023-08-01)
battery   100%  status 5  temp 30.7°C  usb true
RAM       total 11288MB  available 4744MB
current   com.example.app/.MainActivity
...

$ ./adb_phone_cli.py ui
[  5] -E (720,1416) TextView   'Allow this app to sign in?'  id=android:id/message
[  7] CE (969,1595) Button     'Cancel'  id=android:id/button2
[  8] CE (1193,1595) Button    'Allow'   id=android:id/button1
-- 9/9 (C=clickable E=enabled, tap-index uses full-list numbers)

$ ./adb_phone_cli.py tap-text Allow     # find + tap, no screenshot
$ ./adb_phone_cli.py apps musinsa
$ ./adb_phone_cli.py app com.example.app # version, installer, granted permissions
$ ./adb_phone_cli.py dump-all          # getprop/settings/dumpsys/packages/ui -> files
```

Commands: `info` `current` `ui [pattern]` `find <text>` `tap-text <text>`
`tap-id <id>` `tap-index <n>` `apps [pattern] [--all]` `app <package>`
`props [pattern]` `settings [system|secure|global] [pattern]`
`battery` `storage` `mem` `net` `procs` `services` `dump-all [outdir]`
`shell <args...>` `tap X Y` `swipe ...` `text "..."` `key KEYCODE`
`launch <package>` `shot [out.png]` (last resort).

## Field notes (learned the hard way)

- If the SSH remote shell is Windows PowerShell, `>/dev/null` breaks the
  command. This tool sends no redirections.
- `uiautomator dump --compressed` returns empty on some Samsung builds;
  plain dump works.
- `dumpsys window windows` has no `mCurrentFocus`; `dumpsys window` does.
- Command output without a trailing newline glues the next marker onto
  the same line — the parser cuts the UI XML at `</hierarchy>`.
- UI bounds follow the display override size/density if one is set, so
  prefer `tap-text` / `tap-index` (bounds centers) over hand-picked pixels.

## Prior art

Command lists borrowed after checking GitHub first:
[AndroidForensics](https://github.com/codeshamzah/AndroidForensics),
[android_triage](https://github.com/RealityNet/android_triage),
[uiautomator2](https://github.com/openatx/uiautomator2), adbutils.
Those assume adb runs on the same machine as the code; this one also
works when adb is behind SSH on another machine.

## License

MIT
