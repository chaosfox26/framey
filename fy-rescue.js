(function (options) {
	"use strict"; // A function another script has put in the page cannot look back from here at the options and the key.
	const ID = "framey-rescue";
	const old = document.getElementById(ID);
	if (options.close) {
		if (old) old.remove();
		delete window.FYRescueLater;
		return;
	}
	if (options.status) {
		if (old) old.querySelector('[data-part="status"]').textContent = options.status;
		return;
	}
	/* The same card stays as it is. Drawn again, it would take its functions anew, after others could replace them.
	   A card without a line to the service has no mark, so the next drawing replaces it. */
	if (window.FYRescueLater === options.problem || (old && old.dataset.mark === options.mark)) return;
	if (old) old.remove();

	/* The line to the service, taken now, so that a later replacement hears nothing until the card is drawn again. A
	   script in the page can cause that, by removing the card. Only a script world of its own would prevent it. */
	const fyCall = window.fyCall;
	/* Which presses count, by the same rule as __trusted in inject.js. That file may be the damaged one, so the rule is
	   here too, and a test holds the two together. The card comes late, so it asks the browser about earlier presses. */
	let seen = !!(navigator.userActivation && navigator.userActivation.hasBeenActive);
	const mark = event => {
		if (event.isTrusted === true) seen = true;
	};
	["click", "keydown", "pointerdown"].forEach(type => window.addEventListener(type, mark, true));
	const trusted = event =>
		options.trusted === "off" || (options.trusted === "auto" && !seen) || event.isTrusted === true;

	/* fy_rescue.py looks for each text that is given to T in this file and sends what it knows in the chosen language. All others stay
	   English, and so does the whole card when the part of Framey that knows the language is the damaged one. */
	const WORDS = options.words || {};
	const T = (text, gaps = {}) => (WORDS[text] || text).replace(/\{(\w+)\}/g, (gap, name) => gaps[name] ?? gap);
	const add = (parent, tag, text, css) => {
		const node = document.createElement(tag);
		node.textContent = text;
		node.style.cssText = css;
		parent.appendChild(node);
		return node;
	};
	const FONT = '"Noto Sans",system-ui,sans-serif'; // As in inject.js, which may be the damaged file.
	const WRITING = "font:400 16px/1.45 " + FONT + ";color:#dfe3f0;";
	const BUTTON =
		"font:600 16px/1 " +
		FONT +
		";min-height:52px;padding:0 22px;border-radius:14px;cursor:pointer;margin:0 10px 10px 0;";
	const FILLED = BUTTON + "border:0;background:#5585ff;color:#fff;";
	const QUIET = BUTTON + "border:1px solid #39405c;background:transparent;color:#dfe3f0;";

	const card = document.createElement("div");
	card.id = ID;
	card.dataset.mark = typeof fyCall === "function" ? options.mark : "";
	card.setAttribute("role", "alertdialog");
	const steam = options.steam; // An error of Steam's own, and perhaps the plugin that is named for it.
	const title = steam ? steam.title : options.doubt ? T("Framey does not react?") : T("Framey needs a repair");
	card.setAttribute("aria-label", title);
	card.style.cssText =
		"position:fixed;transform:translateX(-50%);z-index:2147483647;width:520px;box-sizing:border-box;border-radius:22px;background:#0e0e1c;border:1px solid #39405c;" +
		WRITING;
	add(card, "div", title, "font:600 20px/1.3 " + FONT + ";color:#fff;margin:0 0 8px;");
	add(
		card,
		"div",
		options.doubt
			? options.problem
			: options.problem +
					" " +
					T("Your plugins and settings are safe. Repairing downloads the newest Framey from GitHub."),
		"margin:0 0 18px;",
	);
	const buttons = add(card, "div", "", "");
	const question = add(card, "div", "", "display:none");
	question.dataset.part = "question"; // fy_steam_error.py asks whether it is open, and lets the card stay as it is.
	const status = add(card, "div", "", "margin:4px 0 0;color:#aab2cc;");
	status.dataset.part = "status";
	status.setAttribute("role", "status");

	const alone = T("Framey is not connected yet. Try again in a few seconds.");
	/* The message is put together by hand: JSON.stringify can be replaced, and it runs any toJSON in the page. */
	const offer = (
		row,
		name,
		css,
		method,
		arg,
		text,
		counts = trusted,
		refused = T("Nothing was started. If you did press the button, use the Framey App to repair Framey."),
	) =>
		add(row, "button", name, css).addEventListener("click", event => {
			const say = words => void (status.textContent = words);
			if (!counts(event)) return say(refused);
			if (typeof fyCall !== "function") return say(alone);
			fyCall(
				'{"gen":"rescue","id":1,"plugin":"_core","method":"' +
					method +
					'","arg":' +
					arg +
					',"t":"' +
					options.token +
					'"}',
			);
			status.textContent = text;
		});
	/* Only a person may do these, so a press made by a script never counts, not even before the first real one. */
	const byHand = (row, name, css, method, arg, text) =>
		offer(
			row,
			name,
			css,
			method,
			arg,
			text,
			event => options.trusted === "off" || event.isTrusted === true,
			T("Nothing was started. If you did press the button, press it once more."),
		);
	const plain = css =>
		byHand(buttons, T("Start without plugins"), css, "start_plain", "true", T("Framey starts again, without plugins."));
	/* A question has buttons of its own, made now and only shown later: a press must not make new ones with functions
	   that another script may have replaced since. */
	const ask = words => {
		buttons.style.display = words ? "none" : "";
		question.style.display = words ? "" : "none";
		status.textContent = words;
	};
	const cancel = () => add(question, "button", T("Cancel"), QUIET).addEventListener("click", () => ask(""));
	const later = (name, css) =>
		add(buttons, "button", name, css).addEventListener("click", event => {
			/* Framey's own window has this card too. So Done and Later go to the service, which closes it in both and
			   knows when to ask again. This page alone remembers it about damage, or without a line to the service. */
			if (options.doubt && options.trusted !== "off" && event.isTrusted !== true)
				return void (status.textContent = T("Press it once more."));
			const method = steam && steam.over ? "card_done" : "card_later";
			if (options.doubt && typeof fyCall === "function")
				fyCall(
					'{"gen":"rescue","id":1,"plugin":"_core","method":"' + method + '","arg":null,"t":"' + options.token + '"}',
				);
			else window.FYRescueLater = options.problem;
			card.remove();
		});
	/* Inside Framey's window while one is open: the page behind it is larger than what a person sees. That window comes from
	   inject.js and its helpers, which may be the damaged part, and its small menu has no room. Then the card stands at the
	   lower edge of the page. */
	const EDGE = { left: "50%", bottom: "min(96px,8vh)", maxWidth: "92vw" },
		ROOM = "24px 24px 16px";
	Object.assign(card.style, EDGE, { padding: ROOM });
	const place = () => {
		const panel = document.querySelector("body>.fy-panel"),
			seen = panel && panel.getBoundingClientRect(),
			onPage = seen && seen.left >= 0 && seen.top >= 0 && seen.right <= innerWidth && seen.bottom <= innerHeight,
			inside = onPage && seen.width > 400 && seen.height > 300;
		/* A long answer below the buttons can make it as tall as the smallest window, or taller where letters are wide. */
		const { style } = card;
		style.padding = ROOM;
		if (inside && card.offsetHeight > seen.height) style.padding = "10px 24px 6px";
		const gap = inside && Math.max(0, Math.min(12, (seen.height - card.offsetHeight) / 2));
		const within = () => ({
			left: seen.left + seen.width / 2 + "px",
			bottom: Math.max(0, innerHeight - seen.bottom) + gap + "px",
			maxWidth: seen.width - 24 + "px",
		});
		Object.assign(card.style, inside ? within() : EDGE);
		return panel;
	};
	/* The window may open, close, grow or be made anew under the card. Nothing asks for that: the browser tells. */
	const follow = home => {
		let watched = null;
		const sizes = new ResizeObserver(place),
			parts = new MutationObserver(() => look());
		const look = () => {
			const panel = card.isConnected && place();
			if (!card.isConnected) {
				parts.disconnect();
				window.removeEventListener("resize", place);
			}
			if (panel === watched) return;
			sizes.disconnect();
			watched = panel;
			if (panel) [panel, card].forEach(it => sizes.observe(it));
		};
		window.addEventListener("resize", place);
		parts.observe(home, { childList: true });
		look();
	};
	const show = () => {
		const home = document.body || document.documentElement;
		home.appendChild(card);
		place();
		if (window.ResizeObserver && window.MutationObserver) follow(home);
	};
	if (steam && steam.busy) {
		later(T("Hide"), QUIET); // The service brings the card back when it is done.
		return show();
	}
	if (steam) {
		const named = steam.name && !["off", "removed"].includes(steam.done);
		/* A newer version of that plugin: its number, or "" while nobody has looked. */
		const newer = typeof steam.update === "string";
		const update = css => {
			const name = steam.update ? T("Update to {version}", { version: steam.update }) : T("Update it");
			byHand(buttons, name, css, "suspect_update", "null", T("Turning it off, then updating it."));
		};
		if (newer && !steam.over) update(FILLED);
		if (steam.over) later(T("Done"), FILLED);
		else {
			const first = newer ? QUIET : FILLED;
			if (named) byHand(buttons, T("Turn off {name}", steam), first, "suspect_off", "null", T("Turning it off."));
			else if (steam.search)
				byHand(buttons, T("Find out which one"), first, "suspect_search", "null", T("Looking for it."));
			else if (options.plain && steam.done !== "looked") plain(first);
			/* After an update that failed it would read as if it tried the update again. That button is there too. */
			if (!newer || !steam.done) byHand(buttons, T("Try again"), QUIET, "steam_again", "null", T("Trying again."));
		}
		if (newer && steam.over) update(QUIET);
		/* Beside an update there is no room for it in a small window. It comes once the plugin is off. */
		if (steam.name && steam.done !== "removed" && !(newer && !steam.done)) {
			/* The name is in the question. On this button too, a long one would make the card too tall for a small window. */
			const remove = () => ask(T("Remove {name}? Its settings are kept.", steam));
			add(buttons, "button", T("Remove it"), QUIET).addEventListener("click", remove);
			byHand(question, T("Remove"), QUIET, "suspect_remove", "null", T("Removing it."));
			cancel();
		}
		if ((named || steam.search) && !steam.over && options.plain) plain(QUIET);
		if (!steam.over) later(T("Later"), QUIET);
		return show();
	}
	if (options.doubt && options.plain) plain(FILLED);
	const GOING = T("Going back. Framey restarts by itself when it is done.");
	offer(
		buttons,
		T("Repair Framey"),
		options.doubt && options.plain ? QUIET : FILLED,
		"loader_update",
		'{"repair":true,"confirm":true}',
		T("Repairing. Framey restarts by itself when it is done."),
	);
	if (options.previous && !options.doubt)
		offer(buttons, T("Use previous version"), QUIET, "loader_roll", "null", GOING);
	else if (options.first && !options.doubt) {
		const old = { v: options.first };
		const sure = T(
			"In Framey {v} your plugins and settings stay. It has no safe mode: plugins kept off that way run again. Plugins for the new Framey do not work there, nor does the page of the new Fan Control: the fan keeps the profile it has. Only the Framey App brings the new Framey back.",
			old,
		);
		add(buttons, "button", T("Use Framey {v}", old), QUIET).addEventListener("click", () => ask(sure));
		offer(question, T("Go back"), QUIET, "loader_first", "null", GOING);
		cancel();
	}
	if (options.plain && !options.doubt) plain(QUIET);
	later(T("Later"), QUIET);
	show();
});
