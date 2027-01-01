# Get your plugin into the Store

You made something for the Steam Frame. Thank you! Here is how other people can find it.

**Not open yet.** The Store belongs to the version in development. Nothing can be listed before that version is released.

**In short:** put your plugin on GitHub and send us the link. We do the rest.

Framey is made by one person with a few helpers, and we read every plugin ourselves. So **it can take a few weeks** until you hear from us. If it has been longer, please write again. That helps us, and it is not rude.

You do not need the Store to share a plugin. Give people the link to its page on GitHub: in Framey, **Store > File or link** installs it from there. The Store makes it easier to find and to update.

## What you do

### 1. Put it on GitHub

You need a free [GitHub account](https://github.com/signup). Do this on a computer.

1. Make a [new public repository](https://github.com/new). Under **License**, choose one from the list. Any usual open licence is fine.
2. There, press **Add file > Upload files**, and drag everything that is in your plugin's folder into the page.

Your plugin's folder on the headset is `~/framey/plugins/` and its id, for example `~/framey/plugins/my-lamp`. Before you have pressed **It's ready**, it is `~/framey/plugins/TEST/my-lamp`. To get it onto your computer, use this command there. It asks for the password you set in the headset's Developer settings; [more about the address](developer-quickstart.md#3-put-it-on-the-headset).

```sh
scp -r steamos@frame:framey/plugins/my-lamp .
```

What you upload is public, so look through your files first. GitHub may show your email address with it, unless **Keep my email addresses private** is on in your GitHub settings. The settings of your plugin are kept elsewhere and are not among them.

### 2. Tell us

Open [**List my plugin**](https://github.com/chaosfox26/framey/issues/new?template=list-my-plugin.yml). It asks three things: the link, what your plugin does, and what you have tried.

That is all. We read the name and the version from your `plugin.json`, run the checker, and write the entry for the Store. A plugin that began with **Make a plugin** already has a `plugin.json` that fits. Two things are worth a look: a name of its own, because no two plugins in the Store can have the same `id`, and [a picture](plugins.md#icon), if you like.

**You want to know beforehand?** [The checker](plugins.md#check-and-pack-a-plugin) finds common mistakes on your computer in a moment.

## What we do

Somebody from Framey reads the code and starts the plugin, with made-up data. [This is the list we go through](review-a-plugin.md), and [this is what was found in the listed ones](looked-at.md). In short:

- **Does it do what it says?** And does it leave the rest of the headset alone?
- **Is it honest?** If it sends something to the internet, the person using it should know.
- **Is it light?** All plugins share 120 MB with Framey, so small is kind to the others.
- **Does it tidy up?** When it is turned off, nothing of it should go on running.

Then we answer in your request, with one of three things: **yes**, **yes, once this small thing is changed**, or **not now, and here is why**. If we can mend something small, we offer you the change.

Your card shows the name of your GitHub account and what you wrote about the plugin. It says "Tested on Steam Frame" only when somebody has run exactly this version in a headset and [written down what they saw](review-a-plugin.md#a-test-report). That can be you. People see it after their next update of Framey.

### Let Framey write it

Anybody who tried a plugin can tell how it went, and Framey fills in the tedious part. Pick the plugin, press **More** (the dots) and then **How did it go?**. Add a line of your own if you like, press **It works**, **Partly** or **It doesn't**, and read the finished text. It is in English, so that every maker can read it. It has the five lines of [a test report](review-a-plugin.md#a-test-report), and below them what a maker would ask first:

- **In my words:** the line you wrote, if you did.
- **Came from:** the list or the link, with the exact commit or package.
- **Decky support:** whether it is on, and whether this plugin uses it.
- **Administrator rights:** whether the switch is on, for a plugin that has one.
- **Other plugins that are on:** how many. Their names only if you say so, and never the name of one that came from a file.
- **Last errors:** up to three different ones of this plugin, or none if you leave them out.

**Nothing is sent by itself.** Framey says where the report goes before you begin: to our page on GitHub for a plugin from the Store or from Decky's, and to its maker's page for one that you installed from a link. **Open on GitHub** opens that page with the text in it, and you send it there. For any other plugin, **Copy** the text and pass it on. If Copy does not work, the text stands in a field, already selected.

Framey leaves out folders, addresses, serial numbers, accounts, and the names of the games on your headset where it recognises them. A game with an everyday name, such as "Home", is left out only where it is written as a name, because otherwise every sentence would have holes. Framey cannot know every name, so do read the text first.

**Being listed does not mean "safe".** It means that somebody has read this version. We can miss things.

## Administrator rights

A plugin that needs them can be listed too. Its card says so in orange before anybody installs it, and a switch on it turns them on. It is off at first. [How to make such a plugin](plugins.md#administrator-rights). We read its code with particular care, so it may take longer.

## What we cannot list

We want to say yes. These are the cases where we cannot, and what may help:

| We cannot list | Because | What may help |
|---|---|---|
| Code nobody can read: scrambled, or a program without its source | We would be asking people to trust something we have not seen | Add the source and how it is built |
| A plugin that fetches new code by itself | People would run something other than what was read | Put the code into the plugin, or declare it as a [helper program](plugins.md#companions) |
| Sending data about a person without asking | It is theirs | Ask first, and say what is sent |
| Other people's work without their yes | It is theirs too | Name them, and follow their licence |
| A repository that is too large | The Store fetches all of it: up to 20 MB, 2000 files, and 5 MB for one file | Keep large pictures and films somewhere else |
| Plugins made to harm somebody, or to cheat other players | | |

If you think we got it wrong, tell us. We have been wrong before.

## A new version

1. Raise `version` in `plugin.json`, for example from `1.0.0` to `1.1.0`.
2. Put the changed files on GitHub, the same way as the first time: **Add file > Upload files**. Files of the same name are replaced.
3. Write in your request "1.1.0 is out", and what is new, in a sentence or two. This works also when the request is closed.

We read only what changed. Until then, people who got your plugin from the Store keep the version they have. Framey keeps a copy of it when they update, so they can go back, and the list keeps your older versions for whoever needs one.

**Does your new version mend something serious?** Say so in the first line, and we look at it first. If a listed version does harm, tell us: we can take it out of the list without waiting for a new one. Whoever has it already keeps it until they remove it.

## If you stop

That is all right. Things you give away for free owe nobody anything.

- **Tell us, if you can.** We write on the card that nobody looks after it any more. People can go on using it.
- **Please leave the repository there.** The Store fetches your plugin from it. Without it, nobody new can install the plugin.
- **If somebody wants to carry it on,** we ask you first. If we do not hear from you within 30 days, we list their copy instead. Your name stays on it.
- **If it stops working,** we take it out of the list and say why in your request. Whoever has it keeps it.
- **You want it gone?** Say so, and we take it out of the list. Copies that people already have stay with them.
