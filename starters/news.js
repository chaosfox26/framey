let words;

const api = Framey.register({
  render(box) {
    words = Framey.el("", "Ready to count");
    box.append(
      api.ui.button({
        label: "Count to five",
        onclick: () => api.call("count"),
      }),
      words,
    );
  },
});

// Python says a number, this shows it.
api.events.on("number", (n) => {
  if (words) words.textContent = "Now at " + n;
});
