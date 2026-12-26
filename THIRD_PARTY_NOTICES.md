# Sources and licences

The code and drawings of Parliamo are under the [MIT licence](LICENSE). What follows belongs to others and keeps its own terms.

## Books

**Il piccolo principe.** Italian translation by Franco Perini (2016) of *Le Petit Prince* by Antoine de Saint-Exupéry, from
[Italian Wikisource](https://it.wikisource.org/wiki/Il_piccolo_principe) and its contributors, under
[CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) ([permission record](https://it.wikisource.org/wiki/Discussione:Il_piccolo_principe),
VRTS ticket 2016111410012419). Changes: plain text, without dedication and drawings. Our recording of it is under the same
licence. Rights in the original work vary from country to country, and the licence of the translation does not remove them.

**Harry Potter e i metodi della razionalità.** [Italian translation](https://sites.google.com/site/hpeimdr/) © 2013–2015 Cato
Philosophus, under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/), of
[*Harry Potter and the Methods of Rationality*](https://hpmor.com/) by Eliezer Yudkowsky, based on the books of J. K. Rowling.
Changes: plain text in six volumes, without illustrations and editorial notes. Our recordings are under the same licence.

**Harry Potter and the Methods of Rationality.** Text of the [revised edition 1.2.16](https://github.com/hpmor-book/hpmor/releases/tag/v1.2.16),
without front matter and illustrations. The audio is the [Methods of Rationality Podcast](https://hpmorpodcast.com/archive/) by
Eneasz Brodski and its cast. The app downloads the original files from the publisher; only the times of the words are ours.

The licences of the translations cover the work of the translators. Books that you add yourself stay on your devices.

## Voices and recordings

The Italian recordings were made with [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) (Apache 2.0). All of their voices are
synthetic and were designed from descriptions. Word times were found with
[Wav2Vec2 Italian](https://huggingface.co/jonatasgrosman/wav2vec2-large-xlsr-53-italian) by Jonatas Grosman and
[Wav2Vec2 960h](https://huggingface.co/facebook/wav2vec2-large-960h-lv60-self) by Facebook (both Apache 2.0). None of these models is included.

The teacher speaks with [Piper 1.4.2](https://github.com/OHF-Voice/piper1-gpl) (GPL-3.0), a separate program that is installed beside
Parliamo. Its voices are downloaded unchanged, with their descriptions:

| Voice | Source |
| --- | --- |
| Paola (Italian) | [Piper voices](https://huggingface.co/rhasspy/piper-voices/tree/e7229f7d33a10e145e109b886d661984201ac3c4/it/it_IT/paola) |
| Serena (Italian) | [committa / it_IT-serena-high](https://huggingface.co/committa/it_IT-serena-high/tree/c704759b2286f5f8c56eb4476169c4e2cda10b02), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Cori (English) | [Piper voices](https://huggingface.co/rhasspy/piper-voices/tree/d5de91c972ba5a13cea0e77a63fda1623faac2c1/en/en_GB/cori), by [Bryce Beattie](https://brycebeattie.com/files/tts/) from public-domain [LibriVox](https://librivox.org/) recordings |
| SIWIS (French) | [Piper voices](https://huggingface.co/rhasspy/piper-voices/tree/d5de91c972ba5a13cea0e77a63fda1623faac2c1/fr/fr_FR/siwis), from [The SIWIS French Speech Synthesis Database](https://doi.org/10.7488/ds/1705) by Yamagishi, Honnet, Garner and Lazaridis, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

## Programs

- **Gemma 4** is downloaded by [Ollama](https://ollama.com/library/gemma4) and has its own licence. It is not included.
- **QR Code generator 1.8.0** by Project Nayuki (MIT, notice in [web/qrcodegen.js](web/qrcodegen.js)), compiled from the
  [original source](https://github.com/nayuki/QR-Code-generator/blob/v1.8.0/typescript-javascript/qrcodegen.ts) with TypeScript 5.9.3.
- **Literata**, the typeface of the books, is under the [SIL Open Font License 1.1](web/reader/fonts/literata-license.txt).
- Parts of the teacher follow **GemRadio**, whose notice is below.

## GemRadio permission notice

MIT License

Copyright (c) 2026 Amir Maimon

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
