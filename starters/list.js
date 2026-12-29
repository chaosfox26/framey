Framey.register({
  render(box, api) {
    const words = Framey.el("", "Pick a colour");
    const list = api.ui.list({
      items: [
        { id: "#5585ff", label: "Blue" },
        { id: "#d940b8", label: "Pink" },
        { id: "#7adf9a", label: "Green" },
      ],
      onselect(id) {
        words.style.color = id;
        words.textContent = "Looks good!";
      },
    });
    box.append(list, words);
  },
});
