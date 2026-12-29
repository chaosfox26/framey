"use strict";
const { assert, stateOf, settle, boot, checked, panelSection, panelEvent, modernPanel } = require("./settings-fixture.js");
const { t, run } = require("./runner");

t("Settings starts with paged categories and no placement decision", async () => {
  const c = boot();
  await c.open(null);
  assert.deepEqual(c.all().map(node => node.getAttribute("aria-label")), ["Updates"]);
  assert.deepEqual(c.scan(() => c.all().map(node => node.getAttribute("aria-label"))).flat(), ["Updates", "Preferences", "Decky", "Upkeep checks", "Memory", "Support"]);
  assert.ok(!c.box.textContent.includes("Above bottom bar"));
  const next = [...c.d.querySelectorAll('[role="navigation"] [role="button"]')].find(node => node.textContent === "Next");
  next.click();
  await settle();
  assert.ok(c.has("Preferences"));
  await c.click("Preferences");
  assert.equal(c.all().length, 1);
  assert.equal(c.find("Check automatically").getAttribute("aria-checked"), "false");
  assert.equal(c.sent("panel_status").length, 0);
  assert.equal(c.sent("panel_mode").length, 0);
});

t("damaged Settings separates recovery text from its repair control screen", async () => {
  const c = boot({ status: { settings_state: "corrupt" } });
  await c.open("Support");
  const screens = c.scan(() => ({ text: c.visibleText(), repair: c.all().some(node => node.getAttribute("aria-label") === "Repair settings") }));
  assert.ok(screens.some(screen => screen.text.includes("Settings file is damaged") && !screen.repair));
  assert.ok(screens.some(screen => screen.repair && !screen.text.includes("Settings file is damaged")));
});

t("ordinary Options categories never expose or request panel mode choices", async () => {
  const c = boot();
  await c.open(null);
  for (const category of ["Updates", "Preferences", "Decky", "Upkeep checks", "Memory", "Support"]) {
    c.go(category);
    const screens = c.scan(() => c.visibleText());
    assert.ok(screens.every(text => !text.includes("Above bottom bar") && !text.includes("Beside active app")));
  }
  assert.equal(c.sent("panel_status").length, 0);
  assert.equal(c.sent("panel_mode").length, 0);
});

t("Support panel diagnostics are lazy read-only pages with manual Retry", async () => {
  const c = boot();
  await c.open("Support");
  assert.equal(c.sent("panel_status").length, 0);
  await c.click("Panel status");
  await settle();
  assert.ok(c.text().includes("Panel host: compact"));
  assert.ok(c.scan(() => panelSection(c).querySelectorAll('[role="option"]').length).every(count => count === 0));
  await c.click("Retry");
  assert.equal(c.sent("panel_status").length, 2);
  assert.equal(c.sent("panel_mode").length, 0);
});

t("legacy panel hosts are described without claiming active-app placement", async () => {
  for (const [mode, expected] of [["embedded", "Recovery"], ["dashboard", "Steam dashboard"], ["floating", "floating"]]) {
    const c = boot({ panel_status: { mode, available: true, active: true } });
    await c.open("Panel status");
    assert.ok(c.text().includes(expected));
    assert.ok(!c.text().includes("Beside active app"));
    assert.equal(c.sent("panel_mode").length, 0);
  }
});

t("an unavailable diagnostic read stays bounded and Retry can recover it", async () => {
  const c = boot({ panel_status: { error: "unknown" } });
  await c.open("Panel status");
  assert.ok(c.text().includes("unavailable"));
  assert.ok(!c.text().includes("unknown"));
  c.R.panel_status = { mode: "embedded", available: false, active: true };
  await c.click("Retry");
  assert.ok(c.text().includes("Recovery"));
  assert.equal(c.sent("panel_mode").length, 0);
  assert.ok(c.has("Check for updates"));
});

t("a pending diagnostic read never blocks an unrelated preference save", async () => {
  let read;
  const c = boot({ panel_status: () => new Promise(resolve => { read = resolve; }) });
  c.R.prefs_set = () => stateOf({ notify_plugins: true });
  await c.open("Panel status");
  assert.equal(c.find("Retry").getAttribute("aria-disabled"), "true");
  await c.click("Retry");
  assert.equal(c.sent("panel_status").length, 1);
  await c.click("Tell me about plugin updates");
  assert.equal(c.find("Tell me about plugin updates").getAttribute("aria-checked"), "true");
  read(modernPanel("window"));
  await settle();
  c.go("Panel status");
  assert.ok(c.text().includes("Panel host: window"));
  assert.equal(c.sent("panel_mode").length, 0);
});

