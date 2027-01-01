"""What Framey's window script does inside Steam's page when the window goes: first hidden, then a pause in which Steam can
draw without it, then closed. And what becomes of a window that was left for the next Framey.

The script runs here in Node with a made-up Steam and a clock that is moved by hand, so nobody waits 30 seconds.
"""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fy_overlay_browser as browser

NODE = r"""
const vm = require('node:vm');
let input = '';
process.stdin.on('data', chunk => input += chunk);
process.stdin.on('end', async () => {
  const {scripts, steps} = JSON.parse(input);
  let now = 1000, timers = [], number = 0;
  const calls = [], results = [];
  const settle = async () => { for (let i = 0; i < 50; i++) await Promise.resolve(); };
  const advance = async ms => {
    const end = now + ms;
    for (;;) {
      await settle();
      const next = timers.filter(t => t.at <= end).sort((a, b) => a.at - b.at)[0];
      if (!next) break;
      timers = timers.filter(t => t !== next);
      now = Math.max(now, next.at);
      next.callback();
    }
    now = end;
    await settle();
  };
  const context = {location: {origin: 'https://steamloopback.host'}, made: 0,
    Date: {now: () => now}, performance: {now: () => now},
    setTimeout: (callback, ms) => (timers.push({id: ++number, at: now + ms, callback}), number),
    clearTimeout: id => { timers = timers.filter(t => t.id !== id); }};
  context.window = context;
  let stuck = '';
  context.g_PopupManager = {constructor: {CreatePopup(name, config) {
    const window = ++context.made, native = {};
    const popup = {closed: false, drawn: null, document: {querySelector: () => popup.drawn}, SteamClient: {Window: native}};
    for (const method of ['ShowWindow', 'HideWindow', 'Close']) native[method] = () => {
      calls.push([method, window, now]);
      if (method === 'Close') popup.closed = true;
      return stuck === method ? new Promise(() => {}) : undefined;
    };
    calls.push(['create', window, now, config.dimensions.width]);
    context.popup = popup;
    return {popup, element: {}};
  }}};
  vm.createContext(context);
  for (const step of steps) {
    if (step.wait) await advance(step.wait);
    else if (step.draw) context.popup.drawn = {by: step.draw};
    else if (step.stuck) stuck = step.stuck;
    else {
      let said = null;
      Promise.resolve(vm.runInContext(scripts[step.run], context)).then(value => said = value);
      await advance(step.for ?? 400);
      results.push(said);
    }
  }
  process.stdout.write(JSON.stringify({calls, results, timers: timers.length,
    record: Object.hasOwn(context, '__frameyPanelHost')}));
});
"""


