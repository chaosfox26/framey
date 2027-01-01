/* A field to type in: one line, several lines, a number or a password. Fetched by fy-ui.js when one is first used. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css = `
.fy-tx-l{padding:0 4px 6px;color:#a9a9bd;font-size:20px;line-height:1.25;overflow-wrap:anywhere}
.fy-tx-i{display:block;box-sizing:border-box;width:100%;height:64px;margin:0;padding:0 18px;border:2px solid transparent;border-radius:22px;outline:0!important;background:#1d1d2b;color:#fff;font:600 22px/1.35 ${core.FONT}}
textarea.fy-tx-i{padding:14px 18px;resize:none;scrollbar-width:thin}
.fy-tx-i::placeholder{color:#8a8aa0}
.fy-tx-i:is(:hover,:focus){background:linear-gradient(#1d1d2b,#1d1d2b) padding-box,linear-gradient(115deg,#5585ff,#ff66c4) border-box}
.fy-tx-i[aria-invalid=true]{border-color:#ff9a9a}
.fy-tx-i:disabled{opacity:.45}
.fy-tx-n{padding:6px 4px 0;color:#ff9a9a;font-size:20px;line-height:1.25;overflow-wrap:anywhere}
.fy-tx-n:empty{display:none}
.fy-tx-b{display:flex;align-items:flex-start;gap:6px}
.fy-tx-b>.fy-c{flex:none;justify-content:center;width:64px;height:64px;padding:0;background:none}
.fy-tx-b svg{width:26px;height:26px}`;
	const KINDS = ["text", "number", "password"];
	const LONGEST = 5000;
	const drafts = new WeakMap(); // A field that is drawn anew while a person types -> what they typed so far.

	const text = (e, o, t) => {
		const kind = o.kind === undefined ? "text" : o.kind,
			number = kind === "number",
			lines = number ? 1 : Math.min(8, Math.max(1, Math.floor(t.num(o.lines, 1))));
		if (!KINDS.includes(kind)) t.wrong('kind can be "text", "number" or "password".');
		if (o.check !== undefined && typeof o.check !== "function")
			t.wrong("check needs a function that returns what is wrong, or nothing.");
		let min, max, longest, empty;
		const field = document.createElement(lines > 1 ? "textarea" : "input");
		if (lines > 1) field.style.height = lines * 30 + 32 + "px";
		else field.type = kind === "password" ? "password" : "text";
		if (number) field.setAttribute("inputmode", "decimal");
		field.className = "fy-tx-i";
		field.dataset.fy = t.id;
		field.autocomplete = "off";
		const name = t.node("fy-tx-l");
		/* What the plugin may change under a person's hands, without another field in its place. */
		const describe = () => {
			min = t.num(o.min, -Infinity);
			max = t.num(o.max, number ? Infinity : 500);
			longest = number ? 40 : Math.min(LONGEST, Math.max(1, Math.floor(max)));
			field.maxLength = longest;
			field.placeholder = t.txt(o.placeholder);
			field.setAttribute("aria-label", t.txt(o.label) || field.placeholder || core.say("Text"));
			name.textContent = t.txt(o.label);
			if (!o.label) name.remove();
			else if (!name.parentNode) e.prepend(name);
		};
		const note = t.node("fy-tx-n");
		note.setAttribute("aria-live", "polite");

		const shown = value => (value === null || value === undefined ? "" : String(value));
		const read = () => {
			const words = field.value;
			if (!number) return { value: words };
			if (!words.trim()) return { value: null };
			const value = Number(words.trim().replace(",", "."));
			if (!Number.isFinite(value)) return { wrong: core.say("Type a number.") };
			if (value >= min && value <= max) return { value };
			const from = Number.isFinite(min),
				to = Number.isFinite(max);
			return {
				wrong: core.say(
					"Type a number " +
						(from && to ? `from ${min} to ${max}.` : from ? `of ${min} or more.` : `of ${max} or less.`),
				),
			};
		};
		const say = (words, bad) => {
			if (empty) empty.style.visibility = field.value ? "" : "hidden";
			note.textContent = words;
			field.setAttribute("aria-invalid", String(!!bad));
		};
		const checked = value => {
			if (!o.check) return "";
			try {
				const words = o.check(value);
				return typeof words === "string" ? t.txt(words) : "";
			} catch (error) {
				t.failed(error);
				return core.say("This could not be checked.");
			}
		};
		/* told: what the plugin knows is finished. typed: the person has typed since. inside: the plugin is hearing of it. */
		let told = "",
			typed = false,
			inside = false,
			ended = false;
		const finish = () => {
			if (ended || !t.active(e) || !typed) return;
			if (field.value === told) {
				typed = false;
				return;
			}
			const now = read(),
				wrong = now.wrong || checked(now.value);
			say(wrong, wrong);
			if (wrong) return;
			told = field.value;
			typed = false;
			o.value = now.value;
			t.invoke(o, "onchange", e, now.value);
		};
		field.addEventListener("input", () => {
			if (ended || !t.active(e)) return;
			typed = true;
			const now = read();
			say(!number && field.value.length >= longest ? core.say(`No more than ${longest} letters fit.`) : "");
			if (now.wrong) return;
			o.value = now.value;
			inside = true;
			t.invoke(o, "oninput", e, now.value);
			inside = false;
		});
		field.addEventListener("keydown", event => {
			const key = core.tools.keyOf(event);
			if (key === "Escape") finish(); // It leads away from here, and what was typed goes along.
			if (key !== "Enter" || event.isComposing || lines > 1) return;
			event.preventDefault();
			finish();
		});
		field.addEventListener("blur", finish);
		/* A plugin that shows every second what it has saved must not take the words out of the field they are typed in. */
		const show = () => {
			if (typed && !inside && document.activeElement === field) {
				o.value = read().value ?? null;
				return;
			}
			const words = shown(o.value).slice(0, longest);
			o.value = number ? (words && Number.isFinite(Number(words)) ? Number(words) : null) : words;
			if (field.value !== shown(o.value)) field.value = shown(o.value);
			if (inside) return; // Still being typed, so onchange is still to come.
			told = field.value;
			typed = false;
			say("");
		};
		if (o.clear) {
			empty = t.ui.button({
				label: core.say("Clear"),
				onclick: () => {
					field.value = "";
					field.dispatchEvent(new Event("input"));
					finish();
					field.focus();
				},
			});
			empty.replaceChildren(t.icon("close"));
			const row = t.node("fy-tx-b");
			row.append(field, empty);
			e.replaceChildren(row, note);
		} else e.replaceChildren(field, note);
		describe();
		show();
		const draft = drafts.get(e);
		drafts.delete(e);
		if (draft) {
			({ told } = draft);
			field.value = draft.words.slice(0, longest);
			typed = true;
		}
		field.disabled = !!o.disabled;
		if (empty) empty.disabled = !!o.disabled;
		return {
			value: show,
			disabled: value => {
				finish();
				field.disabled = !!value;
				if (empty) empty.disabled = !!value;
			},
			label: describe,
			placeholder: describe,
			min: describe,
			max: describe,
			check: value => value === undefined || typeof value === "function" || t.wrong(""),
			/* Another kind of field takes its place, and goes on with what was typed. */
			end: () => {
				ended = true;
				if (typed) drafts.set(e, { words: field.value, told });
			},
		};
	};

	core.controls.add("text", { css, draw: { text } });
})();
