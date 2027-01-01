import { test, expect } from "@playwright/test";
import { readFileSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { spawnSync } from "node:child_process";

const root = resolve(import.meta.dirname, "../..");

// Imports a made-up plugin the way Framey does, and opens it in Framey's window.
async function withPlugin(page, source, check) {
	const temporary = mkdtempSync(join(tmpdir(), "framey-decky-wrapper-"));
	try {
		const builder = spawnSync(
			"python3",
			[
				"-I",
				"-B",
				"-c",
				`import sys,json,io,zipfile,hashlib
sys.path.insert(0,sys.argv[1])
from decky_runtime.importer import import_plugin
from decky_runtime.runtime import frontend_bundle
source=sys.stdin.read();out=io.BytesIO()
with zipfile.ZipFile(out,'w') as z:
 z.writestr('probe/plugin.json',json.dumps({'name':'Route Probe','api_version':2,'flags':[]}))
 z.writestr('probe/package.json',json.dumps({'version':'1.0.0','type':'module'}))
 z.writestr('probe/dist/index.js',source)
 z.writestr('probe/LICENSE','Independently authored test fixture')
raw=out.getvalue();import_plugin(raw,hashlib.sha256(raw).hexdigest(),sys.argv[2],'decky-route-probe')
print(frontend_bundle())`,
				root,
				join(temporary, "plugin"),
			],
			{ input: source, encoding: "utf8", timeout: 10000 },
		);
		expect(builder.status, builder.stderr).toBe(0);
		await page.setViewportSize({ width: 800, height: 720 });
		await page.route("**/*", route =>
			route.request().url() === "https://framey.test/"
				? route.fulfill({ contentType: "text/html", body: '<!doctype html><body style="margin:0"></body>' })
				: route.abort(),
		);
		await page.goto("https://framey.test/");
		await page.evaluate(provider => {
			window.FY_RUNTIME = { panel_layout: "window", panel_navigation: "launcher", trusted_input: "require" };
			window.fyCall = function (raw) {
				const request = JSON.parse(raw);
				(window.sent ??= []).push(raw);
				if (!request.id) return;
				const response =
					request.method === "decky_runtime_frontend"
						? { abi: 1, generation: 1, version: "0.1.0", source: provider }
						: request.method === "state_get"
							? { order: [], hidden: [] }
							: {};
				queueMicrotask(() => Framey._reply(request.gen, request.id, response));
			}.bind(null);
		}, builder.stdout);
		const core = [
			"inject.js",
			"fy-registry.js",
			"fy-shell.js",
			"fy-launcher.js",
			"fy-optional.js",
			"fy-api.js",
			"fy-move.js",
			"fy-notes.js",
			"fy-ui.js",
			"fy-pages.js",
		]
			.map(file => readFileSync(join(root, file), "utf8"))
			.join("\n");
		await page.addScriptTag({ content: `(function(__fyt){${core}\n})('wrapper-core-token');` });
		const original = readFileSync(join(temporary, "plugin/vendor/decky/dist/index.js"), "utf8");
		expect(original).toBe(source);
		const generated = readFileSync(join(temporary, "plugin/main.js"), "utf8");
		await page.addScriptTag({
			content: `(function(Framey){${generated}\n})(window.Framey._k('wrapper-core-token').bind('decky-route-probe','wrapper-plugin-token',{name:'Route Probe'}));`,
		});
		await page.evaluate(() => Framey.open("decky-route-probe"));
		await check();
	} finally {
		rmSync(temporary, { recursive: true, force: true });
	}
}

test("the optional runtime mounts an imported fixture and opens its native route", async ({ page }) => {
	const source = `
const api = window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit.connect(2, 'Route Probe');
api.routerHook.addRoute('/route-probe/:value', () => SP_REACT.createElement('p', null, 'Route value: '+DFL.useParams().value));
export default () => ({content: SP_REACT.createElement('div', null,
 SP_REACT.createElement(DFL.Button, {onClick:()=>DFL.Navigation.Navigate('/route-probe/42')}, 'Open plugin view'),
 SP_REACT.createElement(DFL.Button, {onClick:()=>{try{DFL.findModuleChild(()=>false)}catch{}}}, 'Check unavailable feature'))});
`;
	await withPlugin(page, source, async () => {
		const frame = page.frameLocator('iframe[title="Route Probe compatibility panel"]');
		await expect(frame.getByRole("button", { name: "Open plugin view" })).toBeVisible({ timeout: 3000 });
		await frame.getByRole("button", { name: "Open plugin view" }).click();
		const dialog = frame.getByRole("dialog", { name: "Route Probe custom route" });
		await expect(dialog).toBeVisible();
		await expect(dialog).toContainText("Route value: 42");
		await dialog.getByRole("button", { name: "Close", exact: true }).click();
		await expect(dialog).toHaveCount(0);
		await expect(frame.getByRole("button", { name: "Open plugin view" })).toBeVisible();
		await frame.getByRole("button", { name: "Check unavailable feature" }).click();
		await expect(page.locator(".fy-panel")).toContainText("Part of this plugin may not work in Framey.");
		await expect(page.locator(".fy-panel")).not.toContainText("modules.findModuleChild");
	});
});

test("leaving a plugin's tab saves what was typed, tells the plugin, and stops its work", async ({ page }) => {
	const source = `
const api = window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit.connect(2, 'Route Probe');
const tell = (...args) => { api.call('note', ...args).catch(() => {}); };
function Panel() {
 const [text, setText] = SP_REACT.useState('');
 SP_REACT.useEffect(() => {
  const timer = setInterval(() => tell('tick'), 20);
  return () => { clearInterval(timer); tell('clean-up'); };
 }, []);
 return SP_REACT.createElement(DFL.TextField, {label: 'Name', value: text,
  onChange: event => setText(event.target.value), onBlur: event => tell('typed', event.target.value)});
}
export default () => ({content: SP_REACT.createElement(Panel), onDismount() {
 tell('dismount');
 for (let i = 1; i <= 12; i++) tell('last-' + i);
}});
`;
	await withPlugin(page, source, async () => {
		const field = page.frameLocator('iframe[title="Route Probe compatibility panel"]').getByRole("textbox");
		const notes = () =>
			page.evaluate(() =>
				window.sent.flatMap(
					raw =>
						/"(typed|clean-up|dismount|tick|last-\d+)"(?:,"([^"]*)")?/.exec(raw)?.slice(1, 3).join(" ").trim() ?? [],
				),
			);
		await field.click();
		await page.keyboard.type("Example");
		await expect.poll(notes).toContain("tick");
		await page.evaluate(() => Framey.open("#modules"));
		await expect(field).toHaveCount(0);
		expect((await notes()).filter(note => note !== "tick")).toEqual([
			"typed Example",
			"dismount",
			...Array.from({ length: 12 }, (_, i) => "last-" + (i + 1)), // More than are asked at once.
			"clean-up",
		]);
		const before = (await notes()).length;
		await page.waitForTimeout(200);
		expect((await notes()).length).toBe(before);
		await page.evaluate(() => Framey.open("decky-route-probe"));
		await expect(field).toBeVisible();
	});
});

