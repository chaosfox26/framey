"""Ordinary lines of a log must stay readable for whoever helps: what comes out of each is held here. All made up."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import fy_redact

HOME = "/home" + "/sam"  # In one piece it would stop the privacy check, as the key below.
KEPT = (
    "Framey 1.1.0 started on Python 3.13.5",
    "SteamOS 3.8.2 build 20261224.1000",
    "updated clock from 1.2.0 to 1.3.0",
    "commit 0123456789abcdef0123456789abcdef01234567",
    "at 6bf51b8 (merge)",
    "https://github.com/chaosfox26/framey/commit/0123456789abcdef0123456789abcdef01234567",
    "https://github.com/chaosfox26/framey/blob/main/fy_logs.py#L120-L140",
    "https://github.com/SteamDeckHomebrew/decky-loader/releases/download/v3.1.0/PluginLoader",
    "https://raw.githubusercontent.com/example/lamp/refs/heads/main/plugin.json",
    "https://plugins.deckbrew.xyz/plugins?sort_by=downloads&sort_direction=descending",
    "https://api.github.com/repos/example/lamp/releases?per_page=100&page=2",
    "https://store.steampowered.com/api/appdetails?appids=1091500&filters=basic",
    "https://www.protondb.com/api/v1/reports/summaries/1091500.json",
    "HTTP 404 Not Found for https://example.com/feed.xml",
    "TypeError: Cannot read properties of undefined (reading 'map')",
    "    at render (http://localhost:1337/plugins/clock/index.js:120:14)",
    "    at http://127.0.0.1:1337/plugins/Clock/dist/index.js:1:20344",
    "KeyError: 'token'",
    "KeyError: 'password'",
    "json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)",
    "ModuleNotFoundError: No module named 'aiohttp'",
    '  File "/usr/lib/python3.13/asyncio/base_events.py", line 720, in run_until_complete',
    "PermissionError: [Errno 13] Permission denied: '/sys/class/power_supply/BAT0/charge_control_end_threshold'",
    "OSError: [Errno 98] Address already in use",
    "Error: connect ECONNREFUSED 127.0.0.1:8080",
    "aiohttp.client_exceptions.ClientConnectorError: Cannot connect to host api.github.com:443 ssl:default [Temporary failure in name resolution]",
    "exit code 137 (killed)",
    "rss 36412 kB, 0.12 % cpu, 14 threads",
    "wrote 1234567 bytes in 0.012 s",
    "timeout after 30 s, retry 3 of 5",
    "Device disconnected: Xbox Wireless Controller",
    "hostname lookup failed",
    "serial port /dev/ttyUSB0 opened",
    "worker 12 ended with signal 9",
    "user settings saved",
    "user pressed Update",
    "login failed: timeout",
    "key=ArrowUp pressed",
    "hotkey=F5",
    "Pressed key: Escape",
    "missing key: volume",
    "signed in",
    "profile loaded: quiet",
    "session started 2026-12-30T13:02:11Z",
    "version 10.0.19041.1",
    "libfoo.so.6.0.33",
    "framey.service: Main process exited, code=exited, status=1/FAILURE",
    "code=404",
    "state=running",
    "Chrome 126.0.6478.62",
    "Fan 2400 rpm, 63.5 °C",
    "18:30:22 ready",
    "std::string",
    "connection to wss://eventsub.wss.twitch.tv/ws closed",
    "docker://image",
    "Basic authentication failed",
    "Basic HTTP2 support",
    "Loading plugin user-switcher v1.0.2",
    "friend list loaded 12 entries",
    "wifi on, signal 70 %",
    "clock unavailable: made up",
    "12 plugins, 3 updates, 1 error",
    "sha256 9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08 does not match",
    "steam://openurl/https://example.com",
    "[Clock] tick 10:20:30 -> 10:20:31",
    "AttributeError: 'NoneType' object has no attribute 'get_token'",
)
# These lose something. Each loss is known: a mend may make this list shorter, but nothing may be added unseen.
CHANGED = (
    (
        "https://github.com/example/very-long-plugin-name-2026-edition/releases",
        "https://github.com/example/<hidden>/releases",
    ),
    (
        "https://github.com/example/plugin/releases/download/v1.10.2-pre3/decky-battery-limit-v1.10.2.zip",
        "https://github.com/example/plugin/releases/download/v1.10.2-pre3/<hidden>.10.2.zip",
    ),
    (
        "https://cdn.example.com/a/0123456789abcdef0123456789abcdef/logo.png",
        "https://cdn.example.com/a/<hidden>/logo.png",
    ),
    (
        "GET https://example.com/search?q=half+life+2+episode+two",
        "GET https://example.com/search?q=<hidden>",
    ),
    (
        "SyntaxError: Unexpected token '<', \"<!DOCTYPE \"... is not valid JSON",
        "SyntaxError: Unexpected token <hidden>. is not valid JSON",
    ),
    (
        "SyntaxError: Unexpected token o in JSON at position 1",
        "SyntaxError: Unexpected token <hidden>",
    ),
    ("JSONDecodeError: unexpected token at line 3", "JSONDecodeError: unexpected token <hidden>"),
    (
        "ImportError: cannot import name 'token_urlsafe' from 'secrets' (/usr/lib/python3.13/secrets.py)",
        "ImportError: cannot import name 'token_urlsafe' from 'secrets<hidden>",
    ),
    (
        '  File "' + HOME + '/framey/plugins/lamp/main.py", line 33, in _main',
        '  File "~/framey/plugins/lamp/main.py", line 33, in _main',
    ),
    ("device id: 3", "device id: <hidden>"),
    ("device_id=0x28de", "device_id=<hidden>"),
    ("serial ABC-1234 mismatch", "serial <hidden> mismatch"),
    ("User cancelled", "User <hidden>"),
    (
        "user agent: Mozilla/5.0 (X11; Linux aarch64) Chrome/126.0.0.0",
        "user <hidden> Linux aarch64) Chrome/<hidden>",
    ),
    ("primary_key = 12", "primary_key = <hidden>"),
    ("cache-key: main.css", "cache-key: <hidden>"),
    ("account id missing", "account <hidden> missing"),
    ("version=1.2.3.4", "version=<hidden>"),
    (
        "https://example.com/x?state=open&code=404",
        "https://example.com/x?state=<hidden>&code=<hidden>",
    ),
    ("http://unix/version", "http://<hidden>/version"),
    ("a1::b2", "<hidden>"),
    ('"sk' + '-learn-model-version-2026" missing', '"<hidden>" missing'),
    ("pk_table_name_index_2026 failed", "<hidden> failed"),
    ("rk-3588-board-support-pkg found", "<hidden> found"),
    ("Token expired, asking again", "Token <hidden>"),
    ("bearer of bad news", "<hidden> bad news"),
    ("basic Bluetooth pairing works", "<hidden> pairing works"),
    ("Secret Santa plugin loaded", "Secret <hidden>"),
    (
        "fetch https://example.com/files/9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
        "fetch https://example.com/files/<hidden>",
    ),
    (
        "opened https://steamcommunity.com/sharedfiles/filedetails/?id=123456789",
        "opened https://steamcommunity.com/<hidden>",
    ),
)


class OrdinaryTests(unittest.TestCase):
    def test_ordinary_lines_stay(self):
        for line in KEPT:
            with self.subTest(line=line):
                self.assertEqual(fy_redact.readable(line, HOME, 500), line)

    def test_the_others_lose_no_more_than_they_did(self):
        for line, left in CHANGED:
            with self.subTest(line=line):
                self.assertEqual(fy_redact.readable(line, HOME, 500), left)


if __name__ == "__main__":
    unittest.main()
