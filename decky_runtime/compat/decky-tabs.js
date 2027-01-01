/* Tabs: a row of titles with one page below it, as Steam's library and media pages have. */
const createFrameyDeckyTabs = function ({ React: R, buttons }) {
	const h = R.createElement;
	const NONE = {};
	const css = `
.fy-decky-tabs{display:flex;flex-direction:column;box-sizing:border-box;width:100%;height:100%;min-width:0;min-height:0}
.fy-decky-tab-row{display:flex;gap:4px;flex:none;overflow-x:auto;padding:4px;scrollbar-color:#738b9e #0e141b}
.fy-decky-tab{display:flex;align-items:center;gap:8px;flex:none;min-height:44px;padding:10px 14px;border:0;border-radius:6px;background:transparent;color:#dce8f2}
.fy-decky-tab:hover{background:#213243}
.fy-decky-tab[aria-selected=true]{background:#253e52;color:#fff;font-weight:600}
.fy-decky-tab:focus-visible{outline:2px solid #89caff;outline-offset:-2px}
.fy-decky-tab-count{color:#b8c9d7;font-weight:400}
.fy-decky-tab-page{flex:1;min-width:0;min-height:0;overflow:auto;padding:8px 4px;scrollbar-color:#738b9e #0e141b}
`;
	const reachable =
		"button:not(:disabled),input:not(:disabled),select:not(:disabled),textarea:not(:disabled),a[href],[tabindex='0']";
	function Tabs(p) {
		const tabs = (p.tabs || []).filter(Boolean);
		const [own, setOwn] = R.useState(undefined);
		const prefix = R.useId(),
			titles = R.useRef(new Map()),
			page = R.useRef(null),
			byKey = R.useRef(false);
		const wanted = p.activeTab === undefined ? own : p.activeTab;
		const active = tabs.find(tab => tab.id === wanted) || tabs[0];
		/* What the controller's buttons do while this tab is open, unless something in it wants them itself. */
		const ref = buttons?.useControl(active?.footer || NONE);
		R.useEffect(() => {
			// Somebody walking along the titles with the arrow keys must not be pulled off them.
			if (p.autoFocusContents && !byKey.current) page.current?.querySelector(reachable)?.focus({ preventScroll: true });
			byKey.current = false;
		}, [active?.id]);
		const show = tab => {
			if (tab === active) return;
			setOwn(tab.id);
			p.onShowTab?.(tab.id);
		};
		const keyboard = event => {
			const at = tabs.indexOf(active),
				last = tabs.length - 1;
			const next = {
				ArrowLeft: at > 0 ? at - 1 : last,
				ArrowRight: at < last ? at + 1 : 0,
				Home: 0,
				End: last,
			}[event.key];
			if (next === undefined || event.target !== event.currentTarget) return;
			event.preventDefault();
			byKey.current = next !== at;
			titles.current.get(tabs[next].id)?.focus();
			show(tabs[next]);
		};
		const title = tab =>
			h(
				"button",
				{
					type: "button",
					key: tab.id,
					id: prefix + "-tab-" + tab.id,
					role: "tab",
					className: "fy-decky-tab",
					"aria-selected": tab === active,
					"aria-controls": prefix + "-page",
					tabIndex: tab === active ? 0 : -1,
					ref: node => {
						if (node) titles.current.set(tab.id, node);
						else titles.current.delete(tab.id);
					},
					onClick: () => show(tab),
					onKeyDown: keyboard,
				},
				h("span", { className: "fy-decky-tab-title" }, tab.title),
				tab.renderTabAddon?.(),
			);
		return h(
			"div",
			{ className: "fy-decky-tabs", ref },
			h("style", null, css),
			h("div", { role: "tablist", className: "fy-decky-tab-row" }, tabs.map(title)),
			active
				? h(
						"div",
						{
							key: active.id, // Another tab's page starts afresh.
							id: prefix + "-page",
							role: "tabpanel",
							"aria-labelledby": prefix + "-tab-" + active.id,
							className: "fy-decky-tab-page",
							ref: page,
						},
						active.content,
					)
				: null,
		);
	}
	return { Tabs };
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyTabs };
