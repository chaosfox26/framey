"""Hide private details in text before anyone sees it.

`readable` keeps a log line useful on the device. `strict` is for text that may be posted online.
"""

import ipaddress
import re
import unicodedata
import urllib.parse

from fy_redact_words import hide

TEXT_MAX = 300
LINE_MAX = 2000  # these patterns slow down sharply on long lines, and plugins choose the length
READ_MAX = 12000  # a report body holds 10,000; more is never shown, so it is not read either
CUT = " [rest left out]"
HIDDEN = "<hidden>"
REMOVED = "[private detail removed]"

# both
# How a program colours its words. Such a sign ends in a letter, so it would hide where the next word begins.
COLOUR = re.compile(
    r"(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]|\x1b\([0-9A-Z]"
    # The same written out, as Python and JSON show it inside a quoted text.
    r"|\\{1,8}(?:x1b|u001b|033|e)\[[0-9;]{0,20}m"
)
QUOTE = r"(?:\\{0,8}[\"'])?"  # JSON inside JSON has \ before it
_SET = QUOTE + r"\s*(?:=|:|%3D)\s*(?!" + QUOTE + r"(?:<hidden>|\[private detail))" + QUOTE
STEAM_ID = re.compile(r"(?<!\d)7656119\d{10}(?!\d)|\bSTEAM_[0-5]:[01]:\d+|\[?\bU:1:\d+(?::\d+)?\]?")
COOKIE = re.compile(
    r"(?i)((?:steam(?:login(?:secure)?|rememberlogin|machineauth\w*|refresh_\w+)|browserid|session[_-]?id)"
    + _SET
    + r")[^\s;,\"'&]+"
)
ACCOUNT = re.compile(
    r"(?i)(userdata(?:[\\/]|%2F)+|\b(?:steam|account)[ _-]?id(?:64|32|3)?(?:" + _SET + r"|\s+)"
    r"|\bfriend[ _-]?codes?\b[^\w\n]{0,5}(?:is\s+)?)\d[\d -]*"
)
STEAM_PAGE = re.compile(r"(?i)\b(steamcommunity\.com/|s\.team/)[^\s<>\"']+")
LOCAL_NAME = re.compile(
    r"(?i)(?<![\w./\\-])[\w-]+(?:\.[\w-]+)*\.(?:local|lan|localdomain|fritz\.box|home\.arpa)\b(?![\w/\\(])"
)
HOST = re.compile(  # the name of a device at home in an address: one word, or below a router's own name
    r"(?i)\b((?:https?|wss?|ssh|sftp|ftp|smb|nfs|mqtts?)://(?:[^/@\s]*@)?)(?!localhost(?![\w.-]))"
    r"(?:[\w-]+|(?:[\w-]+\.)+(?:local|lan|localdomain|box|home|internal|arpa))(?![\w.-])"
)
HOST_FIELD = re.compile(
    r"(?i)((?:host[ _-]?name|(?:machine|device)[ _-]?id)"
    + QUOTE
    + r"\s{0,20}[:=]\s{0,20}"
    + QUOTE
    + r")[\w.-]+"
)
# The same name in the mistakes that Python, Node, curl and ssh write when they cannot reach it.
HOST_SAID = re.compile(
    r"(?i)((?:\bhost(?:=|:\s?|\s)[\"']?(?=[\w-]+(?::\d|[\"']))"
    r"|\bconnect(?:ed|ing|ion)?\sto\s(?=[\w-]+(?::\d|\sport\s\d|\stimed\sout\.\s\(connect))"
    r"|\bresolve\s(?:host:\s|hostname\s(?=[\w-]+:)|'(?=[\w-]+'\s\(\[Errno))"
    r"|\b(?:ENOTFOUND|EAI_AGAIN)\s|\bE(?:CONN|HOST|NET|TIMED)[A-Z]{3,12}\s(?=[\w-]+:\d)))"
    r"(?!localhost\b|\d+\b)[\w-]+(?![\w-]|\.\w)"
)
SERIAL = re.compile(r"\b((?i:serial)\s{1,20})(?=[A-Z-]*\d)[A-Z0-9-]{6,}\b")
KEY = re.compile(r"\b(?:sk|pk|rk|xox[a-z]|glpat)[-_](?=[\w-]{0,200}\d)[\w-]{16,}")
JWT = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)?")
MAC = re.compile(r"(?i)(?<![\w])(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}(?![\w])")
IPV4 = re.compile(r"(?<![^\W_])(?<!\d\.)(?:\d{1,3}\.){3}\d{1,3}(?![^\W_]|\.\d)")
IPV6 = re.compile(r"(?<![\w:])[0-9a-fA-F:]*:[0-9a-fA-F:]+(?:%[\w.-]+)?(?![\w:])")

