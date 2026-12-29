const api = Framey.register({
  render(box) {
    box.append(
      Framey.el("font-size: 32px", api.t("hello")),
      Framey.el("", api.t("lang", { x: api.lang })),
    );
  },
});

// Framey picks the person's own language.
api.i18n.add("en", {
  hello: "Good evening!",
  lang: "Your language: {x}",
});
api.i18n.add("de", {
  hello: "Guten Abend!",
  lang: "Deine Sprache: {x}",
});
