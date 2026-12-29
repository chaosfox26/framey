Framey.register({
  render(box, api) {
    const tabs = api.ui.tabs({
      label: "Time of day",
      items: [
        {
          id: "day",
          label: "Day",
          // "part" is the room under the tabs.
          render(part) {
            part.append("The sun is up.");
          },
        },
        {
          id: "night",
          label: "Night",
          render(part) {
            part.append("The owl is awake.");
          },
        },
      ],
    });
    box.append(tabs);
  },
});
