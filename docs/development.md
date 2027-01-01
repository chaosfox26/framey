# Working on Framey

For people changing Framey itself. To write a plugin, use the [quickstart](developer-quickstart.md) instead.

Read these first:

- [CODE_MAP.md](../CODE_MAP.md): what each file does and which module owns which data.
- [API_MAP.md](../API_MAP.md): what plugins and tools may rely on.

[Rules](#rules-for-the-code) · [Set up](#set-up) · [Checks](#checks) · [Add a module](#add-a-module) · [The window](#the-window) · [Steam's insides](#steams-insides) · [Traps](#traps)

## Rules for the code

- **One job each.** A module owns its data. Others ask it, through its published functions.
- **It fails alone.** Framey must start, recover and update itself with any one `fy_*.py` or `fy-*.js` missing or broken.
- **No code file over 1000 lines**, tests included. Split by job, not to reach a number.
- **Python's standard library only** on the headset. Everything in `package.json` and `requirements-dev.txt` is for your computer.
- **Existing plugins keep working.** Anything marked stable in the API map is a promise.
- **What people download stays under 500 files and folders.** Older versions of Framey refuse a bigger update. Tests, most tools and what nobody reads on a headset are left out of the download, in `.gitattributes`. `python3 tools/structure.py` says how many are in it.
- **A SteamOS update needs nothing from the person.** No reinstalling and no command. A warning is a stopgap, not the fix.
- **Never claim a test nobody ran**, in the window or in these pages. A test in a pretend browser says nothing about the headset.
- **Made-up data in tests.** No real names, addresses, serial numbers or home folders.

Keep each file's line endings: some files still use Windows ones (CRLF). JavaScript uses tabs and 120 columns, Python four spaces and 100 columns. The formatters below do this for you.

A comment should say why, when the code cannot. Do not repeat what the code says.

## Set up

You need Linux, Python 3.12 or newer, and Node.js. **Clone the repository.** The ZIP from GitHub has no tests.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements-dev.txt
npm ci --ignore-scripts --no-audit --no-fund
npm run browser:install
```

## Checks

One command runs everything:

```sh
python3 tools/check.py
```

It says what failed, and keeps the full logs in `test-results/check`. A missing tool is an error, never a quiet skip. While you work, run a part:

| What | Command |
|---|---|
| Some groups | `python3 tools/check.py python js` |
| Checks whose name matches | `python3 tools/check.py -k 'updates\|store'` |
| The names of all checks | `python3 tools/check.py --list` |
| One Python test file | `python3 -I tests/run.py tests/test_fy_net.py` |
| Whether every Python test file loads alone | `python3 -I tests/loads.py` |
| How heavy Framey is, next to another commit | `python3 tools/baseline.py --against HEAD` |

The groups are:

| Group | It checks |
|---|---|
| `structure` | File lengths, the list of Framey's files, stray tests, the two maps, and that every Python test file loads alone |
| `style` | Format, common mistakes and types |
| `python`, `js` | Every `test_*.py` and `*.test.js`, wherever it is |
| `browser` | The window in Chromium: every `*.spec.mjs`. They measure words, so install the headset's font first, Noto Sans (`fonts-noto-core` on Ubuntu) |
| `weight` | Memory and processor time: at rest at most 40 MB and 0.3% of one core, with the example plugins at most 120 MB, and at most 10% more than the released version. Plugins are compared by what each running one adds |

`TIMED OUT` is not the same as `FAILED`: the check waited too long, often because the computer was busy. Run it again alone, with `-j 1 -k NAME`.

Each check runs in a room of its own: a throwaway home, no network, and stand-ins for `sudo` and `systemctl`. A test that looks for the real Steam or leaves files behind fails. So does a Python test that uses the home it was lent: `own_home` in `tests/home_fixture.py` gives it one of its own. If your Linux does not allow such rooms, the check says so, and on Ubuntu which setting to change. Do not run test files without the room, and **never point them at a running Framey.**

GitHub runs the same command on x64 and ARM64, one part on each computer (`.github/workflows/fixture-tests.yml`, which also shows the setting for Ubuntu). When you raise a tool's version, change it in the workflow or the lockfile too.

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

For a page script `fy-lamp.js`, add it to `MANIFEST` in `framey.py` and to `PANEL_JS` in `fy_frontend.py`. The order in `PANEL_JS` matters, because later scripts use earlier ones. Each script gets `__FY` (Framey), `__fyt` (Framey's own token) and `__trusted` (whether a press was real). Never give the token to a plugin.

`MANIFEST` and `PANEL_JS` must stay plain written-out lists. Framey reads `MANIFEST` from a new version without running it, and the tools read both.

## The window

- Quiet at rest. One filled button per screen at most. The blue-to-pink ring shows only what is pointed at.
- No scrolling. Four rows per page, then arrows.
- Targets at least 48 px high. Everything reachable with arrow keys, and Escape goes back.
- Words a newcomer understands.
- A reply that arrives after the person has moved on is dropped. Give each screen a turn number, as `fy-home-kit.js` does.

Framey's window is a browser popup it creates through Steam and shows as its own SteamVR overlay. `fy_panel.py` decides where it goes, `fy_panel_window.py` makes it and puts it away, `fy_overlay_browser.py` owns the popup and `fy_overlay.py` makes the SteamVR calls, in a small process of its own (`fy_overlay_helper.py`). While the window waits for Steam's menu, that small process looks for the menu by itself and Framey sleeps until it hears that something changed. Framey never moves, adopts or closes a window that is not Framey's. When Framey ends, it leaves its window hidden, and the next Framey takes it. Before a start without plugins it closes the window instead, because a timer or a drawing of a plugin would live on in it. If none comes within 30 seconds, Steam's page closes it by itself.

`examples/decky-style/main.js` is generated. Change `source.js` or `compat/decky-source.js`, then run `python3 examples/decky-style/build.py`.

## The cards in "Make your own"

A card is one small plugin that a person can try, read and copy.

1. Write `starters/NAME.js`, and `starters/NAME.py` if it needs a Python part. Lines have at most 52 letters, so that they can be read in the headset.
2. Give it a row in `starters/index.json`: its title, one sentence, and the calls it shows.
3. Run `python3 tools/pack_cards.py`. It puts all cards into `starters/cards.jsonl`, the only one of these files that people download and that an installed Framey reads. Commit it too, and never change it by hand. If Git finds a conflict in it, run the tool again.

A Framey that runs from your git checkout shows a changed card at once, also before step 3. If a card has a mistake that stops step 3, it shows the cards of before, and Framey's log says why.

`MANIFEST` and `core-files.txt` stay as they are. `tests/test_pack_cards.py` says when step 3 was forgotten.

## Words and languages

Every word a person reads in the window belongs in `fy-strings-en.js`, or in `fy-words-home.js` for the pages of Framey's own window, as a whole sentence with gaps: `"{name} was not turned on"`, never `name + " was not turned on"`. A page shows it with `core.word("key", { name })`. `tests/test_loose_words.py` fails when a script gets a new text of its own.

- Another language is one file, `words/de.json`: `{"name": "Deutsch", "read_by": "", "words": {"c.back": "Zurück"}}`. Add it to `MANIFEST` in `framey.py`. It is data and never runs.
- `read_by` names who speaks the language and has read all of it. While it is empty, Framey says that the language was made by machine and asks for corrections. Fill it in only with that person's yes.
- Name a new text so that its name can be read: if the list itself does not load, `h.try_again` appears as "Try again".
- Do not count letters to find out whether a text fits. `ui.failedOn` in `fy-home-kit.js` draws a failure, measures it, and gives it a screen of its own if it was cut off.
- `python3 tools/words.py` checks the files, and `python3 tools/words.py missing de` prints what is not there yet. A text that is missing appears in English.
- `python3 tools/words.py pretend FILE` writes a made-up language that is 40% longer and in brackets. A text without brackets was forgotten in the code.

## Steam's insides

Framey depends on private parts of Steam that can change in any update. The names Framey expects are in one file, `fy_platform.py`. [SteamOS updates](steamos-updates.md) says how to check them after an update.

| What | Where it is used |
|---|---|
| Debug port 8080 and page addresses | `fy_cdp.py`, `fy_steam_transport.py` |
| Steam's popup maker in its shared page | `fy_overlay_browser.py` |
| The bottom bar's layout | `bar.js` |
| SteamVR overlay interface `IVROverlay_027` | `fy_overlay.py`. Version 028 has a different layout. Never mix them. |
| `appStore`, `FocusedAppWindowStore`, `downloadsStore` and the running games | `fy_steam_data.py` |

What else is known about Steam, how sure we are, and what was looked for but not found is in [Steam's insides](steam-parts.md). Read it before you use a new part. Framey itself listens to three of Steam's messages, for downloads and running games, and only while a plugin wants them. Steam's own files end them with `unregister()`.

## Traps

- **Tests replace names on `framey`.** Before moving a function, run `grep -rn "fy\.NAME" tests`. `fy_names.py` says which file owns each shared name.
- **A call that timed out may still finish.** `fy_panel_window.py` lets a late SteamVR call end before it starts another. Do not shorten that wait.
- **A window is closed in one order.** SteamVR says that it does not show it any more, Steam hides it, a tenth of a second passes, Steam closes it. `Window.put_away` and `putAway` in `fy_overlay_browser.py` are the only ways. Steam's graphics process has ended twice soon after a window was closed that had just been drawn.
- **A silent Steam is asked less often, not more.** A small question goes first, and nothing large before its answer.
- **A lost reply is not a failed action.** `fy_overlay_browser.py` looks again for its own window instead of making a second one.
- **Capture before plugins run.** `inject.js` saves the browser functions it needs before any plugin can replace them.
- **Logging can fail too.** An error while reporting an error must stop there.
- **Never log what an exception says** if it could hold a path, a token or a reply. Log a fixed description.
- **A number that is not equal to itself** (`x != x`) is a deliberate test for "not a number". It is not a mistake.
- **`onclose` can do anything**, including removing the plugin that owns the page. Read your state again afterwards.
