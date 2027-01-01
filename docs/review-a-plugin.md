# Reading a plugin for the Store

What somebody from Framey goes through before a plugin is listed, and how to write down a test. Makers may read it too: nothing here is secret.

## Before you start

Fetch the newest commit of the repository and note its full number. Everything below is about exactly that commit, and the list names it. For a new version, read the difference to the listed one.

```sh
python3 tools/framey_plugin.py validate FOLDER
```

**The maker need not do any of this.** Mend small things yourself and offer them the change.

## The checks that run by themselves

One command looks at everything that needs no person: that the files are those of the commit on the list, what the plugin asks for, which internet addresses stand in its code, the programs it brings and their processor, old calls, and files over a megabyte. It also opens and closes the plugin in a closed room without a network, so nobody has to do that first on their own headset.

```sh
python3 -B tools/look_at.py try FOLDER          # your own plugin: prints what was found
python3 -B tools/look_at.py run my-lamp COPY    # a listed one: writes the result and the page
python3 -B tools/look_at.py read my-lamp person NAME
```

- `COPY` is a git copy of the project that has the commit on the list. Make it yourself with `git clone`, and do not take one that somebody sent you: then the files are surely those that the Store gets.
- Opening it needs Node.js, and `npm ci` in Framey's folder. Without them, or where Linux allows no such room, that check **did not run**, and the result says so.
- **To know** is no mistake, but a person should read why it is there. **Went wrong** has to be mended or explained before the plugin is listed.
- `read` is for whoever read the code. Give the name you want to be called, or none. After an AI read it, write `read my-lamp ai MODEL`: the page then says that this is not a person's judgement. Whoever left something out adds `--not` and what that was.
- The tool keeps the result in `catalog/looked-at.json`. The Store shows it for exactly that commit, and [the page about all listed plugins](looked-at.md) is made from it. A new version starts with nothing, and a test names whatever is missing.

None of it says that a plugin is safe. The checks find what stands openly in the code. They do not find what somebody hid on purpose, and code that wants to can also mislead the check that opens it. Running them leaves you more time for what only you can judge, the list below.

## The test list

| Look at | It is good when |
|---|---|
| **The checker** | It prints the details. Read `warnings` and `omitted`: the Store installs everything in the folder, also what is named there |
| **Name** | The `id` stands in `plugin.json`, is not in the list yet, and is not a [reserved name](plugins.md#the-folder) |
| **Licence** | An open one is in the repository, and other people's work in it is named and allowed |
| **Size** | The whole repository, not only the folder, is within what [the page for makers](get-listed.md#what-we-cannot-list) says |
| **It installs** | You installed it once from its GitHub link, with **Store > File or link**. This also finds what the checker cannot see, such as a link file somewhere else in the repository |
| **All of the code** | You have read it, and nothing in it is scrambled |
| **Internet** | Every address is one the plugin needs, and its description says what is sent |
| **Programs** | Each one it starts is needed. Each one it brings has its source and runs on ARM64 |
| **Code from elsewhere** | None is fetched later, except as a [helper program](plugins.md#companions) |
| **Files** | It stays in its own folders, or says why not |
| **Administrator rights** | Read twice. It needs them, for one thing that you can name, and the sentence in its entry says for what. Without them it still runs, and turning the switch off undoes what it did |
| **Running it** | Not first in your own Steam, and with made-up data. It opens, does what it says, and survives being turned off, on and restarted |
| **Turned off** | Nothing of it goes on running |
| **Memory** | It stays small beside others, see [Sharing memory](plugins.md#sharing-memory) |

Then answer in the request: yes, yes once something small is changed, or not now, with the reason.

## The entry

One entry in `catalog/index.json`, in one commit that says who read it and when. [What each field means](../catalog/README.md). Made-up example:

```json
{
  "id": "my-lamp",
  "name": "My lamp",
  "version": "1.0.0",
  "description": "Turns the room lamp on and off without leaving your game.",
  "category": "home",
  "tags": ["light"],
  "license": "MIT",
  "homepage": "https://github.com/example/my-lamp",
  "channel": "stable",
  "updated": "2027-02-01",
  "kind": "plugin",
  "platform": ["linux-aarch64"],
  "framey": {"min": "1.1.0"},
  "source": {
    "repository": "https://github.com/example/my-lamp",
    "commit": "0123456789abcdef0123456789abcdef01234567",
    "path": ""
  }
}
```

`id` and `version` must be the same as in `plugin.json`, or the Store refuses to install it. `path` is the folder in a larger repository. Before the entry goes out, run `python3 -B tools/list_upkeep.py --write`, which puts in the day of that copy and whether its project was closed, and keeps this version for the day when a newer one takes its place ([how that works](../catalog/README.md#older-versions)). Then run `python3 tests/test_fy_catalog_released.py`: every released Framey reads this one file.

## A test report

Anybody who has run a listed plugin in a headset can write one, the maker too. Write it into the plugin's request, in your own words. Framey can [write it for you](get-listed.md#let-framey-write-it).

> **Plugin and version:** My lamp 1.0.0
> **Framey and SteamOS:** 1.1.0, 3.9.1
> **Day:** 2 February 2027
> **What works:** It opens. On and off.
> **What does not:** After sleep, the first press does nothing.

Leave out serial numbers, folder paths and names. Write only what you saw yourself.

We add it to `catalog/frame-notes.json` for the exact commit that was run, and the card in the Store says so from the next version of Framey on:

```json
{
  "id": "my-lamp",
  "source": "https://github.com/example/my-lamp",
  "version": "1.0.0",
  "commit": "0123456789abcdef0123456789abcdef01234567",
  "framey": "1.1.0",
  "steamos": "3.9.1",
  "date": "2027-02-02",
  "result": "partly",
  "works": ["Opens", "On and off"],
  "problems": ["After sleep, the first press does nothing"]
}
```
