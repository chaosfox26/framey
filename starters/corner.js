Framey.register({
  render(box, api) {
    let label;
    const show = api.ui.toggle({
      label: "Show it",
      onchange(on) {
        if (label) label.unmount();
        label = on && api.global.mount("hello", {
          zone: "corner",
          render(place) {
            place.append(Framey.el(
              "color: white; font: 24px sans-serif",
              "Hello from the corner",
            ));
          },
        });
      },
    });
    box.append(show);
  },
});
