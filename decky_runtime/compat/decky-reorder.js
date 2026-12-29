/* ReorderableList: entries a person puts in order. Decky moves them with a held controller
 * button; here every row has two buttons, which also work with a pointer. Each move is saved. */
const createFrameyDeckyReorder = function ({ React: R }) {
	const h = R.createElement;
	const inOrder = entries => [...entries].sort((a, b) => a.position - b.position);
	/* When two entries are the same one, the surest sign first. Plugins often make them anew. */
	const SAME = [
		(a, b) => a.label === b.label && a.data === b.data,
		(a, b) => a.data !== undefined && a.data === b.data,
		(a, b) => a.label === b.label,
		(a, b, sameRow) => sameRow, // A guess.
	];
	/* Takes in the plugin's list. Each entry gets a lasting key, so what the plugin draws in a row
	 * moves along with it. The person's own order (`moved`, a list of keys) holds until the plugin
	 * changes the list. A new array alone is no change: a page may make one at every drawing. */
	const takeIn = (memory, given) => {
		const keys = [],
			free = new Set(memory.keys.keys());
		let sure = true;
		SAME.forEach((same, step) =>
			given.forEach((entry, row) => {
				if (keys[row] !== undefined) return;
				const found = [...free].filter(old => same(entry, memory.given[old], row === old));
				if (!found.length) return;
				if (step === SAME.length - 1 || (step && found.length > 1)) sure = false;
				keys[row] = memory.keys[found[0]];
				free.delete(found[0]);
			}),
		);
		given.forEach((entry, row) => (keys[row] ??= memory.next++));
		const looks = JSON.stringify([keys, given.map(entry => entry.position)]);
		if (!sure || looks !== memory.looks) memory.moved = null;
		return Object.assign(memory, { given, keys, looks });
	};
	/* The entries in the order shown. The plugin's own entries are left as they are. */
	const shown = ({ given, keys, moved }) =>
		moved ? moved.map((key, row) => ({ ...given[keys.indexOf(key)], position: given[row].position })) : given;
	const MOVES = [
		{ by: -1, says: "Move up", shows: "↑" },
		{ by: 1, says: "Move down", shows: "↓" },
	];
	function ReorderableList(p) {
		const [, redraw] = R.useState(0);
		const memory = takeIn(
			R.useRef({ given: [], keys: [], next: 0, looks: "", moved: null }).current,
			inOrder(p.entries || []),
		);
		const order = shown(memory),
			keys = memory.moved || memory.keys;
		const list = R.useRef(null),
			follow = R.useRef(null);
		R.useLayoutEffect(() => {
			if (!follow.current) return;
			// Stay on the entry that moved, so it can be moved again with the same button.
			const { row, by } = follow.current;
			follow.current = null;
			// The plugin may have locked or shortened its list meanwhile.
			const buttons = [...(list.current?.children[row]?.querySelectorAll("[data-framey-move]") || [])];
			const same = buttons.find(button => button.dataset.frameyMove === String(by));
			(!same || same.disabled ? buttons.find(button => !button.disabled) : same)?.focus();
		});
		const move = (from, by) => {
			const next = [...keys];
			next.splice(from + by, 0, ...next.splice(from, 1));
			memory.moved = next;
			follow.current = { row: from + by, by };
			const saved = shown(memory); // Before drawing again, which may forget the move.
			redraw(count => count + 1);
			p.onSave?.(saved);
		};
		const button = (row, { by, says, shows }) =>
			h(
				"button",
				{
					key: says,
					type: "button",
					"data-framey-move": String(by),
					"aria-label": typeof order[row].label === "string" ? says + ": " + order[row].label : says,
					disabled: !order[row + by],
					style: { minWidth: "44px", minHeight: "40px" },
					onClick: () => move(row, by),
				},
				shows,
			);
		const extra = p.fieldProps || {};
		return h(
			"div",
			{ role: "list", ref: list, className: "fy-decky-reorder" },
			order.map((entry, row) =>
				h(
					"div",
					{
						key: keys[row],
						role: "listitem",
						className: ["fy-decky-field", extra.className].filter(Boolean).join(" "),
						style: extra.style,
					},
					h("span", { style: { flex: 1, minWidth: 0 } }, entry.label),
					p.interactables ? h(p.interactables, { entry }) : null,
					p.disableReordering ? null : MOVES.map(kind => button(row, kind)),
				),
			),
		);
	}
	return { ReorderableList };
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyReorder };
