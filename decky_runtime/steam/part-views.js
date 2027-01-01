/* The shelf on which one plugin's searches look for Steam's inner parts. Framey fills it, and nothing else is ever shown
 * to them: a search is the plugin's own function and can keep all it sees. So never put anything of Steam's here, only
 * texts, and objects made for this plugin in its own window. On it:
 *   the names of Steam's styles, read from Steam's installed files, and the numbers of its sounds
 *   sounds: plays one of Steam's own, and nothing else
 *   page:   tells the address of the page that Steam shows, and each new one
 *   sleep:  tells when the headset goes to sleep and wakes. It cannot bring that about, nor hold it up.
 *   reaction: tells when a value changes that the plugin can read anyway, through its views (steam-data.js)
 *   the menu of a game: an empty class. What a plugin changes on it, is changed on Steam's own (steam-menus.js)
 *   the picture of a button: empty. Some plugins stop at their start without it. With it they start, what they add there
 *           does not appear, and the report calls it missing. The menu is called that too, until Steam's can be changed.
 * What these are called in Steam stands in layout-table.json.
 *
 * A plugin can replace the methods of its own window. So nothing here calls one of the plugin's lists by a method: that
 * would hand over a function of Framey's, and through it Steam's window.
 *
 * styles()        -> the lists of style names: objects of the plugin's own window, in an array that is not for the plugin
 * parts()         -> two lists: the parts of which Steam has what they need now, and the empty ones
 * instead(found)  -> the line for the report, if what a search found is an empty one. came(line): now it is there after all
 * ready(name)     -> the list that Decky hands out under this name, or undefined
 * wanted(test)    -> what a search that found nothing was for: "Steam: in plain words [the plugin's own word]"
 * lacks(sign, word) -> the same for one word, in the plain words that belong to the sign
 * release()       -> the room ends: nobody is told anything any more, and what the plugin kept does nothing
 * refused(name) hears what a part was asked for and does not do.
 * blank()       is the room's own: a new empty function, made by the room's first script and so in its window */
