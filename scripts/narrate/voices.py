"""The audiobook cast: one designed voice per character, all synthetic.

    runtime/cast/venv/bin/python scripts/narrate/voices.py [name ...]

Each voice is described in words, spoken a few times by Qwen3-TTS VoiceDesign, and the clearest
take is kept in data/narration/voices as the reference that every line is cloned from.
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / 'data/narration/voices'
MODELS = ROOT / 'runtime/cast/models'
TAKES = 8

# name: (pitch range in Hz, how the voice sounds, a line written for it)
VOICES = {
    'narrator': ((90, 140), 'A warm, mature Italian man in his forties, a professional audiobook narrator. Rich baritone, '
                 'natural and unhurried, clear diction, quietly engaged with the story.',
                 'Quella sera la pioggia cadeva piano sui tetti, e nella grande casa di pietra tutti aspettavano in silenzio.'),
    'harry': ((230, 300), 'An eleven-year-old Italian boy, very bright and precocious. Clear, lively child voice, quick and '
              'articulate, curious, speaking like a young scientist.',
              'Va bene, facciamo un esperimento. Se funziona davvero, deve lasciare una prova che tutti possano controllare.'),
    'hermione': ((240, 320), 'A clever, composed twelve-year-old Italian girl. Clear, warm voice in a medium register, never '
                 'shrill, precise diction, earnest and quick.',
                 'Ho già letto tutto il libro, naturalmente. Però il terzo capitolo contiene un errore, e vorrei capire perché.'),
    'draco': ((200, 270), 'An eleven-year-old Italian boy from an aristocratic family. Smooth, haughty, slightly drawling boy '
              'voice, self-assured and disdainful.',
              'Mio padre dice che le persone importanti non hanno bisogno di alzare la voce. Dovresti ricordartelo anche tu.'),
    'quirrell': ((80, 130), 'An Italian man of about forty, a brilliant and dangerous teacher. Dry, calm, precise low voice, '
                 'cold irony, every word measured.',
                 'Interessante. Lei ha dato la risposta corretta alla domanda sbagliata. Ci pensi bene, prima di riprovare.'),
    'voldemort': ((130, 230), 'An inhuman, icy, high and thin male voice, speaking Italian softly and cruelly, almost a hiss, '
                  'with chilling calm.',
                  'Hai commesso un solo errore, ragazzo. Hai creduto che io avessi ancora qualcosa da perdere.'),
    'dumbledore': ((75, 130), 'A very old Italian man with a deep, gentle, slightly trembling voice. Wise, kind and whimsical, '
                   'speaking slowly, with a smile.',
                   'Ah, mio caro ragazzo. Alla mia età si impara che le domande migliori arrivano sempre insieme al tè.'),
    'mcgonagall': ((165, 230), 'A stern Italian woman of about sixty, a respected professor. Crisp, dry, authoritative alto '
                   'voice, impeccable diction, restrained emotion.',
                   'Non tollero scuse nella mia classe. Si sieda, apra il quaderno, e mi mostri quello che ha imparato.'),
    'snape': ((75, 125), 'An Italian man in his thirties with a very low, silky, contemptuous voice. Slow, quiet, menacing, '
              'drawing out the words.',
              'Che cosa curiosa. Uno studente che crede di sapere tutto, e che non sa nemmeno accendere il proprio calderone.'),
    'lucius': ((90, 150), 'A wealthy Italian nobleman in his forties. Smooth, polished, cold baritone, condescending and '
               'perfectly controlled.',
               'Le faccio notare che il mio tempo è prezioso. La prego di arrivare al punto, oppure di lasciarmi passare.'),
    'moody': ((65, 130), 'A gruff old Italian war veteran. Hoarse, growling, gravelly voice, suspicious and abrupt.',
              'Non fidarti mai di una porta aperta, figliolo. Qualcuno ha voluto che tu la trovassi così.'),
    'bellatrix': ((190, 300), 'An Italian woman in her forties, broken and fanatical after years in prison. Hoarse, cracked, '
                  'feverish whispering voice, adoring and unstable.',
                  'Mio signore, siete tornato. Lo sapevo, lo sapevo che non mi avreste dimenticata laggiù, nel buio.'),
    'hagrid': ((60, 112), 'A giant of a man speaking Italian with a very low, rumbling bass voice. Slow, rough, warm and good-natured.',
               'Eh, non ti preoccupare, ragazzo mio. Quella bestiola sembra feroce, ma in fondo è buona come il pane.'),
    'neville': ((200, 290), 'A shy eleven-year-old Italian boy. Soft, hesitant, slightly trembling child voice, sweet and unsure.',
                'Io, ecco, non sono sicuro di farcela. Però se venite con me, forse posso provare un’altra volta.'),
    'ron': ((200, 280), 'An eleven-year-old Italian boy, ordinary and friendly. Casual, slightly rough boy voice, blunt and cheerful.',
            'Ma dai, non ci credo! Hai davvero rinunciato alla partita per restare a studiare in biblioteca?'),
    'weasley': ((150, 250), 'A mischievous fifteen-year-old Italian boy, a prankster. Lively, grinning teenage voice, fast and playful.',
                'Signore e signori, preparatevi! Quello che state per vedere è completamente vietato, e proprio per questo bellissimo.'),
    'zabini': ((190, 270), 'A sly twelve-year-old Italian boy. Smooth, amused, ironic boy voice, always hiding something.',
               'Diciamo che ho ricevuto tre offerte diverse, e che le ho accettate tutte. Mi sembrava la cosa più educata.'),
    'daphne': ((230, 310), 'A twelve-year-old Italian girl from a noble family. Composed, elegant, slightly superior girl voice.',
               'Una signora non corre nei corridoi. Una signora cammina in fretta, e lascia che siano gli altri a spostarsi.'),
    'tracey': ((260, 340), 'An excitable twelve-year-old Italian girl who loves drama. Energetic, high, theatrical girl voice.',
               'Aspettate, aspettate, è una cosa fantastica! Pensate a quanto parleranno di noi quando lo sapranno tutti!'),
    'flitwick': ((190, 300), 'A small, cheerful old Italian man with a thin, high-pitched tenor voice, speaking fast and merrily.',
                 'Molto bene! Polso morbido, giovanotto, e adesso tutti insieme, con un po’ di allegria!'),
    'amelia': ((150, 215), 'An Italian woman of about fifty-five, head of a police force. Low, firm, commanding female voice, no nonsense.',
               'Voglio due squadre alle uscite e una sul tetto. Nessuno si muove finché non lo dico io, è chiaro?'),
    'michael': ((90, 160), 'An Italian university professor in his forties, a loving father. Friendly, educated, slightly pompous '
                'tenor voice, expressive.',
                'Ma tesoro, cerchiamo di ragionare. Una lettera non dimostra niente, chiunque può scrivere una lettera.'),
    'petunia': ((180, 250), 'An Italian mother of about forty. Soft, slightly nervous, tender female voice.',
                'Ti prego, non arrabbiarti. Avrei dovuto dirtelo molto tempo fa, ma non sapevo da dove cominciare.'),
    'lupin': ((85, 150), 'A gentle, tired Italian man in his thirties. Soft, slightly hoarse, melancholic and kind voice.',
              'Conoscevo bene tuo padre. Eravamo giovani, e pensavamo che il mondo ci avrebbe aspettato ancora un po’.'),
    'hat': ((70, 160), 'An ancient, creaky, sardonic Italian male voice, like old leather talking. Raspy and amused.',
            'Vediamo, vediamo. Ne ho viste tante di teste come questa, e quasi tutte pensavano di essere speciali.'),
    'rita': ((190, 280), 'An Italian gossip journalist in her forties. Sugary, insinuating, nasal female voice, falsely friendly.',
             'Ma che storia deliziosa, caro! I miei lettori vorranno sapere tutto, soprattutto quello che non vuoi dirmi.'),
    'man': ((85, 150), 'An ordinary Italian man of about fifty, a civil servant. Plain, solid, natural baritone voice.',
            'Mi scusi, ma il regolamento parla chiaro. Senza la firma del direttore non posso farla entrare.'),
    'man-young': ((95, 170), 'An Italian man of about twenty-five. Fresh, direct, natural tenor voice, alert and practical.',
                  'Ho controllato due volte, signore. La stanza è vuota, ma la finestra era aperta dall’interno.'),
    'man-old': ((80, 170), 'An elderly Italian man, thin and cranky. Dry, cracked, wavering old male voice.',
                'Ai miei tempi si faceva tutto a mano, e nessuno si lamentava. Adesso nessuno ha più pazienza.'),
    'man-rough': ((65, 130), 'A brutal, coarse Italian man. Thick, deep, threatening rough voice, speaking curtly.',
                  'Fermo dove sei. Butta quella roba per terra, e fammi vedere le mani, subito.'),
    'woman': ((165, 250), 'An ordinary Italian woman of about forty-five. Clear, natural, sensible mezzo voice.',
              'Venga, si accomodi pure. Le porto qualcosa di caldo, e intanto mi racconta che cosa è successo.'),
    'woman-old': ((170, 250), 'An elderly Italian woman. Thin, slightly shaky, brisk old lady voice with authority.',
                  'Alla mia età non mi spavento più per così poco. Su, parla più forte, e guarda la gente negli occhi.'),
    'woman-young': ((200, 280), 'An Italian woman of twenty-five. Relaxed, natural, warm female voice in a medium-low register.',
                    'Non ci posso credere, sei venuto davvero! Vieni, ti presento agli altri, stavamo parlando proprio di te.'),
    'boy': ((200, 280), 'A twelve-year-old Italian boy. Natural, clear, everyday boy voice, a bit serious.',
            'Io l’ho visto passare di qua, ma correva così forte che non ho fatto in tempo a chiamarlo.'),
    'boy-teen': ((130, 215), 'A sixteen-year-old Italian boy. Confident teenage voice, recently changed, a little arrogant.',
                 'Lasciate fare a me, sono al sesto anno. Questa roba la facevo già quando voi non eravate ancora arrivati.'),
    'girl': ((240, 325), 'An eleven-year-old Italian girl. Natural, clear, everyday girl voice, friendly.',
             'Anche a me piace quel posto vicino alla finestra. Se vuoi ci sediamo insieme, così mi spieghi i compiti.'),
    'girl-soft': ((230, 320), 'A twelve-year-old Italian girl. Gentle, quiet, thoughtful girl voice.',
                  'Forse nessuno lo ha fatto apposta. Qualche volta le persone dicono cose che poi non sanno come ritirare.'),
    'girl-teen': ((210, 290), 'A sixteen-year-old Italian girl, a school prefect. Confident, clear teenage female voice.',
                  'Silenzio, per favore! In fila per due, e chi resta indietro fa perdere punti a tutta la squadra.'),
    'arthur': ((105, 175), 'An Italian man of thirty, ordinary, polite and completely bewildered. Light tenor voice, hesitant, plaintive.',
               'Scusi, ma c’è un errore. Io stamattina dovevo soltanto comprare il latte, e adesso non esiste più la mia casa.'),
    'ford': ((100, 180), 'A brisk, witty Italian man in his thirties, always slightly drunk and amused. Quick, bright, carefree voice.',
             'Bevi, che è meglio. Fra dodici minuti il conto non lo dovrà pagare più nessuno, te lo garantisco.'),
    'zaphod': ((105, 200), 'A flamboyant, conceited Italian showman. Loud, swaggering, cool male voice, drawling with self-satisfaction.',
               'Ehi, gente! Lo so, lo so, sono ancora più bello dal vivo. Adesso scusatemi, ho un’astronave da rubare.'),
    'trillian': ((175, 245), 'A clever, calm Italian woman of thirty, an astrophysicist. Warm, dry, unflappable female voice.',
                 'Abbiamo cinque minuti prima di essere avvistati. Se smettete di litigare, forse riesco a calcolare la rotta.'),
    'marvin': ((70, 135), 'A deeply depressed robot speaking Italian. Low, flat, slow, monotone male voice, endlessly weary.',
               'Ho un cervello grande come un pianeta, e mi chiedono di raccogliere un foglio. Non che a qualcuno importi.'),
    'eddie': ((130, 260), 'An unbearably cheerful Italian male radio presenter. Bright, bouncy, over-friendly tenor voice.',
              'Salve a tutti, ragazzi! Sono così felice di aiutarvi! Che cosa possiamo fare oggi di davvero simpatico?'),
    'jeltz': ((55, 130), 'A huge, slimy alien bureaucrat speaking Italian. Guttural, bored, booming deep voice.',
              'Il modulo andava consegnato in triplice copia. Non avete protestato in tempo, quindi procederemo con la demolizione.'),
    'slartibartfast': ((85, 170), 'A gentle, absent-minded old Italian craftsman. Slow, soft, tired old male voice, politely sad.',
                       'Io disegno le coste, sa? I fiordi, soprattutto. Danno al continente una certa aria barocca, le pare?'),
    'thought': ((50, 115), 'An immense, majestic computer speaking Italian. Extremely deep, slow, resonant, solemn male voice.',
                'La domanda è difficile. Avrò bisogno di pensarci. Tornate da me fra qualche milione di anni.'),
    'prince': ((250, 350), 'A small, dreamy six-year-old Italian boy. Pure, gentle, soft little child voice, serious and a little sad.',
               'Sul mio pianeta c’è un fiore. È molto piccolo, e io devo ricordarmi di dargli l’acqua ogni mattina.'),
    'fox': ((110, 230), 'A wise, playful fox speaking Italian. Soft, husky, warm tenor voice, patient and tender.',
            'Avvicinati un poco ogni giorno, senza dire niente. Le parole fanno sempre un po’ di confusione.'),
    'rose': ((200, 300), 'A vain, coquettish young Italian woman. Delicate, affected, silvery female voice, yawning and charming.',
             'Ah, mi sono appena svegliata. Mi scusi, sono ancora tutta spettinata. Non le sembro bella lo stesso?'),
    'king': ((75, 160), 'A pompous old Italian king. Grand, sonorous, ceremonious male voice, benevolent and slightly ridiculous.',
             'Ti ordino di sederti. Anzi, ti ordino di restare in piedi, se preferisci. Un re deve essere ragionevole.'),
    'monster': ((50, 140), 'A dark, hollow, unnatural male voice, deep and echoing, speaking slowly in Italian.',
                'Molti anni ho dormito sotto questa pietra. Adesso qualcuno ha pronunciato il mio nome.'),
}


def pitch(take):
    """Median fundamental frequency. Simpler detectors halve the pitch of soft voices."""
    import librosa
    import numpy as np
    wave, rate = take
    tone, voiced, _ = librosa.pyin(librosa.resample(wave, orig_sr=rate, target_sr=16000), fmin=50, fmax=520, sr=16000,
                                   frame_length=1024)
    return float(np.median(tone[voiced])) if voiced.any() else 0.


def trim(wave, rate, edge=.06):
    """Remove the silence around a take but leave a breath of it."""
    import numpy as np
    loud = np.flatnonzero(np.abs(wave) > np.abs(wave).max() * .02)
    return wave[max(0, loud[0] - int(edge * rate)):loud[-1] + int(edge * rate)]


def main(names):
    import soundfile
    import torch
    from qwen_tts import Qwen3TTSModel
    from listen import Listener
    names = names or [n for n in VOICES if not (FOLDER / (n + '.wav')).is_file()]
    if not names:
        return
    FOLDER.mkdir(parents=True, exist_ok=True)
    model, ear, takes = Qwen3TTSModel.from_pretrained(str(MODELS / 'design'), device_map='cuda:0', dtype=torch.bfloat16), Listener(), []
    jobs = sorted(names * TAKES, key=lambda n: len(VOICES[n][2]))
    for at in range(0, len(jobs), 8):
        part = jobs[at:at + 8]
        torch.manual_seed(at + 100 * len(names))
        waves, rate = model.generate_voice_design(text=[VOICES[n][2] for n in part], instruct=[VOICES[n][1] for n in part],
                                                  language=['Italian'] * len(part), max_new_tokens=200, non_streaming_mode=True)
        waves = [trim(w, rate) for w in waves]
        takes += zip(part, waves, [heard['error'] for heard in ear.hear(waves, [VOICES[n][2] for n in part])])
        torch.cuda.empty_cache()
    with ProcessPoolExecutor(8) as pool:
        tones = list(pool.map(pitch, [(wave, rate) for _, wave, _ in takes]))
    for n in names:
        low, high = VOICES[n][0]
        middle = (low * high) ** .5
        score, tone, error, wave = min(((e + max(0, low / t - 1, t / high - 1) + .1 * abs(t / middle - 1), t, e, w)
                                        for (name, w, e), t in zip(takes, tones) if name == n and t), key=lambda c: c[0])
        soundfile.write(FOLDER / (n + '.wav'), wave, rate)
        print(f'{n:14} {len(wave) / rate:4.1f}s  {tone:4.0f} Hz  error {error:.1%}  {"" if score < .1 else "CHECK"}', flush=True)


if __name__ == '__main__':
    main(sys.argv[1:])
