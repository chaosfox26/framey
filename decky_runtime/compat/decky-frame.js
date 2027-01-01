/* The iframe a plugin's page is drawn in, and its size. Mostly the plugin also runs in there; from a room inside
 * Steam it only draws there. open(panel, …) -> its window; remove() takes it away with everything that watches it. */
const createFrameyDeckyFrame = function ({ title, onLayout }) {
	let gone = false;
	const watching = [];
	let frame, realm, container, ownerWindow, availableHeight, own;
	const open = (panel, graphRoot, streamRoot, doorRoot) => {
		container = panel;
		frame = container.ownerDocument.createElement("iframe");
		frame.title = title;
		ownerWindow = container.ownerDocument.defaultView;
		const sizingAncestors = [];
		for (let node = container.parentElement; node && sizingAncestors.length < 32; node = node.parentElement)
			sizingAncestors.push(node);
		availableHeight = () => {
			const bounds = container.getBoundingClientRect(),
				css = ownerWindow.getComputedStyle(container);
			const padding = (parseFloat(css.paddingTop) || 0) + (parseFloat(css.paddingBottom) || 0);
			let height =
				Number(css.flexGrow) > 0
					? ownerWindow.innerHeight - bounds.top
					: container.clientHeight || ownerWindow.innerHeight - bounds.top;
			height = Math.min(height, ownerWindow.innerHeight - bounds.top);
			for (const ancestor of sizingAncestors) {
				const style = ownerWindow.getComputedStyle(ancestor);
				if (!/(auto|scroll|hidden|clip)/.test(style.overflowY)) continue;
				const rect = ancestor.getBoundingClientRect();
				height = Math.min(
					height,
					rect.top + ancestor.clientTop + ancestor.clientHeight - bounds.top - (parseFloat(style.paddingBottom) || 0),
				);
			}
			return Math.max(1, height - padding);
		};
		frame.style.cssText =
			"display:block;width:100%;height:" + availableHeight() + "px;min-height:0;border:0;color-scheme:dark";
		container.append(frame);
		realm = frame.contentWindow;
		own = { MutationObserver: realm.MutationObserver, ResizeObserver: realm.ResizeObserver }; // Before a plugin has them.
		const doc = realm.document;
		const streams = streamRoot ? " " + streamRoot : "";
		doc.open();
		doc.write(
			"<!doctype html><html><head><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-eval' blob:" +
				(graphRoot ? " " + graphRoot : "") +
				"; style-src 'unsafe-inline'" +
				streams +
				"; img-src data: blob:" +
				streams +
				"; media-src data: blob:" +
				streams +
				"; font-src data:" +
				streams +
				"; connect-src data:" +
				streams +
				(doorRoot ? " " + doorRoot : "") +
				"; base-uri 'none'; form-action 'none'\"><style>html{height:100%;overflow:auto;scrollbar-color:#738b9e #0e141b}body{min-height:100%;margin:0;background:#0e141b;color:#e6edf4;font:14px system-ui}button,input,select,textarea{font:inherit;accent-color:#66c0f4}button,select,textarea,input:not([type=checkbox]){padding:8px;border:1px solid #526477;border-radius:4px;background:#1b2838;color:inherit}button{cursor:pointer}header{display:flex;align-items:center;padding:8px 12px 0}header>*{flex:1}header:not(:has(button,input,select,a[href],[role=button])){display:none}header button{min-width:44px!important;min-height:40px!important}:root[data-fy-by=keys] :focus:not(:focus-visible){outline:3px solid #9b6fe0;outline-offset:-3px}.fy-decky-section{padding:12px}.fy-decky-section h2{font-size:16px}.fy-decky-row{margin:8px 0}.fy-decky-field{display:flex;align-items:center;flex-wrap:wrap;justify-content:space-between;gap:10px;margin:10px 0}.fy-decky-field small{flex-basis:100%;color:#b5c0cb}.fy-decky-slider{display:flex;align-items:center;gap:8px;margin-left:auto}.fy-decky-slider input{flex:none}.fy-decky-value{text-align:right;font-variant-numeric:tabular-nums}.fy-decky-value::before{content:attr(data-room);display:block;height:0;overflow:hidden;visibility:hidden}.fy-decky-scroll{overflow:auto}.fy-decky-ModalRoot{display:flex;flex-direction:column;flex:1;min-height:0;max-height:100%}.fy-decky-DialogHeader{font-size:21px;font-weight:bold;margin:0 0 12px;flex:none}.fy-decky-DialogSubHeader{font-size:18px;font-weight:bold;margin:8px 0}.fy-decky-DialogBodyText{white-space:pre-wrap;margin:8px 0;flex:none}.fy-decky-DialogBody{margin:12px 0;min-height:0;overflow:auto;flex:1}.fy-decky-DialogFooter{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px;flex:none}.fy-decky-DialogControlsSection{display:flex;flex-direction:column;gap:8px}.fy-decky-DialogControlsSectionHeader{font-weight:bold}dialog[data-framey-plugin-dialog]::backdrop{background:rgba(0,0,0,.65)}.fy-decky-spinner{animation:fy-decky-spin .9s linear infinite;vertical-align:middle;flex-shrink:0}@keyframes fy-decky-spin{to{transform:rotate(360deg)}}@media(prefers-reduced-motion:reduce){.fy-decky-spinner{animation:none}}</style></head><body><header></header><main></main></body></html>",
		);
		doc.close();
		return realm;
	};
	const watchLayout = () => {
		const doc = realm.document;
		const measureLayout = () => {
			if (gone) return;
			const scrolling = doc.scrollingElement || doc.documentElement;
			const viewportHeight = doc.documentElement.clientHeight,
				viewportWidth = doc.documentElement.clientWidth;
			const contentHeight = scrolling.scrollHeight,
				contentWidth = scrolling.scrollWidth;
			const overflow = contentHeight > viewportHeight + 1 || contentWidth > viewportWidth + 1;
			const next = {
				overflow,
				mode: overflow ? "scroll" : "fit",
				viewportHeight,
				contentHeight,
				viewportWidth,
				contentWidth,
			};
			onLayout(next);
		};
		const contentObserver = new own.MutationObserver(measureLayout);
		watching.push(contentObserver);
		contentObserver.observe(doc.body, { subtree: true, childList: true, characterData: true, attributes: true });
		if (ownerWindow.ResizeObserver) {
			const resize = new ownerWindow.ResizeObserver(() => {
				if (gone) return;
				const height = availableHeight() + "px";
				if (frame.style.height !== height) frame.style.height = height;
				measureLayout();
			});
			resize.observe(container);
			watching.push(resize);
		}
		if (own.ResizeObserver) {
			const contentResize = new own.ResizeObserver(measureLayout);
			watching.push(contentResize);
			contentResize.observe(doc.body);
		}
		measureLayout();
	};
	const remove = () => {
		gone = true;
		for (const observer of watching.splice(0)) observer.disconnect();
		frame?.remove();
	};
	return Object.freeze({ open, watchLayout, remove });
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyFrame };
