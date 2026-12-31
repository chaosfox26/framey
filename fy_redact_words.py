"""Finds private words in plain sentences, such as "password is ..." and "signed in as ...".

No list can know every name, so this works the other way round: after a word that announces a secret
or a name, everything that is not an ordinary word is left out. It reads each text once, from left
to right, so long text cannot slow it down.
"""

import re

# After a secret word the rest of the sentence goes, unless every word in it is ordinary.
# After a name word the name that follows goes. `careful` words count only in text for others.
START = r"(?i)(?<![^\W_])(?<![<-])(?:"  # "_" may come before a name word, as in wifi_ssid
NAMES = (
    r"user(?:[ _-]?name)?|account(?:[ _-]?name)?|persona(?:[ _-]?name)?|nickname"
    r"|(?:log(?:ged)?|sign(?:ed)?)[ _-]?(?:in|on)|friend|ssid|wi-?fi"
)
ANNOUNCE = re.compile(
    START + r"(?<!_)(?P<secret>tokens?|pass(?:word|wd|code|phrase)s?|secrets?|credentials?"
    r"|api[ _-]?keys?|session[ _-]?id|serial[ _-]?(?:numbers?|no)|(?:serial|s/?n)(?=[\s#]{0,4}[:=])|pins?"
    r"|(?:login|guard|auth|authentication|verification|recovery)[ _-]codes?)"
    r"|" + NAMES + r"|(?<!_)(?P<careful>my name|i am|i'm|called|named|profile|player|owner"
    r"|host(?:[ _-]?name)?|hotspot|network|computer|paired|connected|device|machine|headset|folder|directory|drive|volume"
    r"|partition|removed\]))(?![\w>-])"
)
# In a field such as "account: ..." only these words stay. When in doubt, hide: a lost word is a
# nuisance, a shown name is a leak. So add a word only when nobody could be called that.
# "friends:", "logged in as:", "account (steam):"
BETWEEN = r"s?(?: (?:is|as|id|\(steam\)|(?P<aside>\([^()]{1,20}\))))?"
LABEL = re.compile(START + NAMES + r")" + BETWEEN + r"(?:\\{0,8}[\"'])?\s{0,20}[:=]")
STAYS = re.compile(
    r"(?i)(?:[^\w<\[]|<(?:hidden|user)>|\[(?:private (?:detail|field|parameter|key)|email|link"
    r"|path|token|address|authentication|encoded text) removed\]|(?:http \d{3}|true|false|none|null|undefined"
    r"|yes|no|on|off|ok|not|found|missing|empty|unknown|invalid|error|failed|failure|timeout|expired"
    r"|denied|refused|connected|disconnected|steamapierror|timeouterror|connectionerror"
    r"|oserror|permissionerror|runtimeerror|valueerror|typeerror|keyerror)(?!\w))*"
)
GLUE_MAX = 4
GLUE = frozenset("is was as to with of for by named called name s".split())
AFTER_NUMBER = frozenset("after in within for line of than about step used version".split())
JOINERS = frozenset("and or &".split())
WORD = re.compile(r"\[[a-z ]{1,40}\]|<[a-z]{1,20}>|[^\s]+")
SENTENCE = re.compile(r"[.!?;](?=\s|$)")
KEPT = re.compile(r"(?:Plugin|Source|Plugin version|Framey version|Platform): ")
ORDINARY = frozenset(
    """
    a about above access accepted active add added after again all allowed already also always an
    and another any app apps are as asked at attached available away back backend bad be because
    been before being below between both broken browser but button by call called calls can cannot
    can't card catalog change changed check checked choose clicked close closed code connect
    connected connection control copy correct could couldn't crashed created damaged data deck decky
    default denied did didn't different directory disabled disconnected do does doesn't doing done
    don't down each empty enabled ended entry error every exist existing exists expired expires
    fails failed failing failure fan field fields file files filled first folder following for
    found framey free from full gave get gets give given go goes going gone got had happened has
    hasn't have haven't headset help here home how i if ignored in incorrect info information input
    install installed interface into invalid is isn't it its itself keeps last later leave limit
    linux list loaded loading locked log login logs long longer lost made make manager matched
    matches may menu message missing mode module more most must name needed needs never new next no
    none not nothing now of off old on once one only open opened or other out over page panel
    permission pick plugin plugins please press pressed problem prompt quickly read reading ready
    refused rejected reload removed request requested required reset response restart restarted
    returned rotated run running s same save saved says screen second seconds see select selected
    sent server session set settings setup should show shown shows since slow so some something
    started starting state status steam steamos step still stop stopped store such support switch
    tab than that the their them then there they this three through time timed times to too tried
    try turn turned two type unable unavailable under unexpected unknown until up update updated
    updates use used using valid value values version very wait waiting want was wasn't way we were
    what when where which while who why will window with within without won't work worked working
    works would wrong yes yet you your
    """.split()
)


def _bare(word):
    return word.strip(".,:;=!?\"'()[]{}").lower()


def _ordinary(word, before):
    if word[0] in "[<" and word[-1] in "]>":
        return True  # something already left out
    bare = _bare(word)
    if bare.isdigit():
        return len(bare) <= 3 and before in AFTER_NUMBER
    return bare in ORDINARY or not any(c.isalnum() for c in bare)


def _sentence_end(line, start):
    found = SENTENCE.search(line, start)
    return found.start() if found else len(line)


def _secret(line, start):
    """(from, to) of what to leave out after a word such as "password", and where to go on."""
    end = _sentence_end(line, start)
    before, first = "", None
    for word in WORD.finditer(line, start, end):
        first = word.start() if first is None else first
        if not _ordinary(word[0], before):
            return (first, end), end
        before = _bare(word[0])
    return None, end


def _name(line, start):
    """The same after a word such as "user": the run of words that are not ordinary."""
    first, last, joined, before, glue = None, None, False, "", 0
    for word in WORD.finditer(line, start):
        bare = _bare(word[0])
        if first is None and not any(c.isalnum() for c in bare):
            continue  # the ":" in "account : name"
        if first is None and bare in GLUE and glue < GLUE_MAX:
            before, glue = bare, glue + 1
            continue
        if last is not None and bare in JOINERS and not joined:
            joined = True
            continue
        if _ordinary(word[0], before):
            if last is not None and word[0][0].isupper():
                last = word.end()  # "Home" in a name such as "Blue Home"
            break
        first = word.start() if first is None else first
        last, joined, before = word.end(), False, bare
        if SENTENCE.search(word[0]):
            break
    return ((first, last), last) if last is not None else (None, start)


def hide(text, mark, careful=False):
    """`text` with the words after a secret or a name replaced by `mark`."""
    return "\n".join(_line(line, mark, careful) for line in text.split("\n"))


def _line(line, mark, careful):
    if careful and KEPT.match(line):
        return line
    label = LABEL.search(line)
    if label is None:
        return _loose(line, mark, careful)
    stays = STAYS.match(line, label.end())
    first = stays.end() if stays else label.end()
    first = label.start("aside") if label["aside"] else first  # a name may stand in the brackets
    rest = mark if first < len(line) else ""  # nothing after a label is worth the doubt
    return _loose(line[: label.start()], mark, careful) + line[label.start() : first] + rest


def _loose(line, mark, careful):
    """The same for words outside a field."""
    out, done, at = [], 0, 0
    while (found := ANNOUNCE.search(line, at)) is not None:
        at = found.end()
        if found["careful"] and not careful:
            continue
        span, at = (_secret if found["secret"] else _name)(line, at)
        if span:
            out += [line[done : span[0]], mark]
            done = span[1]
    return "".join(out) + line[done:]