# readable
ENCODED_HOMES = re.compile(r"(?i)(%2F(?:home|Users)%2F)[^%/\s\"'&]+")
ENCODED_MAILBOX = re.compile(r"(?i)(?<![\w.+-])[\w.+-]{1,64}%40(?:[\w-]{1,63}\.){1,8}[a-z]{2,}")
BASIC = re.compile(r"(?i:\bbasic)\s+(?=[A-Za-z+/]*[A-Z0-9=])[A-Za-z0-9+/]{8,}={0,2}")
ADDRESS = re.compile(r"(?i)\bhttps?://[^\s<>\"']+")
# A long piece of an address with letters and digits, or a long number, is a key or an account. A commit is neither.
ADDRESS_KEY = re.compile(
    r"(?<=/)(?![0-9a-f]{40}(?![\w-]))(?:(?=[\w-]{0,200}\d)(?=[\w-]{0,200}[A-Za-z])[\w-]{20,}|\d{15,})(?![\w-])"
)
VALUE_MAX = 15  # characters of a value in an address; a longer one may be a key under any name
MAILBOX = re.compile(r"(?<![\w.+-])[\w.+-]+@(?:[\w-]+\.)+[A-Za-z]{2,}[\w.+@-]*")
HOMES = re.compile(r"/home/[^/\s\"']+")
MAC_HOMES = re.compile(r"/Users/[^/\s\"']+")
WIN_HOMES = re.compile(r"(?i)([a-z]:[\\/]+(?:Users|Documents and Settings)[\\/]+)[^\\/\s\"']+")
MEDIA_HOMES = re.compile(r"/run/media/[^/\s\"']+")
BEARER = re.compile(r"(?i)\bbearer\s+\S+")
GITHUB = re.compile(r"\b(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{16,}")
KEYED = re.compile(
    r"(?i)(?<![A-Za-z0-9_.-])([A-Za-z0-9_.-]*(?:token|secret|password|passwd|authorization|api[_-]?key|cookie|[_-]key))("
    + QUOTE
    + r"\s*[=:]\s*)[^\r\n]*"
)
USERINFO = re.compile(r"(://)[^/@\s]+@")
PARAM = re.compile(r"([?&#])([^=&#\s<>\"']{1,100})=([^&#\s<>\"']*)")
QUERY_SECRETS = frozenset(
    (
        "code",
        "state",
        "access",
        "pass",
        "pwd",
        "hash",
        "user",
        "username",
        "email",
        "session",
        "sessionid",
        "session_id",
        "auth",
        "authorization",
        "key",
        "sig",
        "signature",
        "credential",
    )
)
CONTROL = re.compile(r"[\x00-\x1f\x7f]")

# strict
FIELD = re.compile(
    r"(?im)(?<![\w.-])[\w.-]*(?:token|secret|password|passwd|authorization|cookie|session(?:[_ -]?id)?|api[_ -]?key|serial(?:[_ -]?number)?|user(?:[_ -]?name)?|host(?:[_ -]?name)?|machine[_ -]?id|device[_ -]?id)[\w.-]{0,40}"
    + QUOTE
    + r"\s*[:=]\s*[^\n]*"
)
QUERY = re.compile(
    r"(?i)([?&])(?:session(?:_id)?|state|code|auth|authorization|key|sig|signature|credential)=[^&#\s]*"
)
PRIVATE_KEY = re.compile(
    r"-----BEGIN[^\r\n]*PRIVATE KEY-----.*?(?:-----END[^\r\n]*PRIVATE KEY-----|\Z)", re.DOTALL
)
AUTH = re.compile(r"(?i)\b(?:bearer|basic)\s+\S+")
TOKEN = re.compile(
    r"\b(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]+|\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)?|\b[A-Za-z0-9_-]{40,}\b"
)
URL = re.compile(r"(?i)\b[a-z][a-z0-9+.-]{0,31}://[^\s<>\"']+")
WWW = re.compile(r"(?i)\bwww\.[^\s<>\"']+")
MARKDOWN_LINK = re.compile(r"!?\[([^\[\]\n]{0,300})\]\([^\)\n]{0,1000}\)")
EMAIL_RUN = re.compile(r"[\w.!#$%&'*+/=?^`{|}~@-]+")
PATH = re.compile(
    r"(?i)(?:[a-z]:[\\/]|\\\\|(?<![\w])~/|(?<![\w])/)(?:[^\n<>\"'`]*[\\/])?[^\s<>\"'`]*"
)


# A tab or the end of a line, written out: its letter would hide where the next word begins. The first part is a folder
# of Windows, which may hold the same two signs.
WRITTEN = re.compile(r"(?i)(\b[a-z]:\\[^\s\"']*)|\\{1,8}[tnr]")


def uncoloured(text):
    return COLOUR.sub("", text)


def _apart(text):
    return WRITTEN.sub(lambda m: m[1] or " ", uncoloured(text))


def _shared(text, mark):
    """What both cleaners must hide: Steam identity, login cookies and names on the network."""
    # Cookies first: their names and values hold Steam IDs.
    for pattern in (COOKIE, ACCOUNT, STEAM_PAGE, HOST, HOST_SAID, HOST_FIELD, SERIAL):
        text = pattern.sub(lambda match: match[1] + mark, text)
    text = KEY.sub(mark, text)
    return LOCAL_NAME.sub(mark, JWT.sub(mark, STEAM_ID.sub(mark, text)))


