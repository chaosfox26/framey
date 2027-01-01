/* One of Steam's pages with the changes that plugins make to it. page-changes.js puts it into Steam's list.
 *
 * createFrameyPageEntry({ React, patches, failed }) -> page(left), which makes one:
 *   entries       -> who changes it, the oldest first: { plugin, key, fn }. Exchanged by change(entries)
 *   take(entry)   -> Steam's own entry. Is there anything to change in it? Steam has addresses at which it draws nothing
 *   build()       -> our entry for Steam's list, drawn with all changes made. null when nobody is left
 *   rest()        -> nobody is left, but the page is open: it goes on as Steam's own, and does not begin anew
 *   stays         -> can Steam's own entry come back while the page is open, without beginning it anew?
 *   shown         -> what draws the open page again. left() is called when it is closed
 *
 * What a plugin gets is the same for every page, and the same as from Decky: the properties of the entry, whose `children`
 * is one element, and the element's type is a function that draws Steam's part. Steam itself writes its entries in many ways. */
const createFrameyPageEntry = function ({ React, patches, failed }) {
	/* The function that draws a part of Steam's: always the same one for a part, or React would begin the page anew. */
	const parts = new WeakMap(),
		words = new Map(), // for a part of the page's own, which has only a name
		steams = new WeakMap(); // and the part that it draws
	function formOf(type) {
		const forms = ["function", "object"].includes(typeof type) ? parts : words;
		if (!forms.has(type)) {
			const Form = props => React.createElement(type, props);
			forms.set(type, Form);
			steams.set(Form, type);
		}
		return forms.get(type);
	}
	/* What Steam has read from the address, for a page whose content is a function. A plugin that puts something around such
	 * a page need not pass it on. */
	const Address = React.createContext(null);
	const isPart = it => React.isValidElement(it);
	/* Copies, because plugins write into them. */
	const copy = (it, more) => ({ ...it, props: { ...it.props, ...more } });
	const asSteams = it => (isPart(it) && steams.has(it.type) ? { ...it, type: steams.get(it.type) } : it);

	return function page(left) {
		let entries = [],
			steam = null, // Steam's own entry
			now = null, // what the plugins have made of it, see build()
			content; // what Steam draws there, when that is not one part
		const shown = new Set();
		shown.delete = it => {
			const had = Set.prototype.delete.call(shown, it);
			if (had && !shown.size) left();
			return had;
		};
		const plugins = () => entries.map(it => it.plugin);
		/* Steam gives a function there what it reads from the address, or puts several things in a row. */
		const Content = props => {
			const address = React.useContext(Address);
			return typeof content === "function" ? content({ ...props, ...address }) : content;
		};
		function one({ children }) {
			if (isPart(children)) return { ...copy(children), type: formOf(children.type) };
			content = children;
			return React.createElement(Content);
		}
		/* While a plugin is left out, its changes are not made at all. */
		const made = without => (without.size && now ? make(without) : now);
		/* Draws the page's inside. A part of its own, so that it can be drawn again without the rest, and so that a
		 * mistake in there stays in there. */
		const Inside = ({ args, own, without, strict }) => {
			const draw = made(without)?.draw;
			return patches.keep(draw ? draw(args, strict) : own(...args), strict);
		};
		/* The same for a page that Steam draws in one piece, or when a plugin has put something else in its place. */
		const Whole = ({ address, without, strict }) => {
			const it = made(without),
				own = it ? (it.draw ? it.entry.props.children : it.whole) : one(steam.props);
			if (!address) return patches.keep(own, strict);
			return React.createElement(
				Address.Provider,
				{ value: address },
				patches.keep(isPart(own) ? copy(own, address) : own, strict),
			);
		};
		const careful = more => React.createElement(patches.Careful, { plugins, shown, ...more });

		/* Steam's part for a page whose renderFunc draws what is inside. `drew` is what that one drew last. */
		function own() {
			const inside = one(steam.props);
			if (typeof inside.props.renderFunc !== "function") return { inside };
			const draw = patches.seen(inside.props.renderFunc),
				it = { drew: null, broke: null };
			it.steam = (...args) => {
				try {
					return (it.drew = { out: draw(...args) }).out;
				} catch (error) {
					it.broke = { error };
					throw error;
				}
			};
			it.inside = copy(inside, { renderFunc: it.steam });
			return it;
		}
		/* -> { entry, draw, whole }: the entry for Steam's list, and either draw(args, strict) for the page's inside, or
		 * what stands in place of it all. Of a plugin's answer only the `children` count; the rest of the entry stays
		 * Steam's. A plugin that fails may have left its copy half changed. So then all of it is made once more, without
		 * that one. */
		function make(without = new Set()) {
			const failing = new Set();
			again: for (;;) {
				const it = own();
				let props = { ...steam.props, children: copy(it.inside) };
				for (const entry of entries) {
					const { plugin, key, fn } = entry;
					if (failing.has(entry) || without.has(plugin)) continue;
					try {
						const was = isPart(props.children) && copy(props.children);
						patches.run(plugin, key, () => {
							const said = fn(props);
							if (said && typeof said === "object") props = said;
							if (props.path !== steam.props.path || props.children == null)
								throw new TypeError("This is no page any more");
							if (was && isPart(props.children))
								props = { ...props, children: patches.put(plugin, was, props.children) };
						});
					} catch (error) {
						failing.add(entry);
						failed(plugin, error);
						continue again;
					}
				}
				const known = it.steam && typeof props.children.props?.renderFunc === "function",
					whole = known ? asSteams(props.children) : props.children;
				const draw = (args, strict) => {
					it.drew = it.broke = null;
					try {
						const out = whole.props.renderFunc(...args);
						if (out === undefined && !(it.drew && it.drew.out === undefined)) throw new TypeError("Nothing was drawn");
						return out;
					} catch (error) {
						if (!strict || it.broke?.error === error) throw error; // Steam's own goes on to Steam.
						if (!it.drew) it.steam(...args); // It may use React's hooks, and these have to be used at every drawing.
						return patches.instead(error);
					}
				};
				let children = careful({ inside: Whole });
				if (known)
					children = copy(whole, {
						renderFunc: (...args) => careful({ inside: Inside, own: it.steam, args, base: without }),
					});
				else if (typeof steam.props.children === "function") children = address => careful({ inside: Whole, address });
				return { entry: { ...steam, props: { ...steam.props, children } }, draw: known ? draw : null, whole };
			}
		}
		return {
			shown,
			get entries() {
				return entries;
			},
			change(more) {
				entries = more;
			},
			get stays() {
				return typeof steam?.props.children?.props?.renderFunc === "function";
			},
			take(entry) {
				steam = entry;
				return entry.props.children != null && typeof entry.props.children !== "boolean";
			},
			build() {
				const next = entries.length ? make() : null;
				if (!entries.length) return null; // The last one failed too often and is gone.
				now = next;
				return next.entry;
			},
			rest() {
				now = null;
			},
		};
	};
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyPageEntry };
