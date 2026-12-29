# Fan Control as part of Framey: design

Written before the change. It covers where the code lives, how an older headset moves over, how signed updates keep working, and what happens when SteamOS is updated.

**Goal.** Fan Control lives in Framey's repository, plugs in like any other plugin, and never leaves the fan without a controller. If something is wrong, the person is told in plain words.

**Not part of this.** No new cooling features, no change to any limit, no new signing key, and nothing published.

## What must stay true

- PWM 30 to 98, at least 78 from 80 °C, maximum at the sensor limit, maximum at start and when sensors fail.
- Maximum fan is written before a switch to Valve's controller. A failed apply ends on Valve's controller.
- Whenever no controller is running, the fan is at full speed (PWM 98). Never at a low or old value.
- Something always tries again. It never gives up and never restarts in a tight loop.
- Code that runs as root is owned by root and only changes through a signed, newer release or the password step.
- Uninstalling gives the headset back to Valve's controller.

## Where things live

| Part | Place | Runs as |
|---|---|---|
| Source | `modules/fan/` in the Framey repository, history kept | nothing |
| Page and backend | the installed plugin folder, `plugins/fan` | the user |
| Cooling part | `/etc/frame-fan`, systemd units, one sudo rule | root |
| Choices and saved profiles | `~/.config/frame-fan` | the user |

`modules/fan/` is self-contained: its own page, backend, scripts, tests and documents. Framey's loader does not name it and it is not in the core file list, so Framey starts, updates and recovers without it. A developer can link the folder in as `plugins/fan`.

**Front door.** The page and other callers use four backend calls: `get`, `set`, `save` and `delete`. Every call returns the full state or `{"error": "..."}`. The backend asks for a change by writing `fan.json`. Only `fan-apply.py` acts on it, after checking it again.

## Moving over from the separate Fan Control

Every installed path, unit, sudo rule and settings file keeps its name. The new version installs over the old one, so there is nothing to convert.

| Headset has | What happens | Who does it |
|---|---|---|
| 1.0.1 or older (no update helper) | One Install / Update from the Framey App, or `install-root.sh` with the fingerprint. Asks for the password once | the owner |
| A version with the update helper | A signed update from the Fan Control card | the person, no password |
| New page, old cooling part | Works. The request format has not changed. The page says that the cooling part is older | nobody |

Cooling during the move: the old controller keeps running in memory while files are replaced. If it stops in that moment, systemd starts Valve's controller, because the override is removed first. Then the saved choice is applied. If any step fails, Valve's controller takes over.

Saved profiles are never touched: the scripts that run as root do not write in the home folder.

## Signed updates

**Decision: the `frame-fan` repository stays as the download place for signed releases. The source moves to Framey.**

The update helper on a headset has its download address, file name, signer and key built in, and root owns it. That is what makes it safe. A headset with the old helper will only ever look at `frame-fan`, so releases must appear there in any case. Keeping one address means no headset is cut off and no security check changes.

- `tools/sign-release.sh fan-v1.2.3 KEY` builds the package from `modules/fan` at that tag. File name, inner folder, signing name and key are the same as before.
- The tag is `fan-v...`, because Framey already uses `v...` for itself.
- The script refuses a tag that does not match `plugin.json`.
- The package is uploaded to `frame-fan` as release `v1.2.3`, which is what the helper and the loader look for.

Considered and not chosen: publishing on Framey's own releases. The helper reads "the latest release", which would then be Framey's, and every headset would need the password step again. It can be done later, once all headsets have a helper that knows both places.

## When SteamOS is updated

SteamOS replaces the system and carries over only a short list of files from `/etc` (`/usr/lib/rauc/atomic-update-keep.conf`, copied by `/usr/lib/steamos/holo-sync-var`; read on SteamOS 0.5.12).

**The fault.** The list keeps `*.service` files and the override that sends the fan service to `/etc/frame-fan`. It does not keep `/etc/frame-fan` itself. After an update the fan service points at a file that is gone, the recovery service points at a script that is gone, and nothing controls the fan. The page then shows "Stock", because the record is gone too.

