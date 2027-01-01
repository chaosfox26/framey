/* Draws a piece of Steam's page that plugins have changed, so that no mistake of theirs reaches Steam's own drawing.
 *
 * What a plugin's function hands back is drawn by React later, where no `try` helps. So each such piece stands in a part
 * of Framey's. When drawing it fails, the same piece is drawn without any plugin. If that fails too, the error is Steam's
 * own: it goes on to Steam, and nobody is counted for it. Otherwise the plugins come back one after another, the oldest
 * first. Whoever breaks it again has failed once, and stays out of this piece until the page is opened anew. React does
 * all of this before the screen changes.
 *
 * React writes each error it catches to Steam's error reporter (mistakes.js). So what is a plugin's mistake comes here
 * by broken(), without an error in React's drawing. What React still catches here came out of a part of Steam's own.
 *
 * Where it is known whose mistake it was, nobody is looked for. A plugin's own part that takes something of Steam's with it
 * comes by leaves(): the piece is drawn without that plugin. What fails after the drawing, in an effect, comes by heard():
 * the drawing was right, so it stays. Both count once until the page is opened anew.
 *
 * <Careful inside plugins shown again without base …more>
 *   inside(props) -> the part that draws. It gets all of these, `without`: the plugins to leave out (a Set), and
 *                    `strict`: is there still a plugin whose mistake this could be?
 *   plugins()     -> who changed this piece, the oldest first
 *   base          -> optional, a Set of plugins that are left out from the beginning
 *   shown         -> optional, a Set that holds what draws this piece again, for as long as it is on the screen
 *   anew(without) -> optional, a text. With another one than before, the piece begins from nothing
 *   again, without -> optional, for a part that draws by itself: how to have it drawn again, and its own Set */
const createFrameyCareful = function ({ React, mistakes, failed }) {
	const SURE = {}; // Not true: React hands something of its own over in that place.
	const MOST = 20; // React ends a piece that is drawn anew 50 times in a row. Beyond this, all have failed.
	const searching = new Set(); // The pieces that look for whose mistake it was. One may stand inside another.
	/* A piece has worked only when all those inside it are through as well. So the innermost one goes on first. */
	function next() {
		const all = [...searching];
		if (all.length && all.every(it => it.search.drawn)) all.pop().step();
	}
	return class Careful extends React.Component {
		constructor(props) {
			super(props);
			this.state = { broke: null };
			this.without = props.without ?? new Set(props.base);
			this.told = null; // { error }: a mistake that was said during a drawing, and not seen to yet
			this.search = null; // { error, left: who is still to come back, tried, at: who just did, blamed, drawn }
			this.good = null; // Whose changes were in it when it last worked
			this.late = new Set(); // Whose mistakes after a drawing were counted
			this.redraw = () => this.forceUpdate();
		}
		static getDerivedStateFromError(error) {
			return { broke: { error } };
		}
		left() {
			return [...new Set(this.props.plugins())].filter(plugin => !this.without.has(plugin));
		}
		/* The first drawing since somebody came or went: with other hooks than before, React lets it only begin anew. That
		 * is nobody's mistake. */
		differs() {
			return !this.search && this.good !== null && this.good !== this.left().join();
		}
		render() {
			const { broke } = this.state;
			if (broke && !(this.search ? this.search.at : this.left().length) && !this.differs()) throw broke.error;
			if (broke) {
				/* A piece inside that goes now would otherwise take this one for drawn, before componentDidCatch comes. */
				if (this.search) this.search.drawn = false;
				return null; // For no moment that anybody sees: componentDidCatch comes at once.
			}
			const { inside, anew, ...rest } = this.props;
			const what = { ...rest, without: this.without, strict: this.left().length > 0, key: anew?.(this.without) };
			return React.createElement(mistakes.Near.Provider, { value: this }, React.createElement(inside, what));
		}
		/* Told as the drawing goes onto the page. It is drawn again before anybody sees it. */
		broken(error) {
			this.told ||= { error };
			this.forceUpdate();
		}
		/* From the guard around a plugin's part (room-guards.js). -> was that plugin's change in this piece? */
		leaves(plugin, error) {
			if (!this.left().includes(plugin)) return false;
			const { search } = this;
			this.without.add(plugin);
			if (search) {
				search.sure = true;
				if (search.at === plugin) search.at = null;
			}
			failed(plugin, error);
			(this.props.again ?? this.redraw)();
			return true;
		}
		heard(plugin, error) {
			if (this.late.has(plugin)) return;
			this.late.add(plugin);
			failed(plugin, error);
		}
		/* This piece as it is without any plugin. Not where it is drawn by a class: that one can be drawn only once. */
		alone() {
			const { inside, anew: _, again, ...rest } = this.props;
			return again
				? null
				: React.createElement(inside, { ...rest, without: new Set(this.props.plugins()), strict: false });
		}
		seen() {
			const { told } = this;
			this.told = null;
			if (told && (this.search ? this.search.at : this.left().length)) this.componentDidCatch(told.error, SURE);
			return !!told;
		}
		/* What a plugin's own code did needs no search when it is alone. What a part of Steam's did may be Steam's own. */
		componentDidCatch(error, sure) {
			const { search } = this;
			if (this.differs()) this.good = null;
			else if (search) {
				search.blamed.push(search.at);
				this.without.add(search.at);
				search.at = null;
				search.drawn = false;
			} else {
				const all = this.left(),
					left = (all.length > 1 || sure !== SURE) && all.length <= MOST ? all : [];
				this.search = { error, left, tried: null, at: null, blamed: left.length ? [] : all, drawn: false };
				for (const plugin of all) this.without.add(plugin);
				searching.add(this);
			}
			this.setState({ broke: null });
			this.props.again?.();
		}
		step() {
			const { search } = this,
				redraw = this.props.again ?? this.redraw;
			if (search.left.length) {
				search.tried = search.at = search.left.shift();
				search.drawn = false;
				this.without.delete(search.at);
				redraw();
				return;
			}
			this.search = null;
			searching.delete(this);
			/* It worked with all of them this time, so it may have been Steam's. One stays out of this piece all the same,
			 * or this could go on for ever, but nobody is counted. */
			if (!search.blamed.length && !search.sure) {
				this.without.add(search.tried);
				redraw();
			}
			for (const plugin of search.blamed) failed(plugin, search.error);
			next();
		}
		componentDidMount() {
			this.props.shown?.add(this.redraw);
			this.worked();
		}
		worked() {
			if (this.seen()) return false;
			if (!this.state.broke && !this.search) this.good = this.left().join();
			return true;
		}
		componentDidUpdate() {
			if (!this.worked()) return;
			if (!this.search || this.state.broke) return;
			this.search.drawn = true;
			next();
		}
		componentWillUnmount() {
			this.props.shown?.delete(this.redraw);
			if (searching.delete(this)) next();
		}
	};
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyCareful };
