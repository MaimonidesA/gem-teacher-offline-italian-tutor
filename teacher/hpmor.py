"""Metadata and Italian exercises for the optional six-volume HPMOR edition."""
import hashlib
import re

from . import config


SERIES = 'Harry Potter e i metodi della razionalità'
# Follow the translator's index. Chapter numbers in the reader, notes and
# progress are local to each volume, while first_chapter indexes the omnibus.
VOLUMES = {
    f'hpmor-{i}': {
        'series': SERIES, 'volume': i, 'title': title,
        'author': 'Eliezer Yudkowsky', 'language': 'it',
        'first_chapter': first, 'chapter_count': last - first + 1,
    }
    for i, (first, last, title) in enumerate((
        (1, 21, 'I metodi della razionalità'),
        (22, 37, 'La Legione del Caos'),
        (38, 64, 'Le Ombre della Morte'),
        (65, 85, 'Il Richiamo della Fenice'),
        (86, 99, 'Il Nemico finale'),
        (100, 122, 'La Pietra filosofale'),
    ), 1)
}

FILES = {
    'epub': ('ua4ueqj4x6f50lx', 1840448, '3fce271443ea9719ec69aa909cd9a5b588f5ba54df962ecee7de28632fe743ae'),
    'pdf': ('e3k2yf1412stf9s', 6959253, 'b248f9abb0aeac457e05f84c0e966e7131ab4b3e9cbd965bd409d02007c77679'),
}
# One-based page numbers of the 122 chapter headings in the pinned 2018 PDF.
PDF_PAGES = (
    29, 39, 45, 53, 61, 73, 107, 143, 163, 173, 187, 199, 213, 237, 255,
    267, 289, 331, 363, 391, 413, 437, 467, 491, 507, 527, 549, 581, 609, 629,
    657, 661, 667, 703, 719, 735, 751, 757, 767, 793, 799, 809, 821, 845, 851,
    863, 877, 915, 925, 941, 953, 965, 977, 983, 1003, 1025, 1039, 1055, 1071, 1087,
    1101, 1123, 1141, 1191, 1215, 1231, 1237, 1251, 1267, 1279, 1297, 1313, 1343, 1361, 1393,
    1413, 1423, 1457, 1511, 1539, 1559, 1577, 1591, 1595, 1629, 1651, 1721, 1741, 1763, 1773,
    1791, 1807, 1815, 1827, 1841, 1855, 1867, 1889, 1901, 1905, 1925, 1935, 1949, 1959, 1993,
    2003, 2009, 2023, 2069, 2087, 2095, 2123, 2129, 2139, 2147, 2159, 2167, 2175, 2179, 2211,
    2219, 2225,
)


def original_path(ext):
    return config.DATA / 'story/downloads/hpmor' / f'italiano.{ext}'


def original_file(ext):
    """Serve only the two exact downloads, never arbitrary local book files."""
    _, size, digest = FILES[ext]
    try:
        with original_path(ext).open('rb') as f:
            data = f.read(size + 1)
    except OSError:
        return None
    if len(data) == size and hashlib.sha256(data).hexdigest() == digest:
        return data


# Prefer expressions a learner could reuse in conversation. The passage
# supplies the examples, so even the first offline visit has exercises.
_PHRASES = re.compile(
    r'\b(?:a quanto pare|a dire il vero|a dire la verità|in ogni caso|in altre parole|'
    r'in un certo senso|per quanto riguarda|per così dire|come se|a meno che|a patto che|'
    r'nonostante|invece di|piuttosto che|in modo da|allo scopo di|per il momento|'
    r'di tanto in tanto|a poco a poco|all’improvviso|nel frattempo|a quel punto|'
    r'in fin dei conti|a proposito|in realtà|tra l’altro|per lo meno|senza dubbio|'
    r'si rese conto|aveva intenzione|si trattava di|aveva bisogno|sul serio|di nuovo|'
    r'eppure|tuttavia|addirittura|comunque|sebbene|altrimenti|ormai|persino|'
    r'magari|evidentemente|probabilmente|soprattutto|purtroppo|abbastanza|inoltre|'
    r'improvvisamente|finalmente|nemmeno|forse|invece|quindi|ancora|proprio)\b', re.I)
_WORDS = re.compile(r'\b[a-zàèéìòù]{6,}\b')
_CLAUSES = re.compile(r'[^.!?…«»“”\n;:()[\]*]+')


def _excerpt(text):
    """Take a short complete utterance or clause, preserving its spelling."""
    pieces = (m[0].strip(' ,–—-') for m in _CLAUSES.finditer(text))
    choices = [p for p in pieces if 3 <= len(p.split()) <= 16 and len(p) <= 100]
    if choices:
        return min(choices, key=lambda p: abs(len(p) - 48))
    # A long sentence without punctuation, or a very short last page.
    return ' '.join(text.split()[:10])[:120].strip(' «»“”.,?!–—-') or text[:50]


def _focus(text, recent):
    """Space out repeated vocabulary, preferring expressions to single words."""
    expressions = sorted(_PHRASES.findall(text), key=lambda s: (-s.count(' '), -len(s)))
    words = sorted(_WORDS.findall(text), key=lambda s: abs(len(s) - 9))
    choices = expressions + [s for s in words if s not in ('professor', 'professore', 'signora')]
    if not choices:
        return None
    focus = next((s for s in choices if s.lower() not in recent), choices[0])
    recent.add(focus.lower())
    return focus


def add_exercises(chapter, original_number):
    """Create three short tasks per page and a review that uses both ends of a chapter."""
    pages = chapter['sections']
    chapter.update(level='B1+/B2', original_number=original_number)
    recent = set()
    for i, page in enumerate(pages):
        phrase = _excerpt(page['text'])
        focus = _focus(page['text'], recent)
        questions = page['questions']
        questions[0]['prompt'] = (
            f'Come tradurresti «{phrase}» nel contesto di questa pagina?',
            f'Che cosa vuol dire «{phrase}» in parole più semplici?',
            f'Come spiegheresti «{phrase}» a chi sta imparando l’italiano?',
        )[(original_number + i) % 3]
        if focus:
            questions[1]['prompt'] = (
                f'Che cosa significa «{focus}» nella frase in cui compare?',
                f'Come tradurresti «{focus}» senza cambiare il senso della frase?',
                f'Con quali altre parole potresti sostituire «{focus}» in questo brano?',
            )[(original_number + i) % 3]
            questions[2]['prompt'] = (
                f'Usa «{focus}» in una frase italiana su una situazione quotidiana.',
                f'Inventa una battuta di dialogo in italiano con «{focus}».',
                f'Scrivi una breve frase in italiano con «{focus}» in un contesto diverso.',
            )[i % 3]
        else:
            questions[2]['prompt'] = 'Scegli una parola di questa pagina e usala in una nuova frase in italiano.'
    start = _excerpt(pages[min(1, len(pages) - 1)]['text'])
    end = _focus(pages[-1]['text'], recent)
    prompts = [
        f'All’inizio del capitolo leggi «{start}». Che cosa sta succedendo in quel momento?',
        (f'Verso la fine trovi «{end}». Usa questa espressione in una domanda in italiano.'
         if end else 'Racconta in due brevi frasi italiane come finisce il capitolo.'),
    ]
    chapter['questions'] = [{'id': f'c{chapter["number"]}-q{i}', 'prompt': text}
                            for i, text in enumerate(prompts, 1)]
