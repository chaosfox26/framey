/* What a plugin has drawn on its page, while nobody looks at the page. A plugin that says `alwaysRender` counts on it:
 * what was typed, pressed and scrolled is there again, and its page goes on working. The drawing rests in the plugin's
 * own hidden frame, where the browser neither lays it out nor paints it. It is moved, not copied, so React goes on
 * with it.
 *
 * rest(page)  -> takes the drawing out of the page that closes. False: the plugin has emptied the page, nothing is kept
 * bring(page) -> puts it into the page that opened. False: there is none, so it has to be drawn.
 * drop()      -> forgets it */
const createFrameyKeptPage = function (home) {
	let main = null,
		scrolled = [];
	const drop = () => {
		main?.remove();
		main = null;
		scrolled = [];
	};
	return Object.freeze({
		rest(page) {
			drop();
			if (page.hasFocus?.()) page.activeElement?.blur?.(); // Many plugins save a field when it is left.
			main = page.querySelector("main");
			if (!main) return false;
			/* An element that moves to another page forgets how far it was scrolled. */
			scrolled = [page.scrollingElement, ...main.querySelectorAll("*")]
				.filter(it => it && (it.scrollTop || it.scrollLeft))
				.map(it => ({ it: it === page.scrollingElement ? null : it, top: it.scrollTop, left: it.scrollLeft }));
			home.body.append(main);
			return true;
		},
		bring(page) {
			if (!main) return false;
			page.querySelector("main").replaceWith(main);
			for (const { it, top, left } of scrolled)
				(it ?? page.scrollingElement).scrollTo({ top, left, behavior: "instant" });
			main = null;
			scrolled = [];
			return true;
		},
		drop,
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyKeptPage };
