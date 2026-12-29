Framey.register({
  render(box, api) {
    const words = Framey.el("", "Which one first?");
    const day = api.ui.order({
      label: "My day",
      items: ["Sleep", "Eat", "Play"],
      onchange(ids) {
        words.textContent = ids[0] + " is first.";
      },
    });
    box.append(day, words);
  },
});
