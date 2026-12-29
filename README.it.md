<p align="center">
  <img src="docs/images/logo.svg" alt="cratefreak" width="440">
</p>

<p align="center">
  <strong>Tutti i tuoi brani, sistemati.</strong><br>
  Un'app per Mac, per maniaci della libreria musicale in ordine. Sistema nomi, tag e copertine
  dentro i file audio, così la tua libreria è a posto ovunque la apri.
</p>

<p align="center">
  <a href="https://github.com/francescocolombo/cratefreak/releases/latest"><strong>Scarica l'ultima versione</strong></a>
  · <a href="#installazione">Installazione</a>
  · <a href="https://github.com/francescocolombo/cratefreak/releases">Novità</a><br>
  <sub>Gratuita e open source · Mac con chip Apple · MP3, AIFF, WAV, FLAC</sub>
</p>

<p align="center"><a href="README.md">English</a> · <strong>Italiano</strong></p>

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/cratefreak-it-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/cratefreak-it-light.png">
  <img src="docs/images/cratefreak-it-light.png" alt="cratefreak: a sinistra l'elenco dei brani con cosa c'è da sistemare in ognuno; a destra un brano con i valori prima e dopo">
</picture>
</p>

C'è chi vive bene senza una copertina. Noi no.

Ho perso il conto delle ore passate a riordinare la mia musica. Sistemavo a mano titoli, album e anni, un brano alla volta, e intanto pensavo che ci sarebbe voluta un'app. Non c'era, quindi l'ho fatta io.

cratefreak è per chi non sopporta una libreria in disordine. Sistema i nomi, trova album, anno e copertina quando mancano, e butta via quello che con il brano non c'entra niente. Faccio anche il DJ, quindi va d'accordo con Traktor, Serato e rekordbox.

## Cosa si propone di fare

**Mettere in ordine la tua libreria musicale, fino all'ultima copertina.**

Ogni brano dovrebbe portare con sé le sue informazioni, scritte come si deve, e niente che non c'entri. cratefreak ha tre obiettivi:

1. **Far parlare a tutta la libreria la stessa lingua.** Un solo modo di scrivere ogni artista e ogni etichetta, una copertina per brano, una sola notazione per le key, nomi dei file che seguono un unico modello.
2. **Mettere in ordine una volta sola.** Le informazioni vengono scritte dentro il file audio, nei campi e nei formati che i programmi musicali leggono di solito. Cambi programma, computer o chiavetta, e loro ti seguono.
3. **Lasciare a te l'ultima parola.** Vedi ogni modifica prima che venga scritta, e puoi annullarla.

Non c'è una libreria di cratefreak da mantenere e non c'è niente da esportare: l'unica copia che conta è il file.

## Un brano, prima e dopo

| | Prima | Dopo |
|---|---|---|
| **Nome del file** | `01_low_tide_ext_FINAL.mp3` | `Nora Vale - Low Tide (Extended Mix).mp3` |
| **Titolo** | `Low Tide  (Extended Mix) [www.promo-pool.net]` | `Low Tide (Extended Mix)` |
| **Etichetta** | `harbour wax` | `Harbour Wax` |
| **Genere** | `deep house` | `Deep House` |
| **BPM** | `122.00` | `122` |
| **Key** | `Am` | `8A` |
| **Commento** | `Purchased at www.promo-pool.net` | *vuoto* |
| **Copertina** | PNG, 1400 × 1400 | JPEG, 1000 × 1000 |

<sub>Un brano inventato, sistemato con le impostazioni di serie più *Rinomina il file*, senza ricerche online. Etichetta e genere prendono la grafia più usata nella cartella.</sub>

## Perché esiste

Una libreria musicale cresce per anni, un file alla volta, e ogni file porta il suo disordine:

- **I file arrivano sporchi.** Link dei negozi nei commenti, un sito web nel titolo, copertine mancanti, minuscole o enormi.
- **Lo stesso nome è scritto in tanti modi.** Un'etichetta scritta in tre modi diventa tre etichette, e i suoi brani finiscono sparsi.
- **Quello che correggi in un programma può restare lì.** Se la correzione arriva solo alla sua libreria, quando cambi ricominci da capo.

E poi c'è il piacere dell'ordine. Se non sopporti una sola copertina storta sullo scaffale dei dischi, anche la tua crate digitale merita la stessa cura. È questo il *freak* di cratefreak.

**Fa per te se** hai anni di file arrivati da negozi, promo e rip, se vuoi pulire una nuova cartella prima di importarla, o se semplicemente ti accorgi quando manca una copertina.

**E se fai il DJ,** l'ordine fa parte del mestiere: il brano giusto lo devi trovare in pochi secondi, e raramente suoni per sempre con lo stesso software. Traktor a casa, rekordbox nel locale, Serato sul controller di un amico: ognuno legge i tag a modo suo, ma le informazioni sono già nel file.

## Come funziona

1. **Scegli una cartella.** cratefreak la legge e mostra cosa si può migliorare in ogni brano. Non viene modificato nulla.
2. **Controlla l'anteprima.** Ogni campo mostra il valore prima e dopo. Puoi correggerlo o tenere l'originale.
3. **Premi Applica e conferma.** Viene scritto solo quello che hai visto nell'anteprima, e solo nei brani selezionati.

Intanto i tuoi file sono al sicuro:

