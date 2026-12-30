/* Fan Control's page: what the fan is doing, profiles to choose from, and an editor to make your own.
   The backend decides what is true and what is wrong. This file has the words, the looks and the drawing. */
const LIMITS = { speed: [30, 98], hotSpeed: 78, hotFrom: 80, coolest: 25, hottest: 90 };
const PER_PAGE = 4;
/* A warning keeps all its words, so there is room for one profile less. The rest is on the next page. */
const PER_PAGE_WARNED = 3;
const REFRESH = 2000;
const SWITCHING = 15000;
/* All that this page says in English, by key. locales/de.json has the same keys in German. A text that is missing or empty
   there, or a file that is missing, stays English. These texts are about heat: a translation keeps every number and every "not". */
const INSTALL = "Run Install / Update in the Framey App";
const WORDS = {
	/* What is wrong, and what to do: one pair for each code in backend.py's notices(). */
	lost: "Nothing is controlling the fan",
	"lost.do": "Close the game and let the headset cool down, then restart it. If this comes back: " + INSTALL + ".",
	no_fan: "The fan cannot be found",
	"no_fan.do": "Fan Control cannot see or change its speed. Restart the headset. If this stays, look for an update.",
	stopped: "The fan is not turning",
	"stopped.do": "Turn the headset off and check that nothing blocks the fan.",
	hot: "Too hot",
	"hot.do": "Close the game and let the headset cool down.",
	error: "The fan service did not restart",
	"error.do": "Restart the headset. If this stays: " + INSTALL + ".",
	no_sensor: "The temperature cannot be read",
	"no_sensor.do": "Restart the headset if this stays.",
	unproven: "SteamOS has a new fan program",
	"unproven.do": "It is running. Fan Control is still checking that the fan follows the heat. There is nothing to do.",
	removed: "The cooling part is not installed",
	"removed.do": "A SteamOS update can remove it. " + INSTALL + " to use profiles again.",
	unsupported: "This SteamOS works differently",
	"unsupported.do": "Fan Control cannot find the fan service here, so profiles may do nothing. Look for an update.",
	changed: "Your profile is not running",
	"changed.do":
		"A file changed or a change was interrupted, so Valve's own control is running. Choose your profile to bring it back now.",
	differs: "Another profile is running",
	"differs.do": "Your last choice is not in use. Choose it again.",
	unclear: "It is not clear which profile is running",
	"unclear.do": "Choose your profile again.",
	fallback: "Your profile did not work",
	"fallback.do": "Valve's own control is running. Choose a profile to try again.",
	max: "Full speed failed before the last switch",
	"max.do": "Valve's own control took over. Check that the fan turns.",
	old: "Choose Stock before you update SteamOS",
	"old.do": "After an update, this older install can leave the fan without control. " + INSTALL + " to fix that.",
	silent: "Fan Control is not answering",
	"silent.do": "The fan carries on as it was. Trying again.",
	also: "Also: {notices}",

	/* Why a profile did not work, and what happens next: one pair for each of backend.py's REASONS. */
	"why.valve": "This SteamOS has a new fan controller.",
	"why.valve.do": "Your profile comes back by itself once an update supports it.",
	"why.settings": "The saved profile could not be read.",
	"why.settings.do": "Choose your profile again.",
	"why.full": "The headset's storage is full.",
	"why.full.do": "Free some space, then choose it again.",
	"why.files": "A file could not be read or written.",
	"why.start": "It did not keep running.",
	"why.stopped": "It was running, then stopped by itself.",
	"why.late": "No fan controller ran at the start.",
	"why.other": "The cause is not known.",
	"why.do": "Choose it again, or Fan Control tries at the next start.",
	valve_runs: "Valve's own control is running.",

	"refused.range": "That is outside the safe range.",
	"refused.missing": "The cooling part is not installed.",
	"refused.full": "You already have 8 saved profiles. Remove one first.",
	"refused.other": "That did not work. The fan carries on as before.",
	no_switch: "The fan did not switch. {now}",
	"no_switch.look": "This page shows what is running.",

	"about.Stock": "Valve's own fan control",
	"about.Cool": "A bit cooler, a bit louder",
	"about.Cooler": "Cooler still, and louder",
	"about.100%": "Always full speed, loud",
	"about.own": "Your own profile",

	now: "Right now",
	"heat.unknown": "Unknown",
	"heat.hot": "Too hot",
	"heat.very_warm": "Very warm",
	"heat.warm": "Warm",
	"heat.normal": "Normal",
	turns: "{n} turns a minute",
	"turns.unknown": "Speed not measured",
	fan: "Fan at {speed}",
	"fan.unknown": "Fan speed unknown",

	on: "On",
	switching: "Switching…",
	make: "Make your own",
	"page.before": "Previous page",
	"page.after": "Next page",
	page: "{page} of {all}",
	remove: "Remove",
	"remove.name": "Remove {name}",
	"remove.ask": "Remove {name}?",
	"remove.keeps": "The fan keeps running as it is.",
	keep: "Keep it",

	back: "Back to profiles",
	one: "One speed",
	rising: "Rising",
	curve: "Curve",
	use: "Use this",
	save: "Save",
	"now.heat": "Now {heat}",
	too_slow: "The curve must reach at least 80% by 80 °C.",
	quiet: "Quiet, but the headset may get warmer.",
	always: "From 80 °C the fan always runs at 80% or more.",
	speed: "Speed",
	slowest: "Slowest",
	fastest: "Fastest",
	from: "Speeds up from",
	by: "Fastest by",
	bend: "Speeds up",
	"bend.even": "Even",
	"bend.later": "Later {n}",
	"bend.earlier": "Earlier {n}",
	less: "{what}, less",
	more: "{what}, more",
	graph: "Fan speed for each temperature. The buttons below change it too.",
	point: "Point {n} of {all}",
	"point.before": "Previous point",
	"point.after": "Next point",
	"point.heat": "Point temperature",
	"point.speed": "Point speed",
};
/* The language that was chosen in Framey, if this page has it. Framey reads the file, and until then this is English. */
const LANGUAGES = ["de"];
const language = String((window.FY_RUNTIME || {}).lang || "")
	.toLowerCase()
	.split("-")[0];
