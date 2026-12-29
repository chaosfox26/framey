// "box" is your page. "api" is your toolbox.
Framey.register({
  render(box, api) {
    let count = 0;
    const words = Framey.el("", "Not yet");
    const button = api.ui.button({
      label: "Press me",
      onclick() {
        count = count + 1;
        words.textContent = "Pressed: " + count;
      },
    });
    box.append(button, words);
  },
});
