Framey.register({
  render(box, api) {
    const star = Framey.el("font-size: 64px", "★");
    star.style.color = "#5585ff";
    const color = api.ui.color({
      label: "Colour of the star",
      value: "#5585ff",
      onchange(value) {
        star.style.color = value;
      },
    });
    box.append(color, star);
  },
});