let translated = false;
const say = (key, gaps = {}) => {
	const chosen = translated ? api.t(key, gaps).trim() : "";
	return chosen && chosen !== key ? chosen : WORDS[key].replace(/\{(\w+)\}/g, (gap, name) => gaps[name] ?? gap);
};
/* How serious each notice is. */
const NOTICES = {
	lost: "bad",
	no_fan: "bad",
	stopped: "bad",
	hot: "bad",
	error: "bad",
	no_sensor: "ask",
	unproven: "ask",
	removed: "ask",
	unsupported: "ask",
	changed: "ask",
	differs: "ask",
	unclear: "ask",
	fallback: "ask",
	max: "ask",
	old: "ask",
	silent: "bad",
};
const explain = applied => {
	const why = "why." + applied.reason;
	if (!WORDS[why]) return say("fallback.do");
	return [say(why), say("valve_runs"), say(WORDS[why + ".do"] ? why + ".do" : "why.do")].join(" ");
};
const advice = (code, applied) => (code === "fallback" ? explain(applied) : say(code + ".do"));
const ANNOUNCED = ["lost", "no_fan", "stopped", "error", "removed", "unsupported", "changed", "fallback", "old"];
const REFUSED = {
	"out of range": "refused.range",
	"not installed": "refused.missing",
	"profile limit reached": "refused.full",
};
const PICTURES = { Stock: "fan", Cool: "snow", Cooler: "snow", "100%": "fast" };
const ICONS = {
	fan: "M11 10C6 5 9 1 13 3C17 4 16 8 14 10M14 11C20 9 23 14 19 17C16 20 13 17 12.500 14M10 13C8 19 2 19 2 14C2 10 6 9 10 11",
	snow: "M12 3v18M4.200 7.500l15.600 9M19.800 7.500l-15.600 9M9.500 4.500 12 7l2.500-2.500M9.500 19.500 12 17l2.500 2.500",
	fast: "M4 6l7 6-7 6zM13 6l7 6-7 6z",
	own: "M5 4v16M12 4v16M19 4v16M2 8h6m1 8h6m1-8h6",
	back: "m15 5-7 7 7 7",
	next: "m9 5 7 7-7 7",
	less: "M5 12h14",
	more: "M5 12h14M12 5v14",
	bin: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13",
};
const RING = ["#4f79ea", "#7565dd", "#9b52cc", "#bb41b0"];
/* Four .fan-b in a row outrank the older plugin button style that Framey's kit forces on. */
const B = ".fan .fan-b.fan-b.fan-b.fan-b";
const STYLE = `
.fan{box-sizing:border-box;height:100%;display:flex;flex-direction:column;font:400 20px/1.3 "Motiva Sans","Noto Sans",system-ui,sans-serif;color:#fff}
.fan svg{display:block;flex:none}
${B}{position:relative;box-sizing:border-box;display:flex;align-items:center;min-width:64px!important;min-height:64px!important;padding:0;border:3px solid transparent!important;border-radius:22px!important;background:none!important;box-shadow:none!important;outline:0!important;filter:none!important;color:inherit;font-size:20px!important;font-weight:400;text-align:left}
${B}.fan-lift{background:#1d1d2b!important;padding:0 24px;font-size:22px!important;font-weight:600;white-space:nowrap}
${B}:hover,${B}:focus-visible{background:linear-gradient(#1d1d2b,#1d1d2b) padding-box,linear-gradient(135deg,#5585ff,#d940b8) border-box!important}
${B}.fan-go,${B}.fan-go:hover,${B}.fan-go:focus-visible{background:#4168d8!important}
${B}.fan-go:hover,${B}.fan-go:focus-visible{border-color:#fff!important}
${B}:active{transform:scale(.985)!important}
${B}[aria-disabled="true"]{opacity:.45;cursor:default}
${B}.fan-icon{flex:none;width:72px;justify-content:center;color:#a9a9bd}
.fan-icon svg{width:30px}
${B}.fan-press{background:#1d1d2b!important;color:#fff}
${B}.fan-press:hover,${B}.fan-press:focus-visible{background:linear-gradient(#26263a,#26263a) padding-box,linear-gradient(135deg,#5585ff,#d940b8) border-box!important}
.fan-press svg{width:36px}
.fan-card{flex:none;display:flex;flex-wrap:wrap;align-items:center;gap:0 28px;margin-bottom:6px;padding:12px 22px 14px;border-radius:22px;background:#1d1d2b}
.fan-heat{font-size:44px;line-height:52px;font-weight:600}
.fan-soft{color:#a9a9bd}.fan-good{color:#7adf9a}.fan-ask{color:#ffc56b}.fan-bad{color:#ff9a9a}
.fan-card b{display:block;font-size:22px;line-height:28px;font-weight:600}
.fan-turns{margin-left:auto;text-align:right}
.fan-notice{flex-basis:100%;margin-top:8px;padding-top:8px;border-top:2px solid #33334a}
.fan-notice .fan-also{font-size:18px}
.fan-rows{flex:none}
.fan-row{display:flex;align-items:center;height:84px}
${B}.fan-open{flex:1;min-width:0;height:84px;gap:18px;padding:0 14px 0 11px}
.fan-tile{flex:none;width:56px;height:56px;border-radius:17px;display:grid;place-items:center}
.fan-tile svg{width:34px}
.fan-words{flex:1;min-width:0}
.fan-words>div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fan-name{font-size:24px;line-height:31px;font-weight:600}
.fan-foot{margin-top:auto;flex:none;min-height:68px;display:flex;align-items:center;gap:12px}
.fan-pages{margin-left:auto;display:flex;align-items:center;color:#a9a9bd;white-space:nowrap}
.fan-said{flex:1;min-width:0;font-size:18px;color:#a9a9bd}
.fan-kinds{flex:none;display:flex;align-items:center;height:72px}
${B}.fan-kind{padding:0 14px;font-size:24px!important;font-weight:600;color:#a9a9bd}
${B}.fan-kind[aria-pressed="true"]{color:#fff}
.fan-kind[aria-pressed="true"]::after{content:"";position:absolute;left:14px;right:14px;bottom:6px;height:4px;border-radius:2px;background:linear-gradient(135deg,#5585ff,#d940b8)}
.fan-now{margin-left:auto;padding-right:10px;color:#a9a9bd;white-space:nowrap}
.fan-line{flex:none;display:flex;align-items:center;gap:8px;height:82px}
.fan-label{flex:none;width:30%;padding-left:12px;box-sizing:border-box}
.fan-label b{display:block;font-size:24px;line-height:30px;font-weight:600}
.fan-slide{-webkit-appearance:none;appearance:none;flex:1;min-width:0;height:64px;margin:0;background:none;cursor:pointer;outline:0}
.fan-slide::-webkit-slider-runnable-track{height:14px;border-radius:7px;background:linear-gradient(90deg,#4168d8 var(--at),#33334a var(--at))}
.fan-slide::-webkit-slider-thumb{-webkit-appearance:none;width:48px;height:48px;margin-top:-17px;border-radius:24px;border:3px solid #1d1d2b;background:#fff}
.fan-slide:hover::-webkit-slider-thumb,.fan-slide:focus-visible::-webkit-slider-thumb{border-color:#d940b8}
.fan-graph{flex:1 1 160px;min-height:160px;width:100%;touch-action:none;border-radius:22px;background:#0b0b14;cursor:pointer}
.fan-point{flex:none;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;padding-top:6px}
.fan-point>div{display:flex;align-items:center}
.fan-count{min-width:112px;text-align:center;white-space:nowrap}
.fan-step{min-width:76px;text-align:center;font-size:24px;font-weight:600;white-space:nowrap}`;

