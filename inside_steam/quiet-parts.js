/* Draws a plugin's parts inside Steam's page so that React never sees them fail (why: mistakes.js). One for each room.
 *
 * part(type, isOurs)  -> the same part, but every function of it that React would call is called from here. isOurs(type):
 *                        may this one be opened up? Steam's own parts stay as they are
 * hooks               -> React's hooks for the plugin. They are counted, because a part that suddenly uses fewer makes
 *                        React itself fail
 * near()              -> who is told about the part that is being drawn now
 *
 * A function part that fails in the middle has not used all its hooks, and React must not take what it has. So then it
 * says that it waits, for something that never comes, and `near` takes it away in the same moment. */
const createFrameyQuietParts = function ({ React, mistakes, failed }) {
	const { Near, instead, fault, listed, loaders, waits } = mistakes;
	const parts = new WeakMap();
	const ROUNDS = 25; // React draws a part again at once as often as this, and then gives up.
	let drawing = null; // { near, hooks, again }

	function quietFunction(type) {
		return (props, ref) => {
			/* The only thing of ours in here, because React keeps no list of it. The numbers are on the guard: each guard
			 * has one part. Any other hook of ours would be one more than the plugin's part has. */
			const near = React.useContext(Near),
				before = drawing;
			const mine = (drawing = { near, hooks: 0, again: false });
			try {
				const out = listed(type(props, ref));
				near.rounds = mine.again ? near.rounds + 1 : 0;
				if (near.rounds > ROUNDS) throw new RangeError("It sets its state without end");
				/* After a time without any hook React begins anew, and any number is right. */
				const bad =
					mine.hooks && mine.hooks < near.hooks ? new TypeError("It used fewer hooks than before") : fault(out);
				if (bad) throw bad;
				near.hooks = mine.hooks;
				return out;
			} catch (error) {
				near.rounds = 0;
				if (waits(error)) throw error;
				near.broken(error);
				throw { then() {} };
			} finally {
				drawing = before;
			}
		};
	}

	/* What React calls on a class, and what it gets when that failed. */
	const CALLED = {
		componentDidMount: undefined,
		componentDidUpdate: undefined,
		componentDidCatch: undefined,
		getSnapshotBeforeUpdate: null,
		shouldComponentUpdate: true,
		componentWillMount: undefined,
		componentWillReceiveProps: undefined,
		componentWillUpdate: undefined,
		UNSAFE_componentWillMount: undefined,
		UNSAFE_componentWillReceiveProps: undefined,
		UNSAFE_componentWillUpdate: undefined,
	};
	const quietClass = type =>
		class extends type {
			constructor(props, context) {
				try {
					super(props, context);
				} catch (error) {
					const spare = new React.Component(props, context);
					spare.render = () => instead(error);
					return spare;
				}
				this.frameyBroke = null; // { error }
				const attempt = (work, otherwise) => {
					if (this.frameyBroke) return otherwise;
					try {
						return work();
					} catch (error) {
						if (waits(error)) throw error;
						this.frameyBroke = { error };
						/* Not at once: React may be in the middle of something. Before the screen changes all the same. */
						queueMicrotask(() => this.forceUpdate());
						return otherwise;
					}
				};
				this.frameyAttempt = attempt;
				/* A plugin may set these on the object as well as in the class, and may change the class later. */
				const through = (name, otherwise) => {
					if (typeof this[name] !== "function") return;
					const own = Object.hasOwn(this, name) ? this[name] : null;
					this[name] = (...args) => attempt(() => (own ?? type.prototype[name]).apply(this, args), otherwise);
				};
				for (const name of Object.keys(CALLED)) through(name, CALLED[name]);
				const own = Object.hasOwn(this, "render") ? this.render : null;
				this.render = () => {
					const broke = this.frameyBroke ?? this.state?.frameyBroke;
					if (broke) return instead(broke.error);
					try {
						return mistakes.checked((own ?? type.prototype.render).call(this));
					} catch (error) {
						if (waits(error)) throw error;
						return instead(error);
					}
				};
			}
			setState(next, after) {
				const later = fn =>
					typeof fn === "function" ? (...args) => this.frameyAttempt(() => fn.apply(this, args), null) : fn;
				super.setState(this.frameyAttempt ? later(next) : next, this.frameyAttempt ? later(after) : after);
			}
			static getDerivedStateFromProps(props, state) {
				try {
					return type.getDerivedStateFromProps?.(props, state) ?? null;
				} catch (error) {
					return { frameyBroke: { error } };
				}
			}
		};

	function quietLater(type, isOurs) {
		const load = loaders.get(type);
		return React.lazy(async () => {
			try {
				const { default: made } = await load(),
					bad = mistakes.wrong(made);
				if (bad) throw bad;
				return { default: typeof made === "string" ? made : part(made, isOurs) };
			} catch (error) {
				return { default: () => instead(error) };
			}
		});
	}

	function open(type, isOurs) {
		if (typeof type === "function") {
			if (!type.prototype?.isReactComponent) return quietFunction(type);
			const quiet = quietClass(type);
			/* With the one, React leaves out the older calls. So it is only there when the plugin has it too. */
			if (!type.getDerivedStateFromProps) quiet.getDerivedStateFromProps = undefined;
			return quiet;
		}
		if (loaders.has(type)) return quietLater(type, isOurs);
		if (typeof type.render === "function") return React.forwardRef(quietFunction(type.render));
		if (!type.type) return type;
		const same = type.compare;
		return React.memo(
			part(type.type, isOurs),
			same &&
				((...args) => {
					try {
						return same(...args);
					} catch (error) {
						failed("part", error);
						return false;
					}
				}),
		);
	}
	function part(type, isOurs) {
		if (!isOurs(type)) return type;
		if (!parts.has(type)) parts.set(type, open(type, isOurs));
		return parts.get(type);
	}

	/* A part that sets its own state while it is drawn is drawn again at once. So that is noticed. */
	const setters = new WeakMap(); // React's -> ours, always the same one
	function noticed(set) {
		const { near } = drawing;
		if (!setters.has(set))
			setters.set(set, (...args) => {
				if (drawing?.near === near) drawing.again = true;
				return set(...args);
			});
		return setters.get(set);
	}
	const hooks = {};
	for (const name of Object.keys(React))
		if (/^use[A-Z]/.test(name) && name !== "useContext" && name !== "useDebugValue")
			hooks[name] = (...args) => {
				if (!drawing) return React[name](...args);
				drawing.hooks++;
				const out = React[name](...args);
				return name === "useState" || name === "useReducer" ? [out[0], noticed(out[1])] : out;
			};
	return Object.freeze({
		part,
		hooks: Object.freeze(hooks),
		near: () => drawing?.near ?? null,
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyQuietParts };
