<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo-light.svg" alt="CrateFreak" width="360">
  </picture>
</p>

<p align="center">
  <strong>I tuoi brani, sistemati una volta, pronti per qualsiasi software da DJ.</strong><br>
  Un'app per Mac, per DJ e collezionisti, che mette in ordine tag e copertine direttamente dentro i file audio.
</p>

<p align="center">
  <a href="https://github.com/francescocolombo/crate-freak-releases/releases/latest"><strong>Scarica l'ultima versione</strong></a>
  · <a href="#installazione">Installazione</a>
  · <a href="https://github.com/francescocolombo/crate-freak-releases/releases">Novità</a>
</p>

<p align="center"><a href="README.md">English</a> · <strong>Italiano</strong></p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/cratefreak-it-dark.png">
  <img src="docs/images/cratefreak-it-light.png" alt="CrateFreak: a sinistra l'elenco dei brani con cosa c'è da sistemare in ognuno; a destra un brano con i valori prima e dopo">
</picture>

## Il problema

Un DJ raramente suona per sempre con lo stesso software. A casa prepari con Traktor, nel locale trovi rekordbox, il controller di un amico usa Serato. La musica è la stessa, le informazioni che la descrivono no:

- **Ogni programma ha le sue abitudini.** Ognuno decide quali tag leggere, come mostrarli e cosa tenere nella propria libreria. La key può essere `8A`, `1m` o `Am`; il grouping può stare in due campi diversi; un vecchio tag rimasto nel file può prevalere su quello giusto.
- **Quello che correggi in un programma può restare lì.** Se la correzione arriva solo alla libreria di quel programma, quando cambi software ricominci da capo.
- **I file arrivano in disordine.** Link dei negozi nei commenti, `[www.un-sito.com]` nel titolo, la stessa etichetta scritta in tre modi, copertine mancanti, minuscole o enormi.

Il risultato è una collezione che cambia aspetto a seconda di dove la apri, e brani che non trovi quando ti servono.

## L'idea di CrateFreak

**Le informazioni devono stare nel brano, non nel software con cui lo suoni.**

CrateFreak nasce da un DJ che voleva proprio questo: un file che porta già con sé artista, titolo, etichetta, genere, anno, BPM, key e copertina corretti, nei campi e nei formati che i programmi per DJ leggono di solito. Non c'è una libreria di CrateFreak da mantenere e non c'è niente da esportare. Copi il file su un altro computer o su una chiavetta, lo apri con un altro programma, e i suoi tag viaggiano con lui.

E poi c'è il piacere dell'ordine. Se non sopporti una sola copertina storta nella borsa dei dischi, anche la tua crate digitale merita la stessa cura: ogni artista scritto in un modo solo, una copertina per ogni brano, tutti i nomi dei file allineati. È questo il *freak* di CrateFreak.

## Per chi è

- **Per i DJ che usano più di un programma**, o che vogliono essere liberi di cambiarlo.
- **Per i collezionisti** con anni di file arrivati da negozi, promo e rip diversi.
- **Per chi prepara una nuova cartella di musica** e la vuole pulita prima di importarla.

## Cosa fa

| | |
|---|---|
| **Pulisce i tag** | Toglie testi promozionali, link dei negozi, valori finti, campi doppi e residui di altri programmi. I tag di MP3, AIFF e WAV diventano ID3v2.3, una versione molto supportata. |
| **Rende coerente la collezione** | Lo stesso artista, etichetta o genere scritto in modi diversi diventa uno solo. Le key usano un'unica notazione: Camelot, Open Key o musicale. |
| **Sistema le copertine** | Una sola copertina JPEG per brano, 1000 pixel al massimo. Quelle mancanti o piccole vengono cercate su Apple Music e Deezer, oppure le scegli tu da Beatport, Traxsource, Bandcamp o Juno Download. |
| **Completa quello che manca** | Etichetta, genere, anno, BPM, key, ISRC e altro da Beatport, Apple Music o Deezer, secondo quello che offre ciascuno. I brani senza tag si possono leggere dal nome del file o riconoscere dal suono (serve una chiave AcoustID gratuita). |
| **Rinomina e organizza** | File con il nome `Artista - Titolo`, o con un modello tuo; cartelle per genere, artista, etichetta, anno o key. |
| **Trova i doppioni** | Mostra lo stesso brano presente più volte, con formato, durata e peso, così scegli quale copia tenere. |
| **Capisce le richieste scritte** | Con *Freaky* scrivi "togli l'anno e i bpm" o "metti genere Techno" e la modifica viene preparata per tutti i brani selezionati. |

