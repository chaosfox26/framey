const api = Framey.register({
  render(box) {
    box.append(api.ui.button({
      label: "Open the big page",
      onclick: () => api.pages.open("big"),
    }));
  },
});

api.pages.register({
  id: "big",
  mode: "full",
  render(box) {
    box.append(
      Framey.el("font-size: 40px", "So much room!"),
      api.ui.button({
        label: "Close",
        onclick: () => api.pages.close(),
      }),
    );
  },
});
