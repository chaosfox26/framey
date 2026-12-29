const api = Framey.register({
  render(box) {
    box.append(Framey.el("", "Look at Steam"));
  },
});

// This changes Steam's own page, not yours.
api.target("main").css(
  "calm",
  "body { filter: brightness(0.8); }",
);
