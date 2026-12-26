"""The teacher's mind: every question put to the local model through Ollama.

A turn has two parts. `reply` streams what the teacher says, one sentence at a time, so that the voice
can start at once. `review` then looks at the learner's words while they are listening. Both read the
same conversation in the same order: the model keeps what it has already read and only reads the end.
"""
from contextlib import contextmanager, suppress
from difflib import SequenceMatcher
from functools import lru_cache
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlsplit
import base64
import json
import re
import socket
import threading
from . import config
from .config import LANGUAGES
from .lessons import normal

# Words, without the signs that only appear when an answer has gone astray. Then the model can only end it.
TEXT = {"type": "string", "pattern": r'^([^"\\{}<>\x00-\x1f]|\\")*$'}
SPEECH = {"type": "string", "pattern": TEXT["pattern"].replace("*$", "+$")}


class Problem(ValueError):
    """Something to tell the learner. The page has the words for each short name."""


class Interrupted(Exception):
    """Work in the background gave way to a learner waiting for an answer."""


# ----- Ollama -------------------------------------------------------------------------------------

class Gate:
    """One answer at a time. A learner waiting for theirs goes before any work in the background."""
    def __init__(self):
        self.change = threading.Condition()
        self.busy = False
        self.waiting = 0
        self.background = None      # the line to the work that can be cut short

    @contextmanager
    def turn(self, line, background):
        with self.change:
            if background and (self.busy or self.waiting):
                raise Interrupted
            self.waiting += 1
            if self.background:
                with suppress(OSError):
                    self.background.shutdown(socket.SHUT_RDWR)
                self.background = None
            try:
                if not self.change.wait_for(lambda: not self.busy, timeout=90):
                    raise Problem("busy")
            finally:
                self.waiting -= 1
            self.busy, self.background = True, line if background else None
        try:
            yield
            if background and not self.background:
                raise Interrupted
        except (OSError, HTTPException) as error:
            raise Interrupted if background and not self.background else Problem("noOllama") from error
        finally:
            with self.change:
                self.busy, self.background = False, None
                self.change.notify()


gate = Gate()


@contextmanager
def query(path, payload=None, timeout=10, background=None):
    """The answer of Ollama to a request. Work for the model says whether it runs in the `background`."""
    address = urlsplit(config.OLLAMA)
    connection = HTTPConnection(address.hostname, address.port, timeout=timeout)
    try:
        connection.connect()
        with gate.turn(connection.sock, background) if background is not None else suppress():
            connection.request("POST" if payload else "GET", path, json.dumps(payload) if payload else None, {"Content-Type": "application/json"})
            with connection.getresponse() as response:
                if response.status != 200:
                    raise Problem("noModel" if response.status == 404 else json.load(response).get("error", "noAnswer"))
                yield response
    except (OSError, HTTPException) as error:
        raise Problem("noOllama") from error
    finally:
        connection.close()


def models():
    """The models installed on this computer. Those that run in the cloud are left out."""
    with query("/api/tags") as response:
        return [m for m in json.load(response).get("models", [])
                if not m.get("remote_host") and not m.get("remote_model") and "cloud" not in m["name"].lower()]


@lru_cache(maxsize=8)
def listens(model):
    """Whether a model understands recordings by itself."""
    with query("/api/show", {"model": model}) as response:
        return "audio" in json.load(response).get("capabilities", [])


def request(model, messages, limit, **more):
    options = {"num_ctx": 4096, "num_predict": limit}       # another num_ctx would load the model again
    if config.MODEL_THREADS:
        options["num_thread"] = config.MODEL_THREADS
    return {"model": model, "messages": messages, "think": False, "keep_alive": config.KEEP_ALIVE, "options": options, **more}


def chat(model, messages, fields, *, background=False, limit=500, temperature=.5):
    """Ask for a JSON object with these fields, in this order. Yields all that has arrived, again and again."""
    payload = request(model, messages, limit, format={"type": "object", "properties": fields, "required": list(fields)})
    payload["options"]["temperature"] = temperature
    raw = ""
    with query("/api/chat", payload, 180, background) as response:
        for line in response:
            part = json.loads(line)
            if part.get("error"):
                raise Problem(part["error"])
            raw += part["message"]["content"]
            if part.get("done") and part.get("done_reason") == "length":
                raise Problem("tooLong")
            yield raw


def warm(model, messages=()):
    """Have the model in memory, with these messages already read, so that the next answer starts at once."""
    with query("/api/chat", request(model, list(messages), 1, stream=False), 180, True) as response:
        response.read()


def ask(*args, **options):
    """The complete answer to a question."""
    raw = ""
    for raw in chat(*args, **options):
        pass
    try:
        return json.loads(raw)
    except ValueError as error:
        raise Problem("noAnswer") from error


# ----- speaking while the answer is being written ---------------------------------------------------

STRING = re.compile(r'"(\w+)"\s*:\s*"((?:[^"\\]|\\.)*)("?)', re.S)
# A sentence ends at a stop followed by a space, unless the stop belongs to a title.
SENTENCE = re.compile(r'\S.*?(?:(?<!\bMr)(?<!\bMrs)(?<!\bDr)(?<!\bSt)(?<!\bSig)[.!?…]+[»”"’\')]*(?=\s)|$)', re.S)


def plain(text):
    """Without the signs that a voice should not read."""
    return re.sub(r"\s+", " ", re.sub(r"[*_`#\u2600-\u27bf\ufe0f\U0001f000-\U0001faff]", "", text)).strip()


def sentences(text):
    """The sentences of a text. What stands between « and » is never cut."""
    parts = []
    for part in SENTENCE.findall(text):
        if parts and parts[-1].count("«") > parts[-1].count("»"):
            parts[-1] += " " + part
        else:
            parts.append(part)
    return parts


def spoken(stream, languages):
    """Cut the fields of `languages` ({name: language}) into sentences, given as soon as they are complete.
    What was heard comes in one piece, and the last item is (None, the whole answer)."""
    said, raw, heard = dict.fromkeys(languages, 0), "", False
    for raw in stream:
        for name, text, end in STRING.findall(raw):
            if name == "heard" and end and not heard:
                heard = json.loads(f'"{text}"', strict=False).strip()
                if not heard:
                    raise Problem("notHeard")
                yield name, heard
            elif name in languages:
                text = json.loads('"' + re.sub(r"\\u?[0-9a-fA-F]{0,3}$", "", text) + '"', strict=False)
                parts = sentences(plain(text) + ("" if end else " "))
                for part in parts[said[name]:] if end else parts[said[name]:-1]:
                    said[name] += 1
                    yield name, part
    try:
        yield None, json.loads(raw)
    except ValueError as error:
        raise Problem("noAnswer") from error


# ----- the conversation ---------------------------------------------------------------------------

STYLE = {
    "A0": "They are a complete beginner: only the most common words, five or six words per sentence, one idea at a time.",
    "A1": "They know a little: very simple sentences in the present tense, ten words at most.",
    "A2": "They manage in simple situations: short sentences and everyday words. The past tense is fine.",
    "B1": "They can hold a conversation: speak naturally, with everyday words.",
    "B2": "They are at ease: speak as you would to a friend, idioms included.",
}


def quotes(target, base):
    """The voice changes language between these signs."""
    return f"When you use {LANGUAGES[target]} words inside a sentence in {LANGUAGES[base]}, put them between « and »."


def field(name, language):
    """The name of an answer in the learner's own language. Naming the language here keeps the model from drifting into another."""
    return f"{name}_in_{LANGUAGES[language].lower()}"


# Words that are ready, so that the learner hears the teacher at once while the model looks for the rest.
OPENING = {
    "start": {"fr": "Bonjour ! Au programme aujourd’hui : {}", "en": "Hello! Today’s plan: {}", "it": "Ciao! Oggi in programma: {}"},
    "hint": {"fr": "Tu peux dire, par exemple :", "en": "You could say, for example:", "it": "Puoi dire, per esempio:"},
    "simplify": {"fr": "Plus simplement :", "en": "Put more simply:", "it": "Più semplicemente:"}}


