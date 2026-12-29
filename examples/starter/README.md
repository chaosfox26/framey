# Starter

A tour of what a plugin can do: events, notifications with buttons, translations, the file picker, extra pages, an overlay, settings that survive a version change, and tidy clean-up. It needs Framey 1.0.2 or newer.

New here? Start with [Hello and the quickstart](../../docs/developer-quickstart.md). It is much shorter.

| File | What it shows |
|---|---|
| `plugin.json` | Limits for the backend, `data_version`, default language |
| `main.js` | `api.ui`, `api.events`, `api.notify`, `api.onVisible`, `api.t`, `api.pickFile`, `api.pages`, `api.global`, `api.cleanup` |
| `backend.py` | `call`, `startup`, `migrate`, `unload`, `uninstall`, and `framey_api` settings, log, events, fetch and migration |
| `locales/en.json` | Words for `api.t`, including plurals |

## Make your own

1. Copy this folder and give the copy your plugin's id as its name.
2. In `plugin.json` change `id` to match, and set `name`, `short` and `version`.
3. Rename `starter-details` in `main.js` to a page id of your own.
4. Replace the words in `locales/en.json`. Every `api.t("key")` needs a key there.
5. Keep one-time set-up outside `render`, which runs each time the page opens.
6. Make controls with `api.ui`, so a pointer, a controller and a keyboard can all reach them.
7. Create timers and listeners through `api`, so Framey clears them when the plugin stops.
8. In `backend.py`, check every argument and return `{"error": "..."}` for problems you expect.
9. Keep people's data in `framey_api.settings` and `framey_api.dirs`, never in this folder. If its shape changes, raise `data_version` and convert it in `migrate(ctx)`.
10. Copy it to `~/framey/plugins/` on the headset and press **Restart** on the plugin's **More** page after each change.

## Good to know

- The backend is a separate process, so a crash stays there. That is not a security sandbox: it can read your files.
- `fetch_demo` reads `https://example.com/`. Change `URL` to your own address.
- The file picker offers the plugin's own data folder, plus folders listed as `file_roots` in `~/.config/framey/loader.json`.
- Keyboard use is tested. Using these controls with the Steam controllers has not been checked on a headset.

Every call is explained in the [plugin reference](../../docs/plugins.md).