What prevents it:

1. **The override checks before it starts.** See [the two overrides](#the-two-overrides).
2. **Our files are kept.** The install adds `/etc/atomic-update.conf.d/frame-fan.conf`, Valve's documented way to keep extra files. Updates from the headset then still work after a SteamOS update.
3. **The page tells the person.** The backend looks at what is really running, not only at the record. A notice also appears when Framey starts, without opening the page.

| After the update | Fan is run by | The person sees |
|---|---|---|
| Valve's controller is the same | the chosen profile | nothing new |
| Valve's controller or its service changed, and our changes fit | Valve's for a moment, then the chosen profile | nothing new |
| ... and our changes do not fit | Valve's controller, with its new command | that this SteamOS has a new fan controller, and that the profile comes back by itself |
| SteamOS was rolled back | the profile that system last had, then the last one chosen | nothing new |
| Our files are gone, new override | Valve's controller | the cooling part needs to be installed again |
| Our files are gone, old override (1.0.2 and older) | nothing | a red warning, and what to do |

**The chosen profile comes back by itself.** The owner's rule: a SteamOS update needs nothing from the person. `frame-fan-boot.service` runs `fan-apply.py --start` once at each start of the headset. It waits until a controller runs, then compares three things: the last choice (`fan.json`, in the home folder, which every SteamOS version shares), the record, and the checksums of all files.

- All the same: it does nothing.
- Different: it applies the last choice, in the same way as the page does. The old controller runs until then, and full speed fills the gap.
- Our changes do not fit Valve's new file: it finds that out before it touches anything, leaves Valve's controller running and writes down why. The next start tries again.

SteamOS keeps the service and its link by its own rules, and our list keeps the rest. Nothing in the start of the headset waits for it. It also brings a profile back after a single crash, and after a power cut in the middle of an install.

**Old installs cannot be repaired without the password.** Until then the page warns while a custom profile is on, unless the list above already protects it: choose Stock before a SteamOS update. Stock removes the override, so the fault cannot happen.

## The two overrides

systemd starts the fan service and starts it again when it stops. An override is a small file that changes how. SteamOS keeps both of ours through an update, so neither may depend on a file of ours that can be missing.

**The guard, `frame-fan-guard.conf`.** There from install to uninstall, also with Stock. It leaves Valve's own start command alone, so a new SteamOS can rename or change it. It adds three rules:

- Each time the controller stops, for any reason, write full speed and check it.
- Always start it again: after 1 second at first, then more slowly, up to once a minute, without end.
- Watch it from outside. Linux counts how often a program reads and writes. If either count stands still for 10 seconds, the controller hangs and is ended, and the first two rules follow.

**The profile, `frame-fan.conf`.** There only while a custom profile is on.

- Before each start it writes full speed, and only then checks every file: ours, Valve's, and Valve's service file. The list of checksums is `files.sha256`, and the override holds the checksum of that list, so a cut-off list does not pass either.
- If anything differs, it removes itself, and systemd carries on with Valve's service and the guard. Nothing of ours has to work for that, and Valve's command comes from Valve's own service file.
- If the files are right but the controller still stops 10 times in 20 seconds, with any exit code, `frame-fan-stock.service` removes the override. It does that even when `fan-apply.py` is damaged.

- Our controller has to tell systemd that it is well (`WatchdogSec=10s`). It may do so once a round, and only if that round really read every sensor and the fan is as fast as asked, or faster. 3 less is allowed, because the fan's chip rounds: on this headset it said 60 when asked for 59.

**Hanging, with Stock.** Valve's controller cannot say that it is well without a change to its files, and its files stay as they are. So the guard's look from outside is all there is. It sees a controller that stands still, only reads, only writes or only runs. It does not see one that reads and writes but no longer reads the temperature, or that uses an old one. Our own controller is held to more.

**Considered and not chosen.** Reading Valve's command out of its service file ourselves: systemd already does that, with every detail. A longer window than 20 seconds: a sensor that stops answering would then end on Valve's controller, which keeps using the last temperature it saw. Ours goes to full speed.

## When Valve's program is a new one

The page and the start check know Valve's controller by its name, `fancontrol.py --run`. A SteamOS update may change either. Then the page asks systemd which program is the service's main one. That it runs is a sign, not proof, so there are three answers:

| What the page sees | What it says |
|---|---|
| The fan went up while this program ran, and is faster when it is hotter | Valve's control, like before |
| Not seen yet | "SteamOS has a new fan program", still checking, nothing to do. It does not say that Valve's control works |
| 95 °C or more for 10 seconds with the fan below 50, or three starts in a minute with the fan still at full speed | "Nothing is controlling the fan" |

**Why these signs.** The fan is in manual mode, so its speed changes only when a program writes it. The guard writes full speed only after a program has stopped, and each new start has to show it again. For 1 to 2 seconds after a start that full speed is still there, so the rule about three starts waits 5 seconds. Trying one profile after another also starts the service each time: a new choice begins the 20 seconds of patience anew, but it never ends an alarm that is already on. A steady speed proves nothing: Valve's own holds one for a long time. Below 95 °C a slow fan proves nothing either: with little power in use, Valve's own stays at 35 to 40 even at 90 °C. From 95 °C it always asks for its top speed, 55.

**What it cannot tell.** It only looks while the page is open, so "still checking" can last. In this headset's log, the fan and the heat moved together clearly after 35 seconds at best and 30 minutes at worst. A program that changes the fan by chance in step with the heat would pass.

## Every failure

"Full" is PWM 98. Names in the last column are in `tests/`, most of them in `test_every_failure.py`, which measured the times on Valve's controller from SteamOS 0.5.12 with a real systemd.

| What breaks | Who controls the fan then | Speed until then | How soon | Proved by |
|---|---|---|---|---|
| Our controller hangs, or runs without doing its work | Valve's | the speed it had, for up to 10 s, then full | 10.1 s | `our_controller_hangs`, `a_loop_that_only_goes_round...`, `a_round_without_a_real_temperature...`, `a_fan_that_stays_slower...` |
| Valve's controller stands still, with Stock | Valve's, started again | the speed it had, for up to 12 s, then full | 11 s, then 1.2 s | `valves_controller_hangs_with_stock`, `the_watch_ends_a_controller...` |
| Our controller crashes once | Valve's, our profile again at the next start | full | 0.3 s | `our_controller_crashes_once` |
| Our controller is empty, cut off, changed or missing | Valve's | full | 1.5 s | `our_controller_is_empty`, `..._cut_off`, `any_file_is_not_as_it_was` |
| Its config, a module or the checksum list is damaged | Valve's | full | 1.5 s | `any_file_is_not_as_it_was`, `our_record_is_missing_damaged_or_cut_off` |
| It keeps ending, although every file is right | Valve's | full | 13 s | `our_controller_keeps_ending...` |
| SteamOS changes its controller, or how it is started | Valve's new one | full | 1.3 s | `a_new_steamos_starts_its_controller_in_another_way` |
| SteamOS removes `/etc/frame-fan` and the recovery unit | Valve's | full | 1.5 s | `everything_of_ours_is_gone...` |
| Valve's controller cannot start: a sensor is missing, also while hot, also with Stock | nobody, tried again up to once a minute | **held at full** | at once | `a_sensor_is_gone...` (two) |
| ... and the sensor comes back | Valve's | full | at the next try, at most 60 s | `control_comes_back_when_the_sensor_does` |
| `fan-apply.py` is damaged when recovery needs it | Valve's | full | at the next try | `the_recovery_script_is_empty` |
| Valve's controller ends as if all was well | nobody, tried again | **held at full** | at once | `valves_controller_ends_as_if_all_was_well` |
| A sensor stops answering while our controller runs | Valve's if it can start, or else as in the row above | full after 20 failed reads | about 4 s | `a_sensor_that_stops_answering_ends_the_controller` |
| Nothing: the Framey App moves from 1.0.1 to this version, or installs for the first time | the old controller or Valve's, then the new one | full between the two | under 0.1 s | `the_app_moves_on_from_101`, `the_app_installs_for_the_first_time` |
| The App installs, but the profile does not fit this SteamOS | Valve's | full | under 0.1 s | `the_app_installs_but_the_profile_cannot_start` |
| The guard cannot be written or loaded, and Valve's controller does not stay up | nobody, the service is stopped | **held at full** | not timed | `LastResort` (three) |
| Power is cut in the middle of moving from 1.0.1 | Valve's, then the chosen profile | full | at the start | `a_power_cut_while_moving_from_101...` |
| No controller runs within a minute of a start | nobody, tried again | **held at full** | at once | `a_start_that_gives_up_says_so`: the page says why, and to choose the profile again or wait for the next start |
| SteamOS renames Valve's program or starts it in another way | Valve's | Valve's | at once | `a_renamed_controller_of_valve_that_works...`, `a_new_program_that_does_not_control_the_fan...` |
| The disk is full during a switch | Valve's | full | not timed | `a_full_disk_still_goes_back...` |
| An update or a rollback fails half way | the version before, or Valve's | full, the guard stays | at once | `the_backup_and_the_uninstall_cover...`, `restore_discards_stamp...` |
| Valve's service does not stay up after an uninstall | nobody, the guard stays | **held at full** | not timed | `an_uninstall_keeps_the_guard...` |
| The service is stopped by hand, or the headset shuts down | nobody | **held at full** | at once | `the_service_is_stopped_by_hand` |
| A new SteamOS makes the service another type | Valve's | as Valve sets it | at once | `systemd_accepts_the_guard_on_any_kind_of_service` |
| The fan device itself is missing | nobody can | unknown | the page says so in 2 s | `a_missing_fan_device_is_reported`, `a_missing_fan_is_said_in_the_log` |

"At once" was under 0.1 seconds between a controller's end and the write. At a start, full speed is written before the files are checked. The tests allow 2 seconds, because Valve's own controller also takes 1 to 2 seconds to react: it acts once a second, on the average of the last second. The old faults lasted 39 seconds or more.

**What this does not cover.** With Stock, see [hanging](#the-two-overrides) for what the guard cannot see. A program stuck inside the kernel cannot be ended by anyone; systemd stops waiting for it after 5 seconds and writes full speed, which could not be tested. While Valve's controller tries to start without a sensor, it sets 30 for a moment before it stops. In the test that was about 1% of the time. After a clean start of the headset, before the first controller has started, the fan chip decides.

**When only the page or its backend fails,** cooling carries on. The page says that it lost contact, and never claims that all is well when it cannot tell. If nothing runs the fan, or it keeps restarting for over 20 seconds, there is a red warning.

## Installed by the Framey App

The App runs `install-root.sh` first, while an older page may still be there or no page at all. It puts the new page in place only when `/etc/frame-fan/.version` has the new number. So `install-root.sh` takes nothing from the page's folder, removes `.version` before it changes anything, and writes it as its last step. If an install fails, there is no `.version`, even if the uninstall could not finish either. `AppInstall` in `tests/test_overrides.py` proves the order.

## Steps

1. Import with history. Check: files identical, its 9 tests pass.
2. Correct speed. Check: 17258 pulses reads 8629 turns a minute.
3. Limit warning in the log. Check: a curve already at full speed still logs once at 95 °C.
4. SteamOS updates. Check: a pretend update in a temporary folder, using Valve's own copy rules, ends with a running controller.
5. Signing from the new place. Check: a throwaway key, the real script and the helper's own checks.
6. The page. Check: browser test at the real window size.

Undo: each step is its own commit. Nothing on a headset changes until the owner installs it.
