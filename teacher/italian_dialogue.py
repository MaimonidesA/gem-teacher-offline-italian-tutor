"""Italian dialogue delivery for the guillemets of HPMOR and Guida's dialogue dashes."""
from functools import lru_cache
import re


# Weight of Sara's style relative to Nicola's, then duration scale. Blending
# both native Italian styles keeps every turn on the same phoneme clock.
STYLES = {
    'narrator': (0., 1.), 'harry': (.35, .97), 'boy': (.17, .99),
    'man': (0., 1.055), 'woman': (1., 1.025), 'girl': (.83, .98),
}
_GUIDE = 'hitchhikers-guide-digital'
# Keep the two most common exchanges distinct from the low narrator.
# Arthur speaks more hesitantly, Ford rather briskly, Prosser more slowly.
_GUIDE_STYLES = {
    **STYLES, 'arthur': (.44, 1.045), 'ford': (.23, .94), 'man': (.13, 1.115),
    'zaphod': (.07, .91), 'trillian': (.98, .99), 'marvin': (0., 1.19),
    'computer': (.65, 1.045), 'boy': (.39, .96),
}


def voice_style(role, book_id):
    return (_GUIDE_STYLES if book_id == _GUIDE else STYLES)[role]


# Avoid stressing the final syllable of Arthur or reading Beeblebrox as two
# separate e's. Only the voice sees these spellings, one token per name.
_GUIDE_NAMES = {'Arthur': 'Àrtur', 'Beeblebrox': 'Bìbelbrocs', 'Zaphod': 'Zèifod'}
_NAME = re.compile(r'\b(?:' + '|'.join(_GUIDE_NAMES) + r')\b')
_DASH = re.compile(r'(?<!\S)[–—-](?!\S)')
_GUIDE_SPEAKER = re.compile(
    r'\b(?:(?P<arthur>Arthur|Dent)|(?P<ford>Ford|Prefect)|(?P<zaphod>Zaphod|Beeblebrox)|'
    r'(?P<trillian>Trillian|Tricia)|(?P<marvin>Marvin|robot|androide)|'
    r'(?P<computer>computer|Eddie|Pensiero Profondo)|'
    r'(?P<woman>lei|donna|ragazza)|(?P<man>Prosser|Slartibartfast|Jeltz|barista|'
    r'capitano|vecchio|Lunkwill|Loonquawl|Majikthise)|(?P<boy>Fook|Phouchg|Vroomfondel|Frankie)|'
    r'(?P<girl>Benjy))\b', re.I)
_GREETING = re.compile(r'^(?:(?:ehi|ciao|salve|scusa|ascolta|senti|grazie|buongiorno)[,!\s]+)?', re.I)
_INTRO = re.compile(r'^(?:(?:poi|allora|d[’\x27]un tratto),?\s+)?(?:(?:il|la)\s+)?'
                    r'(?:signor(?:a)?\s+)?(?:[A-Z]\.\s+)?', re.I)
_SPEAKER = re.compile(
    r'\b(?:(?P<harry>Harry)|'
    r'(?P<girl>Hermione|Granger|Daphne|Tracey|Susan|Hannah|Lavanda|Padma|Parvati|Ginny|ragazza)|'
    r'(?P<woman>Petunia|madre|McGonagall|Minerva|Lily|Bellatrix|Pomfrey|professoressa|signora|donna|lei)|'
    r'(?P<boy>Draco|Ron|Neville|Fred|George|ragazzo)|'
    r'(?P<man>Michael|padre|Quirrell|Silente|Dumbledore|Snape|Piton|Hagrid|Lucius|'
    r'Voldemort|Moody|Sirius|professore|preside|signor|uomo|lui))\b', re.I)
_SAID = re.compile(r'\b(?:disse(?:ro)?|chiese|rispose|ripeté|replicò|fece|esclamò|sussurrò|'
                   r'continuò|riprese|mormorò|aggiunse|osservò|affermò|gridò|annunciò)\b', re.I)
_QUOTE = re.compile(r'(?<!\S)«[^«»]*(?:»[^\s]*|$)')


def dialogue_reading(text, book_id):
    return _NAME.sub(lambda m: _GUIDE_NAMES[m[0]], text) if book_id == _GUIDE else text


def _speaker(line, quote, recent):
    # Prefer the attribution over an addressee inside the quotation.
    after = re.split(r'[«.!?]', line[quote.end():], maxsplit=1)[0][:80]
    if _SAID.search(after) and (match := _SPEAKER.search(after)):
        return match.lastgroup
    before = line[:quote.start()].rsplit('»', 1)[-1]
    if match := _SPEAKER.search(before):
        return match.lastgroup
    if quote[0].startswith(('«Mamma', '«Papà')):
        return 'harry'
    if recent and (quote[0].startswith('«E ') or re.search(r'\b(?:continuò|riprese|aggiunse)\b', after)):
        return recent[-1]
    # Untagged exchanges usually alternate between two people.
    if len(recent) > 1:
        return recent[-2]
    return 'woman' if recent == ['harry'] else 'harry'


def _guide_subject(line):
    # A name after a verb ("Indicò Prosser") may be the object of the action.
    match = _GUIDE_SPEAKER.match(line, _INTRO.match(line).end())
    return match.lastgroup if match else None


