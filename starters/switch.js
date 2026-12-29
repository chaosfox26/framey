Framey.register({
  render(box, api) {
    const lamp = Framey.el("", "Dark");
    const light = api.ui.toggle({
      label: "Light",
      value: false,
      onchange(on) {
        lamp.textContent = on ? "Bright" : "Dark";
        lamp.style.color = on ? "#ffd75e" : "";
      },
    });
    box.append(light, lamp);
  },
});
