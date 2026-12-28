"use strict";
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { makeDom, TOK } = require("./harness");
const boot = t => {
  const e = makeDom({ loadFiles: ["fy-api.js", "fy-ui.js", "fy-pages.js"], before(w) { w.FY_RUNTIME = { panel_navigation: "launcher", panel_layout: "window", trusted_input: "off" }; } });
  t.after(() => e.window.close());
  e.K = e.window.Framey._k(TOK); e.FY = e.window.Framey;
  e.panel = e.document.querySelector('.fy-panel');
  return e;
};
test("selected window has matching surface and no sibling tabs or Back", t => {
  const e = boot(t);
  e.window.__bindFramey('fan','fixture-fan',{name:'Fan Control'}).register({render(box) { box.append(e.FY.button('Fan action','',()=>{})); }});
  e.FY.open('fan');
  const css = node => e.window.getComputedStyle(node);
  assert.equal(css(e.panel).backgroundColor,'rgb(16, 16, 24)');
  assert.equal(css(e.panel.querySelector('[role=tablist]')).display,'none');
  assert.equal(css(e.panel.querySelector('[aria-label=Back]')).display,'none');
  assert.equal(e.document.activeElement.textContent,'Fan action');
  assert.equal(e.panel.style.width,'560px');
  assert.equal(e.panel.style.height,'520px');
});
test("Escape closes selected window instead of navigating to another screen", t => {
  const e=boot(t);let backs=0;
  e.FY.open('#settings');
  e.K.setPageNavigation({index:0,count:2,onPage(){},onBack(){backs++}});
  e.panel.dispatchEvent(new e.window.KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}));
  assert.equal(backs,0);assert.equal(e.panel.style.display,'none');
});
test("private extra screen shortcuts are selected from the paged accordion", t => {
  const e=boot(t);
  e.K.windowPages=[{id:'#settings:support',name:'Support',render(box){box.textContent='Support screen'}}];
  e.FY.open('#settings:support');assert.equal(e.K.tab(),'#settings:support');
  assert.equal(e.panel.querySelector('[role=tabpanel]').textContent,'Support screen');
  e.K.setPanelLayout('compact');e.K.openLauncher();
  assert.equal(e.K.launcherWidth(),462);
  const toolbar=e.panel.querySelector('.fy-launcher');
  const buttons=()=>[...toolbar.querySelectorAll('[data-fy-launch]')].map(b=>b.dataset.fyLaunch);
  const seen=[];
  for(let i=0;i<10;i++){
    seen.push(...buttons());
    const next=toolbar.querySelector('[aria-label="Next shortcuts"]');
    if(!next||next.getAttribute('aria-disabled')==='true')break;
    next.click();
  }
  assert.ok(seen.includes('#modules'));assert.ok(seen.includes('#settings:support'));
});

const withHome = t => {
  const e=boot(t);
  e.FY.pages.home={render(box){box.append(e.FY.button('Home action','',()=>{}));}};
  e.window.__bindFramey('fan','fixture-fan',{name:'Fan Control'}).register({render(box){box.append(e.FY.button('Fan action','',()=>{}));}});
  e.escape=()=>(e.panel.contains(e.document.activeElement)?e.document.activeElement:e.document.body).dispatchEvent(new e.window.KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}));
  return e;
};
for(const route of ['#settings','#modules','#plugins','fan'])
  test("Escape does what Back does on "+route+", and closes Framey only from its first screen", t => {
    const e=withHome(t);
    e.FY.open('#home');e.FY.open(route);
    assert.equal(e.panel.querySelector('[aria-label=Back]').dataset.fyShown,'true');
    e.escape();
    assert.equal(e.K.tab(),'#home');assert.equal(e.panel.style.display,'flex');
    e.escape();
    assert.equal(e.panel.style.display,'none');
  });
test("Back to the first screen leaves the focus on something that can be used", t => {
  const e=withHome(t);
  e.FY.open('#home');e.FY.open('fan');
  const back=e.panel.querySelector('[aria-label=Back]');
  back.focus();back.click();
  assert.equal(e.document.activeElement.textContent,'Home action');
});
test("Escape uses a page's own Back when that is shown", t => {
  const e=withHome(t);let backs=0;
  e.FY.open('#settings');
  e.K.setPageNavigation({index:0,count:1,onBack(){backs++}});
  e.escape();
  assert.equal(backs,1);assert.equal(e.K.tab(),'#settings');
});
