/* Turns a plugin's toast into a message, and routes its presses back. In Framey's window it is one of Framey's own, and
 * stands in Steam's list too, as Decky's does; while that window is closed, it comes from Steam alone. For a plugin inside
 * Steam (`inSteam`), api.notify is Steam's. `paint(drawing)` makes a picture of the logo. */
const createFrameyDeckyToasts = function ({
	api,
	view,
	active,
	isDisposed,
	missing,
	unsupported,
	own,
	safely,
	recordError,
	paint,
	inSteam = false,
	name = String(api.id ?? ""),
}) {
	const BLOCKS = new Set(
			(
				"div p ul ol li section header footer article main aside nav pre blockquote " +
				"table tr td th dl dt dd h1 h2 h3 h4 h5 h6"
			).split(" "),
		),
		PICTURES = new Set(["img", "svg", "canvas", "video", "input", "select", "textarea"]),
		LARGE = 200000, // Letters. One call takes 256 K (fy_access.py), and the words must arrive. So it is painted small.
		OWN_FILE = /^http:\/\/127\.0\.0\.1:\d+\/[a-f0-9]{64}\/plugins\/[^?#]+$/i, // As in decky-icon.js, which paints it.
		EDGE = "\v", // Where a block begins or ends, which is a new line only between two texts.
		PART = "\f"; // The same for a part of the plugin's own, which is a space only between two of them.
	const tidy = words =>
		words
			.replace(/(?<=\S)\f{2,}(?=\S)/g, " ")
			.replaceAll(PART, "")
			.replace(/^\v+|\v+$/g, "")
			.replace(/\v+/g, "\n");
	/* The words of a title or a body, and a button for each press in it: { words, handlers, complete }.
	 * Nothing of the plugin's runs here: of a part of its own, only the text and buttons it was given are read.
	 * What cannot be shown is left out, and no address is opened: a message never stops the plugin. */
	function readMessage(value, maxActions) {
		const React = view()?.React,
			handlers = new Map(),
			seen = new Set();
		let nodes = 0,
			complete = true;
		function leaveOut() {
			complete = false;
			return "";
		}
		function text(value, depth, collect) {
			if (depth > 12 || ++nodes > 128) return leaveOut();
			if (value == null) return "";
			if (typeof value === "boolean") return depth === 0 ? String(value) : "";
			if (typeof value === "string" || typeof value === "number") return String(value).slice(0, 400);
			if (typeof value !== "object") return leaveOut();
			if (seen.has(value)) return leaveOut();
			seen.add(value);
			try {
				if (Array.isArray(value))
					return value
						.map(child => text(child, depth + 1, collect))
						.join("")
						.slice(0, 400);
				if (!React?.isValidElement(value)) return leaveOut();
				return elementText(value, depth, collect);
			} catch {
				return leaveOut(); // A property that cannot be read.
			} finally {
				seen.delete(value);
			}
		}
		function elementText({ type, props, ref }, depth, collect) {
			const plain = typeof type === "string" || type === React.Fragment;
			if (type === "br") return "\n";
			if (type === "style" || type === "script") return "";
			// A part of the plugin's own, a picture, code, or an address. How it looks is no loss: every word is there.
			if (!plain || PICTURES.has(type) || props.dangerouslySetInnerHTML || (props.href != null && props.href !== "#"))
				leaveOut();
			const action = typeof props.onClick === "function" && !props.disabled,
				button = type === "a" || type === "button",
				before = handlers.size;
			const label = text(props.children, depth + 1, collect && !(action && button));
			if (action) {
				if (!collect || handlers.size !== before || handlers.size >= maxActions || !label.trim()) leaveOut();
				else
					handlers.set("decky-action-" + handlers.size, {
						label: tidy(label).slice(0, 40),
						callback: props.onClick,
					});
			}
			const edge = plain ? (BLOCKS.has(type) ? EDGE : "") : PART;
			return label && edge + label + edge;
		}
		return { words: tidy(text(value, 0, true)), handlers, complete };
	}
	/* Decky's logo is a drawing or a picture of the plugin's own, also a file that Framey serves on this headset. No other
	 * address is asked, as a stranger's server would learn who has the plugin. Without one, the message has the plugin's
	 * icon or none, and all its words. */
	async function picture(drawing) {
		try {
			const source = drawing?.type === "img" && String(drawing.props.src);
			const small = !source || source.length < LARGE;
			const file = source && OWN_FILE.test(source);
			const made =
				source && small && !file
					? /^data:image\/(png|jpeg|webp);base64,/.test(source) && source
					: await paint?.(drawing);
			return made || undefined;
		} catch {
			return undefined;
		}
	}
	/* How Steam's own message comes. It stays in Steam's list, so somebody may press it long after it was shown. */
	function forSteam({ duration, playSound, sound, showToast }, open) {
		const how = {};
		if (duration > 0) how.duration = Number(duration);
		if (showToast === false) how.popup = false;
		if (playSound === false) how.sound = false;
		else if (Number.isInteger(sound) && sound > 0 && sound < 64) how.sound = sound;
		if (open) how.onPress = () => isDisposed() || open();
		return how;
	}
	/* The window has shown it or not, so whether Steam took it as well stops nothing. The person can turn that off. */
	async function intoSteam(message, drawing) {
		try {
			const made = await drawing;
			if (!isDisposed()) await api.steam.notify(made ? { ...message, picture: made } : message);
		} catch {}
	}
	const toastNotices = new Set();
	let onlyInSteam = 0; // Below zero, so that it is no other message's number.
	const retireToast = notice => {
		if (!toastNotices.delete(notice)) return false;
		notice.handlers.clear();
		return true;
	};
	own(() => {
		for (const notice of [...toastNotices]) {
			retireToast(notice);
			safely(() => notice.handle?.dismiss());
		}
	});
	const toaster = {
		toast: message => {
			active();
			if (typeof api.notify !== "function") return unsupported("notifications");
			if (!message || typeof message !== "object" || Array.isArray(message))
				throw new TypeError("Toast message required");
			const open = typeof message.onClick === "function" ? message.onClick : null;
			if (toastNotices.size >= 16) throw new Error("Notification limit reached");
			const content = readMessage(message.body, open ? 2 : 3);
			if (!content.complete) missing("notifications.body");
			const { handlers } = content;
			const under = readMessage(message.subtext, 0);
			if (!under.complete) missing("notifications.subtext");
			const body = [content.words, under.words].filter(words => words.trim()).join("\n");
			let title;
			try {
				title = message.title ?? "";
				if (Array.isArray(title) || view()?.React.isValidElement(title)) {
					const read = readMessage(title, 0);
					if (!read.complete) missing("notifications.title");
					title = read.words;
				}
				title = String(title);
			} catch {
				missing("notifications.title");
				title = "";
			}
			if (!title.trim() && !body.trim()) title = name; // Without any text, Framey would show nothing at all.
			if (open) handlers.set("decky-open", { label: "Open", callback: open });
			const notice = { handlers, handle: null };
			const run = async callback => {
				// Native buttons supply an action ID, not a rendered body DOM node.
				// This inert event supports the reviewed persist/target callback shape.
				const target = { outerHTML: "", onClick: callback };
				const event = {
					type: "click",
					target,
					currentTarget: target,
					persist() {},
					preventDefault() {},
					stopPropagation() {},
				};
				try {
					await callback(event);
				} catch (error) {
					recordError(error);
				}
			};
			const payload = {
				title,
				body,
				actions: [...handlers].map(([id, handler]) => ({ id, label: handler.label })),
				onaction: async id => {
					if (isDisposed() || !toastNotices.has(notice) || !handlers.has(id)) return;
					const handler = handlers.get(id);
					retireToast(notice);
					await run(handler.callback);
				},
				onclose: () => retireToast(notice),
			};
			const given = message.logo ?? message.icon,
				drawing = given == null ? undefined : Promise.resolve(given).then(picture),
				how = forSteam(message, open && (() => run(open))),
				hasButtons = handlers.size > (open ? 1 : 0),
				listed = !inSteam && typeof api.steam?.notify === "function",
				closed = listed && api.visible === false; // Nobody would see it in Framey's window.
			if (drawing) payload.picture = drawing;
			if (inSteam) {
				if (hasButtons) missing("notifications.buttons");
				Object.assign(payload, how);
			} else if (closed && hasButtons)
				payload.duration = 0; // Steam's has no buttons, so they wait here.
			else if (message.duration != null) payload.duration = message.duration;
			active();
			if (toastNotices.size >= 16) throw new Error("Notification limit reached");
			/* Whoever has seen it in the window finds it in Steam's list, and no second one pops up. */
			if (listed)
				intoSteam({ title, body, ...how, ...(closed ? {} : { popup: false, sound: false, seen: true }) }, drawing);
			if (closed && !hasButtons) return Object.freeze({ id: --onlyInSteam, dismiss() {} });
			toastNotices.add(notice);
			try {
				notice.handle = api.notify(payload);
				if (!notice.handle || typeof notice.handle.dismiss !== "function")
					throw new TypeError("Notifier must return dismiss handle");
				if (notice.handle.id === 0) retireToast(notice);
				if (isDisposed()) notice.handle.dismiss();
			} catch (error) {
				retireToast(notice);
				throw error;
			}
			return Object.freeze({
				id: notice.handle.id,
				dismiss() {
					if (retireToast(notice)) notice.handle.dismiss();
				},
			});
		},
	};
	return toaster;
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyToasts };
