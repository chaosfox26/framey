"use strict";
// What a plugin may ask of a pop-up besides its content: to hear that it closed, and wishes Framey does not know.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { withBoth, openPlugin, panel } = require("./decky-renderers.cjs");

/* A panel with one button. It opens a pop-up with these options, and the plugin's own work goes on after it. */
const opener = (options, content = `h(DFL.ConfirmModal,{strTitle:"Sure?"})`) =>
	panel(
		`h("button",{onClick:()=>{window.modal=DFL.showModal(${content},undefined,${options});window.log.push("after");}},"Open")`,
		"window.log=[]",
	);
async function opened(t, create, options, content) {
	const e = await openPlugin(t, create, opener(options, content));
	e.click(e.find("main button"));
	assert.deepEqual([...e.realm.log], ["after"]);
	assert.ok(e.find("dialog"));
	return { ...e, log: e.realm.log };
}
const press = (e, name) => e.click(e.all("dialog button").find(button => button.textContent === name));
const TELLS = `{fnOnClose:()=>window.log.push("closed")}`;

const WAYS = {
	"its OK button": e => press(e, "OK"),
	"its Cancel button": e => press(e, "Cancel"),
	"Framey's Close button": e => press(e, "Close"),
	Back: e => e.act(() => e.find("dialog").dispatchEvent(new e.realm.Event("cancel", { cancelable: true }))),
	"the plugin": e => e.act(() => e.realm.modal.Close()),
	"the page going away": e => e.host.dispose(),
};
withBoth(test, "a pop-up without a title of its own opens", async (t, create) => {
	const e = await opened(t, create, "{strTitle:null}");
	assert.deepEqual(e.host.status().errors, []);
});
for (const [way, close] of Object.entries(WAYS))
	withBoth(test, "fnOnClose is called once when a pop-up is closed by " + way, async (t, create) => {
		const e = await opened(t, create, TELLS);
		close(e);
		e.realm?.modal.Close();
		assert.deepEqual([...e.log], ["after", "closed"]);
		assert.equal(e.host.status().dialogCount, 0);
		assert.deepEqual(e.host.status().unsupported, []);
		assert.deepEqual(e.host.status().errors, []);
	});

withBoth(test, "fnOnClose survives Update, and waits until the pop-up has really closed", async (t, create) => {
	const e = await opened(t, create, TELLS);
	e.act(() => e.realm.modal.Update(e.realm.SP_REACT.createElement(e.realm.DFL.ModalRoot, null, "second")));
	assert.deepEqual([...e.log], ["after"]);
	e.act(() => e.realm.modal.Close());
	assert.deepEqual([...e.log], ["after", "closed"]);
});

withBoth(test, "a mistake in fnOnClose stays out of the page", async (t, create) => {
	for (const mistake of [`()=>{throw new Error("own mistake")}`, `async()=>{throw new Error("own mistake")}`]) {
		const e = await opened(t, create, `{fnOnClose:${mistake}}`);
		press(e, "OK");
		await new Promise(resolve => setImmediate(resolve));
		assert.equal(e.find("dialog"), null);
		assert.deepEqual(e.host.status().errors, ["own mistake"]);
		assert.equal(e.host.status().panel, "mounted");
		e.click(e.find("main button"));
		assert.ok(e.find("dialog"), "The next one still opens");
	}
});

withBoth(test, "fnOnClose may open the next pop-up, but not in a page that is going away", async (t, create) => {
	const again = `{fnOnClose(){window.log.push("closed");DFL.showModal(h(DFL.ModalRoot,null,"next"),undefined,{fnOnClose:()=>window.log.push("next closed")})}}`;
	const e = await opened(t, create, again);
	press(e, "OK");
	assert.match(e.find("dialog").textContent, /next/);
	const other = await opened(t, create, again);
	other.host.dispose();
	assert.deepEqual([...other.log], ["after", "closed"]);
	assert.equal(other.host.status().dialogCount, 0);
});

withBoth(test, "a size and other wishes are noted, and the pop-up opens", async (t, create) => {
	const e = await opened(
		t,
		create,
		`{popupWidth:900,popupHeight:"tall",bForcePopOut:true,browserContext:{},somethingNew:1,fnOnClose:"no function",bHideActionIcons:false,notGiven:undefined}`,
	);
	assert.match(e.find("dialog").textContent, /Sure\?/);
	assert.deepEqual(
		e.host.status().unsupported,
		["bForcePopOut", "browserContext", "fnOnClose", "popupHeight", "popupWidth", "somethingNew"].map(
			name => "dialogs." + name,
		),
	);
	press(e, "OK");
	assert.equal(e.find("dialog"), null);
	assert.deepEqual(e.host.status().errors, []);
});
