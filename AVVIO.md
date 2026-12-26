# Parliamo: la guida

[Français](DEMARRAGE.md) · **Italiano** · [English](QUICKSTART.md)

- [L’app sul telefono](#lapp-sul-telefono): libri letti ad alta voce, senza computer e senza account
- [L’insegnante sul computer](#linsegnante-sul-computer): parlare inglese o italiano con Gemma, senza Internet
- [Tutti e due insieme](#tutti-e-due-insieme)
- [Se qualcosa non va](#se-qualcosa-non-va)

## L’app sul telefono

Serve Android 10 o più recente.

1. **[Scarica l’app](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/releases/latest/download/Parliamo-Reader.apk)** con il telefono, apri il file e tocca **Installa**. Se Android lo chiede, permetti al browser di installare applicazioni.
2. Scegli la lingua dell’app, poi quella che vuoi imparare. Puoi cambiarle in ogni momento, in alto sullo schermo.
3. Apri un libro e tocca **▶**. L’audio arriva capitolo per capitolo mentre ascolti.

**Durante la lettura**

- La parola pronunciata si illumina. **Tocca una parola** per ascoltare da quel punto.
- **Tieni premuto** su una parola o un passaggio per ascoltarlo o tradurlo con l’app di traduzione del telefono.
- Il nome del personaggio che parla appare sopra i pulsanti. Il pulsante **1×** regola la velocità, la luna ferma la lettura dopo un po’.
- Con le cuffie Bluetooth il suono può arrivare in ritardo sulla parola: correggilo in **Impostazioni → Ritardo delle cuffie Bluetooth**.

**Senza connessione.** Nella pagina di un libro, **Scarica tutto** conserva l’audio sul telefono. Calcola circa 170 MB a volume in italiano e 700 MB in inglese. **Libera** restituisce lo spazio, senza perdere il punto in cui sei arrivato.

**I tuoi libri.** **Aggiungi un libro EPUB** apre un file senza protezione (DRM). Lo legge la voce del telefono, anche qui parola per parola. Se manca, l’app ti propone di installarla.

## L’insegnante sul computer

Sofia e Serena ti ascoltano, ti rispondono ad alta voce e correggono le tue frasi con una spiegazione in italiano. Succede tutto sul tuo computer: nessun account, niente viene inviato su Internet.

Serve un computer a 64 bit Intel o AMD, con **16 GB di memoria** e **25 GB liberi**. Il primo avvio scarica circa 8 GB; dopo, la connessione non serve più.

**Windows**

1. Installa [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) con le impostazioni proposte (WSL 2) e aprilo una volta.
2. [Scarica Parliamo](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip). Clic destro sul file, **Estrai tutto**.
3. Nella cartella, fai doppio clic su **`start_windows.cmd`**. Lascia aperta la finestra durante il download: il browser si apre quando tutto è pronto.

**Linux**

1. Installa Docker Engine e Compose per [Ubuntu](https://docs.docker.com/engine/install/ubuntu/) o [Debian](https://docs.docker.com/engine/install/debian/) e [autorizza il tuo account](https://docs.docker.com/engine/install/linux-postinstall/).
2. [Scarica Parliamo](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip) ed estrailo.
3. In quella cartella, esegui **`bash start_portable.sh`**.

| Poi | Windows | Linux |
| --- | --- | --- |
| Avviare | `start_windows.cmd` | `bash start_portable.sh` |
| Fermare e liberare la memoria | `stop_windows.cmd` | `bash stop_portable.sh` |
| Aprire la pagina | [localhost:18765](http://localhost:18765) | [localhost:18765](http://localhost:18765) |

**Per cominciare bene**

- **Percorso** propone lezioni brevi con tre obiettivi, **Caffè** una conversazione libera sull’argomento che vuoi.
- Tocca il microfono e parla: l’insegnante sente da sola la fine della frase. Con **Mani libere** il microfono si riapre dopo ogni risposta.
- Bloccato? **Un aiutino** ti suggerisce una risposta, **Più semplice** riformula.
- Tocca una frase per riascoltarla, anche lentamente, tradurla o conservarla nel **Quaderno**. Il quaderno te la fa ripassare al momento giusto.
- Nelle impostazioni: la tua lingua, il livello, la voce, la sua velocità e i tuoi desideri per l’insegnante. In casa, ognuno può avere il suo profilo.

**Aggiornare.** Ferma Parliamo, scarica ed estrai la nuova versione, poi esegui `update_windows.cmd` o `bash start_portable.sh --update` dalla nuova cartella. Le tue conversazioni e le tue parole restano. Se la vecchia cartella contiene i file `.env`, `.portable-mode` o `.portable-phone`, copiali nella nuova: sono le tue impostazioni.

## Tutti e due insieme

Collegato al computer, il telefono parla con l’insegnante, le chiede di spiegare un passaggio e ritrova i tuoi libri personali. I libri già scaricati si leggono ovunque.

1. Collega i due apparecchi allo stesso Wi-Fi, a casa: chiunque lo usi potrà aprire l’insegnante e i profili.
2. Sul computer, esegui **`start_phone.cmd`** (Windows) o **`bash start_phone.sh`** (Linux). Se un firewall lo chiede, autorizza solo la rete privata.
3. Con la fotocamera del telefono, inquadra il codice mostrato. Installa l’app se serve, poi tocca **Collega l’app** e controlla che i due codici siano identici.

In un libro, seleziona un passaggio e tocca **Chiedi a Gemma**, oppure tocca **Parlarne con Gemma** alla fine di un capitolo.

**iPhone e iPad.** La stessa pagina spiega come aprire l’insegnante e i libri in Safari, con il certificato del tuo computer per il microfono.

Per non far più entrare i telefoni: `start_windows.cmd -ComputerOnly` o `bash start_portable.sh --computer-only`.

## Se qualcosa non va

| Problema | Soluzione |
| --- | --- |
| Il download dell’app è bloccato in WhatsApp o in un’altra app di messaggi | Apri il link in Chrome. |
| «App non installata» | C’è ancora una versione più vecchia, installata in un altro modo. Prima disinstallala. |
| Docker non risponde | Apri Docker Desktop, aspetta che sia pronto e riavvia. |
| Il primo download si è fermato | Riavvia: ciò che è già arrivato resta. |
| Le risposte sono lente | Chiudi le applicazioni pesanti. Con una scheda NVIDIA: `start_windows.cmd -Gpu` o `bash start_portable.sh --gpu`. |
| Il microfono non funziona | Apri la pagina con `localhost` e autorizza il microfono nel browser. Con le cuffie l’insegnante non sente sé stessa. |
| Il telefono non trova più il computer | Forse il suo indirizzo è cambiato: riavvia `start_phone` e inquadra di nuovo il codice. |
| Il computer ha più reti | Indica il suo indirizzo Wi-Fi: `start_phone.cmd -PhoneHost 192.168.1.20` o `bash start_phone.sh --phone-host 192.168.1.20`. |

[Impostazioni avanzate, copia di sicurezza e codice](docs/DETAILS.md) (in inglese) · [Fonti e licenze](THIRD_PARTY_NOTICES.md)
