/* Puts a function of Framey's around one part of Steam's page, only where that part stands now.
 *
 * frameyChangePart(part, around) -> a function that gives Steam its own back. `part` is as React has it.
 *   around(draw, props) draws: draw() as Steam would, and draw(other) with other properties, which only a part that is
 *   a function can take. An error in `around` is Steam's page's error, so it must not have any of its own. */
const frameyChangePart = function (part, around) {
	const it = part.stateNode;
	if (typeof it?.render === "function") {
		const own = Object.hasOwn(it, "render"),
			real = it.render;
		const mine = () => around(() => real.call(it), it.props);
		it.render = mine;
		return () => {
			if (it.render !== mine) return;
			if (own) it.render = real;
			else delete it.render;
		};
	}
	const real = part.type;
	const mine = function (props, ...rest) {
		return around((other = props) => real.call(this, other, ...rest), props);
	};
	const both = fn => {
		for (const it of [part, part.alternate]) if (it) fn(it);
	};
	both(it => (it.type = mine));
	return () => both(it => it.type === mine && (it.type = real));
};
if (typeof module !== "undefined" && module.exports) module.exports = { frameyChangePart };
