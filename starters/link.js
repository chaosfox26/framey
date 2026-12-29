Framey.register({
  render(box, api) {
    box.append(api.ui.button({
      label: "Open the web page",
      onclick() {
        api.openURL("https://example.com/");
      },
    }));
  },
});
