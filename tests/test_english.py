"""English lessons and local passage help with deterministic model responses."""
import json
from unittest.mock import patch

from test_teacher import StoreCase
from teacher import english, engine, lessons, speech
from teacher.server import settings_values


class EnglishTest(StoreCase):
    def setUp(self):
        super().setUp()
        self.prefs = self.store.update_settings(settings_values({"target": "en", "base": "it"}))

    def test_support_settings_follow_course(self):
        self.assertEqual(self.prefs["feedback_base"], "it")
        self.assertEqual(self.store.update_settings({"target": "it"})["base"], "fr")
        self.store.update_settings({"base": "en", "level": "B1"})
        restored = self.store.update_settings({"target": "en"})
        self.assertEqual((restored["base"], restored["level"]), ("it", "A1"))
        self.store.update_settings({"base": "fr"})
        self.assertEqual(self.store.settings()["feedback_base"], "fr")
        self.assertEqual(self.store.settings("it")["base"], "en")
        for target, invalid in (("en", "en"), ("it", "it")):
            for field in ("base", "feedback_base"):
                with self.assertRaises(ValueError):
                    settings_values({field: invalid}, target)
        self.assertEqual(settings_values({"base": "it"}, "en"), {"base": "it"})

    def test_topics_are_teachable_in_both_languages(self):
        topics = english.course_topics("it")
        self.assertEqual(len(topics), 8)
        self.assertEqual(topics[0]["phrases"][0][0], "Hi, my name is…")
        self.assertNotEqual(topics[0]["title"], english.course_topics("fr")[0]["title"])
        for topic in topics:
            beginner = lessons.new_plan(topic["id"], "A0", "en")
            advanced = lessons.new_plan(topic["id"], "B2", "en")
            self.assertNotEqual(beginner["grammar"]["example"], advanced["grammar"]["example"])
            for plan in (beginner, advanced):
                self.assertEqual(len(plan["objectives"]), 3)
                for base in ("it", "fr"):
                    self.assertTrue(plan["grammar"][base])
                    for obj in plan["objectives"]:
                        self.assertTrue(obj[base])
                    self.assertIn(plan["objectives"][0][base], lessons.task_segment(plan, base)["text"])
                self.assertEqual([(v["text"], v["translation"], v["italian"]) for v in plan["vocabulary"]],
                                 list(map(tuple, topic["phrases"])))

    def test_english_example_is_spoken_once_before_the_opening_task(self):
        for language in ("it", "en"):
            session = self.store.new_session("hello")
            text = "Oggi ci presentiamo." if language == "it" else "Hi, I'm Sam."
            result = {"segments": [{"language": language, "text": text}], "assessment": None,
                      "focus": "Presentarsi", "score": 0}
            self.store.commit_turn(session["id"], "", result, "start", {})
            segments = result["segments"]
            self.assertEqual(sum(s["language"] == "en" for s in segments), 1)
            self.assertEqual(segments[-2]["language"], "en")
            self.assertEqual(segments[-1]["language"], "it")
            if language == "it":
                self.assertEqual(segments[-2]["text"], session["lesson"]["grammar"]["example"])

    def test_old_english_session_retains_evidence_and_reviews(self):
        old = lessons.new_plan("hello", "A1", "fr")
        old["objectives"][0]["evidence"] = "I'm Jess."
        old["vocabulary"] = [{"text": "Good morning", "reviews": 2}]
        session = {"topic": "hello", "level": "A1", "target": "en", "mode": "lesson", "lesson": old}
        plan = lessons.read_plan(session)
        self.assertEqual(plan["objectives"][0]["evidence"], "I'm Jess.")
        self.assertEqual(plan["vocabulary"][0]["reviews"], 2)
        self.assertEqual(plan, lessons.read_plan({**session, "lesson": plan}))
        self.assertIsNone(old["grammar"])

    def test_prompt_feedback_progress_and_notes(self):
        session = self.store.new_session("hello")
        for mode in ("lesson", "coffee"):
            request = engine.prompt(self.store.new_session("cafe", mode), self.prefs, "start")
            self.assertIn("natural British English", request)
            self.assertIn("CURRENT SUPPORT LANGUAGE: Italian", request)
            self.assertNotIn("Italian café", request)
        answer = {"corrected": "", "verdict": "correct", "clarity": "clear", "rating": 5,
                  "praise": "Ti sei presentato bene.", "objective": {"achieved": True, "quote": "I am Alex"}}
        with patch.object(engine, "query", return_value={"message": {"content": json.dumps(answer)}}) as mock:
            assessment = engine.assess_phrase("I am Alex", "en", "it", "test",
                                              objective=session["lesson"]["objectives"][0])
        instructions = mock.call_args.args[1]["messages"][0]["content"]
        self.assertIn("Italian ONLY", instructions)
        self.assertNotIn("Io sono 30 anni", instructions)
        result = {"segments": [{"language": "en", "text": "Nice to meet you!"}],
                  "assessment": assessment, "objective_evidence": assessment.pop("objective_evidence"),
                  "focus": "Presentarsi", "score": 3}
        _, earned = self.store.commit_turn(session["id"], "I am Alex", result, "reply", {})
        self.assertGreater(earned, 0)
        self.assertEqual(result["segments"][-1]["language"], "it")
        self.store.update_settings({"base": "fr"})
        updated = self.store.session(session["id"])
        self.assertEqual(updated["lesson"]["objectives"][0]["evidence"], "I am Alex")
        self.assertEqual(updated["base"], "fr")
        self.assertIn("CURRENT SUPPORT LANGUAGE: French", engine.prompt(updated, self.store.settings(), "hint"))
        self.assertEqual(updated["messages"][0]["payload"]["assessment_base"], "it")
        self.store.save_bookmark({"target": "en", "text": "Hello", "italian": "Ciao", "translation": "Bonjour"})
        self.store.update_settings({"target": "it"})
        self.assertFalse(self.store.dashboard()["bookmarks"])
        self.assertFalse(self.store.dashboard()["sessions"])
        self.store.update_settings({"target": "en"})
        book = self.store.dashboard()["bookmarks"][0]
        self.assertEqual((book["italian"], book["translation"]), ("Ciao", "Bonjour"))

    def test_reader_translation_voice_and_privacy(self):
        sample = {"message": {"content": json.dumps({"answer": "**Ciao**", "example": "Hello!"})}}
        request = {"passage": "Hello", "context": "Hello there!", "action": "translate"}
        with patch.object(engine, "story_query", return_value=sample) as model, \
             patch.object(engine, "model_info", return_value={}):
            response = english.reader_answer(request, self.prefs)
            self.assertEqual(response["segments"], [{"text": "Ciao", "language": "it"}])
            self.assertIn("answer in Italian only", model.call_args.args[0]["messages"][0]["content"])
            with patch.object(engine, "wav_audio", return_value=b"wav"), \
                 patch.object(speech, "transcribe", return_value="Cosa significa?") as transcribe:
                response = english.reader_answer({**request, "action": "ask", "audio": "input"}, self.prefs)
            transcribe.assert_called_once_with(b"wav", "it")
            self.assertEqual(response["question"], "Cosa significa?")
            self.assertEqual(response["segments"][1], {"text": "Hello!", "language": "en"})
            response = english.reader_answer({**request, "target": "it", "base": "en"}, self.prefs)
            self.assertEqual(response["segments"][0]["language"], "en")
            self.assertFalse(self.store.dashboard()["sessions"])
            self.assertFalse(self.store.dashboard()["bookmarks"])

    def test_reader_voice_uses_native_audio_when_supported(self):
        sample = {"message": {"content": json.dumps({"heard": "Cosa significa?", "answer": "Ciao!", "example": ""})}}
        request = {"passage": "Hello", "action": "ask", "audio": "input"}
        with patch.object(engine, "story_query", return_value=sample) as model, \
             patch.object(engine, "model_info", return_value={"capabilities": ["audio"]}), \
             patch.object(engine, "wav_audio", return_value=b"wav"), patch.object(speech, "transcribe") as whisper:
            response = english.reader_answer(request, self.prefs)
            whisper.assert_not_called()
            self.assertEqual(model.call_args.args[0]["messages"][1]["images"], ["d2F2"])
            self.assertEqual(response["question"], "Cosa significa?")

    def test_selected_english_quotes_keep_their_voice_without_splitting_translations(self):
        sample = {"message": {"content": json.dumps({"answer": 'Qui "put off" significa rimandare.', "example": ""})}}
        with patch.object(engine, "story_query", return_value=sample), patch.object(engine, "model_info", return_value={}):
            for mode in ("explain", "translate"):
                result = english.reader_answer({"passage":"put off", "action":mode}, self.prefs)
                segment = result["segments"][0]
                if mode == "translate":
                    self.assertNotIn("voices", segment)
                else:
                    self.assertEqual([v["language"] for v in segment["voices"]], ["it", "en", "it"])
                    self.assertEqual(segment["voices"][1]["text"], "put off")

    def test_invalid_reader_requests_never_call_model(self):
        with patch.object(engine, "story_query") as model:
            for extra in ({"passage": ""}, {"context": "x"*1801}, {"question": ["hello"]},
                          {"action": "execute"}, {"target": "en", "base": "en"}, {"target": "fr"}):
                with self.assertRaises(ValueError):
                    english.reader_answer({"passage": "hi", "action": "explain", **extra}, self.prefs)
            model.assert_not_called()
