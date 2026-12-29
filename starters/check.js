Framey.register({
  render(box, api) {
    const words = Framey.el("", "Not yet");
    const go = api.ui.button({
      label: "Take off",
      disabled: true,
      onclick() {
        words.textContent = "We are flying!";
      },
    });
    const belt = api.ui.check({
      label: "My seat belt is on",
      onchange(on) {
        go.disabled = !on;
      },
    });
    box.append(belt, go, words);
  },
});
