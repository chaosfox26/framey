# Framey catalog

`index.json` is the bundled schema 1 discovery catalog. It lists the actual Hello
and Starter examples from Framey commit
`4247757951b8f2aa2f539ada93e416054a2137fc`. Their versions, compatibility,
platforms, and Starter API generation come from the manifests at that commit.
The public source links identify those folders; the manifests' template source
URLs are not download locations. The `stable` channel identifies the example
snapshot, not production readiness or headset verification. `updated` is
the day of the listed copy, and the Store shows it as "Last changed".

The catalog in this experimental branch still points at that earlier example
snapshot; it does not automatically track edits to `examples/` or a branch head.
Loader source version 1.0.2 and catalog channel names do not identify a released
installer or certify those examples for physical VR use. See the
[root README](../README.md) for what Framey does today.

Each plugin source names a repository, immutable commit, and optional package
subdirectory. Metadata contains no guessed release assets or download URLs.
Catalog metadata is not package signing: a pinned commit identifies source, but
does not authenticate a release, verify a package signature, or grant permission
to run code. Package validation, compatibility checks, and installation policy
still apply. Framey plugins run trusted code as the current user.

Fan Control is a `setup` entry and is always ineligible for catalog installation.
It requires [Framey App](https://github.com/chaosfox26/framey-app) signed privileged
setup for its root-owned cooling components. The listing intentionally supplies
no version, source commit, package path, or installable artifact. Follow the
[Fan Control project instructions](https://github.com/chaosfox26/frame-fan) for
setup and its signed release process.

The examples remain covered by Framey's [GPL-2.0-only license](../LICENSE).
Keep existing license notices and the [thanks](../README.md#thanks)
when redistributing source. Catalog inclusion does not change those terms or
claim affiliation or endorsement.

## Adding a field later

Framey reads lists that are newer than itself:

- **A field it does not know** is left out, in an entry or at the top of the list.
- **An entry it cannot read** is left out alone, and Framey's log says which and why. An
  `id` that appears twice leaves out both.
- **Only the first 200 entries** are read, and a wrong `name` of the list becomes
  "Plugin catalog". The log says so.
- **A broken file** is refused: over 512 KB, a field written twice, a number that is none, or
  more than 32 levels. The last good copy stays, and people can go on installing from it for
  30 days after it was downloaded. The same holds when no list arrives.
- **A whole list that Framey cannot use** is refused too: another `schema`, or not one entry
  that can be read. That may be meant to stop something, so the last good copy is only shown.
  Nothing can be installed from it until a list arrives that can be read. For a `schema`
  above 1, the page says that Framey needs an update first.
- Somebody who never had a good copy can only look at the list that came with Framey.
- **Inside `source`, `artifact` and `framey` nothing unknown is accepted.** They say
  exactly what is installed and where it fits, so the entry is left out.
- **An empty value is not "no limit".** `null`, `[]` or `{}` in `platform`, `api`, `framey`
  or `artifact` leaves the entry out. For no limit, leave the field out.
- **A new field that protects people** is named in the entry's `must_know`, for example
  `"must_know": ["withdrawn"]`. A Framey that does not know that field leaves the entry out.
- **`administrator`** says what a plugin wants with administrator rights, and where that part lies
  in its package: see [the page for makers](../docs/plugins.md#administrator-rights). It is always
  named in `must_know`.
- **`"supported": true`** shows "Supported by Framey" on the card. Only for a plugin that Framey's
  own tests run, and that we mend our side for when it breaks.
- **`"archived": true`** says that the maker closed the project on GitHub. The Store then says
  "No longer looked after", and that it may be finished, or have moved. It never stops an install.
  `python3 -B tools/list_upkeep.py --write` asks GitHub and writes this field and `updated`. Do not
  write either by hand, and never take an old day for a closed project.
- **A field named in `must_know` has to be in the entry.** So `"must_know": ["artifact"]`
  says: never take this one without its checksum, also when the name is misspelt.
- **For something the whole list needs,** use a new `schema` number: that stops every install.
  `must_know` at the top of the list does nothing.

**Every released Framey with an online Store reads this one file,** from the branch
`main`, also after a newer version is out. `LATER` in
`tests/test_fy_catalog_released.py` is where a new field is announced. That test reads
the list with the rules of the first released reader, and names spelling mistakes, which
Framey itself passes over in silence.

## Older versions

`index.json` names one version of each plugin, the newest. Older ones stand in a file of their own,
`versions/ID.json` beside the list. A field inside `index.json` was not possible: the first Framey
with an online Store refuses a whole list with a field it does not know. Framey fetches this file
only when somebody opens **Versions** of that plugin. No file means that there are no older ones.

The version that `index.json` names stands there from the day it is listed, so the one before is safe
when a new one comes. `python3 -B tools/list_upkeep.py --write` puts it in, and a test names whatever is
missing. By hand, or without a connection, it is one line:

```bash
python3 -B tools/list_version.py keep sample
```

After that, `notes sample "What is new"` says what the listed version brings, and
`withdraw sample 1.0.0 "Why"` stops an older one from being chosen. A made-up example:

```json
{
  "schema": 1,
  "id": "sample",
  "repository": "https://github.com/example/framey-plugins",
  "path": "sample",
  "versions": [
    {
      "version": "1.0.0",
      "commit": "0123456789abcdef0123456789abcdef01234567",
      "updated": "2026-12-01",
      "notes": "The first one.",
      "framey": {"min": "1.0.2"}
    }
  ]
}
```

- `id`, `repository` and `path` are those of the entry in `index.json`. Otherwise the file does not count.
- Each version is checked as an entry is, with its own `platform`, `api`, `framey`, `artifact`,
  `administrator` and `must_know`. It takes no limit from the newest one, so write each limit here too.
- A version with a mistake is left out alone. At most 40 are read, and the file has at most 64 KB.
- Newest first. The version that `index.json` names may stand here too, only for its `notes`.
- **Somebody's own list** works the same: `versions/ID.json` beside the address of the list. Use the
  tool with `--list FOLDER/index.json`, and `check` instead of `keep ID` to see what is missing.

## How each version was looked at

`looked-at.json` holds how the checks ended that need nobody, for the exact commit that `index.json`
names, and who read its code. Framey fetches it together with its own list and shows it on the plugin's page.
Somebody's own list has no such file: Framey does not ask for one, and says nothing.

- `python3 -B tools/look_at.py run ID COPY` writes it, and makes [the page](../docs/looked-at.md) from
  it. [The steps](../docs/review-a-plugin.md#the-checks-that-run-by-themselves).
- `end` is `fine`, `note` (something to know), `fault` or `not_run`. A check that is missing, or that
  Framey cannot read, counts as `not_run`.
- `read` names who read the code only when they gave a name. For an AI, `by` is `ai`.
- It is a file of its own for the same reason as the older versions: the first Framey with an online
  Store refuses a whole list with a field it does not know.
- Nothing in it stops an install, and none of it says that a plugin is safe.

## Recorded Steam Frame tests

`frame-notes.json` holds what someone really saw when they ran a plugin on a Steam
Frame. Framey adds it to each Store row, and shows "Not tested on Steam Frame yet"
when there is no record. The file ships empty. Add a record only after running that
exact version on a headset; never fill one in from a description or a guess.

The records are kept apart from `index.json` because they are about the headset, not
about the plugin. Each entry in `tests` looks like this made-up one:

```json
{
  "id": "sample",
  "source": "https://github.com/example/framey-plugins",
  "version": "1.0.0",
  "commit": "0123456789abcdef0123456789abcdef01234567",
  "framey": "1.1.0",
  "steamos": "3.9.1",
  "date": "2026-12-01",
  "result": "partly",
  "works": ["Opens in the panel"],
  "problems": ["No sound after sleep"]
}
```

- `source` is the plugin's repository exactly as in `index.json`, or `decky_stable` or
  `decky_testing` for a plugin from the Decky Store (its `id` is then `decky-` and a number).
- `commit` is the full commit that was tested, as in `index.json`. For a Decky Store plugin,
  write `hash` instead, with the SHA-256 of the package. A version number can be reused, so
  Framey says "Tested" only for exactly this code.
- `result` is `works`, `partly` or `fails`. Say what works for the first two, and what
  does not for the last two.
- A plugin can have several records. The newest one for the version on offer is shown first.
- Do not name the tester or include serial numbers or folder paths.
- A record with a mistake is skipped. `tests/test_fy_catalog_notes.py` fails if the
  shipped file has one.

## Decky Store browsing

The separate Decky Store reads the official
[stable catalog](https://plugins.deckbrew.xyz/plugins) and, with Developer mode
enabled, the [testing catalog](https://testing.deckbrew.xyz/plugins). Search,
categories, details, and version history use read-only catalog requests and a
local cache. Saved results are marked when stale or a refresh fails. Browsing
does not load remote images, execute or install plugins, or POST download or
update statistics. This does not change the native Framey `index.json` catalog.

An optional compatibility assessment requires explicitly selecting and
confirming a version. It binds the selected listing and version to their
identities, downloads that version's ZIP within inspection limits, and requires
its SHA-256 to match the catalog. That checksum is not a publisher signature.
The static inspection reads selected manifests, dependency names, file headers,
and limited frontend/backend text for hardware assumptions. It does not execute
code, extract an installed plugin, check every entry's complete contents or CRC,
or test VR behavior.

The ordinary **Install** never accepts a Decky entry. With Decky support switched on, a
reviewed version can be added through the separate experimental import, which refuses
packages that need root access or bring their own programs.
ARM64 support is unknown before inspection. An ARM64 binary header is evidence
only; it does not establish operating-system, dependency, hardware, or Framey
compatibility. Detected Intel/AMD code, administrator flags, additional binary
downloads, and Steam Deck hardware paths can require further porting work.

## Publishing a native example or port

Start with the [developer quickstart](../docs/developer-quickstart.md) and
[offline checking and packing tools](../docs/plugins.md#check-and-pack-a-plugin). Give your module
its own identity and real update repository, preserve its license and credits,
and verify the exact archive you intend to publish. Editing this discovery file
alone does not create a release or make an original Decky package installable.
The [development guide](../docs/development.md) describes contributor tools and
source standards; those tools are not installed with the headset runtime.
