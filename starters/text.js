Framey.register({
  render(box, api) {
    const words = Framey.el("", "Who is there?");
    const name = api.ui.text({
      label: "Your name",
      placeholder: "Type it here",
      max: 20,
      // What you answer here is shown in red.
      check(value) {
        const empty = value.trim() === "";
        return empty ? "One letter will do." : "";
      },
      onchange(value) {
        words.textContent = "Hello, " + value + "!";
      },
    });
    box.append(name, words);
  },
});
