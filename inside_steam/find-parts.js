/* Looks for something in what Steam or a plugin has drawn. `undefined` when it is not there, and it never goes round
 * in circles. The plugin's own test may fail; then the search fails with it.
 *
 * inTree(tree, test, { walkable, ignore }) -> the first thing that passes, from the outside inwards
 * inDrawing(tree, test) -> the same, along the way that React's elements and parts hang together
 * inLists(element, tell) -> tell(it, thing, key) for each element that stands in a list of things among its properties, as what
 *                          a library's tab shows does */
const frameyFindParts = (() => {
	const MOST = 50000, // Things to look at. A game page has a few hundred.
		ROW = 50; // Longer than any row of tabs. A list of games is not looked through.
	/* Not one of Steam's games, whose values may be worked out as they are read. */
	const isPlain = it =>
		it !== null &&
		typeof it === "object" &&
		!it.$$typeof &&
		Object.getPrototypeOf(Object.getPrototypeOf(it) ?? {}) === null;
	function inTree(tree, test, { walkable = null, ignore = [] } = {}) {
		const seen = new Set(),
			left = [tree];
		while (left.length && seen.size < MOST) {
			const at = left.pop();
			if (at === null || typeof at !== "object" || seen.has(at)) continue;
			seen.add(at);
			if (test(at)) return at;
			const names = Array.isArray(at) ? at.keys() : (walkable ?? Object.keys(at));
			const inside = [];
			for (const name of names) if (!ignore.includes(name)) inside.push(at[name]);
			while (inside.length) left.push(inside.pop());
		}
		return undefined;
	}
	const inDrawing = (tree, test) => inTree(tree, test, { walkable: ["props", "children", "child", "sibling"] });
	function inLists({ props }, tell) {
		for (const name in props) {
			const list = props[name];
			if (name === "children" || !Array.isArray(list) || list.length > ROW) continue;
			for (const thing of list)
				if (isPlain(thing))
					for (const key of Object.keys(thing)) if (thing[key]?.$$typeof) tell(thing[key], thing, key);
		}
	}
	return Object.freeze({ inTree, inDrawing, inLists });
})();
if (typeof module !== "undefined" && module.exports) module.exports = { frameyFindParts };
