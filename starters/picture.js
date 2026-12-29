Framey.register({
  async render(box, api) {
    // backend.py paints it, this shows it.
    await api.call("paint");
    const image = document.createElement("img");
    const src = await api.resource(
      "data", "sun.svg",
    );
    image.onload = () => api.revoke(src);
    image.src = src;
    image.width = 240;
    box.append(image);
  },
});
