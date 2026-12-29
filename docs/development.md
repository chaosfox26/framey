# Working on Framey

For people changing Framey itself. To write a plugin, use the [quickstart](developer-quickstart.md) instead.

Read these first:

- [CODE_MAP.md](../CODE_MAP.md): what each file does and which module owns which data.
- [API_MAP.md](../API_MAP.md): what plugins and tools may rely on.

[Rules](#rules-for-the-code) · [Set up](#set-up) · [Checks](#checks) · [Add a module](#add-a-module) · [The window](#the-window) · [Steam's insides](#steams-insides) · [Traps](#traps)

## Rules for the code

- **One job each.** A module owns its data. Others ask it, through its published functions.
- **It fails alone.** Framey must start, recover and update itself with any one `fy_*.py` or `fy-*.js` missing or broken.
- **No code file over 1000 lines**, tests included. Split by job, not to reach a number. A few older files are still longer.
- **Python's standard library only** on the headset. Everything in `package.json` and `requirements-dev.txt` is for your computer.
- **Existing plugins keep working.** Anything marked stable in the API map is a promise.
- **A SteamOS update needs nothing from the person.** No reinstalling and no command. A warning is a stopgap, not the fix.
- **Never claim a test nobody ran**, in the window or in these pages. A test in a pretend browser says nothing about the headset.
- **Made-up data in tests.** No real names, addresses, serial numbers or home folders.

Keep each file's line endings: some files still use Windows ones (CRLF). JavaScript uses tabs and 120 columns, Python four spaces and 100 columns. The formatters below do this for you.

A comment should say why, when the code cannot. Do not repeat what the code says.

## Set up

You need Linux, Python 3.12 or newer, and Node.js.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements-dev.txt
npm ci --ignore-scripts --no-audit --no-fund
npm run browser:install
```

The script tests also need `jsdom`, a pretend browser, in a folder of its own:

```sh
export FRAMEY_JSDOM="$(mktemp -d)"
cp .github/ci/package.json .github/ci/package-lock.json "$FRAMEY_JSDOM/"
npm ci --prefix "$FRAMEY_JSDOM" --ignore-scripts --no-audit --no-fund
```

## Checks

Use a computer that does not run Framey. The tests use throwaway folders and made-up replies, and they never need a headset, an administrator password or the live stores. But they are not sealed off from the computer they run on. **Never point them at a running Framey.**

| What | Command |
|---|---|
| Style and types, everything | `npm run check` |
| Python tests | `python3 -I -m unittest discover -s tests -p 'test_*.py'` |
| One group of Python tests | `python3 -I -m unittest discover -s tests -p 'test_fy_pkg*.py'` |
| Fan Control's tests | `python3 -I -m unittest discover -s modules/fan/tests -p 'test_*.py'` |
| One script test | `node tests/js/api.test.js` |
| All script tests | `for f in tests/js/*.test.js; do node "$f" \|\| echo "FAILED $f"; done` |
| Window tests in Chromium | `npm run browser:test` |
| Decky checks with the network blocked | `python3 -I .github/ci/offline_assessment.py` |
| The two maps | `python3 tools/maps.py` |

GitHub runs most of these on x64 and ARM64 (`.github/workflows/fixture-tests.yml`), but not Fan Control's tests or the maps. It pins its tool versions there. When you raise one, change the version and the lockfile together.

Some limits are checked on purpose, for example that `inject.js` stays under 52 KiB. If a change hits a limit, look for something to remove before you raise it.

A run that was cut short is not a pass. Count the skipped tests and say which they were: a missing tool can be the reason.

Tests in a pretend browser use made-up answers. They cannot show that Steam still works the same, that the window appears in SteamVR, or that it is easy to read and press.

**On a headset**, still check by hand: opening and closing, pressing things with a controller, reading it comfortably, restarting SteamVR, and updating. Say plainly in your notes what you did not try.

## Add a module

For a Python module `fy_lamp.py`:

1. Write one sentence saying what it does. If that needs "and", it may be two modules.
2. Create the file. Functions called from the window take `host` first, and are listed in a `METHODS` table.
3. Add the file to `MANIFEST` in `framey.py`. If the window calls it, add its calls to `OWNER` in `fy_calls.py`. Those that change plugins or Framey also go in `LOCKED`, so that only one runs at a time. Those that wait for the internet first go in `WAITING`, so that nothing else has to wait with them. List what other modules use from it in `REQUIRED` in `fy_names.py`.
4. Load it with `use("fy_lamp")`, and handle getting nothing back: say what is unavailable and carry on.
5. If a plugin may call it, add the call to `SCOPED` in `fy_access.py`. Everything there is reachable by any plugin, so check every argument.
6. Add `tests/test_fy_lamp.py`, including a test with the module missing.
7. Add the file to `pyrightconfig.json` for type checks.
8. Refresh the generated lists:

```sh
python3 tools/pack_core.py --write-manifest
python3 tools/maps.py --write
```

The first sentence of your file becomes its description in `CODE_MAP.md`. Move the row to its section. A new call gets a row in `API_MAP.md`: write one sentence there. `python3 tools/maps.py` names what is still missing.

For a page script `fy-lamp.js`, add it to `MANIFEST` and `PANEL_JS` in `framey.py`. The order in `PANEL_JS` matters, because later scripts use earlier ones. Each script gets `__FY` (Framey), `__fyt` (Framey's own token) and `__trusted` (whether a press was real). Never give the token to a plugin.

`MANIFEST` and `PANEL_JS` must stay plain written-out lists. Framey reads them from a new version without running it.

## The window

- Quiet at rest. One filled button per screen at most. The blue-to-pink ring shows only what is pointed at.
- No scrolling. Four rows per page, then arrows.
- Targets at least 48 px high. Everything reachable with arrow keys, and Escape goes back.
- Words a newcomer understands.
- A reply that arrives after the person has moved on is dropped. Give each screen a turn number, as `fy-home-kit.js` does.

Framey's window is a browser popup it creates through Steam and shows as its own SteamVR overlay. `fy_panel.py` decides where it goes, `fy_overlay_browser.py` owns the popup and `fy_overlay.py` makes the SteamVR calls, in a small process of its own (`fy_overlay_helper.py`). Framey never moves, adopts or closes a window it did not make.

`examples/decky-style/main.js` is generated. Change `source.js` or `compat/decky-source.js`, then run `python3 examples/decky-style/build.py`.

## Steam's insides

Framey depends on private parts of Steam that can change in any update. The names Framey expects are in one file, `fy_platform.py`. [SteamOS updates](steamos-updates.md) says how to check them after an update.

| What | Where it is used |
|---|---|
| Debug port 8080 and page addresses | `fy_cdp.py`, `fy_steam_transport.py` |
| Steam's popup maker in its shared page | `fy_overlay_browser.py` |
| The bottom bar's layout | `bar.js` |
| SteamVR overlay interface `IVROverlay_027` | `fy_overlay.py`. Version 028 has a different layout. Never mix them. |
| `appStore` and `FocusedAppWindowStore` | `fy_steam_data.py` |

What else is known about Steam, how sure we are, and what was looked for but not found is in [Steam's insides](steam-parts.md). Read it before you use a new part. How to stop listening again was not confirmed for most of Steam's messages, so Framey uses none.

## Traps

- **Tests replace names on `framey`.** Before moving a function, run `grep -rn "fy\.NAME" tests`. `fy_names.py` says which file owns each shared name.
- **A call that timed out may still finish.** `fy_panel.py` lets a late SteamVR call end before it starts another. Do not shorten that wait.
- **A lost reply is not a failed action.** `fy_overlay_browser.py` looks again for its own window instead of making a second one.
- **Capture before plugins run.** `inject.js` saves the browser functions it needs before any plugin can replace them.
- **Logging can fail too.** An error while reporting an error must stop there.
- **Never log what an exception says** if it could hold a path, a token or a reply. Log a fixed description.
- **A number that is not equal to itself** (`x != x`) is a deliberate test for "not a number". It is not a mistake.
- **`onclose` can do anything**, including removing the plugin that owns the page. Read your state again afterwards.
