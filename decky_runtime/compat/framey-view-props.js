/* What a drawn element gets from a plugin: its attributes, its style, its value and what it listens to.
 * One part of Framey's own renderer (framey-view.js), written by us. It keeps nothing but which elements listen.
 * `together` runs what an event starts, so that all it changes is drawn once.
 */
const createFrameyViewProps = function (together) {
	"use strict";
	const svgNames = {
		className: "class",
		htmlFor: "for",
		tabIndex: "tabindex",
		xlinkHref: "xlink:href",
		xmlnsXlink: "xmlns:xlink",
	};
	const unitless = new Set([
		"opacity",
		"zIndex",
		"fontWeight",
		"lineHeight",
		"flex",
		"flexGrow",
		"flexShrink",
		"order",
		"zoom",
		"strokeWidth",
		"fillOpacity",
		"strokeOpacity",
		"gridRow",
		"gridColumn",
		"scale",
		"aspectRatio",
		"columnCount",
		"columns",
		"gridArea",
		"gridColumnEnd",
		"gridColumnStart",
		"gridRowEnd",
		"gridRowStart",
		"animationIterationCount",
		"orphans",
		"widows",
		"tabSize",
		"stopOpacity",
		"strokeMiterlimit",
		"WebkitLineClamp",
		"WebkitBoxFlex",
	]);
	/* In these a word says yes or no, and an empty one says neither. */
	const inWords = new Set(["draggable", "spellCheck", "contentEditable"]);
	const eventName = (name, node) => {
		let event = name
			.slice(2)
			.replace(/Capture$/, "")
			.toLowerCase();
		if (event === "doubleclick") event = "dblclick";
		// With React a box hears of the fields inside it, too.
		if (event === "focus") event = "focusin";
		if (event === "blur") event = "focusout";
		if (
			event === "change" &&
			(node.tagName === "TEXTAREA" || (node.tagName === "INPUT" && !["checkbox", "radio", "file"].includes(node.type)))
		)
			event = "input";
		return event;
	};
	const heard = new WeakMap();
	function prop(inst, name, value, oldValue) {
		const node = inst.dom;
		if (["children", "key", "ref", "suppressHydrationWarning", "suppressContentEditableWarning"].includes(name)) return;
		if (/^on[A-Z]/.test(name)) {
			const old = inst.listeners[name];
			if (old) {
				node.removeEventListener(old.event, old.fn, old.capture);
				delete inst.listeners[name];
			}
			if (typeof value === "function") {
				const capture = name.endsWith("Capture"),
					event = eventName(name, node);
				const fn = ev => {
					if (!ev.nativeEvent) ev.nativeEvent = ev;
					if (!ev.persist) ev.persist = () => {};
					together(inst.root, () => value(ev));
				};
				inst.listeners[name] = { capture, event, fn };
				node.addEventListener(event, fn, capture);
				heard.set(node, inst.listeners);
			}
			return;
		}
		if (name === "style") {
			if (typeof value === "string") {
				node.style.cssText = value;
				return;
			}
			if (typeof oldValue === "string") node.style.cssText = "";
			for (const key of Object.keys({ ...(typeof oldValue === "object" ? oldValue : {}), ...value })) {
				const v = value && value[key];
				const text =
					v == null || v === false
						? ""
						: typeof v === "number" && v !== 0 && !unitless.has(key) && !key.startsWith("--")
							? v + "px"
							: String(v);
				if (key.startsWith("--")) node.style.setProperty(key, text);
				else node.style[key] = text;
			}
			return;
		}
		if (name === "dangerouslySetInnerHTML") {
			if (value && value.__html != null && (!oldValue || value.__html !== oldValue.__html))
				node.innerHTML = value.__html;
			else if (!value && oldValue) node.textContent = "";
			return;
		}
		if (name === "value" && node.tagName === "OPTION") {
			node.value = value ?? ""; // Without it an option counts as what it says.
			return;
		}
		if (name === "value" || name === "checked" || name === "selected" || name === "muted") {
			const next = value == null ? (name === "value" ? "" : false) : value;
			const same = node[name] === next || (name === "value" && node[name] === String(next));
			// A list with nothing chosen says "" as well, like one with an empty choice.
			if (!same || (node.tagName === "SELECT" && next === "")) node[name] = next;
			return;
		}
		if (name === "defaultValue" || name === "defaultChecked") {
			// The browser shows it for as long as nobody has typed or pressed there.
			const next = value ?? (name === "defaultValue" ? "" : false);
			if (value !== oldValue && (value != null || oldValue != null) && node.tagName !== "SELECT") node[name] = next;
			return;
		}
		let attr = svgNames[name] || name;
		if (
			inst.svg &&
			!svgNames[name] &&
			![
				"viewBox",
				"preserveAspectRatio",
				"gradientUnits",
				"gradientTransform",
				"markerWidth",
				"markerHeight",
				"refX",
				"refY",
				"patternUnits",
				"patternContentUnits",
				"patternTransform",
				"textLength",
				"lengthAdjust",
				"attributeName",
				"baseFrequency",
				"keyTimes",
				"keySplines",
				"keyPoints",
			].includes(name)
		)
			attr = name.replace(/[A-Z]/g, c => "-" + c.toLowerCase());
		const isWord = attr.startsWith("aria-") || attr.startsWith("data-") || inWords.has(name);
		if (value == null || (value === false && !isWord)) node.removeAttribute(attr);
		else if (typeof value !== "function" && typeof value !== "object")
			node.setAttribute(attr, value === true && !isWord ? "" : String(value));
	}
	function updateProps(inst, old, props) {
		// Type affects which native event represents onChange.
		if (old.type !== props.type && "type" in props) prop(inst, "type", props.type, old.type);
		for (const name of Object.keys({ ...old, ...props })) {
			if (
				!Object.is(old[name], props[name]) ||
				name === "value" ||
				name === "checked" ||
				((name === "onChange" || name === "onChangeCapture") && old.type !== props.type)
			)
				prop(inst, name, props[name], old[name]);
		}
	}
	/* The events a drawn element listens to, by the names the plugin used. */
	const listensTo = node => Object.keys(heard.get(node) ?? {});
	return { prop, updateProps, listensTo };
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyViewProps };
