Framey.register({
  async render(box, api) {
    const words = Framey.el("", "Asking Steam");
    box.append(words);
    try {
      const r = await api.steam.read("visibleApps");
      const count = r.data.visibleCount;
      words.textContent = "Steam shows " + count;
    } catch (error) {
      words.textContent = "Steam did not answer";
    }
  },
});