const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
const percent = speed => Math.round((speed * 100) / LIMITS.speed[1]) + "%";
const degrees = value => Math.round(value) + " °C";
/* Only the part of a profile that decides the fan's speed, in one fixed order, so two can be compared. */
const essence = p =>
	p.stock
		? { stock: true }
		: p.points
			? { points: p.points }
			: { floor: p.floor, ceil: p.ceil, t0: p.t0, t1: p.t1, s: p.s || 0 };
const same = (a, b) => JSON.stringify(essence(a)) === JSON.stringify(essence(b));
const speedAt = (points, heat) => {
	if (heat <= points[0][0]) return points[0][1];
	for (let i = 1; i < points.length; i++) {
		const [t0, v0] = points[i - 1],
			[t1, v1] = points[i];
		if (heat <= t1) return v0 + ((v1 - v0) * (heat - t0)) / (t1 - t0);
	}
	return points[points.length - 1][1];
};
/* Allowed, but worth a word: less than half speed at 70 °C. */
const isQuiet = points => speedAt(points, 70) < LIMITS.speed[1] / 2;
const tooSlow = points => speedAt(points, LIMITS.hotFrom) < LIMITS.hotSpeed;
/* Turns a rising profile into seven points, so it can be carried on as a curve. */
const toPoints = c => {
	const heats =
		c.floor === c.ceil
			? [30, 40, 50, 60, 70, 80, 90]
			: Array.from({ length: 7 }, (_, i) => Math.round(c.t0 + ((c.t1 - c.t0) * i) / 6));
	for (let i = 1; i < 7; i++) heats[i] = Math.max(heats[i], heats[i - 1] + 2);
	const bend = (c.s || 0) / 100;
	let before = LIMITS.speed[0];
	return heats.map(heat => {
		const x = clamp((heat - c.t0) / (c.t1 - c.t0), 0, 1);
		let speed = Math.round(c.floor + (c.ceil - c.floor) * ((1 - bend) * x + bend * x * x));
		if (heat >= LIMITS.hotFrom) speed = Math.max(speed, LIMITS.hotSpeed);
		before = Math.max(before, speed);
		return [heat, before];
	});
};
/* Moves one point, but never past its neighbours or a safety limit. */
const movePoint = (points, i, heat, speed) => {
	const last = points.length - 1;
	heat = clamp(
		Math.round(heat),
		i ? points[i - 1][0] + 2 : LIMITS.coolest,
		i < last ? points[i + 1][0] - 2 : LIMITS.hottest,
	);
	speed = clamp(
		Math.round(speed),
		i ? points[i - 1][1] : LIMITS.speed[0],
		i < last ? points[i + 1][1] : LIMITS.speed[1],
	);
	points[i] = [heat, heat >= LIMITS.hotFrom ? Math.max(speed, LIMITS.hotSpeed) : speed];
};
const warmth = heat => {
	if (heat === null) return ["heat.unknown", "ask"];
	if (heat >= 95) return ["heat.hot", "bad"];
	if (heat >= 85) return ["heat.very_warm", "ask"];
	return heat >= 70 ? ["heat.warm", "soft"] : ["heat.normal", "good"];
};

