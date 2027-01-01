# How the listed plugins were looked at

<!-- Made by tools/look_at.py from catalog/looked-at.json. Do not change it by hand: run that tool. -->

What was checked in each plugin on Framey's list, on which day, and how it ended. **None of this says that a plugin is
safe.** A plugin can do anything you can do on your headset, so read who made it and what it asks for.

- A check that **did not run** says so. It never counts as fine.
- **To know** is no mistake. It is something you may want to know before you install it.
- Each result is about one exact commit. A newer version starts with nothing.
- What only a person can say, who read the code and when, stands apart from the checks.

| Check | What it looks at |
|---|---|
| **Its files** | They are the files of exactly the commit that the list names, with the same name and version |
| **Its package** | Framey's checker for plugin makers accepts it |
| **What it asks for** | Administrator rights, a part inside Steam, devices at home, extra programs, or going on in the background |
| **Internet** | Which addresses stand in its code, and in which file. Whether and when it asks them, only somebody who reads the code can say |
| **Programs** | Compiled programs and their processor, scripts that come with it, and code that starts others |
| **Opening and closing** | Framey opened it in a closed room with a made-up page, closed it, opened it again and turned it off. Nobody saw it, and there was no headset |
| **Old calls** | Whether it was made for Framey 1.0, or needs parts that Python no longer has |
| **Files over 1 MB** | They take room, and are hard to read |

Want to run them on your own plugin? See [Reading a plugin](review-a-plugin.md#the-checks-that-run-by-themselves).

## Hello 1.0.0

**Checked on 31 December 2026: nothing stood out.** The files are [commit 4247757951](https://github.com/chaosfox26/framey/tree/4247757951b8f2aa2f539ada93e416054a2137fc/examples/hello-plugin).

| Check | How it ended | What was found |
|---|---|---|
| Its files | the same |  |
| Its package | accepted |  |
| What it asks for | nothing stood out |  |
| Internet | nothing stood out |  |
| Programs | nothing stood out |  |
| Opening and closing | worked |  |
| Old calls | nothing stood out |  |
| Files over 1 MB | nothing stood out |  |

An AI (Claude Opus 5.6) read the code on 31 December 2026. That is not a person's judgement. No person has written down yet that they read this version.

## Starter 1.0.0

**Checked on 31 December 2026: 1 thing to know.** The files are [commit 4247757951](https://github.com/chaosfox26/framey/tree/4247757951b8f2aa2f539ada93e416054a2137fc/examples/starter).

| Check | How it ended | What was found |
|---|---|---|
| Its files | the same |  |
| Its package | accepted |  |
| What it asks for | nothing stood out |  |
| Internet | to know | `example.com (backend.py)` |
| Programs | nothing stood out |  |
| Opening and closing | worked |  |
| Old calls | nothing stood out |  |
| Files over 1 MB | nothing stood out |  |

An AI (Claude Opus 5.6) read the code on 31 December 2026. That is not a person's judgement. No person has written down yet that they read this version.

## Battery Limit 0.3.4

**Checked on 31 December 2026: 4 things to know.** The files are [commit 7fa4a395ac](https://github.com/EpicGazel/frame-battery/tree/7fa4a395acbd8e4e5d95cdc41f0b13ed0317a9d8).

| Check | How it ended | What was found |
|---|---|---|
| Its files | the same |  |
| Its package | accepted |  |
| What it asks for | to know | administrator rights |
| Internet | to know | `raw.githubusercontent.com (get.sh)`, `api.github.com (get.sh)`, `github.com (get.sh)` |
| Programs | to know | `get.sh`, `install.sh`, `link-plugin.sh`, `make-zip.py`, `run-tests.sh`, `set-repo.sh`, `uninstall.sh`, `root/limiter.py`, `subprocess (tests/sandbox.py)`, `subprocess (tests/test_get.py)`, `os.execvpe (tests/test_get.py)`, `+ 3` |
| Opening and closing | worked | its part with administrator rights was not started |
| Old calls | to know | `Framey 1.0` |
| Files over 1 MB | nothing stood out |  |

An AI (Claude Opus 5.6) read the code on 31 December 2026. That is not a person's judgement. Not read: `tests/`. No person has written down yet that they read this version.

## Fan Control

Not looked at here: the list has no package of it. It is set up with the Framey App, from [its own project](https://github.com/chaosfox26/frame-fan).
