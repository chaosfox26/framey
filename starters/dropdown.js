Framey.register({
  render(box, api) {
    const words = Framey.el("", "Where to?");
    const planet = api.ui.dropdown({
      label: "Planet",
      items: [
        "Mercury", "Venus", "Earth", "Mars",
        "Jupiter", "Saturn", "Uranus", "Neptune",
      ],
      onchange(name) {
        words.textContent = "Off to " + name + "!";
      },
    });
    box.append(planet, words);
  },
});