const shape = (tag, attributes, text) => {
	const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
	Object.entries(attributes).forEach(([key, value]) => e.setAttribute(key, value));
	if (text) e.textContent = text;
	return e;
};
const draw = kind => {
	const svg = shape("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" });
	svg.append(
		shape("path", {
			d: ICONS[kind],
			fill: "none",
			stroke: "currentColor",
			"stroke-width": 2.4,
			"stroke-linecap": "round",
			"stroke-linejoin": "round",
		}),
	);
	return svg;
};
const node = (cls, ...kids) => {
	const e = Framey.el("");
	e.className = cls;
	e.append(...kids.filter(Boolean));
	return e;
};
const button = (cls, label, run, ...kids) => {
	const e = Framey.button("", "", ev => {
		if (e.getAttribute("aria-disabled") !== "true") run(ev);
	});
	e.removeAttribute("style");
	e.className = "fan-b " + cls;
	e.setAttribute("aria-label", label);
	e.append(...kids);
	return e;
};
const act = (label, run, cls = "") => button("fan-lift " + cls, label, run, label);
const iconButton = (kind, label, run, cls = "") => button("fan-icon " + cls, label, run, draw(kind));
const stepButton = (kind, label, run) => iconButton(kind, label, run, "fan-press");

const EMPTY = { applied: {}, profiles: [], notices: [], temp: null, pwm: null, rpm: null };
const settle = reply => ({ ...EMPTY, ...reply });

