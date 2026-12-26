"""The course, and what a learner has done in one lesson."""
import json
import re
from . import config

COURSE = config.ROOT / "resources/course.json"
TOPICS = {topic["id"]: topic for topic in json.loads(COURSE.read_text(encoding="utf-8"))}


LONG = {"m": "am", "re": "are", "ve": "have", "ll": "will"}


def normal(text):
    """The words alone, to compare two sentences: "I’m" and "I am" are the same."""
    return " ".join(LONG.get(word, word) for word in re.findall(r"\w+", re.sub(r"n[’']t\b", " not", text.casefold())))


def meanings(item):
    """A saved word with its meanings by language. Older ones have a `translation` in the support language of their time."""
    return {"text": item["text"], "en": item.get("english", ""), "it": item.get("italian", ""), item.get("base", "fr"): item.get("translation", ""),
            **{key: value for key, value in item.items() if key not in ("translation", "english", "italian", "base")}}


def read(row):
    """The lesson of a session: its goals with their proof, its grammar tip and its words. None in the coffee room."""
    if row["mode"] == "coffee":
        return None
    saved, topic, target = json.loads(row["lesson"] or "{}"), TOPICS[row["topic"]], row["target"]
    proofs = saved.get("evidence") or [goal["evidence"] for goal in saved.get("objectives", [])]
    return {"status": saved.get("status") or ("legacy" if row["finished"] else "active"), "about": topic["about"], "scene": topic["scene"],
            "goals": [{**goal, "evidence": proofs[i] if i < len(proofs) else ""} for i, goal in enumerate(topic["goals"])],
            "grammar": topic["grammar"][target][row["level"] not in ("A0", "A1")],
            "words": [meanings(item) for item in saved.get("words") or saved.get("vocabulary") or []]
                     or [{**phrase, "text": phrase[target]} for phrase in topic["phrases"]],
            "summary": saved.get("summary") or saved.get("teacher_summary")}


def write(row, plan):
    """What the database keeps of a lesson. The texts of the course stay in the course."""
    return json.dumps({**json.loads(row["lesson"] or "{}"), "status": plan["status"], "evidence": [goal["evidence"] for goal in plan["goals"]],
                       "words": plan["words"], "summary": plan["summary"]}, ensure_ascii=False)


def progress(plan, said, review, base):
    """Tick the goals that the learner's own words prove, and collect a useful word. True when every goal is reached."""
    if plan["status"] != "active":
        return False
    for goal, proof in zip(plan["goals"], review["goals"]):
        if goal["evidence"] or not normal(proof):
            continue
        if f" {normal(proof)} " in f" {normal(said)} ":
            goal["evidence"] = proof.strip()[:300]
        elif f" {normal(proof)} " in f" {normal(review['corrected'])} ":     # said with a mistake, and quoted without it
            goal["evidence"] = said.strip()[:300]
    word = review["word"]
    if word and len(plan["words"]) < 12 and normal(word) not in {normal(item["text"]) for item in plan["words"]}:
        plan["words"].append({"text": word, base: review["meaning"]})
    return all(goal["evidence"] for goal in plan["goals"])
