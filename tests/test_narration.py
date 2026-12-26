"""Who says each word of the Italian books, and where the English podcast is."""
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/narrate"))
import cast
import editions


class Voices(unittest.TestCase):
    def test_quotations_and_the_words_around_them(self):
        text = "«Ciao» disse Harry. «Come…\n\n…stai?» chiese.\n\nSilenzio."
        said = cast.words("hpmor-1", text, ["harry", "draco", "hermione"])
        self.assertEqual([word for line in said for word, _ in line], text.split())
        self.assertEqual([voice for line in said for _, voice in line],
                         ["harry", "narrator", "narrator", "draco", "hermione", "narrator", "narrator"])

    def test_dashes(self):
        text = "– Sì – disse Ford. – Andiamo.\n\nEra tardi – molto tardi."
        [(first, spans), (_, none)] = cast.paragraphs("hitchhikers-guide-digital", text)
        self.assertEqual(([first[a:b].strip() for a, b in spans], none), (["– Sì", "– disse Ford.", "– Andiamo."], []))
        self.assertEqual(cast.voice("hitchhikers-guide-digital", 5, "Ford", "– disse Ford."), "narrator")
        self.assertEqual(cast.voice("hitchhikers-guide-digital", 5, "Ford", "– Andiamo."), "ford")

    def test_names(self):
        for name, voice in (("Professoressa McGonagall", "mcgonagall"), ("il Professor Quirrell", "quirrell"), ("Lord Malfoy", "lucius"),
                            ("Draco Malfoy", "draco"), ("strega anziana", "woman-old"), ("ragazzo del settimo anno", "boy-teen"), ("", "narrator")):
            self.assertEqual(cast.voice("hpmor-2", 1, name, "«Sì»"), voice, name)

    def test_pages_become_paragraphs(self):
        page = ET.fromstring("<body><h1>Uno</h1><p>Era una <i>notte</i>\n buia.<br/>Pioveva.</p><div><p>Fine</p></div><script>x</script></body>")
        self.assertEqual(editions.text_of(page), "Uno\n\nEra una notte buia. Pioveva.\n\nFine")

    def test_podcast_covers_the_book(self):
        episodes = editions.episodes()
        chapters = [number for episode in episodes for number in episode["chapters"]]
        self.assertEqual(len({episode["url"] for episode in episodes}), 144)
        self.assertEqual(sorted(set(range(1, 123)) - set(chapters)), [11])
        self.assertEqual(chapters, sorted(chapters))


if __name__ == "__main__":
    unittest.main()