const openPage = (box, api) => {
	let state = EMPTY,
		silent = false,
		known = false,
		pending = null,
		asking = false,
		closed = false,
		update = () => {},
		again = () => {};
	/* What the editor holds. point is the chosen point of the curve. touched: the person has set or used something in it,
	   so nothing else may replace its values. */
	const own = {
		kind: "one",
		cfg: { floor: 60, ceil: 98, t0: 30, t1: 75, s: 0 },
		points: [],
		floor: null,
		point: 0,
		touched: false,
	};
	const card = node("fan-card");
	card.setAttribute("role", "group");
	const body = node("fan-body");
	body.style.cssText = "flex:1;min-height:0;display:flex;flex-direction:column";
	const style = document.createElement("style");
	style.textContent = STYLE;
	box.classList.add("fan");
	box.append(style, card, body);

	const blocked = () => state.notices.includes("removed");
	const isOn = p => !pending && known && !state.notices.includes("lost") && same(p, state.applied);
	/* A switch that failed ends in Stock with one of these. Seen before the switch, they say nothing about it. */
	const failures = s => s.notices.filter(code => ["fallback", "error"].includes(code)).join();
	const isRefusal = s => !!failures(s) && failures(s) !== pending.failures;
	const isNext = p => !!pending && same(p, pending.profile);

	const warnings = () => (silent ? ["silent"] : []).concat(state.notices).filter(code => NOTICES[code]);
	const drawCard = () => {
		const codes = warnings();
		const [word, tone] = warmth(state.temp);
		const heat = node("fan-heat", state.temp === null ? "– °C" : degrees(state.temp));
		const turns = (Math.round(state.rpm / 10) * 10).toLocaleString(translated ? language : "en");
		const fan = node(
			"fan-turns",
			node("", state.pwm === null ? say("fan.unknown") : say("fan", { speed: percent(state.pwm) })),
			node("fan-soft", state.rpm === null ? say("turns.unknown") : say("turns", { n: turns })),
		);
		const kids = [heat, node("fan-name fan-" + tone, say(word)), fan];
		if (codes.length) {
			const head = document.createElement("b");
			head.className = "fan-" + NOTICES[codes[0]];
			head.textContent = say(codes[0]);
			const also = codes.slice(1).map(code => say(code) + ".");
			const notice = node("fan-notice", head, node("", advice(codes[0], state.applied)));
			if (also.length) notice.append(node("fan-also fan-soft", say("also", { notices: also.join(" ") })));
			notice.setAttribute("role", "alert");
			notice.dataset.notice = codes[0];
			kids.push(notice);
		}
		card.setAttribute("aria-label", say("now"));
		card.replaceChildren(...kids);
	};
	let drawn = "";
	const paint = () => {
		if (closed) return;
		const now = JSON.stringify([silent, state.notices, state.applied.reason, state.temp, state.pwm, state.rpm]);
		if (now !== drawn) drawCard();
		drawn = now;
		update();
	};

	const take = reply => {
		if (closed) return;
		silent = !!reply.error;
		if (!silent) {
			state = settle(reply);
			/* The editor begins with what runs now, also when it was opened before that was known. */
			if (!known && !state.applied.stock && !own.touched) {
				startFrom(state.applied);
				if (again === editor) keepFocus(editor);
			}
			known = true;
			if (pending && (same(pending.profile, state.applied) || isRefusal(state))) pending = null;
		}
		if (pending && Date.now() > pending.until) {
			pending = null;
			const who = {
				valve: say("valve_runs"),
				unsure: say("unproven") + ".",
				none: say("lost") + ".",
			};
			Framey.toast(say("no_switch", { now: who[state.control] || say("no_switch.look") }), 5000);
		}
		paint();
	};
	const refresh = () => {
		if (asking) return;
		asking = true;
		api.call("get").then(reply => {
			asking = false;
			take(reply);
		});
	};
	/* A refused request is about what was asked, so it does not mean that the backend is lost. */
	const send = (method, arg) =>
		api.call(method, arg).then(reply => {
			if (!reply.error) {
				take(reply);
				return true;
			}
			pending = null;
			Framey.toast(say(REFUSED[reply.error] || "refused.other"), 5000);
			paint();
			return false;
		});
	const choose = profile => {
		pending = { profile: essence(profile), until: Date.now() + SWITCHING, failures: failures(state) };
		paint();
		return send("set", essence(profile));
	};
	const startFrom = profile => {
		if (profile.points) {
			own.points = profile.points.map(p => [...p]);
			own.kind = "curve";
		} else if (profile.floor) {
			own.cfg = { s: 0, ...essence(profile) };
			own.kind = own.cfg.floor === own.cfg.ceil ? "one" : "rising";
		}
	};

	/* redraw brings the values of this screen up to date, and repeat draws the whole screen again. */
	const show = (redraw, repeat, ...kids) => {
		body.replaceChildren(...kids);
		update = redraw;
		again = repeat;
		redraw();
	};
	/* Other words, and nothing else: the same screen, the values that were set, a switch under way and the selected
	   button stay. The button is found by its place, because its name is one of the words. */
	const reword = () => {
		if (closed) return;
		const controls = () => [...body.querySelectorAll(".fan-b,.fan-slide")];
		const selected = controls().indexOf(document.activeElement);
		drawn = "";
		again();
		paint();
		if (selected >= 0) controls()[selected]?.focus({ preventScroll: true });
	};

	/* Runs change, which draws the screen again. If the selected button is gone, one that cannot change the fan is
	   selected: "Make your own" below the list, the kind of profile in the editor. */
	const keepFocus = change => {
		const had = body.contains(document.activeElement) && document.activeElement;
		change();
		if (!had) return;
		const key = e => e.dataset.profile || e.getAttribute("aria-label");
		const buttons = [...body.querySelectorAll(".fan-b,.fan-slide")].filter(e => e.style.visibility !== "hidden");
		const again =
			buttons.find(e => key(e) === key(had)) || body.querySelector('.fan-kind[aria-pressed="true"],.fan-foot .fan-b');
		if (again) again.focus({ preventScroll: true });
	};
	const profileRow = (p, index, remove) => {
		const picture = !p.custom && PICTURES[p.name],
			icon = picture || "own",
			about = say("about." + (picture ? p.name : "own"));
		const tile = node("fan-tile", draw(icon));
		tile.style.background = RING[index % RING.length];
		const name = node("fan-name", p.name);
		const tag = node("");
		const open = button("fan-open", "", () => choose(p), tile, node("fan-words", name, node("fan-soft", about)), tag);
		open.dataset.profile = p.name;
		const row = node("fan-row", open);
		if (p.custom) row.append(iconButton("bin", say("remove.name", { name: p.name }), remove));
		return {
			row,
			redraw() {
				const status = isOn(p) ? say("on") : isNext(p) ? say("switching") : "";
				tag.textContent = status;
				tag.className = isOn(p) ? "fan-good" : "fan-soft";
				open.setAttribute("aria-label", [p.name, about, status].filter(Boolean).join(", "));
				open.setAttribute("aria-disabled", String(blocked()));
			},
		};
	};
	/* first is the first profile of the page the person opened. A warning that comes and goes brings that page back. */
	const profiles = (first = 0) => {
		card.style.display = "";
		const listed = JSON.stringify(state.profiles);
		const perPage = () => (warnings().length ? PER_PAGE_WARNED : PER_PAGE);
		const count = perPage();
		const pages = Math.max(1, Math.ceil(state.profiles.length / count));
		const page = clamp(Math.floor(first / count), 0, pages - 1);
		const rows = state.profiles
			.slice(page * count, (page + 1) * count)
			.map((p, i) => profileRow(p, i, () => confirmRemove(p, first)));
		const foot = node("fan-foot", act(say("make"), openEditor));
		if (pages > 1) {
			const before = iconButton("back", say("page.before"), () => profiles((page - 1) * count)),
				after = iconButton("next", say("page.after"), () => profiles((page + 1) * count));
			before.style.visibility = page ? "" : "hidden";
			after.style.visibility = page < pages - 1 ? "" : "hidden";
			foot.append(node("fan-pages", before, node("", say("page", { page: page + 1, all: pages })), after));
		}
		show(
			() => {
				if (JSON.stringify(state.profiles) !== listed || perPage() !== count) return keepFocus(() => profiles(first));
				rows.forEach(r => r.redraw());
			},
			() => profiles(first),
			node("fan-rows", ...rows.map(r => r.row)),
			foot,
		);
	};
	const confirmRemove = (p, first) =>
		show(
			() => {},
			() => confirmRemove(p, first),
			node(
				"fan-row",
				node("fan-words", node("fan-name", say("remove.ask", { name: p.name })), node("fan-soft", say("remove.keeps"))),
			),
			node(
				"fan-foot",
				act(say("remove"), () => send("delete", p.name).then(() => profiles(first)), "fan-go"),
				act(say("keep"), () => profiles(first)),
			),
		);

	/* The editor. Nothing here reaches the fan until "Use this". */
	const wanted = () => (own.kind === "curve" ? { points: own.points.map(p => [...p]) } : essence(own.cfg));
	const problem = () => (own.kind === "curve" && tooSlow(own.points) ? say("too_slow") : "");
	const switchKind = kind => {
		const cfg = own.cfg;
		if (kind === own.kind) return;
		own.touched = true;
		if (kind === "curve" && !own.points.length) own.points = toPoints(cfg);
		if (kind === "one") {
			own.floor = cfg.floor;
			cfg.floor = cfg.ceil;
		} else if (kind === "rising" && cfg.floor === cfg.ceil)
			cfg.floor = own.floor !== null && own.floor < cfg.ceil ? own.floor : Math.max(LIMITS.speed[0], cfg.ceil - 30);
		own.kind = kind;
		openEditor();
	};
	const nextName = () => {
		let i = 1;
		while (state.profiles.some(p => p.name === "Custom " + i)) i++;
		return "Custom " + i;
	};
	const openEditor = () => {
		own.point = 0;
		editor();
	};
	const editor = () => {
		card.style.display = "none";
		if (own.kind === "one") own.cfg.floor = own.cfg.ceil;
		const now = node("fan-now");
		const kinds = node(
			"fan-kinds",
			iconButton("back", say("back"), () => profiles()),
		);
		[
			["one", say("one")],
			["rising", say("rising")],
			["curve", say("curve")],
		].forEach(([kind, label]) => {
			const e = button("fan-kind", label, () => switchKind(kind), label);
			e.setAttribute("aria-pressed", String(kind === own.kind));
			kinds.append(e);
		});
		kinds.append(now);
		const said = node("fan-said");
		said.setAttribute("role", "status");
		const taken = () => {
			own.touched = true;
			return wanted();
		};
		const use = act(say("use"), () => choose(taken()), "fan-go");
		const save = act(say("save"), () =>
			send("save", { name: nextName(), ...taken() }).then(done => done && profiles(Infinity)),
		);
		const redraw = () => {
			const bad = problem();
			const fault = state.notices.find(code => NOTICES[code] === "bad");
			now.textContent = state.temp === null ? "" : say("now.heat", { heat: degrees(state.temp) });
			use.setAttribute("aria-disabled", String(!!bad || blocked()));
			save.setAttribute("aria-disabled", String(!!bad));
			const text =
				bad ||
				(fault && say(fault) + ".") ||
				(blocked() && say("removed") + ".") ||
				(isNext(wanted()) && say("switching"));
			said.className = "fan-said" + (bad ? " fan-ask" : fault ? " fan-bad" : "");
			const quiet = isQuiet(own.kind === "curve" ? own.points : toPoints(own.cfg));
			said.textContent =
				text || [isOn(wanted()) && say("on") + ".", quiet && say("quiet"), say("always")].filter(Boolean).join(" ");
			main.redraw();
		};
		const main = own.kind === "curve" ? curve(() => redraw()) : lines(() => redraw());
		show(redraw, editor, kinds, ...main.nodes, node("fan-foot", use, save, said));
	};

	const lines = changed => {
		const cfg = own.cfg;
		const heat = [LIMITS.coolest, LIMITS.hottest];
		const bend = v =>
			v === 0 ? say("bend.even") : v > 0 ? say("bend.later", { n: v }) : say("bend.earlier", { n: -v });
		const rows =
			own.kind === "one"
				? [[say("speed"), "ceil", LIMITS.speed, percent, 1]]
				: [
						[say("slowest"), "floor", LIMITS.speed, percent, 1],
						[say("fastest"), "ceil", LIMITS.speed, percent, 1],
						[say("from"), "t0", [heat[0], 70], degrees, 1],
						[say("by"), "t1", [30, heat[1]], degrees, 1],
						[say("bend"), "s", [-100, 100], bend, 10],
					];
		const redraws = [];
		const nodes = rows.map(([label, key, [low, high], words, step]) => {
			const value = document.createElement("b");
			const slide = document.createElement("input");
			slide.type = "range";
			slide.className = "fan-slide";
			slide.min = low;
			slide.max = high;
			slide.setAttribute("aria-label", label);
			const set = v => {
				own.touched = true;
				cfg[key] = clamp(v, low, high);
				if (own.kind === "one") cfg.floor = cfg.ceil;
				/* The value just moved wins, and the other one follows. */
				if (key === "ceil") cfg.floor = Math.min(cfg.floor, cfg.ceil);
				else cfg.ceil = Math.max(cfg.ceil, cfg.floor);
				if (key === "t1") cfg.t0 = Math.min(cfg.t0, cfg.t1 - 5);
				else cfg.t1 = Math.max(cfg.t1, cfg.t0 + 5);
				changed();
			};
			slide.oninput = () => set(+slide.value);
			redraws.push(() => {
				slide.value = cfg[key];
				slide.setAttribute("aria-valuetext", words(cfg[key]));
				slide.style.setProperty("--at", ((cfg[key] - low) * 100) / (high - low) + "%");
				value.textContent = words(cfg[key]);
			});
			return node(
				"fan-line",
				node("fan-label", value, node("fan-soft", label)),
				stepButton("less", say("less", { what: label }), () => set(cfg[key] - step)),
				slide,
				stepButton("more", say("more", { what: label }), () => set(cfg[key] + step)),
			);
		});
		return { nodes, redraw: () => redraws.forEach(f => f()) };
	};

	const curve = changed => {
		const points = own.points;
		const W = 740,
			H = 330,
			[left, right, top, bottom] = [62, 722, 18, 290];
		const [slow, fast] = LIMITS.speed;
		const x = heat => left + ((heat - LIMITS.coolest) * (right - left)) / 70;
		const y = speed => bottom - ((speed - slow) * (bottom - top)) / (fast - slow);
		let held = false;
		const svg = shape("svg", { viewBox: [0, 0, W, H].join(" "), class: "fan-graph", role: "img" });
		svg.setAttribute("aria-label", say("graph"));
		const put = (...args) => {
			const e = shape(...args);
			svg.append(e);
			return e;
		};
		const label = { fill: "#a9a9bd", "font-size": 18 };
		[30, 50, 70, 90].forEach(t => {
			put("line", { x1: x(t), x2: x(t), y1: top, y2: bottom, stroke: "#26263a" });
			put("text", { ...label, x: x(t), y: H - 12, "text-anchor": "middle" }, t + "°");
		});
		[40, 60, 80, 100].forEach(p => {
			const at = y((p * fast) / 100);
			put("line", { x1: left, x2: right, y1: at, y2: at, stroke: "#26263a" });
			put("text", { ...label, x: left - 8, y: at + 6, "text-anchor": "end" }, p + "%");
		});
		const heatLine = put("line", {
			y1: top,
			y2: bottom,
			stroke: "#ffc56b",
			"stroke-width": 2,
			"stroke-dasharray": "5 5",
		});
		const line = put("polyline", { fill: "none", stroke: "#5585ff", "stroke-width": 4 });
		const dots = points.map(() => put("circle", { fill: "#5585ff", stroke: "#fff" }));
		const count = node("fan-count"),
			heatText = node("fan-step"),
			speedText = node("fan-step");
		const redraw = () => {
			const ends = [[LIMITS.coolest, points[0][1]], ...points, [95, points[points.length - 1][1]]];
			line.setAttribute("points", ends.map(([t, v]) => x(t) + "," + y(v)).join(" "));
			dots.forEach((dot, i) => {
				dot.setAttribute("cx", x(points[i][0]));
				dot.setAttribute("cy", y(points[i][1]));
				dot.setAttribute("r", i === own.point ? 17 : 12);
				dot.setAttribute("stroke-width", i === own.point ? 5 : 0);
			});
			count.textContent = say("point", { n: own.point + 1, all: points.length });
			heatText.textContent = degrees(points[own.point][0]);
			speedText.textContent = percent(points[own.point][1]);
			heatLine.style.display = state.temp === null ? "none" : "";
			if (state.temp !== null) {
				const at = x(clamp(state.temp, LIMITS.coolest, 95));
				heatLine.setAttribute("x1", at);
				heatLine.setAttribute("x2", at);
			}
		};
		const pointer = ev => new DOMPoint(ev.clientX, ev.clientY).matrixTransform(svg.getScreenCTM().inverse());
		svg.onpointerdown = ev => {
			const at = pointer(ev);
			const far = points.map(([t, v]) => Math.hypot(x(t) - at.x, y(v) - at.y));
			const nearest = far.indexOf(Math.min(...far));
			if (far[nearest] > 60) return;
			own.point = nearest;
			held = true;
			svg.setPointerCapture(ev.pointerId);
			changed();
		};
		svg.onpointermove = ev => {
			if (!held) return;
			const at = pointer(ev);
			const heat = LIMITS.coolest + ((at.x - left) * 70) / (right - left);
			movePoint(points, own.point, heat, slow + ((bottom - at.y) * (fast - slow)) / (bottom - top));
			changed();
		};
		svg.onpointerup = svg.onpointercancel = () => {
			held = false;
		};
		const pick = by => () => {
			own.point = (own.point + by + points.length) % points.length;
			changed();
		};
		const nudge = (heat, speed) => () => {
			movePoint(points, own.point, points[own.point][0] + heat, points[own.point][1] + speed);
			changed();
		};
		const steps = node(
			"fan-point",
			node(
				"",
				iconButton("back", say("point.before"), pick(-1)),
				count,
				iconButton("next", say("point.after"), pick(1)),
			),
			node(
				"",
				stepButton("less", say("less", { what: say("point.heat") }), nudge(-1, 0)),
				heatText,
				stepButton("more", say("more", { what: say("point.heat") }), nudge(1, 0)),
			),
			node(
				"",
				stepButton("less", say("less", { what: say("point.speed") }), nudge(0, -1)),
				speedText,
				stepButton("more", say("more", { what: say("point.speed") }), nudge(0, 1)),
			),
		);
		return { nodes: [svg, steps], redraw };
	};

	paint();
	profiles();
	let timer = 0;
	const seen = new IntersectionObserver(entries => {
		clearInterval(timer);
		if (entries[entries.length - 1].isIntersecting) {
			refresh();
			timer = setInterval(refresh, REFRESH);
		} else if (!box.isConnected) close();
	});
	const close = () => {
		closed = true;
		clearInterval(timer);
		seen.disconnect();
	};
	seen.observe(box);
	return { close, reword };
};

