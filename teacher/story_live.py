"""One local listening turn. Only complete spoken commands can move the reader."""
import re
import unicodedata

from . import engine, speech
from .story import native_evidence, string


# Match the entire utterance, never a keyword inside a question, quote or instruction.
# Neither the listening model nor subsequent teacher feedback supplies an action.
_COMMANDS = {
    'continue': (r'continue(?: reading| la lecture)?|keep reading|go on|carry on|on continue(?: la lecture)?|continuez|'
                 r'continua(?: a leggere| la lettura)?|continuiamo|prosegui|vai avanti'),
    'next': (r'next(?: page)?|go (?:to the next page|forward(?: one page| a page)?|one page forward)|'
             r"(?:passe |va )?(?:a la )?page suivante|avance(?: d'une page)?|"
             r'(?:vai |passa )?(?:alla )?pagina (?:successiva|seguente)|avanti(?: di una pagina)?'),
    'previous': (r'previous page|go (?:to the previous page|back(?: one page| a page)?|one page back)|back(?: one page)?|'
                 r"(?:(?:reviens|retourne|retour) a la )?page precedente|(?:une page )?en arriere|recule(?: d'une page)?|"
                 r'(?:(?:torna|vai) alla )?pagina precedente|(?:torna |vai )?indietro(?: di una pagina)?'),
    'questions': (r'(?:the |les |start the |pose les )?questions?|la question|ask me a question|'
                  r'(?:le )?domande|(?:la |fammi una )?domanda|'
                  r'(?:review )?this page|cette page|questa pagina'),
    'next_question': (r'(?:the )?next question|(?:la )?question suivante|(?:la )?(?:prossima domanda|domanda successiva)'),
    'repeat': (r'(?:repeat|replay|reread)(?: (?:this|the) page)?|relis(?: la page| cette page)?|'
               r'rileggi(?: la pagina| questa pagina)?|ripeti(?: la pagina)?'),
    'stop': r'stop|pause|arrete|basta|fermati|pausa',
}
_CHAPTER_REVIEW = (r'(?:review )?the chapter|chapter questions|(?:reviser )?le chapitre|questions du chapitre|'
                   r'(?:ripassiamo )?il capitolo|domande del capitolo')
_NEXT_CHAPTER = r'(?:start the )?next chapter|chapitre suivant|prossimo capitolo|capitolo successivo'
_REQUEST = r"^(?:(?:yes|oui|si|please|per favore),? |(?:can|could|would) you (?:please )?|peux[ -]tu |pouvez[ -]vous |puoi )"
_POLITE = r"(?:,? (?:please|thanks|thank you|merci|s'il (?:te|vous) plait|per favore|grazie))$"
_TRANSLATE = r'^(?:translate|traduis|traduire|traduisez|traduci|tradurre)(?: (.*))?$'
_LANGUAGE = r' (?:into|to|in|en) (english|anglais|inglese|french|francais|francese)$'
_HELP = (r"^(?:explain|what|how|why|which|who|where|when|can you|could you|i don't understand|i have a question|"
         r"explique|que veut|que signifie|quoi|qu'est-ce|pourquoi|comment|quel|qui|ou|j'ai une question|"
         r"je (?:ne )?comprends pas|je n'ai pas compris|non ho capito|non capisco|ho una domanda|"
         r'spiegami|spiega|cosa|che cosa|che vuol|che significa|come si|quale|chi|dove|puoi)\b')
_MEANING = (r'^(?:what does (.+?) mean|(?:explain|que veut dire|que signifie|explique(?:-moi)?|'
            r'(?:(?:che )?cosa |che )(?:significa|vuol dire)|spiegami|spiega) (.+))$')


def _fold(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.casefold().replace('’', "'"))
                   if not unicodedata.combining(c))


def _quote(passage, phrase):
    """Match complete words and return only literal characters from this page."""
    target = re.findall(r'\w+', phrase)
    if not target:
        return None
    words = list(re.finditer(r'\w+', passage))
    keys = [_fold(word[0]) for word in words]
    for i in range(len(words) - len(target) + 1):
        if keys[i:i + len(target)] == target:
            return passage[words[i].start():words[i + len(target) - 1].end()]
    return None


def classify(text, passage, answering=False, last_page=False):
    """Keep ambiguous requests in conversation, never move on a partial match."""
    text = string(text, 'Transcription', empty=True)
    if not re.search(r'\w', text) or re.fullmatch(r'(?:\[.*\]|\(.*\)|<.*>)', text, re.S):
        return {'action': 'empty', 'text': ''}
    plain = ' '.join(_fold(text).split()).rstrip(' .!?…')
    request = re.sub(_POLITE, '', re.sub(_REQUEST, '', plain))
    if re.fullmatch(_CHAPTER_REVIEW, request):
        return {'action': 'questions', 'text': text, 'scope': 'chapter'}
    if last_page and re.fullmatch(_NEXT_CHAPTER, request):
        return {'action': 'next', 'text': text}
    for action, pattern in _COMMANDS.items():
        if re.fullmatch(pattern, request):
            return {'action': action, 'text': text}

    result = {'action': 'explain', 'text': text}
    target = re.search(_LANGUAGE, request)
    if target:
        result['language'] = 'en' if target[1] in ('english', 'anglais', 'inglese') else 'fr'
        request = request[:target.start()]
    translation = re.match(_TRANSLATE, request)
    meaning = re.match(_MEANING, request)
    if translation:
        phrase = translation[1] or ''
        if answering and phrase in ('the question', 'this question', 'la question', 'la domanda'):
            return {**result, 'action': 'translate', 'scope': 'question'}
        if not phrase or re.fullmatch(r'(?:this|the) (?:page|passage)|(?:la|cette) page|(?:le|ce) passage|'
                                      r'(?:la|questa) pagina|(?:il|questo) brano', phrase):
            return {**result, 'action': 'translate'}
    elif meaning:
        phrase = meaning[1] or meaning[2]
    elif answering and '?' not in text and not re.match(_HELP, plain) and not re.match(_HELP, request):
        return {'action': 'answer', 'text': text}
    else:
        return result

    phrase = re.sub(r"^(?:the (?:word|phrase|expression)|le mot|la phrase|l'expression|la parola|la frase|l'espressione) ", '', phrase)
    quote = _quote(passage, phrase)
    if quote:
        result['selected_text'] = quote
        if translation:
            result['action'] = 'translate'
    return result


def live_turn(library, data):
    """Validate the displayed context and transcribe once without modifying progress."""
    if set(data) - {'book_id', 'chapter', 'section_id', 'question_id', 'audio'}:
        raise ValueError('Invalid live reading request.')
    chapter = library.chapter(data.get('book_id'), data.get('chapter'))
    section = next((s for s in chapter['sections'] if s['id'] == data.get('section_id')), None)
    if not section:
        raise ValueError('Unknown reading section.')
    qid = data.get('question_id')
    if qid is not None and not any(q['id'] == qid for q in section['questions'] + chapter['questions']):
        raise ValueError('Unknown question.')
    audio = data.get('audio')
    if not isinstance(audio, str) or len(audio) > 1_500_000:
        raise ValueError('Invalid recording.')
    recording = engine.wav_audio(audio)
    prefs = library.store.settings()
    if prefs['audio_mode'] == 'native' and 'audio' in engine.model_info(prefs['model']).get('capabilities', ()):
        heard, _, _ = native_evidence(recording, prefs['model'], prefs['base'], False)
    else:
        heard = speech.transcribe(recording, 'auto')
    return classify(heard, section['text'], qid is not None, last_page=section is chapter['sections'][-1])
