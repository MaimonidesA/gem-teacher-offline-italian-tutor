"""Decide who speaks every line of a book.

    python3 scripts/narrate/cast.py hpmor-1 [hpmor-2 ...]

A local Gemma reads each chapter in passages with numbered lines. Explicit attributions
("disse la professoressa McGonagall") overrule it, and one paragraph keeps one speaker.
Writes data/narration/cast/<book>.json: {chapter: [voice for each spoken piece]}.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import sys
import urllib.request

import editions
from fixes import FIXES

FOLDER = editions.DATA / 'cast'
MODEL = 'gemma4:latest'
OLLAMA = 'http://' + os.environ.get('OLLAMA_HOST', '127.0.0.1:11434')
PASSAGE, LINES = 5000, 36           # letters and spoken lines per question

# First match wins.
HPMOR = [(v, re.compile(r'\b(?:' + p + r')', re.I)) for v, p in (
    ('narrator', r'narrat|nessuno|libro|lettera|testo|scritt|giornale|titolo|cartello|voce narrante|poesia'),
    ('lucius', r'Lucius|Lord Malfoy'), ('woman', r'Narcissa|Sprout|Pomona|Pomfrey|Poppy|Vector|Hooch|Bumb|Molly|Rosmerta'),
    ('petunia', r'Petunia|Lily|(?:la )?madre|mamma'), ('michael', r'Michael(?! Corner)|Verres-Evans|padre di Harry|papà|padre'),
    ('girl', r'Susan|Padma|Ginny|Millicent|Bulstrode|Su Li|Lisa|Mandy|Morag|Leanne'),
    ('girl-soft', r'Hannah|Abbott|Luna|Lovegood|Lavender|Brown'), ('daphne', r'Daphne|Pansy|Parkinson|signorina Greengrass'),
    ('tracey', r'Tracey|Davis|Parvati|Patil'), ('hermione', r'Hermione|Granger|Generale Sunshine|Sole'),
    ('draco', r'Draco|Malfoy'), ('hagrid', r'Hagrid|Rubeus'), ('moody', r'Moody|Malocchio|Alastor'),
    ('neville', r'Neville'), ('woman-old', r'Augusta|Longbottom|Trelawney|Sibilla|Bathilda|Bagshot|McJorgenson'),
    ('ron', r'Ron\b|Ronald'), ('weasley', r'Fred|George|gemell'), ('zabini', r'Zabini|Blaise'), ('flitwick', r'Flitwick|Filius'),
    ('amelia', r'Amelia|Madama? Bones|Bones'), ('lupin', r'Lupin|Remus'), ('rita', r'Rita|Skeeter|Umbridge'),
    ('bellatrix', r'Bella'), ('snape', r'Snape|Severus|Piton|Maestro (?:di|delle) Pozioni'), ('mcgonagall', r'McGonagall|Minerva|McGonnagal|Professoressa di Trasfigurazione|Vicepreside'),
    ('monster', r'Cappello.e.Mantello|Dissennator|spettro|serpente|creatura|orrore|Salazar'), ('hat', r'Cappello'),
    ('voldemort', r'Voldemort|Signore Oscuro|Oscuro Signore|Tu.Sai|voce (?:fredda|acuta|gelida)'),
    ('quirrell', r'Quirrell|Quirinus|Professore di Difesa|Riddle|Monroe|Jeremy Jaffe'),
    ('dumbledore', r'Silente|Albus|Dumbledore|Preside|(?:vecchio|antico|anziano) mago'), ('man-young', r'James'), ('harry', r'Harry|Potter|Ragazzo.Che|Generale Chaos|Corvonero interiore|Tassofrasso interiore|'
     r'Serpeverde interiore|Grifondoro interiore|Critico interiore|cervello|parte di Harry'),
    ('woman-young', r'Sinistra|Aurora|Tonks|Emmeline|Vance|Nymphadora|Penelope'), ('girl-teen', r'prefett[ao] femmina|Penelope'),
    ('boy-teen', r'Percy|Cedric|Diggory|Flint|Marcus|Jugson|Lesath|Lestrange|prefett|Geoff|Hooper|Oliver|Baston|Wood'),
    ('boy', r'Goldstein|Anthony|Crabbe|Vincent|Goyle|Gregory|Nott|Theodore|Boot|Terry|Corner|Entwhistle|Kevin|Dean|Thomas|'
     r'Seamus|Finnigan|Ernie|Macmillan|Justin|Finch|Colin|Creevey'),
    ('man-old', r'Crouch|Flamel|Aberforth|Slughorn|goblin|folletto|Griphook|Unci|Ollivander|Binns|Mastro'),
    ('man-rough', r'Bahry|Filch|Gazza|Greyback|Macnair|Sirius|Karkaroff|Walden|troll|carcerier'),
    ('man-young', r'Auror|Kingsley|Shacklebolt|Proudfoot|Scrimgeour|Firenze|centaur|Li\b|Komodo|Butnaru|Gawain|Robards'),
    ('man', r'Fudge|Cornelius|Ministro|Arthur|Mr|Greengrass senior'))]
GUIDE = [(v, re.compile(r'\b(?:' + p + r')', re.I)) for v, p in (
    ('arthur', r'Arthur|Dent'), ('ford', r'Ford|Prefect'), ('zaphod', r'Zaphod|Beeblebrox'), ('trillian', r'Trillian|Tricia'),
    ('marvin', r'Marvin|robot|androide'), ('eddie', r'Eddie|computer di bordo|computer|porta'), ('jeltz', r'Jeltz|vogon|Prostetnic|guardia'),
    ('slartibartfast', r'Slartibartfast'), ('thought', r'Pensiero Profondo'), ('man', r'Prosser|barista'),
    ('man-old', r'Lunkwill|Loonquawl|Majikthise|vecchio|Halfrunt'), ('man-young', r'Fook|Phouchg'), ('man-rough', r'Vroomfondel|poliziotto|Shooty|Bang'),
    ('flitwick', r'Frankie|topo'), ('daphne', r'Benjy'), ('narrator', r'narrat|Guida|libro'))]
PRINCE = [(v, re.compile(r'\b(?:' + p + r')', re.I)) for v, p in (
    ('prince', r'(?:piccolo )?principe'), ('fox', r'volpe'), ('rose', r'(?:la )?rosa|fiore|rose'), ('king', r'\bre\b'),
    ('voldemort', r'serpente'), ('lucius', r'vanitoso'), ('man-old', r'bevitore|ubriacone|geografo'), ('man', r'uomo d.affari|mercante|turco|astronomo'),
    ('man-young', r'lampionaio|controllore|deviatore'), ('thought', r'eco'), ('narrator', r'narrat|pilota|aviatore|io\b'))]
BOOKS = {
    'hitchhikers-guide-digital': ('Guida galattica per gli autostoppisti', GUIDE, 'Arthur, Ford, Zaphod, Trillian, Marvin, Eddie (the ship '
                                  'computer), Prosser, barista, Slartibartfast, Jeltz, Pensiero Profondo…'),
    'little-prince': ('Il piccolo principe', PRINCE, 'principe, pilota (who also tells the story), volpe, rosa, re, vanitoso, bevitore, '
                      'uomo d’affari, lampionaio, geografo, serpente, controllore, mercante…')}
HARRY = ('Harry Potter e i metodi della razionalità', HPMOR, 'Harry, Hermione, Draco, McGonagall, Quirrell, Silente, Snape, Neville, Ron, '
         'Lucius, Bellatrix, Voldemort, Moody, Michael (Harry’s father), Petunia (Harry’s mother), Cappello Parlante…')
# Someone without a name, by the words that describe them.
KINDS = [(v, re.compile(p, re.I)) for v, p in (
    ('narrator', r'^$|scritta|insegna|tutti|coro\b'), ('woman-old', r'(?:anzian|vecchi)a\b'),
    ('girl-teen', r'(?:ragazza|strega|student(?:e )?essa|bulla).*(?:quarto|quinto|sesto|settimo)|^bulla$'),
    ('girl', r'strega.*(?:primo|secondo|terzo) anno|ragazze'), ('boy-teen', r'(?:quarto|quinto|sesto|settimo) anno|bullo'),
    ('man-old', r'\b(?:anzian|vecchi)o (?:uomo|mago)|(?:uomo|mago).*(?:anzian|vecchi)|austero|\bDio\b|dipinto|ritratto'),
    ('girl', r'ragazza|ragazzina|student(?:e )?(?:essa|femmina)|bambina|femmina|fanciulla'),
    ('woman', r'strega|donna|signora|commessa|infermiera|guaritrice|femminile|professoressa'),
    ('boy-teen', r'(?:ragazzo|studente|Corvonero|Tassofrasso|Serpeverde|Grifondoro).*(?:grand|grosso|anziano)|universitari|giovan'),
    ('boy', r'ragazz|student|bambin|Corvonero|Tassofrasso|Serpeverde|Grifondoro|compagn|alliev|soldat'),
    ('man-rough', r'figura|sagoma|guardia|ubriaco|pazzo|comandante|mangiamorte|cavernosa'), ('girl', r'^\w+a$'), ('man', r''))]

SAID = (r'(?:disse|chiese|rispose|ripeté|replicò|fece|esclamò|sussurrò|continuò|riprese|mormorò|aggiunse|osservò|affermò|gridò|'
        r'annunciò|domandò|urlò|spiegò|concluse|proseguì|commentò|ribatté|sbottò|dichiarò|strillò|balbettò|borbottò|ammise|'
        r'suggerì|insistette|protestò|sibilò|ringhiò|ordinò|avvertì|interruppe|terminò|obiettò|ansimò|scattò|squittì)')
TAG = re.compile(r'^[»”]?[\s,.;:–—-]*(?:\w+mente\s+)?' + SAID + r'\s+(?:\w+mente\s+)?(?:(?:il|la|lo|l’|un|una)\s*)?'
                 r'((?:(?:signor(?:ina|a|e)?|professor(?:essa|e)?|madama?|lord|lady|zi[ao]|preside|mr|mrs|miss|auror)\s+)*'
                 r'[A-ZÈÀ][\w’-]+(?:\s+[A-ZÈÀ][\w’-]+)?)', re.I | re.U)
QUOTE = re.compile(r'«[^«»]*(?:»|$)')
DASH = re.compile(r'(?:(?<=\s)|^)[–—](?=\s|\w)')
# Between dashes, what starts with a verb of telling belongs to the narrator: «– Sì – disse Ford».
TOLD = re.compile(r'[–—\s]*(?:e )?(?:(?:gli|le|lo|la|li|si|(?-i:mi|ci))\s+|s[’\'])?(?!(?:però|perciò|ciò|può|perché|poiché|finché|affinché|'
                  r'benché|giacché|sicché|così|sì|lì|né|sé|tè|è|cioè|caffè|ahimè|sennò|(?:lune|marte|mercole|giove|vener)dì|'
                  r'\w*(?:avrò|erò|drò|farò|sarò|dirò|verrò|vorrò))\b)'
                  r'(?:\w+(?:ò|é|ì|arono|irono|ettero)|insistette|dis|farfuglio|rispondeva|urlavano|dic(?:e|ono|eva)|'
                  r'(?:disse|fece|chiese|rispose|aggiunse|concluse|riprese|corresse|sorrise|rise|convenne|intervenne|interruppe|propose|'
                  r'volle|prese|diede|rimase|mise|spinse|scosse|gemette)(?:ro)?|dissi|risposi|chiesi|'
                  r'(?:stava|aveva|avevano)(?: \w+)? \w+(?:ndo|to|so)|qui (?-i:[A-Z])\w+)\b', re.I)


def paragraphs(book, text):
    """[(paragraph, [(start, end) of each piece that may be spoken])]."""
    result, inside = [], False
    for p in text.split('\n\n'):
        if book.startswith('hpmor'):
            spans = [m.span() for m in QUOTE.finditer(p)]
            if inside and '»' in p.split('«')[0]:       # the end of a quotation of several paragraphs
                spans.insert(0, (0, p.index('»') + 1))
            inside = p.rfind('«') > p.rfind('»') or inside and '»' not in p
        else:
            cuts = [m.start() for m in DASH.finditer(p)]
            opens = cuts and (cuts[0] == 0 or p[:cuts[0]].rstrip()[-1:] in ':.!?')
            spans = list(zip(cuts, cuts[1:] + [len(p)])) if opens else []
        result.append((p, spans))
    return result


def words(book, text, voices):
    """The words of each paragraph, each with the voice that says it: [[(printed word, voice)…]…]."""
    result, voices = [], iter(voices)
    for paragraph, spans in paragraphs(book, text):
        who, line, last = [next(voices, 'narrator') for _ in spans], [], 'narrator'
        for m in re.finditer(r'\S+', paragraph):
            first = next((i for i in range(*m.span()) if paragraph[i].isalnum()), None)
            if first is not None:
                last = next((v for (a, b), v in zip(spans, who) if a <= first < b), 'narrator')
            line.append((m[0], last))
        result.append(line)
    return result


def named(answer, table):
    return next((voice for voice, pattern in table if pattern.search(answer)), None)


def voice(book, chapter, name, piece):
    """The voice for one piece, from the name that was given to its speaker."""
    if not book.startswith('hpmor') and TOLD.match(piece):
        return 'narrator'
    for number in (chapter, 0):
        for key, who in FIXES.get(book, {}).get(number, {}).items():
            if re.fullmatch(key, name) or any(piece.startswith(start) for start in key.split('|')):
                return who
    return named(name, BOOKS.get(book, HARRY)[1]) or named(name, KINDS)


def ask(system, content, keys):
    body = {'model': MODEL, 'stream': False, 'think': False, 'keep_alive': '10m', 'options': {'temperature': 0, 'num_ctx': 8192},
            'format': {'type': 'object', 'properties': {k: {'type': 'string'} for k in keys}, 'required': keys},
            'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': content}]}
    request = urllib.request.Request(OLLAMA + '/api/chat', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    for _ in range(3):
        try:
            with urllib.request.urlopen(request, timeout=300) as r:
                return json.loads(json.load(r)['message']['content'])
        except ValueError:
            continue            # an unfinished answer
    return {}


def speakers(book, text):
    """The name Gemma or an explicit attribution gives to every spoken piece of a chapter."""
    title, table, names = BOOKS.get(book, HARRY)
    guide = not book.startswith('hpmor')
    system = (f'You prepare a full-cast Italian audiobook of “{title}”. In the passage every '
              + ('piece between dashes is numbered like [7]–. For each number give the character who SPEAKS that piece aloud, or "narrator" '
                 'when the piece is narration such as “disse Ford al barista”.' if guide else
                 'spoken line is numbered like [7]«…». For each number give the character who SPEAKS that line.')
              + ' Use the attribution, the vocatives (the person addressed is not the speaker), the alternation of the dialogue and the '
              'meaning. A quoted word, title or inscription that nobody says aloud is "narrator". A thought or inner voice belongs to the '
              f'character who has it. Use one short name per character, always the same: {names} For an unnamed speaker give a short '
              'Italian description with sex and age, such as "strega anziana" or "ragazzo".')
    pages, answers, at = paragraphs(book, text), [], 0
    while at < len(pages):
        end, size, count = at, 0, 0
        while end < len(pages) and (end == at or size + len(pages[end][0]) < PASSAGE and count + len(pages[end][1]) <= LINES):
            size += len(pages[end][0])
            count += len(pages[end][1])
            end += 1
        before = '\n\n'.join(p for p, _ in pages[max(0, at - 3):at])
        number, blocks, keys = len(answers), [], []
        for p, spans in pages[at:end]:
            for i, (start, _) in reversed(list(enumerate(spans))):
                p = p[:start] + f'[{number + i + 1}]' + p[start:]
            keys += [str(number + i + 1) for i in range(len(spans))]
            number += len(spans)
            blocks.append(p)
        said = {}
        if keys:
            said = ask(system, (f'Before the passage:\n{before}\n\n' if before else '') + 'Passage:\n' + '\n\n'.join(blocks), keys)
        for p, spans in pages[at:end]:
            first = len(answers)
            line = [str(said.get(str(first + i + 1), '')) for i in range(len(spans))]
            spoken = [i for i in range(len(spans)) if named(line[i], table) != 'narrator']
            told = [TAG.match(p[e:] if not guide else p[e:].lstrip('–— ')) for _, e in spans]
            told = [m[1] for m in told if m and named(m[1], table)]
            if spoken and (told or len({named(line[i], table) or line[i] for i in spoken}) > 1):
                who = told[0] if told else Counter(line[i] for i in spoken).most_common(1)[0][0]
                for i in spoken:
                    line[i] = who
            answers += line
        at = end
    return answers


def main(books):
    FOLDER.mkdir(parents=True, exist_ok=True)
    for book in books:
        chapters, table = editions.load(book)['chapters'], BOOKS.get(book, HARRY)[1]
        path = FOLDER / (book + '.names.json')
        names = json.loads(path.read_text()) if path.is_file() else {}
        todo = [c for c in chapters if str(c['number']) not in names]
        with ThreadPoolExecutor(4) as pool:
            for chapter, answer in zip(todo, pool.map(lambda c: speakers(book, c['text']), todo)):
                names[str(chapter['number'])] = answer
                path.write_text(json.dumps(names, ensure_ascii=False))
                print(book, chapter['number'], len(answer), 'lines', flush=True)
        count = Counter(n for line in names.values() for n in line if n and not named(n, table))
        result = {c['number']: [voice(book, c['number'], name, p[a:b]) for name, (p, a, b) in zip(
            names[str(c['number'])], ((p, a, b) for p, spans in paragraphs(book, c['text']) for a, b in spans))] for c in chapters}
        (FOLDER / (book + '.json')).write_text(json.dumps(result, ensure_ascii=False, separators=(',', ':')))
        print(book, 'voices', Counter(v for line in result.values() for v in line).most_common(), flush=True)
        print(book, 'unnamed', [(n, c, named(n, KINDS)) for n, c in count.most_common(80)], flush=True)


if __name__ == '__main__':
    main(sys.argv[1:])
