Framey.register({
  async render(box, api) {
    const r = await api.call("look");
    const names = r.names || [r.error];
    for (const name of names) {
      box.append(Framey.el("", name));
    }
  },
});