def persona(session, settings):
    """Who the teacher is and what this conversation is about. It stays the same from one turn to the next."""
    target, base, teacher = LANGUAGES[session["target"]], LANGUAGES[session["base"]], config.TEACHERS[settings["teacher"]]
    plan, notes = session["lesson"], session["notes"]
    if plan:
        steps = "\n".join(f"Step {i}. They have to: {goal['en'].lower()}. You: {goal['cue']}" for i, goal in enumerate(plan["goals"], 1))
        scene = (f"The scene: {plan['scene']}\nIt has three steps. In each one the learner has something to do and you create the occasion, without "
                 f"announcing it.\n{steps}")
    elif session.get("page"):
        scene = (f"They have just read this in a book ({session['subject']}):\n«{session['page']}»\nYou talk about it over a coffee: what happens, what "
                 "they think of it, an expression worth keeping. Ask about precise details, so that they show what they have understood, and "
                 "gently put right what they have not. You know nothing else of the book and never tell what might come next.")
    else:
        scene = ("This is a relaxed chat over coffee, not a lesson: no exercises and no role play. They choose what to talk about: a book, "
                 "a film, an idea, their day. Be interested in what they tell you. Never pretend to have read their book and never invent quotations."
                 + (f"\nToday's subject: {session['subject']}" if session["subject"] else ""))
    known = [f"What you know about them: {'; '.join(notes['facts'])}." if notes["facts"] else "",
             f"What they still find difficult: {'; '.join(notes['practice'])}." if notes["practice"] else "",
             f"Their own wishes: {settings['instructions'][:800]}" if settings["instructions"] else ""]
    return "\n".join(filter(None, [
        f"You are {teacher['name']}, {teacher['nature']}. You teach {target} to one learner simply by talking with them. A voice reads aloud "
        "everything you write, so write only what you would say: no lists, no emojis, no Markdown, no stage directions. Notes between [square "
        f"brackets] come from the app, not from the learner. {quotes(session['target'], session['base'])}",
        STYLE[session["level"]] + (" Use British English." if target == "English" else ""),
        f"Answer in {target}, in one or two short sentences. React to what they really said and always answer what they ask you. Then give them "
        "something to say, usually by asking one question. Never ask for something they have already told you and never repeat yourself.",
        f"When they make a mistake, just use the right form in your own answer: the app shows them the correction. If they use {base}, "
        f"understand them and help them say it in {target}.", scene, *known]))


# What the learner did when the teacher speaks without having been answered.
SILENT = {"start": "They have just arrived.", "topic": "They would like to talk about something else.", "hint": "They do not know what to answer.",
          "simplify": "They did not understand you.", "again": "They are back after a pause. Take up the scene where you stopped."}


