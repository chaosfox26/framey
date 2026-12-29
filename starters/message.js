Framey.register({
  render(box, api) {
    const words = Framey.el("", "No answer yet");
    const button = api.ui.button({
      label: "Send a message",
      onclick() {
        api.notify({
          title: "Tea or coffee?",
          duration: 10000,
          actions: [
            { id: "tea", label: "Tea" },
            { id: "coffee", label: "Coffee" },
          ],
          onaction(id) {
            words.textContent = "You chose " + id;
          },
        });
      },
    });
    box.append(button, words);
  },
});
