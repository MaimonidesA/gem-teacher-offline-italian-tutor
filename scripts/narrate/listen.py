"""Check rendered speech and measure when each word is said (Italian, CTC alignment)."""
import json
import re
import unicodedata
from pathlib import Path

import torch
import torchaudio
from transformers import Wav2Vec2ForCTC

MODELS = Path(__file__).resolve().parents[2] / 'runtime/cast/models'
STEP = .02                      # seconds per model frame


def letters(text):
    """Lower-case letters as the recogniser writes them, without punctuation."""
    text = unicodedata.normalize('NFC', text.lower())
    text = re.sub('[^a-zàèéìòù]', '', re.sub('[^a-zàèéìòù]', lambda m: unicodedata.normalize('NFD', m[0])[0], text))
    return re.sub(r'(.)\1\1+', r'\1', text)         # aaaaah


def plain(text):
    """Letters without accents, for comparing what was heard with what was written."""
    return re.sub('[^a-z]', '', unicodedata.normalize('NFD', text.lower()))


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1]


class Listener:
    def __init__(self, folder=MODELS / 'asr-it'):
        self.model = Wav2Vec2ForCTC.from_pretrained(str(folder), dtype=torch.float16).cuda().eval()
        self.vocab = json.loads((Path(folder) / 'vocab.json').read_text())
        self.names = {i: c if len(c) == 1 else '' for c, i in self.vocab.items()}
        self.blank = self.model.config.pad_token_id

    @torch.inference_mode()
    def hear(self, waves, readings, rate=24000, group=12):
        """For each clip: letter error rate, and (start, end) for every word that has letters.

        A reading is the spoken text, or a list with the spoken form of every printed word.
        """
        order, result = sorted(range(len(waves)), key=lambda i: len(waves[i])), [None] * len(waves)
        for at in range(0, len(order), group):
            part = order[at:at + group]
            sounds = [torchaudio.functional.resample(torch.as_tensor(waves[i]).float().cuda(), rate, 16000) for i in part]
            sounds = [(s - s.mean()) / (s.std() + 1e-7) for s in sounds]
            size = [len(s) for s in sounds]
            batch = torch.nn.utils.rnn.pad_sequence(sounds, batch_first=True)
            mask = torch.arange(batch.shape[1], device='cuda')[None] < torch.tensor(size, device='cuda')[:, None]
            scores = self.model(batch.half(), attention_mask=mask.long()).logits.float().log_softmax(-1)
            frames = self.model._get_feat_extract_output_lengths(torch.tensor(size)).tolist()
            for i, n, score in zip(part, frames, scores):
                words = readings[i].split() if isinstance(readings[i], str) else readings[i]
                result[i] = self._measure(score[:n], [letters(w) for w in words])
        return result

    def _measure(self, score, words):
        best = torch.unique_consecutive(score.argmax(-1)).tolist()
        heard, wanted = plain(''.join(self.names[c] for c in best)), plain(''.join(words))
        target = [self.vocab[c] for w in words for c in w]
        report = {'heard': heard, 'error': distance(wanted, heard) / max(1, len(wanted)), 'words': [None] * len(words)}
        twins = sum(a == b for a, b in zip(target, target[1:]))        # each needs a gap in between
        if not target or len(score) < max(len(target) * 1.2, len(target) + twins):
            return report
        path, _ = torchaudio.functional.forced_align(score[None], torch.tensor([target], device='cuda'), blank=self.blank)
        path, spans, last = path[0].tolist(), [], self.blank
        for t, c in enumerate(path):
            if c != self.blank:
                if c == last:
                    spans[-1][1] = t + 1
                else:
                    spans.append([t, t + 1])
            last = c
        at = 0
        for i, word in enumerate(words):
            if word:
                report['words'][i] = (spans[at][0] * STEP, spans[at + len(word) - 1][1] * STEP)
                at += len(word)
        return report
