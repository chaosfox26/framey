/* What a plugin did wrong in a drawing, said by one part of Framey to another without an error.
 *
 * React writes every error that it catches to the page's `console.error`, also those that Framey's own parts catch. In
 * Steam's page the error reporter sits there and sends them to Valve. So React must not see a plugin's error at all.
 * Steam's own errors take their usual way, and nothing here touches the reporter.
 *
 * Near      -> the context that names whoever is told: { broken(error) }. OURS in a root of Framey's own, where React is
 *              told to be quiet, and an error may simply be thrown
 * Failed    -> <Failed error> stands in the place of what failed. It draws nothing, and tells it before the screen changes
 * instead(error) -> that element
 * wrong(type, props) -> what React would refuse in one element that a plugin is just making, as an error, or null
 * fault(it) -> the same for all of something drawn. It looks into the page's own elements and into rows. What a part
 *              is given is that part's affair
 * listed(it) -> something drawn, so that it can be looked at: a row that can be walked only once becomes a list, and
 *              what comes later is looked at when it comes
 * checked(it) -> listed, or `instead` when something in it is wrong
 * lent, made -> the parts by which the rooms draw a plugin's own, and the elements that plugins made themselves
 * WHOLE, ABOVE, STOOD, mark(it, name, value) -> three marks on an element of such a part. WHOLE: it stands where something of
 *              Steam's stood. ABOVE: who is told of its mistakes, when that is not who is near.
 *              STOOD: what Steam had in this place of a list that it keeps
 * whole(it)  -> marks it as WHOLE, when it is one. Gives it back
 * holdsSteams(it) -> is there something of Steam's in it? Then that would go with it
 * loaders    -> a part that comes later -> what loads it
 * waits(error) -> is this no error, but React's way to wait for something? */
