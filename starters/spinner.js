Framey.register({
  render(box, api) {
    const words = Framey.el("", "It must be here.");
    const button = api.ui.button({
      label: "Look for the treasure",
      onclick() {
        button.disabled = true;
        const busy = api.ui.spinner({
          label: "Digging",
        });
        words.replaceChildren(busy);
        api.timeout(() => {
          words.textContent = "You found it!";
          button.disabled = false;
        }, 2000);
      },
    });
    box.append(button, words);
  },
});
