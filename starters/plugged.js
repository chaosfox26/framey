let line;

const api = Framey.register({
  async render(box) {
    line = Framey.el("font-size: 28px");
    box.append(line);
    say(await api.headset.state());
  },
});
// What the headset does not say is null.
const say = ({ plugged, charge }) => {
  let words = charge + " % left";
  if (plugged) words = "It is charging";
  if (plugged === null) words = "Nobody knows";
  if (line) line.textContent = words;
};

// These tell you, so you need not ask again.
api.headset.onPower(say);
api.headset.onNetwork((online) =>
  api.log("info", online ? "online" : "offline"),
);