def history(session, settings, until=None):
    """The persona and the recent messages, up to the message `until`. Old messages leave eight at a time, so that
    what the model has already read stays the same for several turns."""
    messages = session["messages"]
    if until:
        messages = messages[:next(i for i, m in enumerate(messages) if m["id"] == until)]
    talk = [{"role": "system", "content": persona(session, settings)}]
    for message in messages[max(0, (len(messages) - 12) // 8 * 8):]:
        if message["role"] == "assistant" and talk[-1]["role"] != "user":
            talk.append({"role": "user", "content": f"[{SILENT.get(message['payload'].get('action'), SILENT['start'])}]"})
        talk.append(turn_text(message))
    return talk


def turn_text(message):
    """A saved message as the model knows it: the teacher's in the form it wrote them."""
    parts = {s.get("name", "say"): s["text"] for s in message["payload"].get("segments", []) if s.get("name") != "opening"}
    return {"role": message["role"], "content": json.dumps(parts, ensure_ascii=False) if parts else message["content"][:1200]}


def words(session, action, text, audio=None):
    """The learner's words with a note for the teacher, and the fields of the answer: {name: language}."""
    target, base, plan = LANGUAGES[session["target"]], LANGUAGES[session["base"]], session["lesson"]
    fields, note = {"say": session["target"]}, SILENT.get(action, "")
    left = [goal for goal in plan["goals"] if not goal["evidence"]] if plan else []
    if action == "start" and plan:
        note += f" You have already told them what this lesson is about. say: your first words in {target}, in the scene. {left[0]['cue']}"
    elif action == "start":
        note += (" Say something relevant about their subject and ask one precise question." if session["subject"] else
                 " Welcome them and ask what is on their mind.")
    elif action == "topic":
        text, note = "", f"{note} Their new subject: {text}. Say something relevant about it and ask one precise question."
    elif action in ("hint", "simplify"):
        name, meaning = "learner_could_say" if action == "hint" else "simpler_words", field("meaning", session["base"])
        fields = {name: session["target"], meaning: session["base"]}
        note += (f" {name}: a good short answer to your last words, in simple {target}, as if you were the learner."
                 + (f" In this step they have to: {left[0]['en'].lower()}." if left else "")) if action == "hint" else (
                 f" {name}: your last words said again in much easier {target}, nothing else.")
        note += f" {meaning}: the same in {base}."
    elif left:
        step = plan["goals"].index(left[0]) + 1
        after = f"go on with step {plan['goals'].index(left[1]) + 1}" if len(left) > 1 else "bring the scene to a warm end"
        note = f"You are at step {step}. If they have just done what they have to do there, answer them and {after}."
    if session["difficulty"] <= -2:
        note += " Speak even more simply than usual."
    if audio:
        note += (" Their words are in the recording. heard: write down exactly what they said, in the language they used, mistakes included. "
                 "Leave it empty if you hear no words. say: then your answer.")
    message = {"role": "user", "content": "\n".join(filter(None, [text, f"[{note.strip()}]" if note else ""]))}
    if audio:
        message["images"] = [base64.b64encode(audio).decode()]
    return message, fields


def reply(session, settings, action, text="", audio=None):
    """What the teacher says: ("heard", the learner's words) for a recording, then (language, sentence) one by one,
    then (None, {"segments": …, "heard": …})."""
    message, languages = words(session, action, text, audio)
    segments, base = [], session["base"]
    if action in OPENING and (action != "start" or session["lesson"]):
        about = session["lesson"]["about"][base] if action == "start" else ""
        segments.append({"name": "opening", "language": base, "text": OPENING[action][base].format(about[:1].lower() + about[1:])})
        yield base, segments[0]["text"]
    fields = {**({"heard": TEXT} if audio else {}), **dict.fromkeys(languages, SPEECH)}
    fancy = .2 if audio else .5         # the less it invents, the better it hears
    for name, part in spoken(chat(settings["model"], [*history(session, settings), message], fields, temperature=fancy), languages):
        if name:
            yield languages.get(name, name), part
    segments += [{"name": name, "language": language, "text": plain(part[name])} for name, language in languages.items() if plain(part[name])]
    yield None, {"segments": segments, "heard": part.get("heard", text).strip()}


AGE = {"en": "«I have twenty years»", "it": "«Sono venti anni»", "fr": "«Je suis vingt ans»"}


def astray(corrected, said, answer):
    """Whether this is no correction: the model has only left out a sentence, or repeats the teacher's answer."""
    if {normal(part) for part in sentences(corrected)} <= {normal(part) for part in sentences(said)}:
        return True
    corrected, said, answer = map(normal, (corrected, said, answer))
    return corrected in answer and SequenceMatcher(None, said, corrected).ratio() < .45


def review(session, settings, mid):
    """What a teacher would note about one message of the learner: the correction and its reason, the goals reached, a word to keep."""
    target, base = LANGUAGES[session["target"]], LANGUAGES[session["base"]]
    at = next(i for i, m in enumerate(session["messages"]) if m["id"] == mid)
    said, answer = session["messages"][at], session["messages"][at + 1]
    goals = {f"goal{i}": goal for i, goal in enumerate(session["lesson"]["goals"] if session["lesson"] else []) if not goal["evidence"]}
    why, meaning, fact = (field(name, session["base"]) for name in ("why", "meaning", "fact"))
    literal = f", such as {AGE[session['target']]} for an age" if re.search(r"\b(years?|ans|anni)\b", said["content"]) else ""
    notes = {
        "corrected": f"the same message in correct {target}. Repair every real mistake of grammar or vocabulary, also what they translated word "
                     f"for word from {base} and nobody says in {target}{literal}, and keep all the rest as "
                     "it is. If nothing is wrong, copy the message exactly, even if you would put it differently. "
                     "Punctuation, capitals, accents and pronunciation do not count, and a short answer is a good answer.",
        why: f"the rule behind your repair in one short, simple sentence in {base}: how one says it and when, not that you repaired it. "
             "Leave it empty only if you copied the message unchanged.",
        **{name: f"copy the words of their message that do this: «{goal['en']}». Leave it empty if their message does not do it."
           for name, goal in goals.items()},
        "word": f"the {target} word or short expression most worth learning from this exchange, four words at most: the one you repaired, "
                "otherwise one they did not use themselves.",
        meaning: f"what it means, in {base}.",
        fact: f"in {base}, something lasting that they have just told you about themselves, such as their name, their work or a taste. Usually empty."}
    request = "\n".join([f"[Leave the conversation for a moment and look, as their teacher, at the last thing the learner said: «{said['content']}»",
                         *(f"{name}: {note}" for name, note in notes.items())]) + "]"
    message, _ = words(session, "reply", said["content"])
    talk = [*history(session, settings, mid), message, turn_text(answer), {"role": "user", "content": request}]
    found = ask(settings["model"], talk, dict.fromkeys(notes, TEXT), background=True, temperature=0)
    if astray(found["corrected"], said["content"], answer["content"]):
        found["corrected"] = said["content"]
    elif not found[why].strip():            # a correction never comes without its reason
        talk += [{"role": "assistant", "content": json.dumps({"corrected": found["corrected"]}, ensure_ascii=False)},
                 {"role": "user", "content": f"[{why}: {notes[why].rpartition(' Leave')[0]}]"}]
        found |= ask(settings["model"], talk, {why: SPEECH}, background=True, temperature=0)
    return {"corrected": found["corrected"], "why": found[why], "word": found["word"], "meaning": found[meaning], "fact": found[fact],
            "goals": [found.get(f"goal{i}", "") for i in range(3)]}


def summarise(session, settings, corrections):
    """A short personal recap at the end of a lesson."""
    base, target, plan = LANGUAGES[session["base"]], LANGUAGES[session["target"]], session["lesson"]
    done = [f"- {goal['en']}: «{goal['evidence']}»" for goal in plan["goals"] if goal["evidence"]]
    left = [f"- {goal['en']}" for goal in plan["goals"] if not goal["evidence"]]
    system = (f"You are a kind {target} teacher at the end of a short lesson. Write to your student in {base}{'' if session['base'] == 'en' else ', saying «tu»'}, simply "
              f"and warmly, without greetings or questions. {quotes(session['target'], session['base'])}\n"
              f"overview: one or two sentences in {base} about what they managed to do.\n"
              f"points: two or three things to remember, each in one short {base} sentence, the corrections first, then the rule of the lesson.\n"
              f"next_step: in {base}, one small thing to try next" + (", to reach what is left." if left else "."))
    facts = ["What they managed to do, in their own words:", *(done or ["- nothing yet"]), *(["Still to do:", *left] if left else []),
             *(["Corrections:", *(f"- «{said}» became «{right}»" for said, right in corrections)] if corrections else []),
             f"The rule of the lesson: {plan['grammar'].get(session['base'], plan['grammar'].get('en', ''))} ({plan['grammar']['example']})"]
    return ask(settings["model"], [{"role": "system", "content": system}, {"role": "user", "content": "\n".join(facts)}],
               {"overview": TEXT, "points": {"type": "array", "items": TEXT, "minItems": 2, "maxItems": 3}, "next_step": TEXT}, temperature=.2)


# ----- translations and help with a book ------------------------------------------------------------

def translate(model, text, source, language):
    return ask(model, [{"role": "system", "content": f"Translate from {LANGUAGES[source]} into natural {LANGUAGES[language]}. Keep the meaning and "
                        "the tone. Write only the translation."}, {"role": "user", "content": text}], {"translation": TEXT}, temperature=0)["translation"]


HELP = {"translate": "Translate all of this into natural {base}, with the meaning it has on this page: «{words}» Write only the translation.",
        "explain": "Explain in {base} what this means here: «{words}» Then say the one thing most worth knowing about it, such as a turn of phrase "
                   "or a verb form. Three short sentences at most."}


def passage(model, learn, support, page, selected, talk, audio=None):
    """Help with words selected in a book, sentence by sentence like `reply`. `talk` has the questions and answers so far:
    [{role, text}…]. A question can be one of HELP, the reader's own words or a recording."""
    target, base = LANGUAGES[learn], LANGUAGES[support]
    messages = [{"role": "system", "content": f"You help someone who speaks {base} to read a book in {target}. Answer in {base}, in plain and correct "
                 f"sentences that a voice can read aloud: no lists, no Markdown. {quotes(learn, support)} Stay with this page and never tell what "
                 f"happens later in the book.\n\nThe page:\n{page}\n\nThe words they have selected:\n{selected}"}]
    for turn in talk:
        messages.append({"role": turn["role"], "content": json.dumps({"say": turn["text"]}, ensure_ascii=False) if turn["role"] == "assistant"
                         else HELP.get(turn["text"], turn["text"]).replace("{base}", base).replace("{words}", selected)})
    fields = {"say": TEXT}
    if audio:
        fields = {"heard": TEXT, **fields}
        messages[-1].update(images=[base64.b64encode(audio).decode()], content="[Their question is in the recording. heard: write down exactly what "
                            "they asked, or nothing if you hear no words. say: then your answer.]")
    for name, part in spoken(chat(model, messages, fields, temperature=.2), {"say": support}):
        if name:
            yield {"say": support}.get(name, name), part