/* As a plugin that draws a chart once its answer from the internet has come: the page is long open by then. */
test("a chart drawn after the page opened stays, and a page that breaks then is reported with its reason", async ({
	page,
}) => {
	const source = `
class Chart extends SP_REACT.Component {
 constructor(props) { super(props); this.state = {}; }
 static getDerivedStateFromProps(props, state) {
  return props.points === state.seen ? null : {seen: props.points, offset: {left: props.points.length}};
 }
 render() {
  return SP_REACT.createElement('svg', {width: 200, height: 80, role: 'img', 'aria-label': 'History'},
   SP_REACT.createElement('path', {d: 'M ' + this.state.offset.left + ' 0 L 200 80', stroke: 'red'}));
 }
}
function Panel() {
 const [points, setPoints] = SP_REACT.useState(null);
 const [broken, setBroken] = SP_REACT.useState(false);
 SP_REACT.useEffect(() => { const timer = setTimeout(() => setPoints([1, 2, 3]), 50); return () => clearTimeout(timer); }, []);
 if (broken) throw new Error('made-up mistake');
 return SP_REACT.createElement('div', null, points ? SP_REACT.createElement(Chart, {points}) : 'Loading',
  SP_REACT.createElement(DFL.Button, {onClick: () => setBroken(true)}, 'Break'));
}
export default () => ({content: SP_REACT.createElement(Panel), onDismount() { throw new Error('goodbye failed'); }});
`;
	await withPlugin(page, source, async () => {
		const frame = page.frameLocator('iframe[title="Route Probe compatibility panel"]');
		await expect(frame.getByRole("img", { name: "History" })).toBeVisible({ timeout: 3000 });
		const failures = () =>
			page.evaluate(() =>
				window.sent
					.map(raw => JSON.parse(raw))
					.filter(m => m.method === "fail")
					.map(m => m.arg),
			);
		expect(await failures()).toEqual([]);
		await frame.getByRole("button", { name: "Break" }).click();
		await expect(page.locator(".fy-panel")).toContainText("This page stopped working. Leave it and open it again.");
		await expect(page.locator("iframe")).toHaveCount(0);
		expect(await failures()).toEqual([{ id: "decky-route-probe", what: "render", msg: "made-up mistake" }]);
	});
});
