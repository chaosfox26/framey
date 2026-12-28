(function (options) {
	const ID = "framey-rescue";
	const old = document.getElementById(ID);
	if (options.close) {
		if (old) old.remove();
		delete window.FYRescueLater;
		return;
	}
	if (options.status ? !old : window.FYRescueLater === options.problem) return;

	const add = (parent, tag, text, css) => {
		const node = document.createElement(tag);
		node.textContent = text;
		node.style.cssText = css;
		parent.appendChild(node);
		return node;
	};
	const FONT = "font:400 16px/1.45 sans-serif;color:#dfe3f0;";
	const BUTTON =
		"font:600 16px/1 sans-serif;min-height:52px;padding:0 22px;border-radius:14px;cursor:pointer;margin:0 10px 0 0;";
	const FILLED = BUTTON + "border:0;background:#5585ff;color:#fff;";
	const QUIET = BUTTON + "border:1px solid #39405c;background:transparent;color:#dfe3f0;";

	const card = old || document.createElement("div");
	if (!old) {
		card.id = ID;
		card.setAttribute("role", "alertdialog");
		card.setAttribute("aria-label", "Framey needs a repair");
		card.style.cssText =
			"position:fixed;left:50%;bottom:min(96px,8vh);transform:translateX(-50%);z-index:2147483647;width:520px;max-width:92vw;box-sizing:border-box;padding:24px;border-radius:22px;background:#0e0e1c;border:1px solid #39405c;" +
			FONT;
		add(card, "div", "Framey needs a repair", "font:600 20px/1.3 sans-serif;color:#fff;margin:0 0 8px;");
		add(card, "div", "", "margin:0 0 18px;").dataset.part = "problem";
		add(card, "div", "", "").dataset.part = "buttons";
		const status = add(card, "div", "", "margin:14px 0 0;color:#aab2cc;");
		status.dataset.part = "status";
		status.setAttribute("role", "status");
		(document.body || document.documentElement).appendChild(card);
	}
	const part = name => card.querySelector('[data-part="' + name + '"]');
	const say = text => (part("status").textContent = text);
	if (options.status) return void say(options.status);
	if (card.dataset.key !== options.token) say(""); // Framey has started again since the last answer.
	card.dataset.key = options.token;

	part("problem").textContent =
		options.problem + " Your plugins and settings are safe. Repairing downloads the newest Framey from GitHub.";
	const ask = (method, arg, text) => () => {
		say(text);
		window.fyCall(JSON.stringify({ gen: "rescue", id: 1, plugin: "_core", method, arg, t: options.token }));
	};
	const buttons = part("buttons");
	buttons.textContent = "";
	add(buttons, "button", "Repair Framey", FILLED).onclick = ask(
		"loader_update",
		{ repair: true, confirm: true },
		"Repairing. Framey restarts by itself when it is done.",
	);
	if (options.previous)
		add(buttons, "button", "Use previous version", QUIET).onclick = ask(
			"loader_roll",
			null,
			"Going back. Framey restarts by itself when it is done.",
		);
	add(buttons, "button", "Later", QUIET).onclick = () => {
		window.FYRescueLater = options.problem;
		card.remove();
	};
});
