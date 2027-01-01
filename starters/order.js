Framey.register({
  render(box, api) {
    const words = Framey.el("", "Which one first?");
    const day = api.ui.order({
      label: "My day",
      items: ["Sleep", "Eat", "Play"],
      buttons: [{
        label: "Skip",
        icon: "bin",
        onclick(id) {
          const all = day.value;
          day.items = all.filter((x) => x !== id);
          words.textContent = "Not today: " + id;
        },
      }],
      onchange(ids) {
        words.textContent = ids[0] + " is first.";
      },
    });
    box.append(day, words);
  },
});
