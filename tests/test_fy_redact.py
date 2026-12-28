"""Private details must not survive in diagnostics or in a problem report. All values are made up."""

import pathlib
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import fy_redact

STEAM_ID = "76561190000000001"
JWT = "eyJ0eXAi.eyJzdWIi.c2lnbmF0"

# what a log line says, and the part nobody else may see
PRIVATE = (
    ("steamLoginSecure=" + STEAM_ID + "%7C%7Cabc123", "abc123"),
    ("steamLoginSecure%3D" + STEAM_ID + "%7C%7Cabc123; next", "abc123"),
    ("steamLogin: q1w2e3", "q1w2e3"),
    ('{"steamRememberLogin": "q1w2e3"}', "q1w2e3"),
    ("steamMachineAuth" + STEAM_ID + "=Q1W2", "Q1W2"),
    ("steamRefresh_steam=q1w2e3", "q1w2e3"),
    ("browserid=314159; other", "314159"),
    ("sessionid=ab12", "ab12"),
    ("a=1; sessionid=ab12; b=2", "ab12"),
    ("session_id: ab12", "ab12"),
    ("Cookie: a=b7", "b7"),
    ("Set-Cookie: a=b7; Path=/", "b7"),
    ("user " + STEAM_ID + " signed in", STEAM_ID),
    ("profile/" + STEAM_ID + ".json", STEAM_ID),
    ("id_" + STEAM_ID, STEAM_ID),
    ("STEAM_0:1:1234567", "1234567"),
    ("[U:1:1234567]", "1234567"),
    ("Steam/userdata/1234567/config", "1234567"),
    ("Steam\\userdata\\1234567\\config", "1234567"),
    ("steamid=1234567", "1234567"),
    ("accountid: 1234567", "1234567"),
    ("AccountID 1234567", "1234567"),
    ("mail from sam@example.com today", "sam@example.com"),
    ("peer 192.0.2.44:1234 closed", "192.0.2.44"),
    ("peer 2001:db8::44 closed", "2001:db8::44"),
    ("adapter 02:00:5e:10:00:01 up", "02:00:5e:10:00:01"),
    ("token abc123", "abc123"),
    ("password hunter22 refused", "hunter22"),
    ("api key k9k9k9k9", "k9k9k9k9"),
    ("got " + JWT, JWT),
    ("one@example.com-q1w2e3@example.com", "q1w2e3"),
    ("sessionid=Bearer q1w2e3", "q1w2e3"),
    ("password\n&state=,a;q1w2e3", "q1w2e3"),
    ("password is hunter", "hunter"),
    ("my password is hunter22", "hunter22"),
    ("the token was abc123def", "abc123def"),
    ("Password has been set to blue horse", "horse"),
    ("password is correct horse battery", "horse"),
    ("PIN 4821", "4821"),
    ("Steam Guard code is B7K9Q", "B7K9Q"),
    ("Login failed for user sam", "sam"),
    ("user 'Sam Doe' not found", "Doe"),
    ("signed in as Sam Doe and Max", "Max"),
    ("could not reach sams-headset.local today", "sams-headset"),
    ("Wi-Fi SamHome5G lost", "SamHome5G"),
    ("see steamcommunity.com/id/samplayer now", "samplayer"),
    ("my friend code is 123 456 789", "456"),
    ("friend code: 123456789", "123456789"),
    ("persona: SampleR", "SampleR"),
    ("nickname: Sample", "Sample"),
    ("nickname = Sample", "Sample"),
    ("nickname=Sample", "Sample"),
    ("SSID: Sample Home", "Home"),
    ("wi-fi: Sample Home", "Home"),
    ("connected to SSID Sample Home", "Home"),
    ('nickname: "Sample the Great"', "Great"),
    ("persona: Sample the Great", "Great"),
    ("ssid: Sample, xfriend Samson", "Samson"),
    ("login: SteamAPIError: sampledoe not allowed", "sampledoe"),
    ("account: HTTP 503 sampledoe", "sampledoe"),
    ("logged in: true, sampledoe", "sampledoe"),
    ("account: open the door for Samson", "open"),
    ("account: SampleError", "Sample"),
    ("account: HTTP 5031", "5031"),
    ("SSID: Home", "Home"),
    ("account: [sampledoe]", "sampledoe"),
    ("friend: [Sample Doe removed]", "Doe"),
    ("nickname: Driver", "Driver"),
    ("wifi ssid = SampleHome", "SampleHome"),
    ("logged in as: The Samson", "Samson"),
    ("account name is: The Samson", "Samson"),
    ("account (steam): The Samson", "Samson"),
    ("account (Sample Doe): true", "Doe"),
    ("friend (sampledoe): ok", "sampledoe"),
    ("user (Sample): not found", "Sample"),
    ("account id = The Samson", "Samson"),
    ("friends: The Samson", "Samson"),
    ("user nickname = Sample", "Sample"),
    ("friend persona = Sample", "Sample"),
    ("login user = sampledoe", "sampledoe"),
    ("password sample1 account: true", "sample1"),
    ("account: <sampledoe>", "sampledoe"),
    ("SSID Sample Home persona = Samson(", "Samson"),
    ("wifi_ssid=SampleHome", "SampleHome"),
    ("steam_persona: SampleR", "SampleR"),
    ('{"persona": "Sample Doe"}', "Doe"),
    ("Serial #: AB1C2-00112233", "00112233"),
    ("S/N: AB1C2-00112233", "00112233"),
    ("SSID: SampleHome", "SampleHome"),
    ("account: sampledoe", "sampledoe"),
    ("friend: Sample", "Sample"),
    ("logged in: Sample Doe", "Doe"),
    ("wi-fi : 'SampleHome'", "SampleHome"),
    ("serial number AB1C2-00112233", "00112233"),
    ("Serial No: AB1C2-00112233", "00112233"),
    ("serial: AB1C2-00112233", "00112233"),
    ("x" * 90 + "q1w2e3" + "x" * 90 + "@example.com", "q1w2e3"),
)
# text for other people: names and parts of paths that a log on the device may keep
PUBLIC = (
    ("cannot open /run/media/deck/Sam Backup/photo.jpg", "Backup"),
    ("cannot open /run/media/deck/Sam Backup/photo.jpg", "photo"),
    ("C:\\Users\\Sam Doe\\My Files\\a.txt missing", "Doe"),
    ("/opt/sam/Tax Papers is missing", "Papers"),
    ("connected to the network Blue Lagoon", "Lagoon"),
    ("my name is Sam", "Sam"),
    ("host sampc refused", "sampc"),
    ("the folder Holiday Pictures is empty", "Pictures"),
)
USEFUL = (
    "token expired after 30 s",
    "password required",
    "password is not accepted",
    "login failed",
    "user settings loaded",
    "account: not found",
    "wi-fi: off",
    "wifi=on",
    "serial number is missing",
    "serial port opened",
    "account: HTTP 503",
    "login: SteamAPIError",
    "logged in: false",
    "user: null",
    "SSID: null",
    "wifi: missing",
    "login: failed, timeout",
    "session main attached in 120 ms",
    "backend timed out after 10 s",
    "Framey 1.0.2 on linux-aarch64",
    "commit 0123456789abcdef0123456789abcdef01234567",
    "listening on 127.0.0.1:8080",
    "started at 12:30:45",
    "app 1234567 opened",
)


