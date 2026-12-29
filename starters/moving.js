let ball, frame;

const api = Framey.register({
  render(box) {
    ball = Framey.el("width: 60px; height: 60px");
    ball.style.background = "#5585ff";
    ball.style.borderRadius = "50%";
    box.append(ball);
    move();
  },
});

// A little further, before each new picture.
function move() {
  api.clear(frame);
  if (!api.visible || !ball.isConnected) return;
  const x = 180 + 180 * Math.sin(Date.now() / 700);
  ball.style.transform = `translateX(${x}px)`;
  frame = api.raf(move);
}
api.onVisible(() => ball && move());
api.cleanup(() => (ball = null));
