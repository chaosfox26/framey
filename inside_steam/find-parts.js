/* Looks for something in what Steam or a plugin has drawn. `undefined` when it is not there, and it never goes round
 * in circles. The plugin's own test may fail; then the search fails with it.
 *
 * inTree(tree, test, { walkable, ignore }) -> the first thing that passes, from the outside inwards
 * inDrawing(tree, test) -> the same, along the way that React's elements and parts hang together */
const frameyFindParts = (() => {
	const MOST = 50000; // Things to look at. A game page has a few hundred.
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
	return Object.freeze({ inTree, inDrawing });
})();
if (typeof module !== "undefined" && module.exports) module.exports = { frameyFindParts };
