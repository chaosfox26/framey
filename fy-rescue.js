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

	const add = (parent, tag, text, css) => {
		const node = document.createElement(tag);
		node.textContent = text;
		node.style.cssText = css;
		parent.appendChild(node);
		return node;
	};
	const FONT = "font:400 16px/1.45 sans-serif;color:#dfe3f0;";
	const BUTTON =
		"font:600 16px/1 sans-serif;min-height:52px;padding:0 22px;border-radius:14px;cursor:pointer;margin:0 10px 10px 0;";
	const FILLED = BUTTON + "border:0;background:#5585ff;color:#fff;";
	const QUIET = BUTTON + "border:1px solid #39405c;background:transparent;color:#dfe3f0;";

	const card = document.createElement("div");
	card.id = ID;
	card.dataset.mark = typeof fyCall === "function" ? options.mark : "";
	card.setAttribute("role", "alertdialog");
	const steam = options.steam; // An error of Steam's own, and perhaps the plugin that is named for it.
	const title = steam ? steam.title : options.doubt ? "Framey does not react?" : "Framey needs a repair";
	card.setAttribute("aria-label", title);
	card.style.cssText =
		"position:fixed;left:50%;bottom:min(96px,8vh);transform:translateX(-50%);z-index:2147483647;width:520px;max-width:92vw;box-sizing:border-box;padding:24px;border-radius:22px;background:#0e0e1c;border:1px solid #39405c;" +
		FONT;
	add(card, "div", title, "font:600 20px/1.3 sans-serif;color:#fff;margin:0 0 8px;");
	add(
		card,
		"div",
		options.doubt
			? options.problem
			: options.problem + " Your plugins and settings are safe. Repairing downloads the newest Framey from GitHub.",
		"margin:0 0 18px;",
	);
	const buttons = add(card, "div", "", "");
	const question = add(card, "div", "", "display:none");
	const status = add(card, "div", "", "margin:14px 0 0;color:#aab2cc;");
	status.dataset.part = "status";
	status.setAttribute("role", "status");

	/* The message is put together by hand: JSON.stringify can be replaced, and it runs any toJSON in the page. */
	const offer = (
		row,
		name,
		css,
		method,
		arg,
		text,
		counts = trusted,
		refused = "use the Framey App to repair Framey.",
	) =>
		add(row, "button", name, css).addEventListener("click", event => {
			const say = words => void (status.textContent = words);
			if (!counts(event)) return say("Nothing was started. If you did press the button, " + refused);
			if (typeof fyCall !== "function") return say("Framey is not connected yet. Try again in a few seconds.");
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
			"press it once more.",
		);
	const plain = css =>
		byHand(buttons, "Start without plugins", css, "start_plain", "true", "Framey starts again, without plugins.");
	/* A question has buttons of its own, made now and only shown later: a press must not make new ones with functions
	   that another script may have replaced since. */
	const ask = words => {
		buttons.style.display = words ? "none" : "";
		question.style.display = words ? "" : "none";
		status.textContent = words;
	};
	const cancel = () => add(question, "button", "Cancel", QUIET).addEventListener("click", () => ask(""));
	const later = (name, css) =>
		add(buttons, "button", name, css).addEventListener("click", () => {
			window.FYRescueLater = options.problem;
			card.remove();
		});
	const show = () => void (document.body || document.documentElement).appendChild(card);
	if (steam) {
		const named = steam.name && !steam.done;
		if (steam.over) later("Done", FILLED);
		else {
			if (named) byHand(buttons, "Turn off " + steam.name, FILLED, "suspect_off", "null", "Turning it off.");
			else if (options.plain) plain(FILLED);
			byHand(buttons, "Try again", QUIET, "steam_again", "null", "Trying again.");
		}
		if (steam.name && steam.done !== "removed") {
			/* The name is in the question. On this button too, a long one would make the card too tall for a small window. */
			const remove = () => ask("Remove " + steam.name + "? Its settings are kept.");
			add(buttons, "button", "Remove it", QUIET).addEventListener("click", remove);
			byHand(question, "Remove", QUIET, "suspect_remove", "null", "Removing it.");
			cancel();
		}
		if (named && options.plain) plain(QUIET);
		if (!steam.over) later("Later", QUIET);
		return show();
	}
	if (options.doubt && options.plain) plain(FILLED);
	const GOING = "Going back. Framey restarts by itself when it is done.";
	offer(
		buttons,
		"Repair Framey",
		options.doubt && options.plain ? QUIET : FILLED,
		"loader_update",
		'{"repair":true,"confirm":true}',
		"Repairing. Framey restarts by itself when it is done.",
	);
	if (options.previous && !options.doubt) offer(buttons, "Use previous version", QUIET, "loader_roll", "null", GOING);
	else if (options.first && !options.doubt) {
		const WORDS =
			"In Framey " +
			options.first +
			" your plugins and settings stay. It has no safe mode: plugins kept off that way run again. Plugins for the new Framey do not work there, nor does the page of the new Fan Control: the fan keeps the profile it has. Only the Framey App brings the new Framey back.";
		add(buttons, "button", "Use Framey " + options.first, QUIET).addEventListener("click", () => ask(WORDS));
		offer(question, "Go back", QUIET, "loader_first", "null", GOING);
		cancel();
	}
	if (options.plain && !options.doubt) plain(QUIET);
	later("Later", QUIET);
	show();
});
