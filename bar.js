(() => {
	if (window.FYBar) return;
	const fyCall = window.fyCall;
	const stringify = JSON.stringify;
	const FONT = '"Noto Sans",system-ui,sans-serif'; // As in inject.js.
	if (typeof fyCall !== "function" || !/\[native code\]/.test(Function.prototype.toString.call(fyCall))) return;
	try {
		Object.defineProperty(window, "fyCall", { value: fyCall, writable: false, configurable: true });
	} catch (error) {}
	/* The service puts these few words here in the chosen language. */
	const say = words => (window.FY_SAID || {})[words] || words;
	let mountTimer = 0;
	let disposed = false;
	let mountAttempts = 0;
	let mountWindowStartedAt = 0;
	let observer = null;
	const PLACE_WAIT = 60000; // Steam may still be loading for this long.
	const MOVED = "Steam's bar has changed. Framey's button is here for now.";
	let placeTimer = 0;
	let noteTimer = 0;
	let usualName = "Framey";
	let place = ""; // "usual", or "moved" or "missing" when this Steam has no usual place.
	const bar = {
		get button() {
			return disposed ? null : button;
		},
		dispose() {
			if (disposed) return;
			disposed = true;
			clearTimeout(mountTimer);
			clearTimeout(placeTimer);
			clearTimeout(noteTimer);
			mountTimer = placeTimer = noteTimer = 0;
			document.removeEventListener("visibilitychange", mountButton);
			window.removeEventListener("resize", lookSoon);
			if (observer) observer.disconnect();
			if (window.FYObs === observer) delete window.FYObs;
			button.remove();
			style.remove();
			if (window.FYBar === bar) delete window.FYBar;
		},
		set(on) {
			if (disposed) return;
			button.classList.toggle("fy-on", !!on);
			button.setAttribute("aria-pressed", String(!!on));
			if (on) endNote(); // Framey is open, so a reason why it did not open is old.
		},
		busy(on) {
			if (disposed) return;
			button.classList.toggle("fy-busy", !!on);
			if (on) button.setAttribute("aria-busy", "true");
			else button.removeAttribute("aria-busy");
			endNote();
			label.textContent = on ? say("Opening Framey") : "Framey";
			positionLabel();
		},
		// Why a press did not open Framey. Nothing else is on screen to say it.
		say(words) {
			if (!disposed) showNote(String(words));
		},
	};
	window.FYBar = bar;
	if (window.FYObs) window.FYObs.disconnect();
	const old = document.getElementById("fy-bar-style");
	if (old) old.remove();
	const style = document.createElement("style");
	style.id = "fy-bar-style";
	style.dataset.fy = "";
	style.textContent =
		".fy-bb{position:relative;flex:none;align-self:center;margin:0 6px 0 2px;width:48px;height:48px;z-index:99999;overflow:visible;cursor:pointer;outline:0;user-select:none;-webkit-tap-highlight-color:transparent}" +
		".fy-bb::before{content:'';position:absolute;left:6px;top:6px;width:36px;height:36px;border-radius:50%;background:#fff;opacity:0;transition:opacity .15s ease}" +
		".fy-bb>i{position:absolute;left:0;top:0;width:48px;height:48px;background:center/24px 24px no-repeat;transition:filter .15s ease,transform .15s ease}" +
		".fy-bb>span{position:absolute;left:50%;top:44px;transform:translate(calc(-50% + var(--x,0px)),var(--y,0px));padding:0 6px;border-radius:6px;background:rgba(8,8,16,.92);color:#fff;font:600 14px/18px " +
		FONT +
		";white-space:nowrap;pointer-events:none;opacity:0;transition:opacity .15s ease}" +
		".fy-bb.fy-on>i{filter:brightness(1.2)}" +
		".fy-bb:hover>i,.fy-bb:focus-visible>i{filter:brightness(1.35)}" +
		".fy-bb:focus-visible{outline:3px solid #8fb0ff;outline-offset:3px;border-radius:8px}" +
		".fy-bb:hover::before,.fy-bb:focus-visible::before{opacity:.16}" +
		".fy-bb:hover>span,.fy-bb:focus-visible>span{opacity:1}" +
		// Dark for a moment, then lit: the same words twice in a row are seen to be new.
		"@keyframes fy-say{0%,15%{opacity:0}30%,60%{opacity:1;background:#2f55c8}}" +
		".fy-bb.fy-note>span{opacity:1;animation:fy-say 1.2s ease}" +
		".fy-bb.fy-on::before{opacity:.24}" +
		".fy-bb:active::before{opacity:.36}" +
		".fy-bb:active>i{transform:scale(.92)}" +
		// Opening can take 12 seconds. A quick one ends before the text appears.
		"@keyframes fy-note{to{opacity:1}}" +
		".fy-bb.fy-busy>span{animation:fy-note .15s .6s forwards}" +
		"@keyframes fy-wait{50%{opacity:.4}}" +
		"@media (prefers-reduced-motion:no-preference){.fy-bb.fy-busy>i{animation:fy-wait 1.2s .6s infinite}}" +
		"@keyframes fy-pulse{50%{transform:scale(.92)}}" +
		"@keyframes fy-glow{50%{opacity:.36}}" +
		"@media (prefers-reduced-motion:no-preference){.fy-bb.fy-p>i{animation:fy-pulse .15s ease}.fy-bb.fy-p::before{animation:fy-glow .15s ease}}" +
		"@media (prefers-reduced-motion:reduce){.fy-bb::before,.fy-bb>i,.fy-bb>span{transition:none}.fy-bb:active>i{transform:none}}";
	document.head.append(style);
	const button = document.createElement("div");
	button.dataset.fy = "";
	button.className = "fy-bb";
	button.tabIndex = 0;
	button.setAttribute("role", "button");
	button.setAttribute("aria-label", "Framey");
	button.setAttribute("aria-pressed", "false");
	const icon = document.createElement("i");
	icon.style.backgroundImage = 'url("' + FY_ICON_URL + '")';
	const label = document.createElement("span");
	label.textContent = "Framey";
	label.setAttribute("aria-hidden", "true");
	button.append(icon, label);
	// Steam's wrappers span the whole bar. Anything narrower is something to see or press.
	const isBackground = element => element.getBoundingClientRect().width >= innerWidth * 0.9;
	const isEmpty = element => {
		const look = getComputedStyle(element);
		return !(
			look.cursor === "pointer" ||
			(look.backgroundImage && look.backgroundImage !== "none") ||
			element.closest("img,svg,canvas,video") ||
			[...element.childNodes].some(node => node.nodeType === 3 && node.data.trim())
		);
	};
	// Words cover nothing where the topmost thing in the bar shows nothing and cannot be pressed.
	const isFreeAt = (x, y, mayBeOurs) => {
		const found = document.elementsFromPoint(x, y);
		if (!found.length || (!mayBeOurs && found.some(element => button.contains(element)))) return false;
		const top = found.find(element => !button.contains(element) && !isBackground(element));
		return !top || isEmpty(top);
	};
	// The nearest place for a line of words that covers nothing: below, beside or above the buttons.
	const freePlace = (center, width, height) => {
		const step = 12;
		const below = innerHeight - height;
		let best = null;
		for (const top of [below, below / 2, 0]) {
			const isFree = x => [1, height / 2, height - 1].every(y => isFreeAt(x, top + y, top === below));
			for (let start = 0, x = 0; start < innerWidth; x += step) {
				if (x < innerWidth && isFree(x)) continue;
				// Free from `start` up to the last step before `x`.
				const last = x - step - width;
				const left = Math.max(start, Math.min(last, center - width / 2));
				const away = Math.abs(left + width / 2 - center);
				if (last >= start && (!best || away < best.away)) best = { left, top, away };
				start = x + step;
			}
		}
		return best;
	};
	const positionLabel = () => {
		const buttonBounds = button.getBoundingClientRect();
		const labelWidth = label.offsetWidth;
		const buttonCenter = buttonBounds.left + buttonBounds.width / 2;
		const free = noteTimer ? freePlace(buttonCenter, labelWidth, label.offsetHeight) : null;
		if (free) {
			label.style.setProperty("--x", free.left + labelWidth / 2 - buttonCenter + "px");
			label.style.setProperty("--y", free.top - buttonBounds.top - 44 + "px");
			return;
		}
		label.style.setProperty(
			"--x",
			Math.max(0, 4 - (buttonCenter - labelWidth / 2)) +
				Math.min(0, innerWidth - 4 - (buttonCenter + labelWidth / 2)) +
				"px",
		);
		label.style.setProperty("--y", Math.min(0, innerHeight - 2 - (buttonBounds.top + 44 + label.offsetHeight)) + "px");
	};
	const ask = arg => fyCall(stringify({ id: 0, plugin: "_core", method: "toggle", arg }));
	// Where the button is in the bar, from 0 to 1. Framey's window opens above it.
	const anchor = () => {
		const bounds = button.getBoundingClientRect();
		const viewportWidth = innerWidth;
		let anchorX = 0.5;
		if (
			Number.isFinite(viewportWidth) &&
			viewportWidth > 0 &&
			Number.isFinite(bounds.left) &&
			Number.isFinite(bounds.width) &&
			bounds.width > 0
		) {
			const position = (bounds.left + bounds.width / 2) / viewportWidth;
			if (Number.isFinite(position)) anchorX = Math.max(0, Math.min(1, position));
		}
		return anchorX;
	};
	// When it was made goes along: Steam can hand a press over seconds later while it does not draw this page.
	const togglePanel = event => {
		if (!disposed) ask({ anchor_x: anchor(), made: event.timeStamp });
	};
	button.addEventListener("mouseenter", positionLabel);
	button.addEventListener("focus", positionLabel);
	button.addEventListener("click", event => {
		endNote();
		button.classList.remove("fy-p");
		void button.offsetWidth;
		button.classList.add("fy-p");
		togglePanel(event);
	});
	button.addEventListener("animationend", () => button.classList.remove("fy-p"));
	button.addEventListener("keydown", event => {
		if (event.key === "Enter" || event.key === " ") {
			event.preventDefault();
			if (!event.repeat) button.click();
		}
	});
	const usualPlace = () => {
		let steamBar = document.querySelector("img.avatar");
		while (steamBar && steamBar.getBoundingClientRect().width < 200) steamBar = steamBar.parentElement;
		return steamBar && steamBar.children.length >= 2 ? steamBar : null;
	};
	const endNote = () => {
		if (!noteTimer) return;
		clearTimeout(noteTimer);
		noteTimer = 0;
		button.classList.remove("fy-note");
		// The badge may have given the button a newer name in the meantime.
		if (button.getAttribute("aria-label") === label.textContent) button.setAttribute("aria-label", usualName);
		label.textContent = "Framey";
	};
	const showNote = text => {
		endNote();
		usualName = button.getAttribute("aria-label");
		label.textContent = text;
		button.setAttribute("aria-label", text);
		void label.offsetWidth; // Without this the browser would not start the animation again.
		noteTimer = setTimeout(endNote, 15000);
		button.classList.add("fy-note");
		positionLabel();
	};
	const tellPlace = found => {
		if (place === found) return;
		place = found;
		ask({ place });
	};
	// Steam's bar has a new shape: show the button in a free spot of the same page instead.
	const floatButton = () => {
		placeTimer = 0;
		if (disposed) return;
		if (document.hidden || !innerWidth || !innerHeight) {
			document.addEventListener("visibilitychange", mountButton, { once: true });
			return;
		}
		const top = Math.max(0, (innerHeight - 48) / 2);
		const middle = Math.min(top + 24, innerHeight / 2);
		// Stricter than for words, since the button would also take the presses.
		const isFree = left =>
			[0, 24, 47].every(x =>
				[4, middle, innerHeight - 4].every(y => {
					const found = document.elementsFromPoint(left + x, y);
					return found.length > 0 && found.every(e => button.contains(e) || isBackground(e));
				}),
			);
		// Where it already is, if that is still free; otherwise from the right edge to the left.
		let left = button.isConnected ? parseFloat(button.style.left) : innerWidth - 56;
		if (!isFree(left)) for (left = innerWidth - 56; left >= 0 && !isFree(left); left -= 24);
		if (left >= 0) {
			button.style.cssText = "position:fixed;margin:0;left:" + left + "px;top:" + top + "px";
			if (!button.isConnected) document.body.append(button);
		}
		if (left < 0 || !button.contains(document.elementFromPoint(left + 24, middle))) {
			button.remove();
			endNote();
			tellPlace("missing");
			return;
		}
		if (place) return;
		showNote(say(MOVED));
		tellPlace("moved");
	};
	// Steam may keep redrawing its bar. Never answer it more than 20 times in 10 seconds.
	const tooOften = () => {
		const now = Date.now();
		if (now - mountWindowStartedAt > 10000) {
			mountWindowStartedAt = now;
			mountAttempts = 0;
		}
		if (++mountAttempts <= 20) return false;
		mountTimer = setTimeout(mountButton, Math.max(1, 10001 - (now - mountWindowStartedAt)));
		return true;
	};
	const mountButton = () => {
		mountTimer = 0;
		if (disposed) return;
		const steamBar = usualPlace();
		if (!steamBar) {
			// Steam also hides its picture for a while, so a place that was there may return.
			if (placeTimer || (place && place !== "moved") || tooOften()) return;
			if (place) floatButton();
			else placeTimer = setTimeout(floatButton, PLACE_WAIT);
			return;
		}
		if (steamBar.children[1] === button || tooOften()) return;
		clearTimeout(placeTimer);
		placeTimer = 0;
		if (button.style.position) {
			button.style.cssText = "";
			endNote();
		}
		place = "usual";
		steamBar.insertBefore(button, steamBar.children[1]);
		bar.set(button.classList.contains("fy-on"));
	};
	const lookSoon = () => {
		if (!disposed && !mountTimer) mountTimer = setTimeout(mountButton, 300);
	};
	observer = new MutationObserver(lookSoon);
	window.addEventListener("resize", lookSoon);
	window.FYObs = observer;
	mountButton();
	observer.observe(document.body, { childList: true, subtree: true });
	// Left here by the Framey before this one, whose window was open when it was asked to restart (fy_reopen.py).
	try {
		const ago = Date.now() - Number(sessionStorage.fyReopen),
			page = sessionStorage.fyReopenPage || "";
		delete sessionStorage.fyReopen;
		delete sessionStorage.fyReopenPage;
		if (ago >= 0 && ago < 120000) ask({ again: true, anchor_x: anchor(), page });
	} catch (error) {}
})();
