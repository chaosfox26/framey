# Using Framey

New here? The [README](../README.md) covers installing Framey and adding your first plugin. This page is for everything after that.

[The window](#the-window) · [Plugins](#plugins) · [Store](#store) · [Updates](#updates) · [Settings](#settings) · [When something goes wrong](#when-something-goes-wrong) · [Files Framey keeps](#files-framey-keeps) · [Install by hand](#install-by-hand) · [Remove Framey](#remove-framey) · [Privacy and safety](#privacy-and-safety) · [Not checked yet](#not-checked-yet)

These pages describe the source they come with. The number under **Settings > Updates** is your version. If your window looks different, you have a different one.

## The window

Press the Framey icon on Steam's bottom bar to open or close it. The bar is there while Steam's menu is open, and Framey hides and comes back with that menu. It is made to open over a game too, but nobody has seen that work on a headset yet. A small dot on the icon means an update was found.

There are three tabs: **Plugins**, **Store** and **Settings**. Nothing scrolls; longer lists have arrows. With a keyboard or controller, the arrow keys move between buttons and Escape goes back.

If a plugin has its own page, **Open** shows it. The arrow at the top brings you back.

## Plugins

Each plugin has a switch to turn it on or off. Pick a plugin to see its card, which says what Framey knows about it on this headset:

| Card | Meaning |
|---|---|
| Running on this headset | It is on and has reported no problems. |
| Should work on this headset | What it asks for matches this headset. Nobody is claiming to have tried it. |
| Not working right now | It needs something that is off now, such as Decky plugins. |
| Needs a newer Framey, Made for an older Framey | Only Framey's version is in the way. |
| Won't work on this headset | It needs something this headset does not have. The card says what. |
| Not checked on Frame | Its maker did not say what it needs. |

**Pin to the top** puts the plugins you use most first, in the list and in the launcher, whatever order you chose for the others. Pick the plugin, then **More** (the dots), then **Pin to the top**; there is a small pin on its picture then. **Unpin** is in the same place and puts it back where it was. Several pinned plugins stand in the order you pinned them, and **More tools** can move them. A hidden plugin can be pinned too: it comes first in the list and stays hidden from the launcher. A plugin you remove keeps its pin if you keep its settings.

**More** (the dots) has the rest, always in this order:

| Button | What it does |
|---|---|
| Update | Gets the newest version. |
| Put it back clean | Fetches the version you have once more and replaces its files. Its settings stay. It is not there for a plugin from a file. |
| Restart | Stops and starts just this plugin. Try it first when something is odd. |
| Versions | Every version of this plugin: a newer one, an older one, or the same one again. See [below](#another-version-of-a-plugin). |
| More tools | The picture with the sliders at the top: order, hiding, freezing and repair. |
| Pin to the top | Puts this plugin first. |
| Rename | Gives it a name of your own. |
| How did it go? | Tells its maker, or our list, whether it works for you. Framey writes the report, you read it first, and [nothing is sent by itself](get-listed.md#let-framey-write-it). |
| Devices at home | The devices in your home network that this plugin may use, and a way to take that back. It is here for a plugin that asks for them. |
| Messages in Steam | Turns off the messages this plugin shows while Framey is closed. The switch is here once the plugin has sent one, and always in **More tools** under **More options**. |
| Remove | Takes it off. Its settings are kept unless you also choose **Delete its settings too**. A plugin can tidy up after itself only while it is on. If it had something to tidy up and could not, Framey says so. The plugin's page in the Store has this button too. |

**A name of your own.** Press the dots and then **Rename**. Type the name you like and press **Save**. **Maker's name** takes it back with one press, and so does an empty name. Your name then stands in the list, on the plugin's card and page, in its messages and in updates, and the dots still show what its maker calls it. When Framey asks whether you trust a plugin, the maker's name comes first and yours beside it. The Store, reports and logs only use the maker's. If two plugins would have the same name, the second shows its maker's name too. A plugin you remove keeps your name for it if you keep its settings.

**Administrator rights.** A few plugins can do more with them, for example Battery Limit, which pauses the charging. The switch for that is on the plugin's card and above its page. It is off at first, and the orange words beside it say what the plugin does with it: it can change the system. Some plugins from the Decky Store have the switch too, and with it on they can do everything on this headset. Turn it off, and that stops at once. The first time, Framey needs your password: press **+** on Steam's bar, then **Framey setup**, and press **Update or repair** there. If you installed Framey from a computer, there is no Framey setup on the headset: open the newest Framey App on your computer once and press **Install / Update**. Then the switch goes on by itself, and you are not asked again.

#### Another version of a plugin

**After a bad update**, press **Go back** on the plugin's page. It is there while the version from before is still on your headset, also when the plugin has stopped or is turned off, and it needs no connection. The two versions change places, so you can go forward again the same way.

**Versions** (the dots, then **Versions**) lists every version that is offered where the plugin came from, the newest first, with its day, what is new if that is known, which one you have and which one worked here before. Pick one:

- **Install** puts that version in place. One that does not fit this headset or your Framey has no button, and the page says why.
- **Put it back clean** fetches the version you have once more, for a plugin with damaged files. It is also under the dots, and on the page of a plugin that stopped.
- **Use this version** is for the one that is still on your headset.

Framey keeps your settings. Before another version goes in, it puts a copy of today's settings in a folder of their own, because that version may not understand them and write new ones. Only two things need no such copy: the very same package put back, and an ordinary update, whose settings from before lie with the version that **Go back** brings. Then the other version starts with the settings of now. Only the version kept on your headset can bring its own from back then: when the plugin's maker says that the two versions save their settings differently, or when it does not start with today's.

**When you go forward again,** with **Go back**, **Use this version** or an update:

- **If the two versions save their settings differently,** or the older one ran with its own from back then, today's settings come back. What you changed in the older version then lies in a folder.
- **Otherwise the plugin keeps the settings it has,** with everything you changed meanwhile. If they are not the same as today's any more, today's stay in their folder. That is so for most plugins from the Decky Store.
- With **Keep** or **Go back** in **Plugin tools**, a plugin from a link to a file, or a version in between, today's settings stay in their folder too.

Good to know:

- The plugin's page names the newest folder. "(+1)" behind it means that there is one more beside it. They lie in `~/.config/framey/plugins/`, and each is called after the plugin and the version, for example `my-plugin.settings-1.1.0`.
- **How long they stay:** for each plugin the ten newest folders, and the one that waits to come back. When there are more, the oldest goes. Framey deletes no other settings by itself. **Delete its settings too**, when you remove the plugin, deletes all of them. To keep one for good, copy it to another place.
- If an update threw your settings away, press **Go back** before you update again. The page then names the folder with the ones from before. If another update came since, they are usually in one of these folders.
- An ordinary update copies settings only up to 4 MB and 400 files. If a plugin keeps more there, for example your own sounds, copy them yourself before you update it.
- If today's settings cannot be copied, because the headset is full or they are over 200 MB or 20,000 files, nothing is changed and Framey says so. An ordinary update goes in all the same.
- A file that Framey may not read, for example one that a program with administrator rights made, stays in the folder. The plugin goes on with a copy of all the others.
- If the plugin is off when you go back, its settings from back then stay ready for the first time you turn it on.
- Only settings are kept this way. Other files of the plugin stay as the newer version left them, and so do settings that a plugin keeps somewhere else.
- With the switch **Administrator rights** on, some plugins keep their settings with the part that has those rights. Framey asks that part for a copy first. If it does not get one, nothing is changed and Framey says so. If the older version keeps the rights, today's settings stay in their folder when you go forward.
- If the version you chose does not start, you keep the one you had, with its settings.

**It stays where you put it.** After going to an older version, no update brings the plugin forward. Its page says "It stays at version 1.0.0", and **Let it update** ends that. If you had frozen the plugin yourself before, it is frozen again when you go forward.

**Fan Control, and a plugin that is a link to your own folder,** have no **Versions**. For them, press the dots and then **Go back a version**. For Fan Control that takes its part in the system back too. They do not stay there: the next update brings the newer version again.

A plugin from a file has only the versions on your headset. For one from a list, its maker or the list decides which older ones there are.

The same tools are always under **Settings > Advanced > Plugin tools**. Some words there:

- **Hide** removes a plugin's shortcut. It keeps running.
- **Freeze** keeps a plugin on its version. Update all and automatic checks skip it until you choose **Unfreeze**.
- **Repair** installs the same version again and keeps your settings.
- **Versions** there lists the releases of a plugin from GitHub.
- The **https:// link** field installs a plugin from a link to its `.zip`. The Store does the same, and shows what is inside first.

You can also add a plugin [from a file or a link](#a-plugin-from-a-file-or-a-link), with the Framey App's **Add plugin**, or by copying its folder to `~/framey/plugins/`. A plugin you copied says "Needs starting": pick it and press **Start**.

## Store

Pick a plugin to read about it, then **Install**. Framey shows who made it and asks once more. Then it says how far it is, such as "Downloading, 25%".

- **To stop an install,** press **Cancel** while it is shown. Nothing is changed then. Once the new files are going in, it is too late, and the button goes away.
- **Closing Framey or leaving the page does not stop it.**
- **If the headset is full,** Framey says so and changes nothing.
- **If a new version does not start,** you get back the version and settings you had. Other files it changed are not put back.

### A plugin from a file or a link

For a plugin that is not in the Store:

1. In the Store, press **File or link**, then choose:
   - **From a file:** a ZIP you downloaded or put on a memory card. Framey opens your Downloads folder and shows its folders and ZIP files. **Locations** also has the Desktop and a memory card, if they are there.
   - **From a link:** the `https://` link of the plugin's ZIP, or its project page or release on GitHub. If you copied a link and Framey may read the clipboard, the link is already filled in. Press **Look inside**.
2. Framey shows what is inside: name, version, who made it, what it brings and whether it fits this headset. Nothing is installed yet.
3. Press **Install**. If you have that plugin already, your settings stay, and **Go back** or **Versions** brings the old one back.

Framey opens only the file you pick, and your ZIP stays where it is. For a plugin made for Framey, a project page on GitHub gives the newest state of the project, which may be newer than its last release. If it is not a plugin, or does not fit, Framey says why and changes nothing. Nobody has checked such a plugin for you, so only add one from somebody you trust.

**A plugin made for Decky Loader** goes the same way, and Framey sees by itself which kind it is.

- Before you press **Install**, the page also says what of it may not work here, whether it wants administrator rights, and whether the Decky Store has the same package. If it needs a program from elsewhere, press **Next** and read which one.
- From a project page, Framey takes the ZIP of the newest release, because only that is finished. If a release has several, you choose. If there is only the source, Framey says so.
- One that you have already is updated and keeps its settings. If the Decky Store knows the plugin, later versions come from there. Otherwise a newer file brings the newer version.
- If Decky support was never on, Framey gets it first. If you turned it off, the page asks you.

- **Who made it** is what the file says about itself. Anybody can write any name there. For a link, the title shows the address it comes from.
- **Replace** instead of **Update** means that the file is another plugin with the same internal name as one you have. It would take that plugin's place and get its settings. For a Decky plugin it means the same name from another maker.
- Some plugins are add-ons without a page. Framey says so, and another plugin uses them.

Good to know:

- The list comes from this project on GitHub and is refreshed when it is more than a day old. **Saved list** means you are seeing an older copy: press **Refresh** before installing. If the newest list cannot be read, you can install from the older copy for 30 days; the plugin itself still needs a connection. If **Refresh** cannot reach the list, the first Store page says **No connection**. You can still look at the plugins; installing has to wait until it is back.
- If GitHub refuses, or asks Framey to slow down, the Store waits before it asks again: 15 minutes, or as long as GitHub says, up to 7 days. **Refresh** cannot shorten that.
- A card shows the plugin's picture when it has one, and who made it. Pictures are loaded only for the cards you are looking at, and kept on the headset, 24 MB at most. In the Decky Store, open a plugin and press its picture to see it large.
- A plugin's page says when it last changed. **No longer looked after** means that its maker has closed the project on GitHub. It may simply be finished, or have moved, and you can still install it. An old date alone never means that. For a plugin from Framey's own list, its page under Plugins says so too. For Decky's plugins Framey recognises the project by the maker's and the plugin's name. Whenever it cannot be sure, it says nothing, for example when the maker has another project with that name that goes on.
- An installed plugin has **Remove** on its page in the Store as well, in the Decky Store too. It asks the same question as under **Plugins**, and then you are back on that page, where you can install it again. Only Fan Control comes back another way: through the Framey App on your computer, or **Add Fan Control** in **Framey setup** on the headset, if you have that.
- Being listed is not a safety check. It means the plugin is pinned to one exact copy, so what you install is what was listed.
- Hello and Starter are examples for people making plugins.
- **Fan Control** is part of Framey, but the Store cannot install it. It controls cooling and needs the headset's password once, so the [Framey App](https://github.com/chaosfox26/framey-app) installs it, from a signed release. On a headset where you installed Framey without a computer, that is **+** on Steam's bar, then **Framey setup**, then **Add Fan Control**.
- A plugin from the Store is updated from the list it came from, not from its project, whatever list the full Store shows at the moment. Its older versions, if the list keeps any, are under **Versions** on its page.
- A plugin is called tested on a Steam Frame only when somebody recorded a test of that exact version. Today there are no such records.
- **Search** forgives. Capitals, accents, spaces, dashes and points do not matter: `css loader`, `CSSLoader` and `css-loader` find the same. The words can stand in any order, and the beginning of a word is enough. One typing mistake in a word of five letters or more is fine, and two in one of nine or more. In the Store a maker's name finds their plugins too, if it is spelled right. What fits exactly stands first. If there is only something similar, the page says **Nothing here is called exactly that. Did you mean:** above it. Every search for plugins follows these rules: on the first Store page, in the full Store with all its lists, and for your own plugins in Plugin tools.
- **Sort**, the button with the two arrows, puts the list in another order: by name from A to Z or back, or by the newest or oldest change. Framey remembers your choice, and each card says what it is sorted by. The Decky Store counts its downloads, so there you can also see the most or least used first. Nobody counts them for Framey's own plugins, so that choice is not shown there. While you search, the best match comes first, unless you choose otherwise.
- **Search > More filters** opens the full Store, with categories, sorting and other lists. **All details** opens it too. Pick the plugin there to see its permissions and tags.

### Another list

The full Store can show another list than Framey's own. Open it with **Search > More filters**, then press **Filters**:

- **The test list:** choose **Source > Testing**. It also has plugins that are not finished yet, and they may not work. You do not need developer mode.
- **A list of your own:** press **Custom catalog URL**, type its address and press **Apply source**. The address has to begin with `https://` and be open to everybody on the internet. Anyone can make such a list, and Framey does not check what is on it. It cannot offer a plugin that has the ID or the name of one on Framey's own list, such as Battery Limit or Fan Control.

Your choice stays after a restart, and the title says which list you see, for example **Store: Testing**. To go back, press **Back to Framey's own list**. It stands on the list's own page, and under **Filters**. Where there is little room it says only **Framey's list**. If an address does not answer or has no plugin list, the page says so. The first Store page always shows Framey's own list, whatever you choose here.

**A plugin stays with its list.** Framey remembers which list each plugin came from and updates it only from there, so no other list can replace it. Under **Plugins**, the plugin's card names the list when it is not Framey's own. A plugin that you installed with an older Framey counts as one from Framey's own list; if it came from another one, remove it and install it again from there. If a list cannot be reached, its plugins stay as they are, and all others are updated as usual. To take a plugin from another list, open its page there, press **Remove** and install it from there.

Framey gives administrator rights only to plugins on its own list and on Decky's ordinary one, not to those from anybody else's list.

For plugins made for Decky Loader, see [Decky plugins](decky.md). The Decky Store has [the same choice of lists](decky.md#another-list-of-decky-plugins).

## Updates

**Plugins.** Press **Check for updates** at the bottom of the Plugins tab, then **Update 3**, or however many there are: one press updates all of them, wherever they came from. If one cannot be updated, the others still are, and the page says which one and why. Framey unpacks and checks the new version before it touches the old one. If the new one will not start, the old one is put back.

When Steam shows an error and Framey names a plugin for it, the card in Steam can bring the update too, see [When something goes wrong](#when-something-goes-wrong). For that, Framey looks once for a newer version of that plugin, unless you turned the daily look off. A frozen plugin stays as it is.

**Framey.** Go to **Settings > Updates**. The new version is tried before it replaces yours, then Framey restarts. Your Framey from before is kept, so you can go back to it. To read what is new, open **Versions and notes** there. To undo an update, choose **Roll back** on that page. If no copy of a newer version is kept, the page offers **Use Framey 1.0.1**, the version from before the new Framey. Your plugins and settings stay. Plugins made for the new Framey do not work there, nor does the page of the new Fan Control, so choose Stock in Fan Control first. Only the Framey App brings the new Framey back.

Framey looks for updates once a day, from the start. It only looks and tells you: nothing is installed until you press **Update**. The first look comes a few minutes after Framey started, and without internet Framey works the same. If you turned the look off before, or said no to it, it stays off.

Framey asks GitHub for the newest versions of itself and of your plugins, and sends nothing about you. As with every website, GitHub sees your internet address and what was asked for. Plugins from Decky's store are looked up at that store.

You can change this at any time in **Settings > Updates**:

- **Check every day** turns the look on or off. Off, Framey looks only when you ask.
- **Framey updates** and **Plugin updates** show a message when one is ready. They need the daily check. Everything found comes in one message, once for each version.
- A dot on Framey's button in Steam's bar and on its tile means something is ready. **Settings** shows how many. Turning the daily check off takes the dot away.
- Plugins from the Decky Store are looked up too, while Decky plugins are turned on. They are updated with the others.

**SteamOS and Steam.** Framey and your plugins are in your home folder, which a SteamOS update does not replace, so there is nothing to prepare or reinstall. If an update changes a part of Steam that Framey needs, Framey opens inside Steam where it can and says why. [After an update](steamos-updates.md) has the details.

One exception, for your headset's cooling: **Fan Control 1.0.2 or older** can leave the fan without control after a SteamOS update. Until you have a newer one, choose **Stock** in Fan Control before you update SteamOS. Version 1.0.3 is made to fix this. It passed with a pretend update and has not been through a real one.

**Test versions.** A test version of Framey has new things early, but it is tried less and can go wrong. To get them, turn on **Settings > Updates > Test versions** (on the second page), then check for updates. Turning it on or off installs nothing by itself, and your choice stays after an update. To go back, turn it off and check again: Framey offers the newest finished version, and asks first if that one is older than yours. Finished versions from before 1.0.2 cannot be put in this way; **Versions and notes** has the way back to those.

This is about Framey only. **Plugin test versions**, below it on the same page, does the same for plugins whose makers offer such versions. A plugin that went wrong goes back from its own list, with **Go back**.

**What is checked.** All downloads use `https`. A plugin from the Store must match the exact copy that was listed. An ordinary plugin update comes from the plugin's own GitHub project, and has no checksum to compare. Neither proves who made it. Only Fan Control's releases carry a signature that is checked. Framey's own updates do not.

## Settings

| Page | What is there |
|---|---|
| Updates | See above. |
| Decky plugins | Turns support for Decky plugins on or off. The first look at their list in the Store turns it on. See [Decky plugins](decky.md). |
| Advanced > Remote access | Whether computers in your network can sign in to this headset (SSH), which the Framey App needs. You can turn it on here. You turn it off in Steam, with **Enable Developer Mode**, which also ends remote desktop and Steam's other tools for developers. If something else turns it on, Framey says so when you next open its window. There is no message when it was turned on before you first opened Framey's window. |
| Advanced > Plugin tools | The detailed plugin list. |
| Advanced > Memory | **One plugin at a time.** Off, as many plugins keep their background part running as fit in memory. On, one runs and the others rest until you use them; that counts at once. A plugin that works from the start of the headset has a switch for that on its own page: press the plugin under **Plugins**, then **Works in the background**. |
| Advanced > Upkeep checks | Whether to look up if a plugin's project is still active. |
| Advanced > Start without plugins | See [When something goes wrong](#when-something-goes-wrong). |
| Advanced > Developer mode | More tools for people who make plugins. While it is on, **Developer tools** is right under it. It also lets every plugin use simple web links (http), where others on the way can read or change what comes through, and opens the Steam pages listed in its file to them. You do not need it to make a plugin. |
| Advanced > More settings | News about updates, and what the two switches do. |
| Help | Write a problem report, see Framey's status, or read and copy the **Logs**: what Framey and each plugin wrote down. |

**Upkeep** shows one of these for each plugin: Archived, Unmaintained (declared), Recent activity, No recent activity, or Unknown. It is information only. An old project is not necessarily an abandoned one, and Framey never blocks a plugin because of it.

## When something goes wrong

| Problem | Try |
|---|---|
| A plugin stopped | Open its card and press **Try again**. **Show the log** there says why it stopped. |
| A plugin misbehaves after an update | **Go back** on its page. If it is not there: **More > Versions**. |
| Everything is odd | **Settings > Help > Status**, then **Reload modules**. This restarts all plugins. |
| A card in Steam offers **Repair Framey** | Part of Framey is damaged, and the card says which. **Repair Framey** downloads the newest released Framey, which can be a different version from yours. **Use previous version** goes back to the copy you had, and **Use Framey 1.0.1** to the version from before the new Framey. Your plugins and settings are kept either way. |
| **Framey went back** is among your plugins | The one file that Framey's whole window needs was damaged, so Framey took the copy from before by itself. Your plugins and settings are kept. To get the newer Framey again, look for updates in **Settings**. If the page then comes back, that version has a fault: wait for the next one. |
| A card in Steam says **Steam ran into an error** | A plugin may be the cause, and the card names it when Framey can tell. **Update to 2.0.0**, or whichever number is the newest, is there when that plugin has a newer version. It says **Update it** when the maker changed files but not the number. Framey turns the plugin off at once, updates it and turns it on again. If the update fails, or the new version has a question for you, the plugin stays off and the card says why. The same files that were there when Steam broke are not offered again. **Turn off** and **Start without plugins** work without an update. When Framey cannot tell which plugin it is, **Find out which one** turns them off one after another and then on again: the one that brings the error back stays off, all others are on again at the end. If a plugin cannot be turned off, for example because the storage is full, **Remove it** takes the place of the update. |
| "Clock is off" when Framey opens | Framey turned that plugin off because of an error in Steam, and its update was not done: it failed, or Framey ended before, for example because the headset was switched off. The message says which, and comes back until you close it or use the plugin's switch. In the Plugins tab, open the plugin: **Turn on** is there, and **More** has **Update** and **Remove**. If the new version had already arrived, Framey turns the plugin on by itself. |
| "Clock was turned off" when Framey opens | Steam's page broke within two minutes after that plugin was turned on, installed or updated, so Framey turned it off and let all others go on. **It froze Steam** means that Framey saw it. **Steam's page broke soon after it started** is only a guess, and so is **The headset was switched off soon after it started**. To try it again, turn it on in the Plugins tab. If Steam's page breaks again, it is off again. |
| "Your plugins are off" when Framey opens | Steam's page broke three times soon after your plugins started, and nothing was new that could be the cause. Press **Start plugins** in the Plugins tab, or turn off the one you suspect first. |
| Framey does not react | Press its icon five times within ten seconds. A card in Steam then offers **Start without plugins**, because a plugin may be in the way. |
| Framey opened inside Steam, not in its own window | Framey says why. It tries its own window again by itself, when you press the icon later. |
| No icon on the bar | Wait a minute. If Steam's bar has changed, the icon moves to a free spot, or Framey opens inside Steam. Either way it says so. Otherwise restart the headset, then read the log, below. |
| "Framey's settings file is damaged" | Press **Fix it** in the Plugins tab. Plugins stay off until you do. The damaged file is kept beside the new one. |
| "Steam restarted its pages, so Framey opened again." | Nothing to do. If Steam's pages end again within ten minutes, Framey stays closed and its button says so. If it names a plugin, that plugin's page was open both times, which does not prove that it was the cause. Press the button to open Framey. |
| The window is gone after SteamVR restarted | It opens again by itself within a minute, if it was open before. Otherwise press the icon. |

**Starting without plugins** (safe mode) lets you turn off or remove the one that is in the way. In the window: **Settings > Advanced > Start without plugins**. Framey starts again and no plugin runs. The first screen then has the button **Start plugins** to go back.

If the window does not open at all, do the same over SSH or in a terminal. Delete the file and restart again to go back:

```sh
touch ~/.config/framey/safe
systemctl --user restart framey.service
```

**The logs.** **Settings > Help > Logs** shows what Framey and each of your plugins wrote down. A plugin that stopped also has the button **Show the log** on its card. The newest lines come first, mistakes are red and warnings are orange, and **Mistakes only** leaves out the rest. **Copy** takes the lines in the order they were written, with a first line that says which versions you have, so you can paste them for somebody who helps. If copying does not work, the text stands in a field, already selected.

Framey hides the private things it finds: names of home folders, passwords and keys, mail addresses, account numbers, and addresses in your home network. It cannot find everything, so look through the text before you send it. Copying sends nothing.

If the window does not open, this shows Framey's own log over SSH or in a terminal. Nothing is hidden there:

```sh
journalctl --user -u framey.service -n 100 --no-pager
```

**Reporting a problem.** Use **Settings > Help > Report a problem**, or **Report** on a plugin that failed. Framey writes a draft, and you can change anything in it. Nothing is sent until you send it on GitHub, where it is public. Send Framey problems here, not to Decky or a plugin's maker.

**If Framey is damaged.** On start it finishes or undoes an interrupted update, and brings back plugins that a cut-off install left in the older copy. If a file of its own is missing or damaged, it still starts, and the repair card names the file within a few seconds. Plugins are not blamed for it: their programs wait until Framey is repaired. If a complete older copy that really starts is there, it can go back to that by itself.

## Files Framey keeps

Your settings are in `~/.config/framey/`.

| File | Who writes it | What it is |
|---|---|---|
| `settings.json` | Framey | Which plugins are on, their order, which are pinned, your choices, and which plugins are still off after an update from the card in Steam |
| `plugins/<id>/` | The plugin | That plugin's settings |
| `catalog.json`, `decky-catalog.json` | Framey | Saved store lists |
| `maint.json` | Framey | Saved upkeep answers |
| `decky-runtime.json` | Framey | Whether Decky support is on |
| `loader.json` | You | Extra settings, below |
| `broke-steam.json` | Framey | Which versions of a plugin were there when Steam showed an error, so that the card does not offer the same files again |
| `card-search.json` | Framey | Which plugins are off only while Framey looks for the one behind an error in Steam. It is there only during that search |
| `developer` | You, or the switch | If this file exists, developer mode is on. It can be empty. Turned off in the window, a file with something in it is kept as `developer.off`. |
| `ran-a-minute` | Framey | Shows that the new Framey has worked here, so it never goes back to 1.0.1 by itself |
| `safe` | You, or the switch | If this file exists, Framey starts without plugins |

Elsewhere:

| Folder | What it is |
|---|---|
| `~/framey` | Framey, with plugins in `plugins/` |
| `~/framey.bak` | The Framey you had before the last update |
| `~/.local/share/framey/<id>` | A plugin's own files |
| `~/.local/state/framey/<id>` | A plugin's logs |
| `~/.local/state/framey/.store-pictures` | Pictures from the Store, 24 MB at most. You can delete it. |
| `~/.local/state/framey/.decky-icons` | The icons of your Decky plugins, one small picture each. You can delete it. |
| `~/.local/share/framey/runtimes/decky` | Decky support, once turned on |

**`loader.json`** is a JSON object such as `{"channel": "stable"}`. The window cannot change it, on purpose: a plugin in the same page could press the same button.

| Key | Values (first is the default) | What it does |
|---|---|---|
| `channel` | `"stable"`, `"prerelease"` | Which versions to offer, for plugins and for Framey. `"prerelease"` also needs developer mode. For Framey alone, use **Settings > Updates > Test versions**. |
| `file_roots` | `[]`, up to 8 folders | Extra folders plugins may offer in the file picker. They must be inside `/home/`, `/run/media/` or `/mnt/`, and not your whole home folder. |
| `trusted_input` | `"auto"`, `"off"`, `"require"` | Ignore presses made by scripts. `"auto"` starts after the first real press. |
| `isolation` | `false`, `true`, `"auto"` | Run Framey's page code apart from Steam's. Not checked on a headset. |
| `log_level` | `"debug"`, `"info"`, `"warning"`, `"error"` | The least important lines that plugins' logs keep. It is used from the next start of Framey. |

If a value here is wrong, Framey still starts, uses the usual value and says so on the Plugins page.

**Plugins on another disk.** Framey's plugins may be somewhere else as a whole. Move the folder `~/framey/plugins` there and put a link with the same name in its old place. The new place must not be inside `~/framey`: every update replaces that folder, so Framey does not update while your plugins are in it. Updates from Framey leave the link and the plugins alone. While the disk is away Framey still starts, and says where the folder should be. Connect the disk before you press **Install / Update** in the Framey App 1.0.1 or older: those versions lose the link while the disk is away. Your plugins are still on the disk then; make the link again.

## Install by hand

The Framey App is easier and can repair a broken install. But its **Install / Update** always brings the released Framey. Used after these steps, for example to add Fan Control, it replaces this version with that one.

By hand, on a headset with Developer Mode on:

1. Copy this repository's branch `experimental` to `~/framey`. When you update later, leave its `plugins` and `store` folders alone.
2. Create `~/.config/systemd/user/framey.service`:

```ini
[Unit]
Description=Framey

[Service]
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStartPre=-/bin/sh -c "if [ ! -e %h/framey/.git ] && ! python3 -c 'import ast,sys;sys.exit(not ast.parse(open(sys.argv[1]).read()).body)' %h/framey/framey.py 2>/dev/null; then s=%h/framey.next; for c in %h/framey.bak %h/framey.bak.prev; do if ! python3 -c 'import ast,sys;sys.exit(not ast.parse(open(sys.argv[1]).read()).body)' $$s/framey.py 2>/dev/null; then s=$$c; fi; done; if python3 -c 'import ast,sys;sys.exit(not ast.parse(open(sys.argv[1]).read()).body)' $$s/framey.py 2>/dev/null; then if [ -e %h/framey.broken ] || [ -L %h/framey.broken ]; then { k=$$(mktemp -d %h/framey.kept-XXXXXXXX) && mv %h/framey.broken $$k/; } || mv -T %h/framey.broken $$(mktemp -u %h/framey.kept-XXXXXXXX) || exit 1; fi; for k in plugins store; do if [ -e %h/framey/$$k ] || [ -L %h/framey/$$k ]; then [ -e $$s/$$k ] || [ -L $$s/$$k ] || mv %h/framey/$$k $$s/$$k; fi; done; if [ -e %h/framey ]; then mv %h/framey %h/framey.broken || exit 1; fi; mv $$s %h/framey; fi; fi"
ExecStart=/usr/bin/python3 %h/framey/framey.py
Restart=always
RestartSec=5
Nice=19
CPUSchedulingPolicy=idle
CPUWeight=1
MemoryHigh=128M
MemoryMax=150M
OOMPolicy=continue
KillMode=mixed
TimeoutStopSec=15

[Install]
WantedBy=default.target
```

3. Start it:

```sh
systemctl --user daemon-reload
systemctl --user enable --now framey.service
```

`%h` means your home folder. Leave it as it is. The long line that starts with `ExecStartPre` is one line. If Framey's main file is damaged, it puts the copy from before the last update back, with your plugins. The memory lines are a ceiling for Framey and all plugin backends together, not what it normally uses.

## Remove Framey

If Fan Control is installed, use the App's **Remove**. It puts back Steam's own cooling first, which the steps below do not.

By hand:

```sh
systemctl --user disable --now framey.service
python3 -I -B ~/framey/fy_admin.py leave
rm -r ~/.config/systemd/user/framey.service ~/framey
rm -rf ~/framey.bak ~/framey.bak.prev ~/framey.broken ~/framey.new ~/framey.next
rm -rf ~/.config/framey ~/.local/share/framey ~/.local/state/framey
```

The second line takes away the part for administrator rights, with every plugin that has such rights and the settings of those plugins. Without that part it does nothing. If it says that something went wrong, run it again before you delete the folders: afterwards only the App's **Remove** can do it.

The last line deletes the settings and files of all other plugins. Skip it to keep them.

Folders called `~/framey.kept-` and eight more characters are older copies that were set aside. Plugins can be in them, so look inside before you delete them.

## Privacy and safety

- **Plugins are trusted code.** A plugin can read your files and change what Steam shows. Framey keeps a crash in one plugin from stopping the others. That is not a sandbox, and it does not stop a harmful plugin.
- **Who Framey talks to.** GitHub, for the Store, updates and upkeep checks. Decky's public store, when you open it, and in the daily look for updates while Decky plugins are on and you have one from there. The pictures on Store cards come from the same places: GitHub (`raw.githubusercontent.com`) for Framey's list, and Decky's own file server (`cdn.tzatzikiweeb.moe`) for Decky's. When you open the page of a plugin from Decky's store or from another list, Framey asks GitHub whether its maker has closed the project. That question names the maker or the project. The answer is kept for a day, so within that day the same question is not asked again, unless 60 other makers or projects were asked about meanwhile. Without an answer, Framey asks again when you open such a page at least 15 minutes later, or after a restart. For Framey's own list it never asks. They see your IP address, that Framey asks, and which file was asked for, so also which cards you looked at. Nothing else is sent, and a picture is not asked for again while it is saved on the headset. Framey collects no statistics about you.
- **Reports and diagnostics** hide the private details Framey recognises. Read them before you share them.
- **Steam's debug port** (`127.0.0.1:8080`) is how Framey reaches Steam. Framey does not open it.

## Not checked yet

Automatic tests cover Framey's logic and its window in an ordinary browser. They cannot cover these on a real headset:

- Pressing everything with the Steam controllers, and reading it comfortably.
- `trusted_input` and `isolation` with real controller presses.
- The window returning when you press the icon after SteamVR restarted.
- The window returning by itself after Steam's pages, or the whole of Steam, restarted.
- The repair card, and Framey opening inside Steam after Steam has changed.
- Opening Framey over a running game, flat or VR. It is placed beside Steam's window, or above Steam's bar if SteamVR has no such window, never beside the game's own.
- Signed Fan Control updates from start to finish.
- Other SteamOS versions. Framey works through Steam's own pages, so a Steam update can break it.
