Framey.register({
  render(box, api) {
    const words = Framey.el("", "Not sent yet");
    const button = api.ui.button({
      label: "Send it",
      async onclick() {
        try {
          // Pressed in Steam, it opens this page.
          await api.steam.notify({
            title: "Tea is ready",
            body: "Press to come back",
          });
          words.textContent = "Now look in Steam";
        } catch (error) {
          words.textContent = error.message;
        }
      },
    });
    box.append(button, words);
  },
});