let opened = null;
const api = Framey.register({
	render(box, own) {
		opened?.close();
		box.replaceChildren();
		opened = openPage(box, own);
	},
	dispose() {
		opened?.close();
	},
});
/* The page does not wait for its German words: what it says about the fan is there at once, in English if need be. */
if (LANGUAGES.includes(language) && api.i18n)
	api.i18n.load(language).then(found => {
		if (!found) return;
		translated = true;
		opened?.reword();
	});

/* Says a serious fault out loud when Framey starts, because a SteamOS update can cause one and the
   page may not be opened for weeks. Each fault is said once until Steam restarts. */
const TOLD = "fyFanTold";
const told = () => {
	try {
		return (sessionStorage[TOLD] || "").split(" ");
	} catch (error) {
		return [];
	}
};
const lookOut = () =>
	api.call("get").then(reply => {
		if (reply.settling) api.timeout(lookOut, 25000);
		const before = told();
		const { notices, applied } = settle(reply);
		const code = notices.find(c => ANNOUNCED.includes(c));
		if (!code || before.includes(code)) return;
		try {
			sessionStorage[TOLD] = [...before, code].join(" ");
		} catch (error) {}
		api.notify({
			title: say(code),
			body: advice(code, applied),
			duration: 60000,
		});
	});
api.timeout(lookOut, 5000);
