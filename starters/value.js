Framey.register({
  render(box, api) {
    const score = api.ui.value({
      label: "Score",
      value: 0,
    });
    const button = api.ui.button({
      label: "Score a point",
      onclick() {
        score.value = score.value + 1;
      },
    });
    box.append(score, button);
  },
});
