"""Best-effort voices for local English TTS when a cast recording is unavailable."""
from functools import lru_cache
import re


_NAME = re.compile(
    r'\b(?:(?P<woman>(?:Professor )?McGonagall|Minerva|Petunia|Lily|Bellatrix|Pomfrey|'
    r'Mrs|Madam|woman|(?:Harry[’\x27]s )?mother)|'
    r'(?P<man>(?:Harry[’\x27]s )?father|Michael|Quirrell|Dumbledore|Snape|Hagrid|Lucius|'
    r'Voldemort|Moody|Sirius|Headmaster|Professor|Mr|man)|'
    r'(?P<harry>Harry)|'
    r'(?P<girl>Hermione|Granger|Daphne|Tracey|Susan|Hannah|Lavender|Padma|Parvati|Ginny|girl)|'
    r'(?P<boy>Draco|Ron|Neville|Fred|George|boy))\b', re.I)
_SAID = re.compile(
    r'\b(?:said|asked|answered|whispered|shouted|told|called|replied|repeated|began|'
    r'explained|cried|screamed|continued|added|muttered|announced|spoke|yelled|suggested)\b', re.I)
_QUOTE = re.compile(r'(?<!\S)“[^”]*(?:”\S*|$)')


def _speaker(prefix, speech, suffix, recent):
    # In “Harry,” Hermione said to Draco, the first name in the tag speaks.
    tag = re.split(r'[“.!?]', suffix, 1)[0][:80]
    if _SAID.search(tag):
        subject = re.split(r',|\b(?:to|at|with)\b', tag, 1, re.I)[0]
        if who := _NAME.search(subject):
            return who.lastgroup
        if pronoun := re.search(r'\b(she|he)\b', subject, re.I):
            female = pronoun[1].lower() == 'she'
            candidates = [r for r in recent if (r in ('woman', 'girl')) == female]
            if len(candidates) == 1:
                return candidates[0]
            if not candidates:
                return 'woman' if female else 'harry'
        if re.search(r'\b(?:added|continued|repeated)\b', tag) and recent:
            return recent[-1]
    for sentence in reversed(re.split(r'[.!?]\s+', prefix)):
        if who := _NAME.search(sentence):
            return who.lastgroup
    if re.match(r'“(?:Mum|Dad|Mom)\b', speech):
        return 'harry'
    # Untagged exchanges normally alternate between the two recent speakers.
    # The person addressed at the start of a line is rarely the speaker.
    name = _NAME.match(speech, 1)
    addressed = name.lastgroup if name and speech[name.end():].startswith((',', '!', '?')) else None
    return next(role for role in (*recent, 'harry', 'woman')
                if role != addressed and (addressed or recent[-1:] != (role,)))


@lru_cache(maxsize=2)
def _chapter(pages):
    """Keep exchanges and long quotations intact across arbitrary page breaks."""
    recent, continuing = (), None
    result = []
    for text in pages:
        cues = []
        index = 0

        def append(fragment, role):
            nonlocal index
            count = len(fragment.split())
            if count and (not cues or cues[-1][1] != role):
                cues.append((index, role))
            index += count

        for line in text.splitlines():
            if not line.strip():
                continue
            if continuing and not line.startswith('“'):
                end = re.search(r'”\S*', line)
                if not end:
                    append(line, continuing)
                    continue
                append(line[:end.end()], continuing)
                line = line[end.end():]
                continuing = None
            quotes = list(_QUOTE.finditer(line))
            if quotes:
                first = quotes[0]
                prefix = line[:first.start()].strip()
                # Leave quoted terms embedded in an ordinary sentence alone.
                if prefix and not prefix.endswith(('.', '!', '?', ':')) and not _SAID.search(prefix):
                    quotes = []
            if not quotes:
                append(line, 'narrator')
                continue
            role = continuing or _speaker(prefix, first[0], line[first.end():], recent)
            if recent[-1:] != (role,):
                recent = (*recent[-1:], role)
            start = 0
            for quote in quotes:
                append(line[start:quote.start()], 'narrator')
                append(quote[0], role)
                start = quote.end()
            append(line[start:], 'narrator')
            continuing = role if '”' not in quotes[-1][0] else None
        if not any(role != 'narrator' for _, role in cues):
            recent = ()
        result.append(cues)
    return result


def role_starts(sections, current):
    """Return voice changes indexed by the original whitespace-separated words."""
    cues = _chapter(tuple(s['text'] for s in sections))[sections.index(current)]
    return [{'index': i, 'role': role} for i, role in cues]