t("malformed diagnostic status never replaces the confirmed host", async () => {
  for (const reply of [{}, { ok: true }, { mode: "compact", active: true }, modernPanel("invalid"), modernPanel("compact", { placements: [] }), modernPanel("compact", { placements: { compact: true, window: "yes" } }), modernPanel("compact", { layout: "dashboard" }), modernPanel("compact", { pending: true, requested_mode: "invalid" }), modernPanel("compact", { input_notice: {} })]) {
    const c = boot();
    await c.open("Panel status");
    c.R.panel_status = reply;
    await c.click("Retry");
    assert.ok(c.text().includes("Panel host: compact"));
    assert.ok(c.text().includes("did not confirm"));
  }
});

t("pending host status can be confirmed by an event or one manual Retry without polling", async () => {
  const c = boot({ panel_status: modernPanel("window", { requested_mode: "compact", pending: true }) });
  await c.open("Panel status");
  assert.ok(c.text().includes("pending"));
  panelEvent(c, modernPanel("compact"));
  await settle();
  assert.ok(c.text().includes("Panel host: compact"));
  c.R.panel_status = modernPanel("window");
  await c.click("Retry");
  assert.ok(c.text().includes("Panel host: window"));
  assert.equal(c.sent("panel_status").length, 2);
  c.env.clock.tick(60000);
  await settle();
  assert.equal(c.sent("panel_status").length, 2);
});

t("diagnostic pointer notices remain supplied, bounded, and rendered as text", async () => {
  const notice = "<img src=x onerror=alert(1)>" + "x".repeat(300);
  const c = boot({ panel_status: modernPanel("compact", { input_notice: notice }) });
  await c.open("Panel status");
  assert.ok(c.scan(() => panelSection(c).textContent).join("").includes(notice.slice(0, 240)));
  assert.ok(!c.scan(() => panelSection(c).textContent).join("").includes(notice.slice(0, 241)));
  assert.equal(panelSection(c).querySelector("img"), null);
});

t("only validated private layouts update presentation from diagnostic replies or events", async () => {
  const c = boot();
  const layouts = [];
  const original = c.w.__S.K.setPanelLayout;
  c.w.__S.K.setPanelLayout = layout => { layouts.push(layout); return original(layout); };
  await c.open("Panel status");
  assert.deepEqual(layouts, ["compact"]);
  panelEvent(c, modernPanel("window"));
  await settle();
  assert.deepEqual(layouts, ["compact", "window"]);
  panelEvent(c, modernPanel("compact", { layout: "dashboard" }));
  await settle();
  assert.deepEqual(layouts, ["compact", "window"]);
  assert.ok(c.text().includes("Panel host: window"));
});

t("a missing presentation helper keeps diagnostics and Options usable", async () => {
  const c = boot();
  delete c.w.__S.K.setPanelLayout;
  await c.open("Panel status");
  assert.ok(c.text().includes("Panel host: compact"));
  assert.ok(c.has("Check for updates"));
});

t("diagnostic replies and events after leaving Options cannot repaint the destination", async () => {
  let finish;
  const c = boot({ panel_status: () => new Promise(resolve => { finish = resolve; }), list: [], store: [] });
  await c.open("Panel status");
  c.FY.pages.settings.leave();
  c.FY.pages.modules.render(c.box);
  await settle();
  const destination = c.text();
  const layout = c.d.querySelector(".fy-panel").dataset.fyLayout;
  finish(modernPanel("compact"));
  panelEvent(c, modernPanel("window"));
  await settle();
  assert.equal(c.text(), destination);
  assert.equal(c.d.querySelector(".fy-panel").dataset.fyLayout, layout);
  assert.ok(c.text().includes("No plugins yet. Add one from the Store."));
});

t("panel subscriptions are replaced on rerender and removed on leave/dispose", async () => {
  const c = boot();
  const baseline = c.FY.diag().subs;
  await c.open();
  assert.equal(c.FY.diag().subs, baseline + 1);
  await c.open();
  assert.equal(c.FY.diag().subs, baseline + 1);
  c.FY.pages.settings.leave();
  assert.equal(c.FY.diag().subs, baseline);
  await c.open();
  c.FY.pages.settings.dispose();
  assert.equal(c.FY.diag().subs, baseline);
});

run();