def _guide_line(line, recent, cue):
    """Keep the original whitespace tokens, including dashes, in their original order."""
    starts = [match.start() for match in _DASH.finditer(line)]
    if not starts:
        return [(line, 'narrator')]
    prefix = line[:starts[0]].strip()
    # A parenthetical dash inside ordinary prose is not a change of speaker.
    if prefix and not prefix.endswith((':', '.', '!', '?')):
        return [(line, 'narrator')]
    spans = [line[start:end] for start, end in zip(starts, starts[1:] + [len(line)])]
    # In "– Arthur! – disse Ford. – Aspetta!" Ford speaks both pieces.
    # Examine only the attribution, never an addressee or the sentence after it.
    tag = re.split(r'[.,!?:;]', spans[1][1:].strip(), 1)[0][:70] if len(spans) > 1 else ''
    match = _GUIDE_SPEAKER.search(tag)
    if match and not re.search(r'\b(?:a|ad|al|alla|verso|con)\s+$', tag[:match.start()], re.I):
        role = match.lastgroup
    elif prefix and (subject := _guide_subject(prefix)):
        role = subject
    elif recent and re.match(r'(?:indicò|disse|rispose|continuò|riprese)\b', prefix, re.I):
        role = recent[-1]
    elif (intro := re.search(r'\bio,\s+', spans[0], re.I)) and (match := _GUIDE_SPEAKER.match(spans[0], intro.end())):
        role = match.lastgroup
    elif cue:
        role = cue
    elif recent and re.match(r'(?:riprese|continuò|aggiunse|insistette|pensò|rispondeva|diceva)\b', tag):
        role = recent[-1]
    else:
        avoid = _guide_subject(_GREETING.sub('', spans[0][1:].strip()))
        # Prefer the other participant of the current exchange. Treat a
        # vocative as the person being addressed, not the person speaking.
        candidates = [*recent, 'arthur', 'ford']
        role = next(r for r in candidates if r != avoid and (avoid or recent[-1:] != [r]))
    return [(prefix, 'narrator')] + [(s, role if i % 2 == 0 else 'narrator') for i, s in enumerate(spans)]


def _dialogue(text, book_id):
    return bool(_DASH.search(text)) if book_id == _GUIDE else '«' in text


@lru_cache(maxsize=128)
def _carry(text, recent, book_id):
    if not _dialogue(text, book_id):
        if book_id == _GUIDE and (subject := _guide_subject(text.rsplit('\n', 1)[-1])):
            return (subject,)
        return ()
    for _, _, role, _ in turns(text, recent, book_id):
        if role != 'narrator' and (not recent or recent[-1] != role):
            recent = (*recent[-1:], role)
    return recent


def preceding_roles(sections, current, book_id=None):
    """Keep exchanges across page breaks consistent even after seeking backwards."""
    i = sections.index(current)
    if not i or not _dialogue(current['text'], book_id):
        return ()
    # Guida can alternate untagged replies across several consecutive pages.
    # Preserve the two-page context of existing HPMOR recordings.
    recent = ()
    start = 0 if book_id == _GUIDE else max(0, i - 2)
    for section in sections[start:i]:
        recent = _carry(section['text'], recent, book_id)
    return recent


def role_starts(sections, current, book_id):
    """Start indexes of voice changes among original whitespace tokens for phone TTS."""
    previous = preceding_roles(sections, current, book_id)
    result = []
    for _, index, role, _ in turns(current['text'], previous, book_id):
        if not result or result[-1]['role'] != role:
            result.append({'index': index, 'role': role})
    return result


def turns(text, previous=(), book_id=None):
    """Yield (original words, first token, role, gap) without inventing timestamps."""
    offset = 0
    recent = list(previous)
    cue = None
    for line in text.splitlines():
        if not line.strip():
            continue
        quotes = [q for q in _QUOTE.finditer(line) if any(c.isalnum() for c in q[0])]
        if quotes:
            first = quotes[0]
            # Do not dramatize an isolated quoted term embedded in prose.
            if first.start() and not _SAID.search(line) and not line[:first.start()].rstrip().endswith(('.', ':', '?', '!')):
                quotes = []
        if book_id == _GUIDE:
            parts = _guide_line(line, recent, cue)
            speaker = next((role for _, role in parts if role != 'narrator'), None)
            cue = None
            if speaker:
                if not recent or recent[-1] != speaker:
                    recent = [*recent[-1:], speaker]
            else:
                cue = _guide_subject(line)
        elif quotes:
            role = _speaker(line, quotes[0], recent)
            if not recent or recent[-1] != role:
                recent = [*recent[-1:], role]
            start, parts = 0, []
            for quote in quotes:
                parts.extend(((line[start:quote.start()], 'narrator'), (quote[0], role)))
                start = quote.end()
            parts.append((line[start:], 'narrator'))
        else:
            parts = [(line, 'narrator')]
            recent.clear()
        parts = [(s.strip(), role) for s, role in parts if s.strip()]
        for i, (fragment, role) in enumerate(parts):
            if any(c.isalnum() for c in fragment):
                pause = .44 if i == len(parts) - 1 else .27 if fragment.endswith(('.', '!', '?')) else .14
                yield fragment, offset, role, pause
            offset += len(fragment.split())
