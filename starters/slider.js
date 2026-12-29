Framey.register({
  async render(box, api) {
    // Ask backend.py what was saved last time.
    const saved = await api.call("read");
    const slider = api.ui.slider({
      label: "Brightness",
      min: 0,
      max: 100,
      value: saved.level || 0,
      onchange(level) {
        api.call("save", level);
      },
    });
    box.append(slider);
  },
});
