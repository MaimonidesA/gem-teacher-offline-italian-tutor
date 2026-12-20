"""Optional Italian dialogue delivery for guillemet-quoted HPMOR pages."""
import re


# Weight of Sara's style relative to Nicola's, then duration scale. Blending
# both native Italian styles keeps every turn on the same phoneme clock.
STYLES = {
    'narrator': (0., 1.), 'harry': (.35, .97), 'boy': (.17, .99),
    'man': (0., 1.055), 'woman': (1., 1.025), 'girl': (.83, .98),
}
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


def preceding_roles(sections, current):
    """Keep exchanges across page breaks consistent even after seeking backwards."""
    i = sections.index(current)
    if not i or '«' not in current['text']:
        return ()
    recent = []
    for section in sections[max(0, i - 2):i]:
        for _, _, role, _ in turns(section['text'], recent):
            if role != 'narrator' and (not recent or recent[-1] != role):
                recent = [*recent[-1:], role]
        if '«' not in section['text']:
            recent.clear()
    return tuple(recent)


def turns(text, previous=()):
    """Yield (original words, first token, role, gap) without inventing timestamps."""
    offset = 0
    recent = list(previous)
    for line in text.splitlines():
        if not line.strip():
            continue
        quotes = [q for q in _QUOTE.finditer(line) if any(c.isalnum() for c in q[0])]
        if quotes:
            first = quotes[0]
            # Do not dramatize an isolated quoted term embedded in prose.
            if first.start() and not _SAID.search(line) and not line[:first.start()].rstrip().endswith(('.', ':', '?', '!')):
                quotes = []
        if quotes:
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