const createFrameyPartViews = function ({
	room,
	table,
	lists,
	layout,
	blank,
	lend = fn => fn,
	refused = () => {},
	menus,
	came = () => {},
}) {
	/* Before the plugin can put something else there. */
	const { parse } = room.JSON;
	const RoomError = room.Error,
		{ then } = room.Promise.prototype;
	const forms = { function: room.Function.prototype, object: room.Object.prototype };
	let client = room.SteamClient; // Already a view (steam-data.js), which ends its listeners with the room.
	const UNKNOWN = "a part of Steam that Framey does not know";
	const { words = {}, styles: signs = {} } = table;
	let copies = null;

	/* The plugin's own objects, in a list that it never sees. */
	function styles() {
		if (copies) return copies;
		const all = parse(lists) ?? [];
		copies = [];
		for (let n = 0; n < all.length; n++) copies[n] = all[n];
		return copies;
	}
	const plain = says => Object.keys(words).find(text => words[text].some(says)) ?? UNKNOWN;
	const line = (text, word) =>
		"Steam: " + text + (typeof word === "string" && word ? " [" + word.slice(0, 60) + "]" : "");

	/* Names that say nothing about the part. */
	const COMMON = [
		"default",
		"prototype",
		"toString",
		"length",
		"constructor",
		"then",
		"__esModule",
		"$$typeof",
		"part",
	];
	/* Looks like a part of Steam and is empty. It writes down what it is asked for. */
	function empty(asked, inside) {
		const note = name => {
			if (typeof name === "string" && !COMMON.includes(name)) asked.push(name);
		};
		return new Proxy(Object.assign(Object.create(null), inside && { part: inside }), {
			has(target, name) {
				note(name);
				return name in target;
			},
			get(target, name) {
				note(name);
				return target[name] ?? (["default", "prototype"].includes(name) ? inside : undefined);
			},
		});
	}
	function wanted(test) {
		const asked = [];
		let code = "";
		try {
			code = Function.prototype.toString.call(test);
			test(empty(asked, empty(asked)));
		} catch {}
		const known = Object.values(words).flat();
		const word = known.find(it => asked.includes(it)) ?? known.find(it => code.includes(it));
		return line(
			plain(it => it === word),
			word ?? asked[0],
		);
	}

	/* ---------- the parts ---------- */

	/* The one gate that every part goes through: own(thing) makes it as if the plugin's own window had made it, so that no
	 * way leads from it to Steam's. That holds for each function in it, whatever it does inside:
	 *   an error becomes one of the room's own, without a word of Steam's in it
	 *   an answer, or a thing inside, is let out only if it is plain or was made here with own() too. */
	const mine = new WeakSet();
	const isPlain = it => it === null || (typeof it !== "object" && typeof it !== "function");
	function safe(fn) {
		/* A method, because it has a "this" and no prototype of its own. */
		const { [fn.name]: gate } = {
			[fn.name](...given) {
				let answer;
				try {
					answer = fn.apply(this, given);
				} catch {
					throw new RoomError("Framey: this part of Steam did not work");
				}
				if (isPlain(answer) || mine.has(answer)) return answer;
				unheard(answer);
				return undefined;
			},
		};
		Object.defineProperty(gate, "length", { value: fn.length });
		mine.add(gate);
		return Object.setPrototypeOf(gate, forms.function);
	}
	function own(thing) {
		for (const [name, about] of Object.entries(Object.getOwnPropertyDescriptors(thing))) {
			if (typeof about.value === "function" && !mine.has(about.value)) about.value = safe(about.value);
			else if (!isPlain(about.value) && !mine.has(about.value)) about.value = undefined;
			if (about.get) about.get = safe(about.get);
			Object.defineProperty(thing, name, about);
		}
		mine.add(thing);
		return Object.setPrototypeOf(thing, forms.object);
	}
	/* Plugins know a function of Steam's by words in its text. */
	const speaks = (fn, words) => Object.assign(fn, own({ toString: () => words }));
	/* A promise that is refused and that nobody takes would count as an error of Steam's page, or as the plugin's. */
	const { nothing } = own({ nothing() {} });
	const unheard = answer => {
		try {
			Reflect.apply(then, answer, [undefined, nothing]); // Not then.call: that would be the plugin's own "call".
		} catch {} // No promise.
	};
	/* Steam's part, unless the room has ended or this Steam has none. */
	const steams = name => (layout ? layout.now(name).value : undefined);
	const quietly = fn => {
		try {
			unheard(fn());
		} catch {} // Steam's own mistake.
	};
	const SOUND = /^(?:https:\/\/steamloopback\.host)?\/?sounds\/([\w-]{1,80}\.(?:wav|m4a))$/;
	const makeSounds = () => {
		const audio = own({
			PlayNavSound(number) {
				if (typeof number === "number" && table.sounds?.[number]) quietly(() => steams("sounds")?.PlayNavSound(number));
			},
			AudioPlaybackManager: own({
				/* What Steam answers leads to its own things, so the plugin gets no answer. */
				PlayAudioURL(address) {
					const file = typeof address === "string" && SOUND.exec(address)?.[1];
					if (file) quietly(() => steams("sounds")?.AudioPlaybackManager.PlayAudioURL("/sounds/" + file));
					else refused("Steam's sounds: a sound that is not Steam's own");
				},
			}),
		});
		return own({ GamepadUIAudio: audio });
	};
	const ears = new Set();
	const address = pathname => own({ pathname: pathname ?? "" });
	const makePage = () => {
		const way = own({
			get location() {
				return address(layout?.place());
			},
			listen(fn) {
				if (!layout || typeof fn !== "function") return own({ stop() {} }).stop;
				const tell = lend(fn),
					stop = layout.onTurn(at => tell(address(at)));
				ears.add(stop);
				return own({
					stop() {
						if (ears.delete(stop)) stop();
					},
				}).stop;
			},
		});
		return own({ m_history: way });
	};
	/* What Steam gave to end a listener with, or nothing: then the plugin goes on, and the report says so. */
	const taken = (what, begin, endOf = it => it) => {
		let given;
		try {
			given = begin();
			if (typeof endOf(given) === "function") return given;
		} catch {}
		unheard(given);
		refused(what + ": Steam did not take the listener");
		return undefined;
	};
	/* The view of Steam's program tells it already, once for each sleep, to plugins that ask there. */
	const telling = call => fn => {
		if (!client || typeof fn !== "function") return own({ unregister() {} });
		/* Without the plugin's answer: Steam could take one for "wait". */
		const tell = Object.setPrototypeOf(() => void fn(), forms.function); // Never handed out, so not through own().
		const heard = taken(
			"sleep and wake",
			() => client.System[call](tell),
			it => it?.unregister,
		);
		return own({ unregister: () => quietly(() => heard?.unregister()) });
	};
	const NEWS = "news of changes in Steam's values",
		LIMIT = 50; // times in a row that one function may fail. Then its listener is ended.
	const LEFT_OUT = ["onError", "scheduler", "compareStructural", "requiresObservable"];
	/* What Steam's own hands to a plugin's functions leads to everything it watches, so they get a small one of Framey's. */
	const reaction = (look, tell, options) => {
		const start = steams("reaction");
		if (!start || typeof look !== "function" || typeof tell !== "function") return own({ stop() {} }).stop;
		const { equals, delay, fireImmediately, signal } = options ?? {};
		if (signal?.aborted) return own({ stop() {} }).stop;
		for (const name of LEFT_OUT) if (options?.[name] !== undefined) refused(NEWS + ": the option " + name);
		let end = null,
			over = false,
			last, // what the plugin read when that last worked
			unread = false;
		/* Lent like the plugin's own, so its mistakes are noted as its own. `failed` hears of them first. */
		const counted = (fn, failed = () => {}) => {
			let often = 0;
			const run = (...given) => {
				try {
					const back = fn(...given);
					often = 0;
					return back;
				} catch (error) {
					failed();
					if (++often === LIMIT) {
						refused(NEWS + ": a listener that only failed was ended");
						stop();
					}
					throw error;
				}
			};
			return lend(Object.setPrototypeOf(run, forms.function));
		};
		const ask = counted(look, () => {
				unread = true;
			}),
			say = counted(tell),
			same = typeof equals === "function" && counted(equals);
		/* A reading that failed is no change: Steam gets the last one that worked. */
		const read = () => {
			unread = false;
			const now = ask(it);
			if (!unread) last = now;
			return last;
		};
		const { stop } = own({
			stop() {
				over = true;
				ears.delete(stop);
				quietly(() => end?.());
				end = null;
				last = undefined;
			},
		});
		const it = own({ dispose: stop });
		ears.add(stop);
		const how = {
			fireImmediately: fireImmediately === true,
			...(typeof delay === "number" && { delay }),
			...(same && { equals: (one, other) => same(one, other) }),
		};
		signal?.addEventListener?.("abort", stop);
		end = taken(NEWS, () =>
			start(
				() => (over ? undefined : read()),
				(now, before) => void (over || unread || say(now, before, it)),
				how,
			),
		);
		if (over) stop();
		return stop;
	};
	const makeReaction = () => speaks(own({ reaction }).reaction, "fireImmediately requiresObservable");
	const makeSleep = () =>
		own({
			RegisterForNotifyRequestSuspend: telling("RegisterForOnSuspendRequest"),
			RegisterForNotifyResumeFromSuspend: telling("RegisterForOnResumeFromSuspend"),
		});
	const made = new Map();
	const makers = [
		["sounds", "sounds", makeSounds],
		["page", "main-window", makePage],
		["sleep", "sleep", makeSleep],
		["reaction", "reaction", makeReaction],
	];
	const empties = new Map(),
		MENU = "LibraryContextMenu";
	let waiting = null; // Takes back that this plugin waits for Steam's menus.
	/* The class and the function that draws it, by which plugins look for it. */
	function makeEmpty() {
		const kind = (more = {}) => {
			/* Not through the gate, because "new" has to work on it. So it is made in the room's window: whatever a plugin
			 * makes in its name leads there, and not to Steam's. */
			const part = blank();
			mine.add(part);
			part.prototype = own({ constructor: part, render: () => null, ...more });
			return part;
		};
		const Menu = kind({ AddToNewCollection: nothing, AddToFavorites: nothing, BuildManageSubmenu: nothing });
		const { DrawMenu, DrawButton, Button } = own({
			DrawMenu: () => own({ type: Menu, props: own({}) }),
			DrawButton: () => own({ type: Button, props: own({}) }),
			Button: () => null,
		});
		speaks(DrawMenu, "().LibraryContextMenu createElement navigator:");
		speaks(DrawButton, ".HomeMenu button: className: .className");
		const menu = own({ DrawMenu, Menu });
		const button = own({ DrawButton });
		menus?.stand(Menu.prototype);
		for (const it of [menu, DrawMenu, Menu, Menu.prototype]) empties.set(it, MENU);
		for (const it of [button, DrawButton]) empties.set(it, "HomeMenu");
		return [menu, button];
	}
	/* A Steam without these calls: then they come from the system (steam-data.js). */
	const sleeps = () =>
		!!table.parts?.sleep &&
		["RegisterForOnSuspendRequest", "RegisterForOnResumeFromSuspend"].every(call => call in (client?.System ?? {}));
	function parts() {
		if (!layout) return [];
		const all = {};
		for (const [name, needs, make] of makers) {
			const { answer } = layout.now(needs);
			/* Only for its page can a plugin wait: the layout hangs its ear on Steam's window when that comes. */
			if (answer !== "found" && !(name === "page" && answer === "not loaded yet") && !(name === "sleep" && sleeps()))
				continue;
			if (!made.has(name)) made.set(name, make());
			all[name] = made.get(name);
		}
		if (table.sounds) {
			if (!made.has("numbers")) {
				const both = Object.fromEntries(
					table.sounds.flatMap((name, number) => [
						[name, number],
						[number, name],
					]),
				);
				made.set("numbers", own(parse(JSON.stringify(both))));
			}
			all.numbers = made.get("numbers");
		}
		if (!made.has("empty")) made.set("empty", makeEmpty());
		return [own(all), ...made.get("empty")];
	}

	return Object.freeze({
		styles,
		parts,
		instead(found) {
			const word = empties.get(found);
			if (!word || (word === MENU && menus?.there())) return undefined;
			const says = line(
				plain(it => it === word),
				word,
			);
			if (word === MENU) waiting ??= menus?.whenThere(() => came(says));
			return says;
		},
		ready(name) {
			const fit = styles().filter(list => list[signs[name]] !== undefined);
			return fit.length === 1 ? fit[0] : undefined;
		},
		wanted,
		lacks: (name, word) =>
			line(
				plain(it => it === (signs[name] ?? word)),
				word,
			),
		release() {
			for (const stop of ears) quietly(stop); // One that fails does not keep the others.
			ears.clear();
			waiting?.();
			empties.clear();
			layout = client = null;
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyPartViews };
