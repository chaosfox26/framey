"""A slow or silent Steam page must not cost the user the panel."""

import asyncio
import json
import pathlib
import sys
import types
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

TAB = {"id": "steam", "url": "https://steam/", "webSocketDebuggerUrl": "ws://x/main"}


class QuickProbe:
    """The loader's asyncio, with the 5 second health check shortened."""

    def __getattr__(self, name):
        return getattr(asyncio, name)

    @staticmethod
    async def sleep(seconds):
        await asyncio.sleep(0.03 if seconds == 5 else seconds)


class SlowPage(H.Page):
    """Answers a load of the panel script only when told to."""

    held = None
    late = 0  # Seconds it takes to answer anything else, once a load is held.

    async def send(self, obj):
        expression = obj["params"].get("expression", "")
        if self.held is not None and expression.startswith("(function(__fyt){"):
            self.sent.append(obj)
            self.held.append(obj["id"])
            return
        if self.held and self.late:
            await asyncio.sleep(self.late)
        await super().send(obj)

    def loads(self):
        return sum(e.startswith("(function(__fyt){") for e in self.exprs())


class SessionRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        session = self.fy.use("fy_session")
        self.addCleanup(setattr, session, "asyncio", session.asyncio)
        session.asyncio = QuickProbe()
        self.list_failures = 0
        self.lists = 0

        async def tabs():
            self.lists += 1
            if self.list_failures:
                self.list_failures -= 1
                raise TimeoutError
            return [TAB]

        self.fy.tabs = tabs

    async def attach(self, page):
        async def fake_open(cls, url):
            return page

        page.fy = self.fy
        self.fy.WS.open = classmethod(fake_open)
        task = asyncio.create_task(
            self.fy.session(
                "main", TAB, self.fy.main_code, "typeof window.Framey", lambda url: True
            )
        )

        async def stop():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

        self.addAsyncCleanup(stop)
        self.assertTrue(await H.settle(lambda: "main" in self.fy.LIVE, 3))
        return task

    async def test_one_failed_page_list_does_not_end_the_health_check(self):
        page = SlowPage()
        await self.attach(page)
        self.assertTrue(await H.settle(lambda: page.loads() == 1, 3))
        page.probe = "object"
        self.list_failures = 1
        self.assertTrue(await H.settle(lambda: self.list_failures == 0, 3))
        page.probe = "undefined"
        self.assertTrue(await H.settle(lambda: page.loads() > 1, 3), "panel not loaded again")
        self.assertIn("probe failed: TimeoutError", self.loader.errors.getvalue())

    async def test_a_page_that_stays_silent_is_named_once_until_it_answers_again(self):
        page = SlowPage(probe="object")
        await self.attach(page)
        said = lambda: self.loader.errors.getvalue().count("does not answer")
        for silence in (1, 2):
            self.list_failures = 2  # Of the three times a silent page is asked before Framey begins anew.
            self.assertTrue(await H.settle(lambda: self.list_failures == 0, 3))
            asked = page.exprs().count("typeof window.Framey")
            self.assertTrue(
                await H.settle(lambda: page.exprs().count("typeof window.Framey") > asked + 1, 3)
            )
            self.assertEqual(said(), silence)

    async def test_a_probe_during_a_load_does_not_start_a_second_load(self):
        page = SlowPage()
        page.held = []
        await self.attach(page)
        self.assertTrue(await H.settle(lambda: page.held, 3))
        await asyncio.sleep(0.15)
        self.assertEqual(len(page.held), 1)
        page.probe = "object"
        page.q.put_nowait(
            json.dumps({"id": page.held[0], "result": {"result": {"objectId": "core"}}})
        )
        self.assertTrue(await H.settle(lambda: self.fy.LIVE["main"].core == "core", 3))

    async def test_a_panel_that_does_not_load_is_logged_and_tried_again(self):
        page = SlowPage()
        page.held = []
        await self.attach(page)
        self.assertTrue(await H.settle(lambda: page.held, 3))
        failure = H.refusal("Error: fixture\n at x")
        page.q.put_nowait(json.dumps({"id": page.held[0], "result": failure}))
        # Every script of the window is tried by itself first. Its answers are a sign of life.
        self.assertTrue(await H.settle(lambda: len(page.held) > 1, 3))
        self.assertIn("panel code did not load: Error: fixture", self.loader.errors.getvalue())

    async def test_a_slow_page_is_kept_while_framey_looks_for_the_broken_script(self):
        """It answers about one script after the other. That takes longer than a silent page is given."""
        page = SlowPage()
        page.held, page.late = [], 0.02
        task = await self.attach(page)
        self.assertTrue(await H.settle(lambda: page.held, 3))
        failure = H.refusal("Error: fixture\n at x")
        page.q.put_nowait(json.dumps({"id": page.held[0], "result": failure}))
        self.assertTrue(await H.settle(lambda: len(page.held) > 1 or task.done(), 10))
        self.assertFalse(task.done(), "Framey hung up in the middle of the search")

    async def test_a_reply_after_its_deadline_does_not_end_the_session(self):
        page = SlowPage()
        task = await self.attach(page)
        self.assertTrue(await H.settle(lambda: self.fy.LIVE["main"].core, 3))
        page.probe = "object"
        question = asyncio.create_task(self.fy.LIVE["main"].query("function(){return 1}"))

        def asked():
            return next((o for o in page.sent if "return 1" in json.dumps(o)), None)

        self.assertTrue(await H.settle(asked, 3))
        answer = json.dumps({"id": asked()["id"], "result": {"result": {"value": 1}}})
        # The deadline and the reply come due together: the waiter is cancelled
        # but the question has not yet run its own cleanup.
        page.q.put_nowait(answer)
        question.cancel()
        await asyncio.gather(question, return_exceptions=True)
        await asyncio.sleep(0.1)
        self.assertFalse(task.done())

    async def test_backend_events_reach_the_separate_window_without_the_main_page(self):
        sent = []

        async def window(method, **params):
            sent.append(params)

        window.ui = window.accepting = True
        window.core = "core"
        self.fy.UI_SURFACE = "panel"
        self.fy.LIVE["panel"] = window
        self.addCleanup(self.fy.LIVE.pop, "panel", None)
        self.loader.plugin("sample", {"api": 1}, backend="async def call(m, a):\n    return a\n")
        self.fy.load_backends()
        self.fy.supervisor.events.put("sample", "tick", {"n": 1})
        self.fy.flush()
        self.assertTrue(await H.settle(lambda: sent, 2), "event was not delivered")
        self.assertEqual(
            [a["value"] for a in sent[0]["arguments"]], ["sample", "tick", {"n": 1}, 0]
        )

    async def test_a_silent_panel_does_not_block_decky_and_is_reloaded_when_it_stops(self):
        closed = []

        async def silent(function, args=()):
            await asyncio.Event().wait()

        sender = types.SimpleNamespace(
            ui=True, core="core", accepting=True, query=silent, close=lambda: closed.append(1)
        )
        self.fy.LIVE["main"] = sender
        self.addCleanup(self.fy.LIVE.pop, "main", None)
        await self.fy.decky_runtime_start()
        self.assertEqual(closed, [])
        await self.fy.decky_runtime_stop()
        self.assertEqual(closed, [1])
        self.assertIn("did not take the Decky runtime state", self.loader.errors.getvalue())

    async def test_a_silent_panel_does_not_block_moving_the_panel(self):
        async def silent(function, args=()):
            await asyncio.Event().wait()

        self.fy.LIVE["main"] = types.SimpleNamespace(
            ui=True, core="core", accepting=True, query=silent
        )
        self.addCleanup(self.fy.LIVE.pop, "main", None)
        state = await asyncio.wait_for(self.fy.capture_panel_state(), 4)
        self.assertEqual(state, {"open": self.fy.PANEL, "tab": None})

    async def test_an_error_without_text_still_names_itself(self):
        service = self.fy.use("fy_decky_runtime")
        detail = service._Manager.detail(TimeoutError())
        self.assertEqual(detail, {"code": "runtime_error", "message": "TimeoutError"})


if __name__ == "__main__":
    unittest.main()
