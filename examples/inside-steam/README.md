# Inside Steam

A line on the page of every game and on Steam's home page, a tab in Steam's library, and a tab in Steam's side menu with one button. It shows what a plugin can do inside Steam's own page. There is no Python part and no build step.

**This version of Framey does not start `steam.js` yet.** The part was tried on a copy of Steam's pages in Framey's own tests, not in the headset.

- `plugin.json` names the file: `"steam": "steam.js"`. Because of that Framey asks the person before it turns the plugin on.
- `steam.js` draws the lines and the tabs. If Steam has changed and Framey does not find the place, nothing is drawn and nothing breaks.
- `main.js` is the plugin's page in Framey's window, as always.

To make it yours, copy the folder, give the copy your plugin's id as its name, and put the same id in `plugin.json`.

Everything is explained under [Inside Steam](../../docs/plugins.md#inside-steam).
