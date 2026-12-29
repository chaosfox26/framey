Framey.register({
  render(box, api) {
    const words = Framey.el("", "Which one?");
    const yes = api.ui.button({
      label: "Yes",
      onclick: () => (words.textContent = "Yes!"),
    });
    const no = api.ui.button({
      label: "No",
      onclick() {
        words.textContent = "Are you sure?";
        api.ui.focus(yes);
      },
    });
    box.append(api.ui.group(yes, no), words);
  },
});
