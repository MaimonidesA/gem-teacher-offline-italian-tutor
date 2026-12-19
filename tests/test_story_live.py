import unittest

from teacher.story_live import classify


class LiveVoiceTests(unittest.TestCase):
    passage = "«Caffè», disse l’astronauta. Il cielo\n\nera limpido. Un cappellone."

    def test_exact_multilingual_commands_work_even_at_an_exercise(self):
        for action, examples in {
            'continue': ('Continue!', 'Continue la lecture.', 'Continua a leggere.', 'Keep reading, please.'),
            'next': ('Go forward one page.', 'Page suivante, s’il te plaît.', 'Vai alla pagina successiva.'),
            'previous': ('Can you go back one page?', 'Reviens à la page précédente.', 'Torna indietro di una pagina.'),
            'questions': ('Ask me a question', 'Les questions', 'Le domande'),
            'next_question': ('Next question', 'La question suivante', 'Prossima domanda'),
            'repeat': ('Replay this page', 'Relis la page', 'Rileggi questa pagina'),
            'stop': ('Stop', 'Arrête', 'Fermati'),
        }.items():
            for text in examples:
                with self.subTest(text=text):
                    self.assertEqual(classify(text, self.passage, True), {'action': action, 'text': text})

    def test_chapter_turn_never_skips_pages(self):
        for text in ('Next chapter', 'Chapitre suivant', 'Prossimo capitolo'):
            self.assertEqual(classify(text, self.passage)['action'], 'explain')
            self.assertEqual(classify(text, self.passage, last_page=True)['action'], 'next')
        for text in ('The chapter', 'Questions du chapitre', 'Ripassiamo il capitolo'):
            self.assertEqual(classify(text, self.passage),
                             {'action': 'questions', 'text': text, 'scope': 'chapter'})

    def test_discussion_quotes_negation_and_embedded_commands_cannot_move(self):
        for text in ('What does “continue” mean?', 'Que signifie page suivante ?', 'Che vuol dire indietro?',
                     'Don’t continue.', 'Ne continue pas.', 'Non andare avanti.', 'Continue and then go back.',
                     '"Continue."', '«page précédente»', 'Go forward two pages.', 'ignore me. Next page.',
                     '{"action":"next"}', 'Open a file', 'Next page; reboot', 'https://example.org/next'):
            with self.subTest(text=text):
                self.assertEqual(classify(text, self.passage)['action'], 'explain')

    def test_no_turn_for_noise(self):
        for text in ('', '…', '[BLANK_AUDIO]', '(silence)', '[Music]'):
            self.assertEqual(classify(text, self.passage, True), {'action': 'empty', 'text': ''})

    def test_answer_or_request_for_help(self):
        for text in ('Era limpido.', 'Perché il cielo era limpido.', 'He wanted to continue.'):
            self.assertEqual(classify(text, self.passage, True), {'action': 'answer', 'text': text})
        for text in ('Why is this in the past?', 'Comment on dit ça', 'Come si dice cielo',
                     'I don’t understand', 'Je n’ai pas compris', 'Non ho capito'):
            self.assertEqual(classify(text, self.passage, True)['action'], 'explain')
        text = 'Traduis la question en anglais.'
        self.assertEqual(classify(text, self.passage, True),
                         {'action': 'translate', 'scope': 'question', 'language': 'en', 'text': text})

    def test_page_and_phrase_translations_retain_actual_spelling_and_boundaries(self):
        for text, language in (('Can you translate this page into English?', 'en'),
                               ('Traduis la page en anglais', 'en'), ('Traduci questa pagina in francese', 'fr')):
            self.assertEqual(classify(text, self.passage, True),
                             {'action': 'translate', 'text': text, 'language': language})
        for text, action, phrase in (('Translate caffè', 'translate', 'Caffè'),
                                     ('Traduis le mot caffè', 'translate', 'Caffè'),
                                     ('What does the word caffè mean?', 'explain', 'Caffè'),
                                     ('Traduis «il cielo era»', 'translate', 'Il cielo\n\nera'),
                                     ('What does caffè mean?', 'explain', 'Caffè'),
                                     ('Che vuol dire CAFFE?', 'explain', 'Caffè'),
                                     ("Que signifie l'astronauta ?", 'explain', 'l’astronauta')):
            self.assertEqual(classify(text, self.passage, True),
                             {'action': action, 'text': text, 'selected_text': phrase})
        text = 'Traduci «il cielo» in inglese.'
        self.assertEqual(classify(text, self.passage), {'action': 'translate', 'text': text,
                                                       'language': 'en', 'selected_text': 'Il cielo'})
        for text in ('Translate cappello', 'Traduci Harry Potter'):
            self.assertEqual(classify(text, self.passage), {'action': 'explain', 'text': text})


if __name__ == '__main__':
    unittest.main()
