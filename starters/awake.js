let line;

const api = Framey.register({
  render(box) {
    line = Framey.el("font-size: 28px");
    line.textContent = "Wide awake";
    box.append(line);
  },
});
const say = (words) => {
  if (line) line.textContent = words;
};

// You have a moment before the headset sleeps.
api.headset.onSleep(() => say("Good night"));

api.headset.onWake((slept) => {
  // null when nobody knows how long
  const hours = Math.round(slept / 3600);
  const after = hours ? ` after ${hours} h` : "";
  say("Good morning" + after);
});
