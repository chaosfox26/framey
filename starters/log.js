Framey.register({
  render(box, api) {
    const words = Framey.el("", "Nothing yet");
    const button = api.ui.button({
      label: "Write a line",
      async onclick() {
        api.log("info", "The page was here");
        const r = await api.call("write");
        words.textContent = r.error || r.said;
      },
    });
    box.append(button, words);
  },
});
