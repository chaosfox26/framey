// plugin.json needs this line as well:
// "home": {"lamp": {"label": "your lamp"}}
Framey.register({
  async render(box, api) {
    const state = await api.home.state("lamp");
    const mine = state !== "not_allowed";
    box.append(api.ui.button({
      label: mine ? "Turn it on" : "Choose it",
      onclick() {
        // Your page never learns the address.
        if (mine) api.fetch("home://lamp/on");
        else api.home.choose("lamp");
      },
    }));
  },
});
