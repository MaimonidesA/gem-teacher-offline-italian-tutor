import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

from scripts import prepare_reader_audio as preparation
from teacher import config, reader
from teacher.speech import Speech
from teacher.story import DIGITAL_GUIDE, StoryLibrary
from teacher.story_audio import dialogue_options, save_voice_timing


class PrepareReaderAudioTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        paths = patch.multiple(config, DATA=Path(temp.name) / 'data', RUNTIME=Path(temp.name) / 'runtime')
        paths.start()
        self.addCleanup(paths.stop)
        folder = config.RUNTIME / 'voices/nicola'
        folder.mkdir(parents=True)
        for name in ('model.onnx', 'im_nicola.bin', 'if_sara.bin', 'tokenizer.json'):
            (folder / name).write_bytes(b'test')
        self.book = 'hpmor-2'
        self.chapter = dict(number=1, book_id=self.book, title='Test', original_number=22, source={},
                            sections=[dict(id=f'c1-s{i + 1}', text=f'Pagina {i + 1}.') for i in range(4)])

    def cache(self, page, voice='cast', frames=12000):
        section = self.chapter['sections'][page]
        text = section['text']
        path = Speech.cached_path(text, 'it', 1., voice, cache_dir=config.DATA / 'story/audio',
                                  **dialogue_options(self.chapter, section, voice))
        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), 'wb') as audio:
            audio.setparams((1, 2, 24000, 0, 'NONE', ''))
            audio.writeframes(bytes(frames * 2))
        save_voice_timing(path, text, [dict(index=i, text=word, start=i * .2, end=i * .2 + .1)
                                       for i, word in enumerate(text.split())])

    def test_selects_cast_before_single_voice_and_never_uses_old_solo_guide(self):
        self.cache(0, 'nicola')
        self.cache(1, 'nicola')
        self.cache(1)
        self.cache(3)
        groups = list(preparation.groups(self.chapter))
        self.assertEqual([[(p.page, p.voice) for p in group] for group in groups],
                         [[(0, 'nicola')], [(1, 'cast')], [(3, 'cast')]])
        self.chapter['book_id'] = DIGITAL_GUIDE
        self.assertEqual(list(preparation.groups(self.chapter)), [])
        self.cache(1)
        self.assertEqual([p.page for group in preparation.groups(self.chapter) for p in group], [1])

    @unittest.skipUnless(shutil.which('ffmpeg'), 'MP3 encoder unavailable')
    def test_mp3_timings_and_hashes_match_the_reader_and_reuse_unchanged_files(self):
        self.cache(0, frames=12345)
        self.cache(1)
        self.cache(3)
        source = reader.edition_file(self.book)
        source.parent.mkdir(parents=True, exist_ok=True)
        source.touch()
        with patch.object(StoryLibrary, 'seed', return_value={1: self.chapter}):
            manifest = preparation.prepare(self.book)
            self.assertEqual(manifest['sha256'], hashlib.sha256(reader.book_bytes(self.book)).hexdigest())
            first, final = manifest['episodes']
            self.assertEqual((first['firstPage'], first['lastPage'], first['partial']), (0, 1, True))
            self.assertEqual((final['firstPage'], final['lastPage']), (3, 3))
            path = config.DATA / 'reader/it/audio' / (first['id'] + '.mp3')
            self.assertEqual(first['audio'], hashlib.sha256(path.read_bytes()).hexdigest())
            raw = path.with_suffix('.json').read_bytes()
            self.assertEqual(first['trackHash'], hashlib.sha256(raw).hexdigest())
            self.assertEqual(first['trackSize'], len(raw))
            self.assertEqual(json.loads(raw)['marks'], [[0, 100, 22, 0, 0], [200, 300, 22, 0, 1],
                                                       [514, 614, 22, 1, 0], [714, 814, 22, 1, 1]])
            decoded = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(path), '-f', 's16le', '-'])
            self.assertEqual(len(decoded), (12345 + 12000) * 2)
            with patch.object(preparation, 'pack', side_effect=AssertionError('unnecessary encode')):
                self.assertEqual(preparation.prepare(self.book), manifest)
            self.cache(2)
            with patch.object(preparation, 'pack', side_effect=ValueError('interrupted')):
                with self.assertRaises(ValueError):
                    preparation.prepare(self.book)
            self.assertEqual(json.loads((config.DATA / 'reader/it/hpmor-2.json').read_bytes()), manifest)
            self.assertTrue(path.is_file())
