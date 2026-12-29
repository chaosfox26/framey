let box, timer;

function draw() {
  const now = new Date().toLocaleTimeString();
  box.replaceChildren(
    Framey.el("font-size: 64px", now),
  );
}

const api = Framey.register({
  render(page) {
    box = page;
    draw();
    if (api.shown) start();
  },
});

// Only tick while somebody can see it.
function start() {
  api.clear(timer);
  timer = api.interval(draw, 1000);
}
api.onShown((yes) => {
  if (yes && box) start();
  else api.clear(timer);
});
