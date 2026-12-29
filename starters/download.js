Framey.register({
  render(box, api) {
    const words = Framey.el("", "Not asked yet");
    const ask = async () => {
      try {
        const r = await api.fetch(
          "https://example.com/news.txt",
        );
        words.textContent = r.text;
      } catch (error) {
        words.textContent = "No answer";
      }
    };
    box.append(
      api.ui.button({
        label: "Get it",
        onclick: ask,
      }),
      words,
    );
  },
});
