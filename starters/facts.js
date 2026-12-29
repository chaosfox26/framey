Framey.register({
  render(box, api) {
    const facts = {
      "This plugin": api.id,
      "Its version": api.runtime.version,
      "Framey": api.runtime.framey,
      "Headset": api.runtime.platform,
      "Language": api.runtime.lang,
    };
    for (const name in facts) {
      const line = name + ": " + facts[name];
      box.append(Framey.el("", line));
    }
  },
});
