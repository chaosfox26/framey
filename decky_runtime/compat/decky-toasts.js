/* Turns a plugin's toast into a Framey notification and routes its buttons back. */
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
	name = String(api.id ?? ""),
}) {
	const BLOCKS = new Set(
			(
				"div p ul ol li section header footer article main aside nav pre blockquote " +
				"table tr td th dl dt dd h1 h2 h3 h4 h5 h6"
			).split(" "),
		),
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
			const plain = typeof type === "string" || type === React.Fragment,
				known = Object.keys(props).every(key => ["children", "onClick", "href"].includes(key));
			// A part of the plugin's own, a style, or an address, for example.
			if (!plain || !known || ref != null || (props.href != null && props.href !== "#")) leaveOut();
			if (type === "br") return "\n";
			if (type === "style" || type === "script") return leaveOut();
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
	const toastNotices = new Set();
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
			if (message.onClick != null && !open) missing("notifications.onClick");
			if (toastNotices.size >= 16) throw new Error("Notification limit reached");
			const content = readMessage(message.body, open ? 2 : 3);
			if (!content.complete) missing("notifications.body");
			const { words: body, handlers } = content;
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
			if (message.logo != null) missing("notifications.logo");
			const notice = { handlers, handle: null };
			const payload = {
				title,
				body,
				actions: [...handlers].map(([id, handler]) => ({ id, label: handler.label })),
				onaction: async id => {
					if (isDisposed() || !toastNotices.has(notice) || !handlers.has(id)) return;
					const handler = handlers.get(id);
					retireToast(notice);
					// Native buttons supply an action ID, not a rendered body DOM node.
					// This inert event supports the reviewed persist/target callback shape.
					const target = { outerHTML: "", onClick: handler.callback };
					const event = {
						type: "click",
						target,
						currentTarget: target,
						persist() {},
						preventDefault() {},
						stopPropagation() {},
					};
					try {
						await handler.callback(event);
					} catch (error) {
						recordError(error);
					}
				},
				onclose: () => retireToast(notice),
			};
			if (message.duration != null) payload.duration = message.duration;
			active();
			if (toastNotices.size >= 16) throw new Error("Notification limit reached");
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
