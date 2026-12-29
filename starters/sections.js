Framey.register({
  render(box, api) {
    const season = (name, text) => ({
      id: name,
      label: name,
      render: (part) => part.append(text),
    });
    const seasons = api.ui.sections({
      label: "Seasons",
      items: [
        season("Spring", "Everything grows."),
        season("Summer", "Time for ice cream."),
        season("Autumn", "Leaves on the ground."),
        season("Winter", "Stay in and play."),
      ],
    });
    box.append(seasons);
  },
});
