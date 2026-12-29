Framey.register({
  render(box, api) {
    const words = Framey.el("", "It looks at you.");
    const cat = api.ui.button({
      label: "The cat",
      async onclick() {
        const what = await api.ui.menu({
          title: "The cat",
          items: ["Feed it", "Pet it", "Play"],
        });
        // Nothing was picked: the menu was closed.
        if (!what) return;
        words.textContent = what + ": it purrs.";
      },
    });
    box.append(cat, words);
  },
});