- **Prima il backup.** Gli originali vengono copiati in `~/Music/CrateFreak Backup` prima di scrivere (si può disattivare) e con ⌘Z li rimetti a posto.
- **I dati da DJ non si toccano.** Cue point, loop e beatgrid che Serato e Traktor salvano nel file restano come sono. Anche l'audio.
- **La tua musica resta sul tuo Mac.** Nessun account, nessun caricamento dei tuoi file. La ricerca di copertine e dati invia solo ciò che identifica il brano, come artista e titolo, o un'impronta audio se usi il riconoscimento dal suono.

## Cosa puoi farci

- **Pulire i tag:** spariscono testi promozionali, link dei negozi, valori finti, campi doppi e residui di altri programmi.
- **Completarli:** etichetta, genere, anno, BPM, key e altro da Beatport, Apple Music o Deezer, secondo quello che offre ciascuno.
- **Sistemare le copertine:** quelle mancanti o piccole vengono cercate su Beatport, Apple Music, Deezer e MusicBrainz, oppure le scegli tu da Beatport, Traxsource, Bandcamp o Juno Download.
- **Riconoscere i brani senza tag:** dal nome del file, o dal suono (serve una chiave AcoustID gratuita).
- **Rinominare e organizzare:** un modello tuo per i nomi dei file, e cartelle per genere, artista, etichetta, anno o key.
- **Trovare i doppioni:** confronti formato, durata e peso, e scegli quale copia tenere.
- **Chiedere a parole tue:** con *Freaky* scrivi "togli l'anno e i bpm" e la modifica viene preparata per tutti i brani selezionati.

Funziona con **MP3, AIFF, WAV e FLAC**, in italiano e in inglese, ed è pensata per cartelle con migliaia di brani. Ogni regola, fonte e impostazione è nella [guida](docs/guide.it.md).

## Cosa non fa

- Non converte cue point, loop, beatgrid o playlist da un programma per DJ a un altro.
- Non analizza l'audio per calcolare BPM e key: li prende dai negozi o da quello che c'è già nel file.
- Non può far mostrare ogni campo a ogni programma. Alcuni ignorano certi tag, e il supporto ai tag nei file WAV è quello che varia di più: per l'audio non compresso è più sicuro l'AIFF.

## Installazione

Serve un Mac con **chip Apple** (M1 o successivo).

1. Scarica `CrateFreak-mac-arm64.zip` dall'[ultima release](https://github.com/francescocolombo/cratefreak/releases/latest), aprilo e sposta **cratefreak** nella cartella Applicazioni.
2. Apri l'app. macOS mostra un avviso, perché non è ancora autenticata da Apple.
3. Vai in **Impostazioni di Sistema → Privacy e sicurezza**, scorri in basso, fai clic su **Apri comunque** e conferma. Serve solo la prima volta ([guida di Apple](https://support.apple.com/it-it/102445)).

Da lì in poi è l'app ad avvisarti quando c'è una versione nuova, e si aggiorna con un clic.

## Hai già questi brani in un altro programma?

> [!IMPORTANT]
> Un programma cerca i file con il nome che avevano quando li hai importati. cratefreak li rinomina solo se accendi *Rinomina il file* in Impostazioni → File, spento di serie dalla 0.6.6: se lo accendi, dopo Applica ricollega i brani da quel programma. La musica nuova conviene pulirla **prima** di importarla.

Molti programmi, soprattutto quelli per DJ, ricordano anche i tag letti la prima volta: vanno riletti dal file. Nella guida trovi i passaggi per [Traktor, Serato, rekordbox e Apple Music](docs/guide.it.md#dopo-applica).

## Domande e segnalazioni

Hai trovato un problema o ti manca qualcosa? Usa *Segnala un problema* in Impostazioni → Informazioni, oppure [apri una segnalazione](https://github.com/francescocolombo/cratefreak/issues), indicando la versione dell'app, il formato del file e il programma con cui ascolti o suoni la tua musica. Vanno bene sia l'italiano sia l'inglese.

L'app è scritta in Python. Per avviarla da sorgente, modificarla o pubblicare una versione, vedi [CONTRIBUTING.it.md](CONTRIBUTING.it.md).

## Ringraziamenti

Grazie a **Matthew Tronca** e **FCMT** per l'aiuto che danno a cratefreak.

## Licenza

cratefreak è software libero con licenza [GNU General Public License](LICENSE), versione 3 o successiva. Usa
[mutagen](https://mutagen.readthedocs.io) (GPL 2 o successiva) per leggere e scrivere i tag. Le licenze di tutte
le librerie incluse sono in Impostazioni → Informazioni. Il nome e il logo cratefreak non sono coperti dalla licenza.

cratefreak non è affiliato, sponsorizzato o approvato da Apple, Beatport, Deezer, Traxsource, Bandcamp, Juno Download, MusicBrainz, AcoustID, Native Instruments, Serato o AlphaTheta. I nomi appartengono ai rispettivi proprietari e servono solo a indicare compatibilità o provenienza dei dati. Apple Music e Mac sono marchi di Apple Inc.

Dati e immagini arrivano da servizi di terzi e restano dei rispettivi titolari. cratefreak non li ospita e non garantisce che siano corretti. Chi usa l'app è responsabile di rispettare i termini di ogni servizio e i diritti sui propri file.
