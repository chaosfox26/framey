// For a page that was only hidden, not loaded anew.
let job;
Framey.register({
  async render(box, api) {
    const bar = api.ui.progress({
      label: "Counting stars",
      value: 0,
      max: 1,
    });
    const follow = started => {
      job = started;
      job.progress(now => {
        bar.value = now.part || 0;
        bar.note = now.text;
      });
      job.then(
        stars => {
          bar.value = 1;
          bar.note = stars + " stars!";
        },
        error => (bar.note = error.message),
      );
    };
    const start = api.ui.button({
      label: "Count 100 stars",
      onclick: () => follow(api.run("count", 100)),
    });
    const stop = api.ui.button({
      label: "Stop",
      onclick: () => job && job.stop(),
    });
    box.append(bar, start, stop);
    // Close the page, open it again: it went on.
    const [running = job] = await api.jobs();
    if (running) follow(running);
  },
});
