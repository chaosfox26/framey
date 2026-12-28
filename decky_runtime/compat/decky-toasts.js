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
}) {
	// Translate a bounded host-element body to text and native action buttons.
	// No component, HTML, URL, or callback executes during collection.
	function collectToastBody(value, maxActions) {
		const handlers = new Map(),
			seen = new Set();
		let nodes = 0;
		function text(value, depth = 0, collect = true) {
			if (depth > 12 || ++nodes > 128) throw new TypeError("Toast body limit exceeded");
			if (value == null) return "";
			if (typeof value === "boolean") return depth === 0 ? String(value) : "";
			if (typeof value === "string" || typeof value === "number") return String(value).slice(0, 400);
			if (typeof value !== "object") throw new TypeError("Unsupported toast body");
			if (seen.has(value)) throw new TypeError("Toast body is cyclic");
			seen.add(value);
			try {
				if (Array.isArray(value))
					return value
						.map(child => text(child, depth + 1, collect))
						.join("")
						.slice(0, 400);
				if (!view()?.React.isValidElement(value) || value.ref != null || typeof value.type !== "string")
					throw new TypeError("Unsupported toast element");
				if (!["a", "button", "span", "div", "p", "strong", "b", "em", "i", "br"].includes(value.type))
					throw new TypeError("Unsupported toast element tag");
				for (const key of Object.keys(value.props))
					if (!["children", "onClick", "href"].includes(key)) throw new TypeError("Unsupported toast element property");
				if (value.props.href != null && (value.type !== "a" || value.props.href !== "#"))
					throw new TypeError("Unsupported toast navigation");
				if (value.props.onClick != null && typeof value.props.onClick !== "function")
					throw new TypeError("Invalid toast action callback");
				const action = typeof value.props.onClick === "function";
				if (action && !["a", "button"].includes(value.type)) throw new TypeError("Unsupported toast action tag");
				if (value.type === "br") return "\n";
				const label = text(value.props.children, depth + 1, collect && !action);
				if (action) {
					if (!collect) throw new TypeError("Unsupported nested toast action");
					if (handlers.size >= maxActions) throw new TypeError("Native notifications allow three actions");
					if (!label.trim()) throw new TypeError("Toast action label required");
					handlers.set("decky-action-" + handlers.size, { label: label.slice(0, 40), callback: value.props.onClick });
				}
				return label;
			} finally {
				seen.delete(value);
			}
		}
		return { body: text(value), handlers };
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
			if (message.onClick != null && typeof message.onClick !== "function")
				throw new TypeError("Invalid toast click callback");
			if (toastNotices.size >= 16) throw new Error("Notification limit reached");
			let collected;
			try {
				collected = collectToastBody(message.body, message.onClick ? 2 : 3);
			} catch (error) {
				missing("notifications.body");
				throw error;
			}
			const { body, handlers } = collected;
			if (message.onClick) handlers.set("decky-open", { label: "Open", callback: message.onClick });
			if (message.logo != null) missing("notifications.logo");
			const notice = { handlers, handle: null };
			const payload = {
				title: String(message.title ?? ""),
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
