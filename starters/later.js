Framey.register({
  render(box, api) {
    const egg = Framey.el("font-size: 40px");
    egg.textContent = "Press this egg";
    api.on(egg, "click", () => {
      egg.textContent = "Three more seconds";
      api.timeout(() => {
        egg.textContent = "It is ready!";
      }, 3000);
    });
    box.append(egg);
  },
});