Funziona con **MP3, AIFF, WAV e FLAC**, in italiano e in inglese, ed è pensata per cartelle con migliaia di brani.

## Decidi sempre tu

1. **Scegli una cartella.** CrateFreak la legge e mostra cosa si può migliorare in ogni brano. Non viene modificato nulla.
2. **Controlla l'anteprima.** Ogni campo mostra il valore prima e dopo. Puoi correggerlo o tenere l'originale.
3. **Premi Applica e conferma.** Viene scritto solo quello che hai visto nell'anteprima, e solo nei brani selezionati.

- **Prima il backup:** gli originali vengono copiati in `~/Music/CrateFreak Backup` prima di scrivere (si può disattivare) e con ⌘Z li rimetti a posto.
- **I dati da DJ non si toccano:** cue point, loop e beatgrid che Serato e Traktor salvano nel file restano come sono. Anche l'audio.
- **La tua musica resta sul tuo Mac:** nessun account, nessun caricamento dei tuoi file. La ricerca di copertine e dati invia solo ciò che identifica il brano, come artista e titolo, o un'impronta audio se usi il riconoscimento dal suono.

## Cosa non fa

- Non converte cue point, loop, beatgrid o playlist da un programma per DJ a un altro.
- Non analizza l'audio per calcolare BPM e key: li prende dai negozi o da quello che c'è già nel file.
- Non può far mostrare ogni campo a ogni programma. Alcuni ignorano certi tag, e il supporto ai tag nei file WAV è quello che varia di più: per l'audio non compresso è più sicuro l'AIFF.

## Installazione

Serve un Mac con **chip Apple** (M1 o successivo).

1. Scarica `CrateFreak-mac-arm64.zip` dall'[ultima release](https://github.com/francescocolombo/crate-freak-releases/releases/latest), aprilo e sposta **CrateFreak** nella cartella Applicazioni.
2. Apri l'app. macOS mostra un avviso, perché non è ancora autenticata da Apple.
3. Vai in **Impostazioni di Sistema → Privacy e sicurezza**, scorri in basso, fai clic su **Apri comunque** e conferma. Serve solo la prima volta ([guida di Apple](https://support.apple.com/it-it/102445)).

Da lì in poi è l'app ad avvisarti quando c'è una versione nuova, e si aggiorna con un clic.

<details>
<summary>Mac Intel e versioni vecchie</summary>

L'ultima versione per i Mac Intel è la [0.4.3](https://github.com/francescocolombo/crate-freak-releases/releases/tag/v0.4.3) (`CrateFreak-mac-x86_64.zip`). Fino alla 0.1.14 l'app si chiamava Music Manager: il file `MusicManager-mac-arm64.zip` presente in ogni release è la stessa app con il vecchio nome, e serve a quelle versioni per aggiornarsi.

</details>

## Dopo Applica: ricarica i tag nel tuo software

I programmi per DJ ricordano quello che hanno letto la prima volta. Per i brani già nella loro libreria:

| Programma | Cosa fare |
|---|---|
| **Traktor** | Seleziona i brani, tasto destro → *Reload Metadata from File* |
| **Serato DJ** | Pannello *Files* → *Re-scan File Info*, oppure trascina sul pulsante solo alcuni brani |
| **rekordbox** | Tasto destro sui brani → *Reload Tag* (sostituisce le informazioni modificate in rekordbox con i tag del file) |
| **Apple Music** | Apri *Informazioni* sul brano, oppure riproducilo |

> [!IMPORTANT]
> **I brani sono già nella libreria di un software per DJ?** CrateFreak di serie rinomina i file, e il programma li cerca con il vecchio nome. Spegni *Rinomina il file* in Impostazioni → File prima di premere Applica, oppure ricollega i brani dal tuo software dopo. La musica nuova conviene pulirla **prima** di importarla.

## Domande e segnalazioni

Hai trovato un problema o ti manca qualcosa? [Apri una segnalazione](https://github.com/francescocolombo/crate-freak-releases/issues) indicando la versione dell'app, il formato del file e il software per DJ che usi. Vanno bene sia l'italiano sia l'inglese.

Questo repository contiene l'app pronta, non il codice sorgente.

<sub>CrateFreak è un progetto indipendente, non affiliato alle aziende citate né approvato da loro. Traktor, Serato, rekordbox, Beatport, Apple Music, Deezer e gli altri nomi appartengono ai rispettivi proprietari.</sub>
