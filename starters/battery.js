Framey.register({
  async render(box, api) {
    const r = await api.call("battery");
    const text = r.error || r.percent + " %";
    box.append(
      Framey.el("font-size: 64px", text),
    );
  },
});
