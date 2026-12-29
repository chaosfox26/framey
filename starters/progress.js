Framey.register({
  render(box, api) {
    const bar = api.ui.progress({
      label: "Baking bread",
      value: 0,
      max: 10,
      note: "The oven is cold",
    });
    const button = api.ui.button({
      label: "Start the oven",
      onclick() {
        button.disabled = true;
        bar.note = "It smells good already";
        const timer = api.interval(() => {
          bar.value = bar.value + 1;
          if (bar.value < bar.max) return;
          api.clear(timer);
          bar.note = "Your bread is ready!";
        }, 300);
      },
    });
    box.append(bar, button);
  },
});