@unittest.skipUnless(shutil.which("node"), "Node is required for browser-expression behavior")
class Page(unittest.TestCase):
    def run_steps(self, *steps):
        scripts = {a: browser._expression(a) for a in ("probe", "ensure", "show", "hide", "close", "leave")}
        scripts["small"] = browser._expression("ensure", "compact", 462)
        steps = [{"run": step} if isinstance(step, str) else step for step in steps]
        done = subprocess.run(
            [shutil.which("node"), "--unhandled-rejections=strict", "-e", NODE],
            input=json.dumps({"scripts": scripts, "steps": steps}),
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        said = json.loads(done.stdout)
        self.said, self.results = said, said["results"]
        return said["calls"]

    def names(self, calls):
        return [(call[0], call[1]) for call in calls]


class Closing(Page):
    def test_a_window_that_is_shown_is_hidden_first_and_closed_after_a_pause(self):
        calls = self.run_steps("ensure", "show", "close")
        hidden, closed = calls[-2:]
        self.assertEqual(self.names(calls[-2:]), [("HideWindow", 1), ("Close", 1)])
        self.assertGreaterEqual(closed[2] - hidden[2], 100, "Steam needs time to draw without it")
        self.assertTrue(self.results[-1]["ok"])
        self.assertFalse(self.said["record"])

    def test_one_hidden_a_moment_ago_waits_for_the_rest_of_the_pause(self):
        calls = self.run_steps("ensure", "show", {"run": "hide", "for": 1}, "close")
        self.assertEqual(self.names(calls[-2:]), [("HideWindow", 1), ("Close", 1)])
        self.assertGreaterEqual(calls[-1][2] - calls[-2][2], 100)

    def test_one_hidden_for_long_is_closed_at_once(self):
        calls = self.run_steps("ensure", "show", "hide", {"wait": 5000}, "close")
        self.assertEqual(calls[-1][:2], ["Close", 1])
        self.assertEqual(calls[-1][2] - calls[-2][2], 400 + 5000)

    def test_a_steam_that_never_says_it_is_hidden_does_not_keep_it(self):
        calls = self.run_steps("ensure", "show", {"stuck": "HideWindow"}, {"run": "close", "for": 3000})
        self.assertEqual(self.names(calls[-2:]), [("HideWindow", 1), ("Close", 1)])
        self.assertTrue(self.results[-1]["ok"])


    def test_one_that_steam_is_just_showing_is_closed_too(self):
        calls = self.run_steps(
            "ensure", {"stuck": "ShowWindow"}, {"run": "show", "for": 10}, {"run": "close", "for": 3000}
        )
        self.assertEqual(self.names(calls[-2:]), [("HideWindow", 1), ("Close", 1)])
        self.assertFalse(self.said["record"])


class Left(Page):
    """Framey has ended and left its window hidden."""

    def test_the_next_framey_takes_it_and_nothing_is_closed(self):
        calls = self.run_steps("ensure", "show", "leave", "ensure", "show", {"wait": 60000})
        self.assertEqual(self.results[2], {"ok": True, "created": False, "requested": "leave"})
        self.assertEqual(self.results[3], {"ok": True, "created": False, "requested": "hide"})
        self.assertEqual({call[0] for call in calls}, {"create", "HideWindow", "ShowWindow"})
        self.assertEqual(calls[-1][0], "ShowWindow")
        self.assertEqual(self.said["timers"], 0)

    def test_when_nobody_comes_the_page_closes_it(self):
        calls = self.run_steps("ensure", "show", "leave", {"wait": 29000})
        self.assertEqual(calls[-1][0], "HideWindow")
        calls = self.run_steps("ensure", "show", "leave", {"wait": 31000})
        self.assertEqual(self.names(calls[-2:]), [("HideWindow", 1), ("Close", 1)])
        self.assertFalse(self.said["record"])

    def test_the_next_framey_wants_another_size(self):
        calls = self.run_steps("small", "show", "leave", {"wait": 2000}, "ensure", {"wait": 60000})
        self.assertEqual(
            self.names(calls)[-3:], [("Close", 1), ("create", 2), ("HideWindow", 2)]
        )
        self.assertEqual(self.results[-1], {"ok": True, "created": True, "requested": "hide"})

    def test_another_size_is_still_refused_while_framey_runs(self):
        calls = self.run_steps("small", "show", "ensure")
        self.assertEqual(self.results[-1], {"ok": False, "code": "layout_conflict"})
        self.assertEqual(calls[-1][0], "ShowWindow")

    def test_left_twice_it_is_closed_once(self):
        calls = self.run_steps("ensure", "leave", {"wait": 20000}, "leave", {"wait": 20000})
        self.assertNotIn("Close", {call[0] for call in calls})
        calls = self.run_steps("ensure", "leave", "leave", {"wait": 90000})
        self.assertEqual([call[0] for call in calls].count("Close"), 1)

    def test_an_older_framey_that_draws_in_it_keeps_it(self):
        """It knows nothing of the 30 seconds, so nothing stops them. What it draws does."""
        ensure = browser._expression("ensure")
        self.assertIn("clearTimeout", ensure)
        calls = self.run_steps("ensure", {"draw": "old"}, "leave", {"draw": "new"}, {"wait": 60000})
        self.assertNotIn("Close", {call[0] for call in calls})
        calls = self.run_steps("ensure", {"draw": "old"}, "leave", {"wait": 60000})
        self.assertEqual(calls[-1][0], "Close", "what the one before left in it is nobody's")

    def test_a_steam_that_never_says_it_is_hidden_does_not_keep_it_for_ever(self):
        """Framey is stopped or removed just then, and no other one comes."""
        calls = self.run_steps("ensure", "show", {"stuck": "HideWindow"}, "leave", {"wait": 60000})
        self.assertEqual(self.names(calls[-2:]), [("HideWindow", 1), ("Close", 1)])
        self.assertFalse(self.said["record"])

    def test_nothing_to_leave(self):
        self.assertEqual(self.run_steps("leave"), [])
        self.assertEqual(self.results, [{"ok": True, "absent": True}])

    def test_the_page_says_how_long_ago_the_last_window_was_closed(self):
        self.run_steps("probe", "ensure", "close", {"wait": 7000}, "probe")
        self.assertEqual(self.results[0], {"ok": True, "available": True}, "none that it knows of")
        self.assertAlmostEqual(self.results[-1]["closed"], 7.4, delta=0.5)


if __name__ == "__main__":
    unittest.main()
