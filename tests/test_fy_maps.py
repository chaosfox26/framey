"""The map checker names what is missing or gone, keeps people's words and never runs Framey."""

import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("fy_maps_tool", ROOT / "tools/maps.py")
maps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(maps)

FRAMEY = """
raise SystemExit("the map checker must not run Framey")
"""
FRONTEND = 'PANEL_JS = ("inject.js",)\n'
CALLS = """
OWNER = {"lamp_set": "fy_lamp", "lamp_get": "fy_lamp"}
JOBS = {"update": "do_update", "loader_update": "loader_update"}
HERE = {"list": print, "locale": print}
"""
ACCESS = """
def authorize(host, req):
    method, token = req.get("method"), req.get("t")
    if token == host.CORE_TOK:
        return method != "lamp_get", req.get("arg")
    if host.enabled(host.TOKS.get(token)) and method in ("lamp_get", "locale"):
        return bool(host.use("fy_files")), {}
    return method == "list", None
"""
LAMP = '''"""Looks after the lamp. Knows nothing else."""
import fy_wire
NAME = "lamp.json"


def shine(host):
    return host.js("fy-rescue.js")
'''
TYPES = """
interface FrameyApi {
  readonly id: string;
  readonly ui: FrameyUi;
  /** Opens a link. */
  openURL(url: string): Promise<{ requested: true }>;
  on(target: Window, fn: () => void): void;
  on(target: Document, fn: () => void): void;
}
interface FrameyUi {
  button(options: { label: string }): HTMLElement;
}
"""
STUB = """
PLUGIN: str

class _Settings:
    def get(self, key: str, default: object = ...) -> object: ...

settings: _Settings

async def fetch(url: str, *, method: str = ...) -> dict: ...
"""
CODE_MAP = """# Code map

| File | Job | Uses |
|---|---|---|
| `framey.py` | Starts everything. | old |
| `fy_gone.py` | Was removed. | - |

| What | Owner | Where |
|---|---|---|
| Lamp state | `fy_lamp.py` | `lamp.json` |
"""
API_MAP = """# API map

Words by a person.

<!-- maps:page -->
| `api.` | What it does |
|---|---|
| `id` | Your plugin's id. |
| `blink(times)` | Went away. |
<!-- /maps -->

<!-- maps:backend -->
<!-- /maps -->

<!-- maps:methods -->
<!-- /maps -->
"""


class MapsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fy-maps-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name, text in {
            "framey.py": FRAMEY,
            "fy_frontend.py": FRONTEND,
            "fy_calls.py": CALLS,
            "fy_access.py": ACCESS,
            "fy_names.py": 'LENT = {"do_update": "fy_jobs", "js": "fy_frontend"}\n',
            "fy_lamp.py": LAMP,
            "fy_wire.py": '"""Rings the wire."""\n',
            "inject.js": "/* The window\n   frame. More words. */\n",
            "fy-rescue.js": "",
            "modules/fan/fan-apply.py": '"""Sets the fan."""\n',
            "modules/fan/install-root.sh": "#!/bin/bash\n# Installs the fan.\n",
            "modules/fan/tests/test_fan.py": "",
            "node_modules/x/index.js": "",
            "plugins/mine/main.js": "",
            "types/framey.d.ts": TYPES,
            "types/framey_api.pyi": STUB,
            "tests/test_lamp.py": "",
            "CODE_MAP.md": CODE_MAP,
            "API_MAP.md": API_MAP,
        }.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    def run_tool(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = maps.main(["--root", str(self.root), *args])
        return code, out.getvalue()

    def read(self, name):
        return (self.root / name).read_text()

    def edit(self, name, change):
        (self.root / name).write_text(change(self.read(name)))

    def describe_everything(self):
        """What a person does after a join: write the sentences and move the new rows."""
        self.run_tool("--write")
        for name in ("CODE_MAP.md", "API_MAP.md"):
            self.edit(name, lambda text: text.replace(maps.TODO, "Does its job."))
        self.edit("CODE_MAP.md", lambda text: text.replace(maps.NEW, "## Lamps"))

    def test_the_check_names_each_missing_and_gone_row_and_changes_nothing(self):
        before = self.read("CODE_MAP.md"), self.read("API_MAP.md")
        code, said = self.run_tool()
        self.assertEqual(code, 1)
        for line in (
            "CODE_MAP.md: fy_lamp.py is missing",
            "CODE_MAP.md: modules/fan/fan-apply.py is missing",
            "CODE_MAP.md: modules/fan/install-root.sh is missing",
            "CODE_MAP.md: fy_gone.py is gone from the code",
            "API_MAP.md: lamp_set is missing (methods)",
            "API_MAP.md: settings.get is missing (backend)",
            "API_MAP.md: openURL is missing (page)",
            "API_MAP.md: blink is gone from the code (page)",
        ):
            self.assertIn(line + "\n", said)
        self.assertEqual(before, (self.read("CODE_MAP.md"), self.read("API_MAP.md")))

    def test_tests_and_a_persons_own_plugins_are_left_out(self):
        said = self.run_tool()[1]
        for name in ("test_fan", "test_lamp", "node_modules", "plugins/mine"):
            self.assertNotIn(name, said)

    def test_write_keeps_words_adds_new_rows_and_drops_gone_ones(self):
        self.run_tool("--write")
        files, calls = self.read("CODE_MAP.md"), self.read("API_MAP.md")
        self.assertIn("| `framey.py` | Starts everything. | - |", files)
        self.assertIn("| `fy_lamp.py` | Looks after the lamp. | `fy_frontend`, `fy_wire` |", files)
        self.assertIn("| `inject.js` | The window frame. | panel |", files)
        self.assertIn("| `fy-rescue.js` | %s | loaded on its own |" % maps.TODO, files)
        self.assertIn("| `modules/fan/install-root.sh` | Installs the fan. | - |", files)
        self.assertNotIn("fy_gone.py", files)
        self.assertIn("Words by a person.", calls)
        self.assertIn("| `id` | Your plugin's id. |", calls)
        self.assertNotIn("blink", calls)

    def test_it_stays_red_until_a_person_has_written_and_moved_the_new_rows(self):
        code, said = self.run_tool("--write")
        self.assertEqual(code, 1)
        self.assertIn("CODE_MAP.md: fy-rescue.js needs a sentence about its job\n", said)
        self.assertIn('CODE_MAP.md: move fy_lamp.py from "New files" to its section\n', said)
        self.assertIn("API_MAP.md: lamp_get needs a sentence (methods)\n", said)
        self.describe_everything()
        self.assertEqual(self.run_tool(), (0, "Maps are up to date.\n"))

    def test_after_a_join_only_the_new_file_and_call_are_named(self):
        self.describe_everything()
        (self.root / "fy_bell.py").write_text('"""Rings."""\n')
        self.edit("fy_calls.py", lambda text: text + 'OWNER["ring"] = "fy_bell"\n')
        said = self.run_tool()[1].splitlines()
        named = ["CODE_MAP.md: fy_bell.py is missing", "API_MAP.md: ring is missing (methods)"]
        self.assertEqual(said[:-1], named)

    def test_calls_show_what_to_give_who_answers_and_who_may_ask(self):
        self.describe_everything()
        text = self.read("API_MAP.md")
        for row in (
            "| `openURL(url)` | Does its job. |",
            "| `ui.button(options)` | Does its job. |",
            "| `settings.get(key, default?)` | Does its job. |",
            "| `await fetch(url, *, method?)` | Does its job. |",
            "| `lamp_get` | Does its job. | `fy_lamp` | plugins |",
            "| `lamp_set` | Does its job. | `fy_lamp` | Framey |",
            "| `locale` | Does its job. | `fy_calls` | Framey, plugins |",
            "| `list` | Does its job. | `fy_calls` | anyone |",
            "| `update` | Does its job. | `fy_jobs` | Framey |",
            "| `loader_update` | Does its job. | `framey` | Framey |",
        ):
            self.assertIn(row + "\n", text)
        self.assertEqual(text.count("| `on("), 1)

    def test_a_new_rule_for_who_may_ask_shows_even_when_no_list_changed(self):
        self.describe_everything()
        self.edit("fy_access.py", lambda text: text.replace('"locale")', '"locale", "update")'))
        self.assertIn("API_MAP.md: a list is out of date\n", self.run_tool()[1])
        self.run_tool("--write")
        self.assertIn("| `fy_jobs` | Framey, plugins |\n", self.read("API_MAP.md"))

    def test_an_empty_sentence_is_a_missing_sentence_in_both_maps(self):
        self.describe_everything()
        self.edit("CODE_MAP.md", lambda text: text.replace("| Rings the wire. |", "|  |"))
        self.edit(
            "API_MAP.md",
            lambda text: text.replace("`lamp_get` | Does its job. |", "`lamp_get` | |").replace(
                "`id` | Your plugin's id. |", "`id` |  |"
            ),
        )
        code, said = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("CODE_MAP.md: fy_wire.py needs a sentence about its job\n", said)
        self.assertIn("API_MAP.md: lamp_get needs a sentence (methods)\n", said)
        self.assertIn("API_MAP.md: id needs a sentence (page)\n", said)

    def test_an_upright_bar_in_a_sentence_is_named_and_write_keeps_the_words(self):
        self.describe_everything()
        self.edit("CODE_MAP.md", lambda text: text.replace("Rings the wire.", "Rings | the wire."))
        self.edit("API_MAP.md", lambda text: text.replace("Your plugin's id.", "Your | id."))
        said = self.run_tool()[1]
        self.assertIn('CODE_MAP.md: fy_wire.py has a "|" in its sentence\n', said)
        self.assertIn('API_MAP.md: id has a "|" in its sentence (page)\n', said)
        self.assertEqual(self.run_tool("--write")[0], 0)
        self.assertIn("Rings \\| the wire. |", self.read("CODE_MAP.md"))
        self.assertIn("Your \\| id. |", self.read("API_MAP.md"))

    def test_only_folders_that_never_hold_framey_are_left_out(self):
        self.describe_everything()
        for name in ("modules/fan/store/pump.py", "examples/dist/lamp.js", "examples/tests/on.py"):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text("")
        said = self.run_tool()[1]
        self.assertIn("CODE_MAP.md: modules/fan/store/pump.py is missing\n", said)
        self.assertIn("CODE_MAP.md: examples/dist/lamp.js is missing\n", said)
        self.assertIn("CODE_MAP.md: examples/tests/on.py is missing\n", said)

    def test_a_list_that_is_out_of_date_fails_the_check(self):
        self.describe_everything()
        self.edit("fy_wire.py", lambda text: text + "import fy_lamp\n")
        code, said = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("CODE_MAP.md: a list is out of date\n", said)

    def test_words_around_the_tables_may_not_name_what_is_gone(self):
        self.describe_everything()
        self.edit("CODE_MAP.md", lambda text: text + "`python3 tools/lost.py -k x`, `lost.js`\n")
        self.edit("API_MAP.md", lambda text: text + "`api.blink(2)`, `api.ui`, `fy_*.py`\n")
        said = self.run_tool()[1]
        self.assertIn("CODE_MAP.md: it names tools/lost.py, which is gone\n", said)
        self.assertIn("CODE_MAP.md: it names lost.js, which is gone\n", said)
        self.assertIn("API_MAP.md: it names api.blink, which is gone\n", said)
        self.assertNotIn("api.ui", said)
        self.assertNotIn("fy_*", said)

    def test_data_row_must_name_a_file_its_owner_mentions(self):
        self.describe_everything()
        self.edit("fy_lamp.py", lambda text: text.replace("lamp.json", "light.json"))
        self.assertIn("CODE_MAP.md: fy_lamp.py never mentions lamp.json\n", self.run_tool()[1])

    def test_a_half_finished_join_is_named_in_one_sentence(self):
        self.edit("framey.py", lambda text: "<<<<<<< HEAD\n" + text)
        with self.assertRaises(SystemExit) as stopped:
            self.run_tool()
        self.assertIn("framey.py, line 1, cannot be read as Python.", str(stopped.exception))

    def test_two_rows_for_one_file_are_named(self):
        self.describe_everything()
        self.edit("CODE_MAP.md", lambda text: text + "\n|  `fy_wire.py` | Again. | - |\n")
        self.assertIn("CODE_MAP.md: fy_wire.py has two rows\n", self.run_tool()[1])

    def test_two_rows_for_one_call_are_named(self):
        self.describe_everything()
        row = "| `lamp_get` | Does its job. | `fy_lamp` | plugins |\n"
        self.edit("API_MAP.md", lambda text: text.replace(row, row + row))
        self.assertIn("API_MAP.md: lamp_get has two rows (methods)\n", self.run_tool()[1])

    def test_data_has_one_owner_and_one_row(self):
        self.describe_everything()
        row = next(x for x in self.read("CODE_MAP.md").splitlines() if x.endswith("lamp.json` |"))
        two = row.replace("`fy_lamp.py`", "`fy_lamp.py`, `fy_wire.py`")
        self.edit("CODE_MAP.md", lambda text: text.replace(row, two))
        what = row.split("|")[1].strip()
        said = self.run_tool()[1]
        self.assertIn('CODE_MAP.md: "%s" needs exactly one owner\n' % what, said)
        self.edit("CODE_MAP.md", lambda text: text.replace(two, row + "\n" + row))
        said = self.run_tool()[1]
        self.assertIn('CODE_MAP.md: "%s" has two rows\n' % what, said)

    def test_links_and_command_options_in_the_words_must_exist(self):
        self.describe_everything()
        words = "[a](docs/gone.md) [b](#lamps) [c](API_MAP.md#nowhere) [d](https://example.com/x)\n"
        words += "`python3 modules/fan/fan-apply.py --now --slow`\n"
        self.edit("fy_wire.py", lambda text: text + 'OPTIONS = ("--slow",)\n')
        self.edit("CODE_MAP.md", lambda text: text + words)
        said = self.run_tool()[1]
        self.assertIn("CODE_MAP.md: its link docs/gone.md leads nowhere\n", said)
        self.assertIn("CODE_MAP.md: its link API_MAP.md#nowhere leads nowhere\n", said)
        self.assertIn("CODE_MAP.md: no program has the option --now\n", said)
        self.assertNotIn("--slow", said)
        self.assertNotIn("#lamps leads", said)
        self.assertNotIn("example.com", said)


if __name__ == "__main__":
    unittest.main()
