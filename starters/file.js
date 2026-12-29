Framey.register({
  render(box, api) {
    const words = Framey.el("", "Nothing chosen");
    const tell = (pick) => {
      words.textContent = pick
        ? "You chose " + (pick.path || "all of it")
        : "Nothing chosen";
    };
    box.append(
      api.ui.button({
        label: "Choose a file",
        onclick: () => api.pickFile().then(tell),
      }),
      api.ui.button({
        label: "Choose a folder",
        onclick: () => api.pickFolder().then(tell),
      }),
      words,
    );
  },
});
