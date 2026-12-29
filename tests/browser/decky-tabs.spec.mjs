import { test, expect } from "@playwright/test";
import { compatSource } from "../js/decky-compat-source.cjs";

/* A made-up twin of a store plugin's page: its own route with three tabs, a count beside two of
 * them that it finds through findModule, and a pop-up opened in the window findSP names. */
const TWIN = `(()=>{
const R=SP_REACT,h=R.createElement,ui=DFL;
const api=window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit.connect(2,"Example");
const films=["Waves","Clouds","Rain"];
function Film({name,closeModal}){return h(ui.ModalRoot,{onCancel:closeModal},h("p",null,"About "+name),h(ui.DialogButton,{onClick:closeModal},"Done"));}
function Page(){
	const [tab,setTab]=R.useState("all"),[mine,setMine]=R.useState([]);
	const {TabCount}=ui.findModule(m=>typeof m==="object"&&!!(m.TabCount&&m.TabTitle));
	const count=n=>()=>h("span",{className:TabCount},n);
	return h("div",{style:{marginTop:"40px",height:"calc(100% - 40px)"}},h(ui.Tabs,{activeTab:tab,onShowTab:setTab,tabs:[
		{id:"all",title:"Browse",renderTabAddon:count(films.length),content:h(ui.Focusable,null,films.map(name=>h(ui.DialogButton,{key:name,onClick:()=>{setMine(list=>[...list,name]);ui.showModal(h(Film,{name}),ui.findSP());}},name)))},
		{id:"mine",title:"Installed",renderTabAddon:count(mine.length),content:h("div",null,mine.join(", ")||"Nothing yet")},
		{id:"about",title:"About",content:h("p",null,"Made up")}]}));
}
api.routerHook.addRoute("/example-films",Page);
return {content:h(ui.PanelSection,{title:"Films"},h(ui.HoloDeck,null,h(ui.ButtonItem,{onClick:()=>ui.Navigation.Navigate("/example-films")},"Manage")))};
})`;

test("a page with tabs, counts and a pop-up works from the pointer and the keyboard", async ({ page }) => {
	await page.route("**/*", route =>
		route.request().url() === "https://framey.test/"
			? route.fulfill({
					contentType: "text/html",
					body: '<!doctype html><style>body{margin:0}#panel{height:600px}</style><div id="panel"></div>',
				})
			: route.abort(),
	);
	await page.goto("https://framey.test/");
	await page.addScriptTag({
		content:
			compatSource() +
			"\nwindow.parts={createFrameyDeckyHost,createFrameyViewRuntime,createFrameyDeckyMenus,createFrameyDeckySidebar};",
	});
	await page.evaluate(async source => {
		const { createFrameyDeckyHost, createFrameyViewRuntime, createFrameyDeckyMenus, createFrameyDeckySidebar } =
			window.parts;
		window.host = createFrameyDeckyHost(
			{ call: async () => null, events: { on: () => () => {} }, cleanup: () => () => {} },
			{
				name: "Example",
				nativeRoutes: true,
				createViewRuntime: createFrameyViewRuntime,
				createMenus: createFrameyDeckyMenus,
				createSidebar: createFrameyDeckySidebar,
			},
		);
		await window.host.load(source, "iife", document.getElementById("panel"));
	}, TWIN);
	const inside = page.frameLocator("iframe");
	await expect(inside.getByText("This part is not available here")).toBeVisible();
	await inside.getByRole("button", { name: "Manage" }).click();

	const tab = name => inside.getByRole("tab", { name });
	await expect(tab(/^Browse/)).toHaveAttribute("aria-selected", "true");
	await expect(tab(/^Browse/)).toHaveText("Browse3");
	await expect(tab(/^Installed/)).toHaveText("Installed0");
	expect((await tab(/^Browse/).boundingBox()).height).toBeGreaterThanOrEqual(44);

	// The page itself is a dialog too, so this one is named after its plugin.
	const popUp = inside.getByRole("dialog", { name: "Example dialog" });
	await inside.getByRole("button", { name: "Clouds" }).click();
	await expect(popUp).toContainText("About Clouds");
	await inside.getByRole("button", { name: "Done" }).click();
	await expect(popUp).toHaveCount(0);
	await expect(tab(/^Installed/)).toHaveText("Installed1");

	await tab(/^Installed/).click();
	await expect(inside.getByRole("tabpanel")).toHaveText("Clouds");
	await page.keyboard.press("ArrowRight");
	await expect(tab(/^About/)).toBeFocused();
	await expect(inside.getByRole("tabpanel")).toHaveText("Made up");
	await page.keyboard.press("ArrowRight");
	await expect(tab(/^Browse/)).toHaveAttribute("aria-selected", "true");

	const status = await page.evaluate(() => window.host.status());
	expect(status.unsupported.filter(name => name !== "layout.overflow")).toEqual(["DFL.HoloDeck"]);
	expect(status.errors).toEqual([]);
	await page.evaluate(() => window.host.dispose());
	await expect(page.locator("iframe")).toHaveCount(0);
});