def _emails(match):
    """Replace every address in one unbroken run, in a single pass however long the run is."""
    before, at, after = match[0].rpartition("@")
    if not at or not before:
        return match[0]
    return "[email removed]" + re.sub(r"\A[\w.-]*", "", after)


def _addresses(text, mark, keep_local):
    def four(match):
        local = match[0].startswith("127.") or match[0] == "0.0.0.0"
        return match[0] if keep_local and local else mark

    def six(match):
        try:
            found = ipaddress.IPv6Address(match[0])
        except ValueError:
            return match[0]
        local = found.is_loopback or found.is_unspecified
        return match[0] if keep_local and local else mark

    return IPV6.sub(six, MAC.sub(mark, IPV4.sub(four, text)))


def readable(text, home="", limit=TEXT_MAX):
    """One line of a log, for the person and for whoever helps them. `home` becomes ~."""
    t, cut = _cut(_apart(str(text)), LINE_MAX)
    t = PRIVATE_KEY.sub(HIDDEN, t)
    if len(home) > 1:
        t = re.sub(re.escape(home.rstrip("/\\")) + r"(?=$|[\\/\s\"'])", "~", t)
    t = HOMES.sub("/home/<user>", t)
    t = MAC_HOMES.sub("/Users/<user>", t)
    t = WIN_HOMES.sub(lambda m: m.group(1) + "<user>", t)
    t = MEDIA_HOMES.sub("/run/media/<user>", t)
    t = ENCODED_HOMES.sub(r"\1<user>", t)
    t = ENCODED_MAILBOX.sub(HIDDEN, t)
    t = USERINFO.sub(r"\1<hidden>@", t)
    t = PARAM.sub(_parameter, t)
    t = ADDRESS.sub(lambda m: ADDRESS_KEY.sub(HIDDEN, m[0]), t)
    t = BEARER.sub(HIDDEN, t)
    t = BASIC.sub(HIDDEN, t)
    t = GITHUB.sub(HIDDEN, t)
    t = KEYED.sub(lambda m: m.group(1) + m.group(2) + HIDDEN, t)
    t = _shared(t, HIDDEN)
    t = MAILBOX.sub(HIDDEN, t)
    t = _addresses(t, HIDDEN, keep_local=True)
    t = CONTROL.sub(" ", hide(t, HIDDEN))
    return (t[: limit - len(cut)] + cut).lstrip() if cut else t[:limit]


def _parameter(match):
    key = urllib.parse.unquote_plus(match.group(2)).lower().replace("-", "_")
    secret = (
        key in QUERY_SECRETS
        or len(match.group(3)) > VALUE_MAX
        or any(
            part in key
            for part in (
                "token",
                "secret",
                "password",
                "passwd",
                "api_key",
                "credential",
                "signature",
            )
        )
    )
    return match.group(1) + match.group(2) + "=<hidden>" if secret else match.group(0)


def _plain(text):
    return "".join(
        c
        for c in unicodedata.normalize("NFKC", _apart(text))
        if c in "\n\t" or unicodedata.category(c)[0] != "C"
    )


def _cut(text, limit):
    """The start of a long text, ending between words so that no half secret stays."""
    if len(text) <= limit:
        return text, ""
    kept = re.match(r"(?s).*(?=\s)", text[:limit])
    return kept[0] if kept else "", CUT


def strict(value, limit=300, multiline=False, words=True):
    """`words=False` is for text Framey made itself, such as a plugin's name."""
    if not isinstance(value, str):
        return ""
    read = min(READ_MAX, 4 * limit + 1000)
    text, cut = _cut(value, read)
    text, more = _cut(_plain(text), read)  # one character can stand for eighteen
    cut = cut or more
    for _ in range(12):
        decoded = _plain(urllib.parse.unquote(text))
        if decoded == text:
            break
        text = decoded
    else:
        return "[encoded text removed]"
    text = re.sub(r"(?:%[0-9a-fA-F]{2})+", "[encoded text removed]", text)
    text = PRIVATE_KEY.sub("[private key removed]", text)
    text = QUERY.sub(lambda match: match[1] + "[private parameter removed]", text)
    text = FIELD.sub("[private field removed]", text)
    text = AUTH.sub("[authentication removed]", text)
    text = TOKEN.sub("[token removed]", text)
    text = MARKDOWN_LINK.sub(lambda match: match[1] + " [link removed]", text)
    text = URL.sub("[link removed]", text)
    text = WWW.sub("[link removed]", text)
    text = EMAIL_RUN.sub(_emails, text)
    text = PATH.sub("[path removed]", text)
    text = _shared(text, REMOVED)
    text = _addresses(text, "[address removed]", keep_local=False)
    if words:
        text = hide(text, REMOVED, careful=True)
    text = text.replace("<", "(").replace(">", ")")
    if multiline:
        text = "\n".join(line.strip() for line in text.splitlines())
    else:
        text = " ".join(text.split())
    return text[: limit - len(cut)].strip() + cut