class RedactTests(unittest.TestCase):
    def test_private_details_are_hidden_everywhere(self):
        for name in ("readable", "strict"):
            for text, private in PRIVATE:
                with self.subTest(cleaner=name, text=text):
                    self.assertNotIn(private, getattr(fy_redact, name)(text))

    def test_names_and_paths_are_left_out_of_reports(self):
        for text, private in PUBLIC:
            with self.subTest(text=text):
                self.assertNotIn(private, fy_redact.strict(text))

    def test_ordinary_sentences_stay_in_reports(self):
        for text in USEFUL[:5] + (
            "Opened the menu and pressed Update. Nothing happened.",
            "The network connection was lost while the plugin was loading",
            "account: HTTP 503",
            "login: SteamAPIError",
            "logged in: false",
        ):
            with self.subTest(text=text):
                self.assertEqual(fy_redact.strict(text), text)

    def test_what_is_too_long_is_left_out_and_said(self):
        text = fy_redact.strict("word " * 9000 + "sam@example.com", 10000, multiline=True)
        self.assertTrue(text.endswith("[rest left out]"))
        self.assertLessEqual(len(text), 10000)

    def test_hiding_does_not_depend_on_letter_case(self):
        for name in ("readable", "strict"):
            for text in ("STEAMLOGINSECURE=ab12", "SessionID=ab12", "Token ab12cd"):
                with self.subTest(cleaner=name, text=text):
                    self.assertNotIn("ab12", getattr(fy_redact, name)(text))

    def test_diagnostics_stay_useful(self):
        for text in USEFUL:
            with self.subTest(text=text):
                self.assertEqual(fy_redact.readable(text), text)

    def test_no_text_can_hold_framey_up(self):
        code = (
            "import sys, time; sys.path.insert(0, sys.argv[1]); import fy_redact as r\n"
            "units = ['[a](', chr(0xfdfa), chr(0xfdfa) + '@', chr(0xfdfa) + '/', 'a.', '/', '.', '%2525',\n"
            "  'token', 'token ', 'user ', 'called ', 'is ', 'removed] ', 'userdata/', 'session-', 'a', 'a ',\n"
            "  'x@example.com ', '1:', '::', '[a]', '!', 'http://a ', '-----BEGIN ', 'friend code ',\n"
            "  'a.local ', '. ', '/ ', '/a b', 'serial' + ' ' * 39000]\n"
            "for unit in units:\n"
            "    text = (unit * (40000 // len(unit) + 1))[:40000]\n"
            "    for clean in (r.readable, lambda t: r.strict(t, 10000, multiline=True)):\n"
            "        start = time.process_time(); clean(text); took = time.process_time() - start\n"
            "        assert took < 1, (unit, took)\n"
        )
        root = str(pathlib.Path(fy_redact.__file__).parent)
        done = subprocess.run(
            [sys.executable, "-I", "-c", code, root], capture_output=True, text=True, timeout=120
        )
        self.assertEqual(done.returncode, 0, done.stderr[-300:])

    def test_a_report_cleaned_twice_stays_clean(self):
        for name in ("readable", "strict"):
            clean = getattr(fy_redact, name)
            for text, private in PRIVATE + (PUBLIC if name == "strict" else ()):
                with self.subTest(cleaner=name, text=text):
                    self.assertNotIn(private, clean(clean(text)))
            for text in USEFUL:
                with self.subTest(cleaner=name, text=text):
                    self.assertEqual(clean(clean(text)), clean(text))


if __name__ == "__main__":
    unittest.main()