const createFrameyMistakes = function ({ React }) {
	const OURS = Object.freeze({ ours: true });
	const Near = React.createContext(null);
	class Failed extends React.Component {
		static contextType = Near;
		tell() {
			this.context?.broken?.(this.props.error);
		}
		componentDidMount() {
			this.tell();
		}
		componentDidUpdate(before) {
			if (before.error !== this.props.error) this.tell();
		}
		render() {
			if (this.context === OURS) throw this.props.error;
			return null;
		}
	}

	const instead = error => React.createElement(Failed, { error });
	/* On the element, where React passes it on and the plugin's part does not see it: room-guards.js takes it off. */
	const WHOLE = Symbol("in the place of something of Steam's"),
		ABOVE = Symbol("who is told"),
		STOOD = Symbol("what stood here"),
		lent = new WeakSet(),
		made = new WeakSet();
	const mark = (it, name, value) => {
		if (it.props[name] !== value) it.props = { ...it.props, [name]: value };
	};
	const whole = it => {
		if (React.isValidElement?.(it) && lent.has(it.type)) mark(it, WHOLE, true);
		return it;
	};
	const isSteams = it => React.isValidElement(it) && !(made.has(it) && (holds(it.type) || lent.has(it.type)));
	const holdsSteams = it => !!frameyFindParts.inDrawing(it, isSteams);

	const VOID = /^(area|base|br|col|embed|hr|img|input|keygen|link|menuitem|meta|param|source|track|wbr)$/,
		TAG = /^[a-z_:][^\s<>/]*$/i;
	const isObject = it => it !== null && typeof it === "object";
	const no = what => new TypeError(what);
	/* "memo", "lazy", "portal" and so on, for what React has made. */
	const kindOf = it => (typeof it?.$$typeof === "symbol" ? Symbol.keyFor(it.$$typeof)?.replace("react.", "") : "");
	const isRow = it => typeof it[Symbol.iterator] === "function";
	const drawable = it => !!it.$$typeof || isRow(it) || typeof it.then === "function";
	function isPart(type) {
		if (typeof type === "function") return true;
		if (typeof type === "string") return TAG.test(type);
		if (typeof type === "symbol") return !!Symbol.keyFor(type)?.startsWith("react.");
		const kind = kindOf(type);
		if (kind === "memo") return isPart(type.type);
		if (kind === "forward_ref") return typeof type.render === "function";
		return !!kind && kind !== "portal" && !React.isValidElement(type);
	}
	const takesRef = type =>
		typeof type === "string" || !!type.prototype?.isReactComponent || (kindOf(type) === "memo" && takesRef(type.type));
	/* These draw their children as they are. Any other part may do with them what it likes. */
	const holds = type => ["string", "symbol"].includes(typeof type) || ["context", "provider"].includes(kindOf(type));
	/* Such a row can be walked only once, and that is for React to do. */
	const once = it => it[Symbol.iterator]() === it;
	function row(it) {
		if (!isObject(it)) return null;
		if (!drawable(it)) return no("An object cannot be drawn");
		if (!it.$$typeof && isRow(it) && !once(it))
			for (const one of it) {
				const bad = row(one);
				if (bad) return bad;
			}
		return null;
	}
	/* The browser gets the text of every value. An object may have none, or fail when it is asked. */
	const LOOKED_AT = ["children", "dangerouslySetInnerHTML", "ref", "style"]; // Below, each in its own way.
	function unreadable(type, props) {
		if (type.includes("-")) return null; // Such an element may take the object itself.
		const styles = Object.values(props.style ?? {});
		try {
			for (const name of Object.keys(props)) if (isObject(props[name]) && !LOOKED_AT.includes(name)) `${props[name]}`;
			for (const value of styles) if (typeof value === "symbol" || isObject(value)) `${value}`;
			return null;
		} catch (error) {
			return error;
		}
	}
	/* An element is one of the page's own when its type is a word. Only then is it known what it does with all this. */
	function wrong(type, props) {
		if (!isPart(type)) return no("There is no such part");
		if (props?.ref != null && takesRef(type) && !["function", "object"].includes(typeof props.ref))
			return no("A ref has to be a function or an object");
		if (!props || !holds(type)) return null;
		const { style, children, dangerouslySetInnerHTML: html } = props;
		if (typeof type !== "string") return row(children) ?? row(props.fallback);
		if (style != null && typeof style !== "object") return no("A style has to be an object");
		if (html != null && (!isObject(html) || !("__html" in html) || (html.__html != null && children != null)))
			return no("This HTML cannot be put in");
		if (VOID.test(type) && (children != null || html != null)) return no("Nothing can stand inside this");
		if (type === "textarea") {
			const text = props.value == null ? children : null;
			if (html != null || (text != null && (props.defaultValue != null || (Array.isArray(text) && text.length > 1))))
				return no("A field has one text to begin with");
			return unreadable(type, { ...props, text });
		}
		return unreadable(type, props) ?? row(children);
	}
	/* React would go round in it for ever, and the page with it. Here a part's children are looked at, whoever's it is. */
	const LEAVE = {};
	function isInItself(drawn) {
		const left = [drawn],
			around = new Set(), // what the piece stands in
			done = new Set();
		while (left.length) {
			const it = left.pop();
			if (it === LEAVE) {
				const one = left.pop();
				around.delete(one);
				done.add(one);
				continue;
			}
			if (!isObject(it) || done.has(it) || !(Array.isArray(it) || it.$$typeof)) continue;
			if (around.has(it)) return true;
			around.add(it);
			left.push(it, LEAVE);
			if (Array.isArray(it)) left.push(...it);
			else left.push(kindOf(it) === "portal" ? it.children : it.props?.children);
		}
		return false;
	}
	function fault(drawn) {
		if (!isObject(drawn)) return null;
		if (isInItself(drawn)) return no("A part cannot stand inside itself");
		const left = [drawn];
		while (left.length) {
			const it = left.pop();
			if (!isObject(it)) continue;
			if (!drawable(it)) return no("An object cannot be drawn");
			if (kindOf(it) === "portal") left.push(it.children);
			else if (React.isValidElement(it)) {
				const bad = wrong(it.type, it.props);
				if (bad) return bad;
				if (holds(it.type)) left.push(it.props.children);
			} else if (!it.$$typeof && isRow(it) && !once(it)) left.push(...it);
		}
		return null;
	}

	const loaders = new WeakMap(),
		coming = new WeakMap(); // Always the same one for the same: React waits anew for each new one.
	function whenItComes(it) {
		if (typeof it.then === "function") return Promise.resolve(it).then(checked, instead);
		const load = loaders.get(it);
		return !load
			? it
			: React.lazy(async () => {
					try {
						return { default: checked((await load()).default) };
					} catch (error) {
						return { default: instead(error) };
					}
				});
	}
	function listed(it) {
		if (!isObject(it)) return it;
		if (kindOf(it) !== "lazy") {
			if (it.$$typeof) return it;
			if (isRow(it)) {
				const all = [...it].map(listed);
				return Array.isArray(it) && all.every((one, at) => one === it[at]) ? it : all;
			}
			if (typeof it.then !== "function") return it;
		}
		if (!coming.has(it)) coming.set(it, whenItComes(it));
		return coming.get(it);
	}
	function checked(it) {
		const out = listed(it),
			bad = fault(out);
		return bad ? instead(bad) : out;
	}
	/* 460 is the number of React's own sign, thrown by React.use(). */
	const waits = error => typeof error?.then === "function" || /#460\b|^Suspense Exception/.test(error?.message);
	return Object.freeze({
		Near,
		OURS,
		WHOLE,
		ABOVE,
		STOOD,
		mark,
		lent,
		made,
		whole,
		holdsSteams,
		instead,
		wrong,
		holds,
		fault,
		listed,
		checked,
		loaders,
		kindOf,
		waits,
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyMistakes };
