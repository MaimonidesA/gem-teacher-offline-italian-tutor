# Third-party components

The application's original source and artwork are licensed under the MIT
license in [LICENSE](LICENSE). The assets below are external dependencies; their
licenses are separate, and `runtime/` is excluded from the public source repository.

## Offline phone QR codes

[`web/qrcodegen.js`](web/qrcodegen.js) is Project Nayuki's **QR Code generator
v1.8.0**, licensed under MIT. Its complete copyright and permission notice is
retained at the top of the file. [Upstream pinned source](https://github.com/nayuki/QR-Code-generator/blob/v1.8.0/typescript-javascript/qrcodegen.ts).
The upstream TypeScript was compiled without source changes using TypeScript
5.9.3 (`--target ES2015 --lib ES2015,DOM --outFile web/qrcodegen.js`). No compiler,
Node installation, CDN or QR service is needed to run the app.

## Portable installation

The Docker recipe installs external software inside the image. Pinned package
versions are listed in [requirements-portable.txt](requirements-portable.txt),
base images and the whisper.cpp source archive in [Dockerfile](Dockerfile), and
exact speech asset URLs, checksums and model-card files in
[resources/portable-assets.json](resources/portable-assets.json) and
[the speech installer](scripts/install_speech_assets.py).

Piper 1.4.2 is GPL-3.0; its installed package retains the license, and its source
is available from [OHF-Voice/piper1-gpl](https://github.com/OHF-Voice/piper1-gpl).
whisper.cpp's MIT notice is installed with the compiled tool. Other Python
packages retain their notices in the image. Voice model cards are downloaded
beside each voice, including the separately licensed Serena voice below.

The local Gemma model is downloaded by Ollama during explicit setup and kept in
its own volume. Its upstream model license applies. The source repository
contains no model weights, downloaded voices, private book imports, human
narration, or learner data. Retain component notices when redistributing a
prepared installation.

## British English speech on native and portable installations

The preferred English voice is [Piper Cori medium](https://huggingface.co/rhasspy/piper-voices/blob/d5de91c972ba5a13cea0e77a63fda1623faac2c1/en/en_GB/cori/medium/MODEL_CARD).
[Bryce Beattie](https://brycebeattie.com/files/tts/) trained this voice on
public domain recordings from [LibriVox](https://librivox.org/). The installer
verifies the model, configuration and model card. The worker exposes the
existing phoneme durations in memory to isolate short translations. The
downloaded files and weights stay unchanged.

## French speech on native and portable installations

The preferred French voice is [Piper SIWIS medium](https://huggingface.co/rhasspy/piper-voices/blob/d5de91c972ba5a13cea0e77a63fda1623faac2c1/fr/fr_FR/siwis/medium/MODEL_CARD).
Its model card identifies the training dataset as
[The SIWIS French Speech Synthesis Database](https://doi.org/10.7488/ds/1705)
by Junichi Yamagishi, Pierre-Edouard Honnet, Philip Garner and Alexandros
Lazaridis (University of Edinburgh, 2017), licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The installer saves the original ONNX model, configuration and model card.
For single words, the speech worker exposes existing phoneme durations in
memory. The downloaded weights stay unchanged.

## Original native installation

Parliamo's native runtime uses these independently installed components:

- **Ollama / Gemma 4:** the system's existing service and model files; not copied
  into this source checkout. Model/version details are in [the usage guide](docs/USER_GUIDE.md#model-and-measured-performance).
- **Piper TTS 1.4.2:** copied local Python runtime. Its GPL-3.0 license and the
  other packages' notices remain under `runtime/piper/` (including
  `piper_tts-1.4.2.dist-info/licenses/COPYING`). No Piper source is imported into
  the application's Python process; it runs as a local subprocess.
- **Piper voices:** Paola (Italian), UPMC/Jessica (French, speaker 0), and
  Jenny Dioco (British English). Copied from the installed Voice Studio assets.
  Original ONNX JSON metadata is preserved beside each voice. Upstream model
  cards and dataset terms are available in the
  [Piper voices repository](https://huggingface.co/rhasspy/piper-voices/tree/main).
  These assets are local runtime files, excluded from the source repository.
- **whisper.cpp:** copied executable, shared libraries and multilingual small
  weights. Its MIT license is preserved in `runtime/whisper/LICENSE`.
- **Additional Italian voice — Serena:** created by
  [committa / it_IT-serena-high](https://huggingface.co/committa/it_IT-serena-high),
  published under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  Trained on the author's `serena-synthetic-it-28h` dataset, generated with
  Qwen3-TTS. The optional installer downloads unmodified ONNX
  weights and configuration from revision
  `c704759b2286f5f8c56eb4476169c4e2cda10b02`, preserving the upstream model card
  and source attribution locally. Local filenames are changed only for lookup.
  The author describes female Standard Italian with no regional accent.
  These runtime files are excluded from the source repository. The previous
  Aurora/Leonardo voice models are no longer installed or offered.
- **GemRadio:** local implementation reference for the audio input protocol,
  GPU-aware context configuration, and persistent speech worker. Relevant
  permission notice is reproduced below. The tutor uses independent local
  implementations and has no imports from GemRadio or Voice Studio.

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
# Story Time: Il piccolo principe

`resources/story/little-prince.json` contains the Italian translation by **Franco Perini (2016)** of Antoine de Saint-Exupéry's *Le Petit Prince*, obtained from
[Italian Wikisource](https://it.wikisource.org/wiki/Il_piccolo_principe).
The [edition's permission record](https://it.wikisource.org/wiki/Discussione:Il_piccolo_principe)
identifies **CC BY-SA 3.0**, with Wikimedia VRTS permission ticket
2016111410012419. [License and legal code](https://creativecommons.org/licenses/by-sa/3.0/).
Credit also belongs to the Wikisource contributors listed in each linked chapter's
history. The JSON preserves source URLs, revision identifiers where supplied,
and checksums. The source refresh script is an explicit online maintenance tool.
On Android, the optional Italian download fetches the same attributed
[edition from this repository](resources/story/little-prince.json) when
requested and checks its SHA-256 digest. The APK contains no chapter text.

Changes: chapter paragraphs were extracted as plain text; dedication, artwork,
site navigation and fonts are omitted. The app divides the text into short
learning sections. This text and adaptations of it retain CC BY-SA 3.0;
they are **not covered by the application's MIT license**. Original-work rights
vary by jurisdiction; the translation's license does not remove those rights.
Locally synthesized narration is derived from this credited text and uses the
separately attributed Piper voices below. No human audiobook is bundled.

Edisco provides [chapter audio downloads](https://www.edisco.it/i-coriandoli/configurazione/il-piccolo-principe/audiolibro/)
for its own edition. Its text/recording permissions and correspondence with the
Perini translation have not been established here, so those recordings are not
downloaded or redistributed by the application. Users can import matching
authorized section recordings locally.

The separately downloaded local edition under `data/story/downloads/digrande/`
comes from [Giuseppe Di Grande's audiobook page](https://www.digrande.it/it/Blogs/audiobooks/antoine-de-saint-exupery-il-piccolo-principe-audiolibro-completo).
The archive's README credits Giuseppe Di Grande for voice, interpretation and
postproduction. Its original 27 MP3 chapters and download metadata are retained.
The corresponding local reference PDF credits **Nini Bompiani Bregoli** as
translator and was obtained from
[Ferdinando Pellegrino's public book resource](https://www.ferdinandopellegrino.com/images/piccolo-principe/Il-piccolo-principe.pdf).
This personal imported edition is separate from the bundled Perini resource:
neither the application's MIT license nor that translation's CC BY-SA license
applies to it. Original files, references, documented recording variants and
prepared excerpts remain in ignored local data, outside the distributed source.

# Story Time: Guida galattica per gli autostoppisti

The library includes original paper-book teaching materials for all 35 chapters
of Douglas Adams's first Hitchhiker novel in
`resources/story/hitchhikers-guide-paper.json`. Its short context notes and questions
are independently written; per-chapter references identify the sources used to check
events and chapter boundaries. The teaching materials are not the novel's text or
an abridged translation, and readers use their own Italian paper copy. Original
lesson content is part of this MIT application; the novel and linked third-party
sources retain their own rights.

No novel text, cover art or recording of this work is bundled. Users may supply their own
digital edition for synchronized read-along; converted EPUB or PDF text and imported audio remain
under ignored `data/story/`. These materials retain their own copyright and are
not licensed under this application's MIT license.

The [Kobo single-volume Italian ebook](https://www.kobo.com/it/it/ebook/guida-galattica-per-gli-autostoppisti)
credits Laura Serra's translation, Mondadori, ISBN 9788852022562, and is listed as
EPUB3 DRM-Free. A listing is not a copy of the book: the application does not
download purchased content or bypass DRM. [Rai lists a Valerio Aprea narration](https://www.radiocorrieretv.rai.it/wp-content/uploads/2020/03/RDTV-N13_download.pdf#page=17).
Its historical download links returned HTTP 403 on 2026-12-17. No such recording
is included.

# Story Time · Harry Potter e i metodi della razionalità

The [Italian translation site](https://sites.google.com/site/hpeimdr/) offers
a complete [EPUB](https://www.dropbox.com/s/ua4ueqj4x6f50lx/Harry_Potter_e_i_metodi_della_razionalit%C3%A0-volume_unico.epub?dl=0)
and [PDF](https://www.dropbox.com/s/e3k2yf1412stf9s/Harry_Potter_e_i_metodi_della_razionalit%C3%A0-volume_unico.pdf?dl=0).
Their front matter credits *Harry Potter* © 1997 Joanne Rowling and
[*Harry Potter and the Methods of Rationality*](https://hpmor.com/) © 2010–2015
Eliezer Yudkowsky. The Italian translation is © Cato Philosophus, 2013–2015
for the EPUB and 2013–2018 for the PDF, licensed under
[CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
The translation license applies to the translator’s contribution.

First portable setup and explicit updates fetch missing originals directly
from the translator's download links into local storage. Native installations
can run [the same installer](scripts/install_hpmor.py) separately.
It extracts the EPUB chapters, omits illustrations and editorial notes,
normalizes formatting and divides the reading into six volumes and short pages.
The source and translator’s license accompany the local adaptations.
The repository includes installation code and original exercise templates.
It does not include the books, derived recordings or podcast episodes.

## Offline reader · English HPMOR and podcast

The [desktop installer](scripts/install_english_books.py) and Android reader retrieve the
[revised EPUB, version 1.2.16](https://github.com/hpmor-book/hpmor/releases/tag/v1.2.16)
of [Eliezer Yudkowsky’s story](https://hpmor.com/), based on J. K. Rowling’s
*Harry Potter* books. It extracts chapter text, omits front matter and
illustrations, and groups the 122 original chapters into six volumes. The
printed split in chapter 113 is joined to match the serial.

The [Methods of Rationality Podcast](https://hpmorpodcast.com/archive/) is
presented by Eneasz Brodski with a full cast. Optional audio downloads use
the publisher’s original MP3 files, including [bonus readings](https://hpmorpodcast.com/archive/other-audio/).
Local timing files match words to those recordings without altering the MP3s.

The generic Android installer contains the reader software, an empty
catalog and original language tips in
[`tips.js`](web/reader/tips.js). The tips teach common English vocabulary
and grammar. The installer contains no book chapters or recordings.
Selecting an edition in the Android app fetches the EPUB directly from
the Italian translator or the English release above. The app checks its
size and SHA-256 digest before storing any pages. It credits the edition
in the voice menu. The local Italian adaptation preserves the translation’s
CC BY-SA 3.0 notice. Other books, recordings and word timings can be
transferred from your computer on demand.
Personal builds include a local teacher address, its public certificate and
library metadata. Keep these builds private. The application’s MIT license
does not cover third-party books or recordings.

## Story Time speech tools

- [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) and the
  [ONNX export with im_nicola and if_sara](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/tree/1939ad2a8e416c0acfeecc08a694d14ef25f2231)
  are available under the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0).
  The installer verifies the model, voice and tokenizer checksums. The worker
  exposes the existing `/encoder/CumSum_output_0` tensor in memory for word
  timing. The optional Italian dialogue mode blends the two voice styles
  during synthesis. The downloaded files and weights stay unchanged.
- [Giorgio by kirys79](https://huggingface.co/kirys79/piper_italiano/tree/37020d3892ae230be3b8da27cec260459ecb0594/Giorgio)
  is an Italian Piper voice under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  The optional installer verifies the source checksums and exposes the model’s
  existing `/Ceil_output_0` tensor to measure phoneme durations. The weights
  stay unchanged. Attribution and the model card are saved beside the voice.
- The optional timing tool uses [parseh/aligner-it](https://huggingface.co/parseh/aligner-it/tree/e2785517cb23ef5825e64fa87ca7a75546401731),
  an ONNX conversion of [Jonatas Grosman’s Italian Wav2Vec2](https://huggingface.co/jonatasgrosman/wav2vec2-large-xlsr-53-italian)
  under the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0).
  Users supply the model and vocabulary separately.
- The [English timing tool](scripts/align_english_podcast.py) downloads and
  verifies [Xenova’s ONNX export](https://huggingface.co/Xenova/wav2vec2-base-960h/tree/a19f851b3d42865797e410752b4c570c871e4825/onnx)
  of [Facebook’s Wav2Vec2 Base 960h](https://huggingface.co/facebook/wav2vec2-base-960h).
  The original model card lists the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0).
  The tool uses locally installed FFmpeg, NumPy and ONNX Runtime. Android
  narration uses the device’s installed voices.

These models are downloaded separately and are absent from this repository.
