# Guida a cratefreak

[English](guide.md) · **Italiano**

## Il primo avvio

Una breve introduzione mostra come funziona l'app, con brani inventati: aprire una cartella, controllare le modifiche,
trovare una copertina che manca, applicare e annullare, organizzare in cartelle. Nessun file viene toccato e si salva
solo la notazione della key che scegli lì. **Salta** la chiude; **Impostazioni → Informazioni → Fai un giro nell'app** la riapre.

## Pulire e applicare

Scegli una cartella, o trascinala sulla finestra vuota: la colonna **Ottimizzazione** e il filtro **Da ottimizzare** dicono cosa c'è da
sistemare in ogni brano. La scheda del brano mostra ogni campo con il valore che avrà dopo Applica, quello
che ha ora e il motivo della modifica, divisi in **Copertina**, **Tag ID**, **Metadati** e **Nome file**.
Fai clic su un valore per cambiarlo, oppure tieni l'originale. I campi senza modifiche restano come sono.

In **Impostazioni** scegli quali regole usare: quelle spente non compaiono nell'anteprima e non vengono
scritte. La scelta resta salvata in `~/Library/Application Support/CrateFreak/settings.json`.

| Cosa | Risultato |
|---|---|
| Versione tag (MP3/AIFF/WAV) | ID3v2.3, letto allo stesso modo da Apple Music, Traktor e gli altri |
| ID3v1 (MP3) | rimosso |
| Copertina | una sola, JPEG, lato massimo 1000px (mai ingrandita), tipo "front" |
| Copertine mancanti | per i brani senza copertina (o con copertina sotto i 500px) la cerca su Beatport, Apple Music, Deezer e MusicBrainz, in quest'ordine, in sottofondo, e la propone nell'anteprima solo se artista e titolo corrispondono. Se non la trova resta "Cerca copertina": la scegli tu dai negozi |
| Commenti | uno solo; via i commenti promozionali/link ("Purchased at…", URL…); via i commenti secondari |
| Campi doppi | un solo valore per campo (es. FLAC `ORGANIZATION` + `LABEL` → `LABEL`, `DESCRIPTION` → `COMMENT`) |
| Grouping | scritto sia in `TIT1` (Traktor e altri) sia in `GRP1` (Apple Music), con lo stesso valore |
| Testo | spazi doppi, caratteri invisibili, `[www.sito.com]` e simili tolti; BPM `124.00` → `124` |
| Artista nel titolo | `Artista - Titolo` nel campo Titolo → solo il titolo |
| Artista album | spento di serie: vuoto o diverso → uguale all'Artista (le compilation restano come sono) |
| Uniformità tra brani | stessi artisti/etichette/generi scritti in modo diverso (maiuscole, accenti, `&`/`and`) → la grafia più usata |
| Campi inutili | link dei negozi (`WXXX`, `WOAF`…), dati Windows Media/Amazon, encoder |
| Key | nella notazione scelta in Impostazioni: Camelot (`8A`), Open Key (`1m`), musicale (`Am`) o non convertire. Il campo di Mixed In Key (`TXXX:INITIALKEY`) resta com'è |
| Nome del file | Artista e Titolo vuoti → presi da nomi come `01 - Artista - Titolo` |
| Rinomina il file | spento di serie (acceso se usavi già l'app prima della 0.6.6). Se è acceso, il file diventa `Artista - Titolo.mp3` (modello cambiabile in Impostazioni → Nome file). Se un campo del modello è vuoto il file resta com'è; se il nome esiste già aggiunge ` (2)`. La conferma prima di Applica dice quanti file cambiano nome. Traktor e Apple Music cercano il vecchio nome: in Traktor *Check Consistency* → *Relocate*, in Apple Music aggiungi di nuovo la cartella |
| **Mai toccati** | dati dei software DJ: cue point e beatgrid di Serato (`GEOB`), Traktor (`PRIV:TRAKTOR4`), key di Mixed In Key, audio |

## Completare i dati mancanti

**Aggiorna dati da…**, sotto la forma d'onda, interroga una fonte alla volta per i brani selezionati:

| Fonte | Cosa dà |
|---|---|
| Beatport | dati e copertina, compresi BPM, key, etichetta e numero di catalogo; la copertina sostituisce anche quella nel file. I brani che non trova si possono scegliere a mano sul sito |
| Apple Music | album, genere, anno |
| Deezer | etichetta, ISRC, a volte il BPM |
| Riconosci dal suono | artista, titolo e dati da MusicBrainz, con l'impronta AcoustID. Serve una chiave gratuita in Impostazioni → Store online: si crea su https://acoustid.org/new-application |
| Dal nome del file | un modello come `{traccia} - {artista} - {titolo}` riempie i campi, offline |

- I dati vanno **solo nei campi vuoti**, e solo se artista e titolo corrispondono; mix e durata decidono tra
  versioni diverse, e se il file ha l'ISRC si cerca prima quello. Un brano scelto a mano sostituisce i valori.
- Se il titolo non ha la versione, viene aggiunta quella dello store: `Titolo (Extended Mix)` (si può spegnere).
- Le copertine si possono anche scegliere a mano da Beatport, Traxsource, Bandcamp e Juno Download.

## Modificare più in fretta

- **Freaky**: scrivi cosa cambiare nei brani selezionati, per esempio "togli l'anno e i bpm" o "metti genere
  Techno" (funziona anche in inglese: "remove the year and bpm"). I comandi comuni funzionano offline; per le
  frasi più libere usa il modello Apple sul Mac (macOS 26 con Apple Intelligence attiva).
- **Suggerimenti mentre scrivi**: propone i valori già presenti nella libreria (`hou` → `House`); una grafia
  diversa di un valore noto diventa quella già usata. Restano in `vocabulary.json`, accanto alle impostazioni.
- **Annulla e Ripeti**: ⌘Z e ⇧⌘Z per ogni azione, Applica compreso. I file cambiati dopo da un'altra app
  restano come sono.
- **Ascolto**: barra spaziatrice per play/pausa, ← → per 10 secondi indietro/avanti.

## Organizzare e trovare i doppioni

- **Rinomina il file** con il modello `{artista} - {titolo}`. Campi: `{artista} {titolo} {remixer} {album}
  {etichetta} {anno} {traccia} {bpm} {key} {catalogo} {genere}`, o i loro nomi inglesi.
- **Organizza** copia o sposta i brani selezionati in cartelle per genere, artista, etichetta, anno o key, con
  l'anteprima. Nessun file viene mai sovrascritto.
- **Duplicati**: stesso artista e titolo (senza "feat." e "Original Mix") e durata quasi uguale. Il filtro
  compare solo se ce ne sono; la scheda mostra le copie, così scegli quale tenere.

## Dopo Applica

I programmi per DJ ricordano quello che hanno letto la prima volta. Per i brani già nella loro libreria:

- **Traktor**: seleziona i brani → tasto destro → *Reload Metadata from File*. Se il file è stato rinominato:
  *Check Consistency* → *Relocate*.
- **Serato DJ**: pannello *Files* → *Re-scan File Info*, oppure trascina sul pulsante solo alcuni brani.
- **rekordbox**: tasto destro sui brani → *Reload Tag* (sostituisce le informazioni modificate in rekordbox).
- **Apple Music**: rilegge i tag quando apri *Informazioni* o riproduci il brano. Se il file è stato
  rinominato, aggiungi di nuovo la cartella.
- Il supporto ai tag nei file WAV varia da programma a programma: è più sicuro l'AIFF.

## Lingua

L'app è in **italiano** e in **inglese** e segue la lingua del Mac: italiano con il Mac in italiano, inglese
con qualsiasi altra lingua. **Impostazioni → Lingua** può fissarne una. I modelli del nome file e i comandi di
Freaky funzionano in entrambe.

## Installare e aggiornare

Serve un Mac con chip Apple (M1 o successivo). L'app non è autenticata da Apple: la prima
volta aprila, poi vai in **Impostazioni di Sistema → Privacy e sicurezza → Apri comunque**. All'avvio controlla
sul repository pubblico se c'è una versione nuova e si aggiorna con un clic; poi una piccola scheda *Novità* mostra
cosa è cambiato. Fino alla 0.1.14 si chiamava Music Manager.
