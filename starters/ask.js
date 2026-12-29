Framey.register({
  render(box, api) {
    const words = Framey.el("", "One cake left.");
    const eat = api.ui.button({
      label: "Eat the cake",
      async onclick() {
        // Wait here until there is an answer.
        const sure = await api.ui.ask({
          title: "Eat the whole cake?",
          text: "It is the last one.",
          yes: "Eat it",
          no: "Leave it",
        });
        words.textContent = sure
          ? "That was good."
          : "The cake is still there.";
      },
    });
    box.append(eat, words);
  },
});
