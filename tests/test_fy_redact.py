"""Private details must not survive in diagnostics or in a problem report. All values are made up."""

import pathlib
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import fy_redact

STEAM_ID = "76561190000000001"
SK = "sk" + "-q1w2e3r4t5y6u7i8o9p0"
DASHES = "-" * 5  # A real-looking key in one piece would stop the privacy check.
JWT = "eyJ0eXAi.eyJzdWIi.c2lnbmF0"
ORANGE, PLAIN = "\x1b[33m", "\x1b[0m"  # How a program colours a word in a terminal.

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
    ("GET http://sams-pc:8123/api/states", "sams-pc"),
    ("lost ws://sams-pc/api", "sams-pc"),
    ("GET http://sams-pc.fritz.box/x", "sams-pc"),
    ("sams-pc.fritz.box refused", "sams-pc"),
    ("sams-pc.home.arpa refused", "sams-pc"),
    ("hostname: sams-pc", "sams-pc"),
    ('{"host_name": "sams-pc"}', "sams-pc"),
    ("machine_id=0123456789abcdef0123456789abcdef", "0123456789abcdef"),
    ("device-id: 0123456789abcdef", "0123456789abcdef"),
    ("using basic c2FtOmh1bnRlcg==", "c2FtOmh1bnRlcg"),
    ("key is " + SK, "q1w2e3r4"),
    ("sent " + SK + " along", "q1w2e3r4"),
    ("serial AB1C200112233 connected", "AB1C200112233"),
    ("https://chat.example.com/api/webhooks/123456789012345678/q1w2e3r4t5y6u7i8o9p0", "q1w2e3r4"),
    (
        "https://chat.example.com/api/webhooks/123456789012345678/q1w2e3r4t5y6u7i8o9p0",
        "123456789012345678",
    ),
    ("https://example.com/x?access=q1w2e3&pass=hunter2", "hunter2"),
    ("https://example.com/x?access=q1w2e3&pass=hunter2", "q1w2e3"),
    ("https://example.com/x?v=q1w2e3r4t5y6u7i8", "q1w2e3r4"),
    ("mail sam%40example.com", "sam%40"),
    ("open %2Fhome%2Fsam%2Fnotes.txt", "sam"),
    (
        DASHES + "BEGIN PRIVATE KEY" + DASHES + " MIIq1w2e3 " + DASHES + "END PRIVATE KEY" + DASHES,
        "MIIq1w2e3",
    ),
    *(
        (around % private, private)
        for around in (
            ORANGE + "%s" + PLAIN,
            "\x1b[38;5;214m%s\x1b[m",
            "\x1b(B\x1b[1;31m%s",
            "\x1b(B%s",
            "\x9b33m%s",
            "\\x1b[33m%s\\x1b[0m",  # Written out, as Python shows it inside a quoted text.
            "\\u001b[1;31m%s",
            "a\\t%s",
            "a\\n%s",
            "a\\\\r\\\\n%s",
        )
        for private in (
            "192.168.1.5",
            "gh" + "p_" + "q1w2e3r4" * 4,
            JWT,
            SK,
            "02:00:5e:10:00:01",
            "livingroom.lan",
            "sam@example.com",
            "STEAM_0:1:1234567",
        )
    ),
    (ORANGE + "token" + PLAIN + "=" + ORANGE + "q1w2e3r4" + PLAIN, "q1w2e3r4"),
    (ORANGE + "Bearer q1w2e3r4" + PLAIN, "q1w2e3r4"),
    ("http://" + ORANGE + "my-nas" + PLAIN + ":8123", "my-nas"),
    ("Cannot connect to host my-nas:8123 ssl:default [Connect call failed]", "my-nas"),
    ("Cannot connect to host my_nas.fritz.box:443 ssl:default", "my_nas"),
    ("HTTPConnectionPool(host='my-nas', port=8123): Max retries exceeded", "my-nas"),
    ("Failed to resolve 'my-nas' ([Errno -2] Name or service not known)", "my-nas"),
    ("Connection to my-nas timed out. (connect timeout=5)", "my-nas"),
    ("Error: getaddrinfo ENOTFOUND my-nas", "my-nas"),
    ("no answer: ENOTFOUND my-nas.", "my-nas"),
    ("Error: getaddrinfo EAI_AGAIN my-nas:8123", "my-nas"),
    ("connect ECONNREFUSED my-nas:8123", "my-nas"),
    ("curl: (6) Could not resolve host: my-nas", "my-nas"),
    ("curl: (7) Failed to connect to my-nas port 8123 after 3 ms", "my-nas"),
    ("ssh: Could not resolve hostname my-nas: Name or service not known", "my-nas"),
    ("connecting to my-nas:8123", "my-nas"),
    ("Host: my-nas:8123", "my-nas"),
    ('{\\"access_token\\": \\"q1w2e3r4\\"}', "q1w2e3r4"),
    ('{\\\\\\"api_key\\\\\\":\\\\\\"q1w2e3r4\\\\\\"}', "q1w2e3r4"),
    ('{\\"sessionid\\": \\"q1w2e3\\", \\"a\\": 1}', "q1w2e3"),
    ('{\\"steamid\\": \\"1234567\\"}', "1234567"),
    ('{\\"machine_id\\": \\"0123456789abcdef\\"}', "0123456789abcdef"),
    ('{\\"persona\\": \\"Sample Doe\\"}', "Doe"),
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
    "GET http://localhost:8080/json returned 404",
    "GET https://api.example.com/v1/apps?appid=1234567&page=2",
    "https://github.com/example/lamp/archive/0123456789abcdef0123456789abcdef01234567.zip",
    "steam://rungameid/1234567",
    "basic settings loaded",
    'File "plugins/lamp/backend.py", line 12, in call',
    "at render (main.js:120:14)",
    "Cannot connect to host api.example.com:443 ssl:default [Name or service not known]",
    "Cannot connect to host localhost:8080 ssl:default [Connect call failed ('127.0.0.1', 8080)]",
    "HTTPSConnectionPool(host='api.example.com', port=443): Max retries exceeded",
    "Error: getaddrinfo ENOTFOUND api.example.com",
    "connect ECONNREFUSED 127.0.0.1:8080",
    "curl: (6) Could not resolve host: api.example.com",
    "Failed to connect to the server",
    "Failed to resolve 'lodash' from main.js",
    "could not resolve dependencies",
    "cannot resolve hostname for this",
    "Error main:12 is missing",
    "connected to 3 plugins: all well",
    'answer {\\"state\\": \\"ready\\", \\"count\\": 3}',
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

    def test_a_long_line_ends_between_words_so_that_no_half_secret_is_left(self):
        for before in range(1940, 2002, 3):
            text = "x" * before + " ghp_" + "q1w2e3r4" * 6
            self.assertNotIn("q1w2", fy_redact.readable(text, limit=3000), before)

    def test_a_long_line_without_a_space_is_not_lost_without_a_word(self):
        for text, left in (
            ('ERROR {"a":1,' + '"b":2,' * 5000, "ERROR [rest left out]"),
            ('{"a":1,' + '"b":2,' * 500, "[rest left out]"),
        ):
            self.assertEqual(fy_redact.readable(text), left)
        long = fy_redact.readable("word " * 900)
        self.assertTrue(long.endswith("word [rest left out]"), long[-40:])
        self.assertLessEqual(len(long), 300)

    def test_the_signs_for_colours_leave_nothing_behind(self):
        for name in ("readable", "strict"):
            clean = getattr(fy_redact, name)
            for text in (
                ORANGE + "WARNING" + PLAIN + " slow",
                "\x1b[1;38;5;214mWARNING\x1b[m slow",
            ):
                self.assertEqual(clean(text), "WARNING slow", name)

    def test_a_longer_line_can_be_asked_for(self):
        self.assertEqual(len(fy_redact.readable("word " * 100)), 300)
        self.assertEqual(len(fy_redact.readable("word " * 100, limit=400)), 400)

    def test_no_text_can_hold_framey_up(self):
        code = (
            "import sys, time; sys.path.insert(0, sys.argv[1]); import fy_redact as r\n"
            "units = ['[a](', chr(0xfdfa), chr(0xfdfa) + '@', chr(0xfdfa) + '/', 'a.', '/', '.', '%2525',\n"
            "  'token', 'token ', 'user ', 'called ', 'is ', 'removed] ', 'userdata/', 'session-', 'a', 'a ',\n"
            "  'x@example.com ', '1:', '::', '[a]', '!', 'http://a ', '-----BEGIN ', 'friend code ',\n"
            "  'a.local ', '. ', 'http://', 'http://a/', '%40', 'a%40', 'serial A', 'hostname', 'basic ', 'a-', 'sk-',\n"
            "  '%2Fhome%2F', '-' * 5 + 'BEGIN PRIVATE KEY' + '-' * 5, '/ ', '/a b', 'serial' + ' ' * 39000,\n"
            "  'host ', 'host a', 'host=', 'connect to a', 'resolve host ', 'token' + chr(92), chr(92), chr(27) + '[', chr(27) + '[0m']\n"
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
