/* A screen of the plugin's own on top of its page, with whatever it draws there. Fetched by fy-ui.js when one is first
   opened. It follows the rules of a question: Back is always there, and a plugin that opens it again and again is left. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css = `
.fy-ly-body.fy-sn{overflow:auto;scrollbar-width:thin;scrollbar-color:#6a6a86 transparent;overflow-wrap:anywhere}
.fy-sn>div>*+*{margin-top:10px}`;

	/* Resolves to what the plugin closes it with, or to null however else it ends. */
	const screen = (o, t) => {
		const title = t.txt(o.title),
			layer = t.part("layer");
		if (!title) t.wrong("title needs a name for the screen, in a few words.");
		if (typeof o.render !== "function") t.wrong("needs render(box, close), a function that draws what is on it.");
		const { page, from } = layer.here(t, title, "Open it while it is.");
		return new Promise(resolve => {
			let answer = null;
			const shown = layer.open(from, title, { page, onclose: () => resolve(answer) }, t);
			const close = (given = null) => {
				answer = given instanceof Event ? null : given; // As with onclick: close.
				shown.close(true);
			};
			shown.body.classList.add("fy-sn");
			const draw = () => {
				t.drawPart({ label: title, render: box => o.render(box, close) }, x => shown.body.replaceChildren(x), {
					role: "",
					again: draw,
				});
				/* The first control may still be on its way. Until then the keys are at Back. */
				shown.back.focus();
				t.ui.focus(shown.body.querySelector(".fy-w[aria-busy=true],[tabindex='0'],input,textarea"));
			};
			draw();
		});
	};
	core.controls.add("screen", { css, screen });
})();
