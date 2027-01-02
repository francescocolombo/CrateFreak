"""What's new in each version, shown once in a small card on the first start after an update.

Before each release put the new version at the TOP of CHANGES. Every line is a pair
(English, Italian): the card shows the language the app is in. The release workflow stops
if the version being released has no entry here, and the tests stop if a line is missing
one of its two languages."""
from __future__ import annotations

import re

from . import i18n

# Style: short and professional, no chatty sentences.
#  - a new feature: its name, then one sentence on what it does
#    ("Name: what it does." / "Nome: cosa fa.")
#  - a fix: "Fixed: …" / "Corretto: …"
#  - interface / UX work only: the standard line UI below, not a list of the details
UI = ("Interface and user experience improvements.",
      "Miglioramenti all'interfaccia e all'esperienza utente.")

CHANGES: list[tuple[str, list[tuple[str, str]]]] = [
    ("0.6.14", [
        ("Introduction: smoother from one step to the next, and each step shows more clearly what the app does.",
         "Introduzione: più fluida da un passaggio all'altro, e ogni passaggio mostra meglio cosa fa l'app."),
    ]),
    ("0.6.13", [
        ("Faster on big folders: the preview updates much sooner when the same names are written in different ways, "
         "and reading the folder again opens only the files that changed.",
         "Più veloce con le cartelle grandi: l'anteprima si aggiorna molto prima quando gli stessi nomi sono scritti "
         "in modi diversi, e rileggere la cartella apre solo i file cambiati."),
        ("Fixed: different names in non-Latin alphabets, such as Cyrillic or Japanese, were taken for the same name, "
         "so an artist or a cover could be proposed for the wrong track.",
         "Corretto: nomi diversi in alfabeti non latini, come cirillico o giapponese, erano presi per lo stesso nome, "
         "e un artista o una copertina potevano essere proposti per il brano sbagliato."),
        UI,
    ]),
    ("0.6.12", [
        ("Fixed: with many tracks open, a setting just changed, such as the backup, looked as before for a few "
         "seconds and the next Apply ignored it.",
         "Corretto: con molti brani aperti, un'impostazione appena cambiata, come il backup, per qualche secondo "
         "risultava come prima e l'Applica successivo la ignorava."),
    ]),
    ("0.6.11", [
        ("Credits: Settings → About now thanks the people who help with cratefreak.",
         "Ringraziamenti: Impostazioni → Informazioni ora ringrazia chi aiuta cratefreak."),
    ]),
    ("0.6.10", [
        UI,
    ]),
    ("0.6.9", [
        ("Introduction: it now shows Organize too, with the tracks going into folders by artist, genre, label or year.",
         "Introduzione: ora mostra anche Organizza, con i brani che vanno nelle cartelle per artista, genere, etichetta o anno."),
    ]),
    ("0.6.8", [
        ("Introduction: a short tour of the app at the first start, always in Settings → About.",
         "Introduzione: un breve giro dell'app al primo avvio, sempre in Impostazioni → Informazioni."),
        ("What's new: a small card after an update, in place of the window.",
         "Novità: una piccola scheda dopo un aggiornamento, al posto della finestra."),
    ]),
    ("0.6.7", [
        UI,
    ]),
    ("0.6.6", [
        ("Safer renaming: off by default on new installs, and the confirmation before Apply says how many files get a new name.",
         "Rinomina più sicura: spenta di serie nelle nuove installazioni, e la conferma prima di Applica dice quanti file cambiano nome."),
        ("Report a problem: a link in Settings → About opens a report on GitHub, with the versions already filled in.",
         "Segnala un problema: un link in Impostazioni → Informazioni apre una segnalazione su GitHub, con le versioni già compilate."),
    ]),
    ("0.6.5", [
        ("New logo: a record that smiles, in the app, in its icon and on GitHub; it turns while the app searches or writes.",
         "Nuovo logo: un disco che sorride, nell'app, nell'icona e su GitHub; gira mentre l'app cerca o scrive."),
        ("Open by dragging: with an empty list, drag a folder onto the window to open it.",
         "Apri trascinando: con la lista vuota, trascina una cartella sulla finestra per aprirla."),
        ("Fixed: the Geist font was not loaded, so the texts used the system font.",
         "Corretto: il font Geist non veniva caricato e i testi usavano quello di sistema."),
        UI,
    ]),
    ("0.6.4", [
        ("Open source: the source code is public under the GPL 3 license, with a link in Settings → About.",
         "Open source: il codice sorgente è pubblico con licenza GPL 3, con un link in Impostazioni → Informazioni."),
    ]),
    ("0.6.3", [
        ("About: privacy, trademarks, data sources and open-source licenses in Settings.",
         "Informazioni: privacy, marchi, fonti dei dati e licenze open source nelle Impostazioni."),
        ("Security: the app only answers its own window, and every update is verified before it is installed.",
         "Sicurezza: l'app risponde solo alla propria finestra e ogni aggiornamento è verificato prima di essere installato."),
        ("Fixed: if writing a file fails half way, for example with a full disk, the original is put back at once.",
         "Corretto: se la scrittura di un file si interrompe a metà, per esempio con il disco pieno, l'originale viene rimesso subito al suo posto."),
        ("Fixed: Undo stopped at the first file it could not put back; now it goes on with the others and lists it.",
         "Corretto: Annulla si fermava al primo file che non poteva ripristinare; ora prosegue con gli altri e lo segnala."),
        ("Fixed: very long artists and titles, or ones in Japanese, Chinese or Korean, could give a file name the disk refuses.",
         "Corretto: artisti e titoli molto lunghi, o in giapponese, cinese o coreano, potevano dare un nome file rifiutato dal disco."),
        ("Fixed: the app did not start with a damaged settings file.",
         "Corretto: l'app non si apriva con il file delle impostazioni danneggiato."),
    ]),
    ("0.6.2", [
        ("Fixed: the Settings window changed size and position from tab to tab.",
         "Corretto: la finestra Impostazioni cambiava dimensione e posizione da una scheda all'altra."),
        UI,
    ]),
    ("0.6.1", [
        ("Accessibility: counters, red and green highlights and the borders of checkboxes and switches now meet WCAG AA contrast.",
         "Accessibilità: contatori, evidenziazioni rosse e verdi e bordi di caselle e interruttori ora rispettano il contrasto WCAG AA."),
    ]),
    ("0.6.0", [
        ("Language: cratefreak is in English and Italian; it follows the language of the Mac "
         "and can be changed in Settings → Language.",
         "Lingua: cratefreak è in inglese e in italiano; segue la lingua del Mac e si cambia "
         "in Impostazioni → Lingua."),
        ("File name and Freaky: patterns and commands work in both languages ({artist} or {artista}).",
         "Nome file e Freaky: modelli e comandi funzionano in entrambe le lingue ({artist} o {artista})."),
        ("Performance: large folders open up to 10 times faster and with much less memory; every change shows at once, even with thousands of tracks.",
         "Prestazioni: cartelle grandi aperte fino a 10 volte più in fretta e con molta meno memoria; ogni modifica si vede subito anche con migliaia di brani."),
        ("List: scrolls smoothly and responds at once to search, filters and selection, even with 10,000 tracks.",
         "Lista: scorre fluida e risponde subito a ricerca, filtri e selezione, anche con 10.000 brani."),
        ("Fixed: the Apply button could be cut off when the bar at the bottom showed a long message.",
         "Corretto: il pulsante Applica poteva risultare tagliato quando la barra in basso mostrava un messaggio lungo."),
        UI,
    ]),
    ("0.5.14", [
        UI,
    ]),
    ("0.5.13", [
        ("Search: always next to the filters; with a narrow list it becomes a magnifier that opens across the row when clicked (⌘F).",
         "Ricerca: sempre accanto ai filtri; con la lista stretta diventa una lente che al clic si apre sulla riga (⌘F)."),
    ]),
    ("0.5.12", [
        ("Other fields: every text field changes with a click and any field can be cleared.",
         "Altri campi: ogni campo di testo si cambia con un clic e qualsiasi campo si può svuotare."),
        ("Backup: turns on and off in Settings; on by default.",
         "Backup: si accende e si spegne in Impostazioni; di serie è acceso."),
        ("Version in the title: clearer description in Settings.",
         "Versione nel titolo: descrizione più chiara in Impostazioni."),
        UI,
    ]),
    ("0.5.11", [
        ("Data from: the menu above Cover and Metadata picks the source each time (Beatport, Apple Music, Deezer, by sound); From the file name also works offline. The source is no longer chosen in Settings.",
         "Dati da: il menu sopra Copertina e Metadati sceglie ogni volta la fonte (Beatport, Apple Music, Deezer, dal suono); Dal nome del file funziona anche offline. La scelta della fonte non è più in Impostazioni."),
        ("Beatport: data and cover together, also replacing the cover in the file, with the Beatport pill; a window shows the progress and, when a track has to be picked by hand, opens Beatport with Pick by hand.",
         "Beatport: dati e copertina insieme, anche al posto della copertina nel file, con la pillola Beatport; una finestra mostra l'avanzamento e, se qualche brano va scelto a mano, apre Beatport con Scegli a mano."),
        ("Traxsource removed from the data sources: it stays among the cover sites.",
         "Traxsource tolto dalle fonti dei dati: resta tra i siti per le copertine."),
    ]),
    ("0.5.10", [
        ("Automatic Beatport and Traxsource: Search on Beatport or Traxsource finds data and cover for all the selected tracks by itself; the store window opens only for the ones it cannot find.",
         "Beatport e Traxsource automatici: Cerca su Beatport o su Traxsource trova da solo dati e copertina di tutti i brani selezionati; la finestra dello store si apre solo per quelli che non trova."),
        ("ISRC: when the file has an ISRC, Beatport, Deezer and MusicBrainz look up that code first, for an exact match.",
         "ISRC: se il file ha l'ISRC, Beatport, Deezer e MusicBrainz cercano prima quel codice, per un risultato esatto."),
        ("Title matching: \"The\", \"Original Mix\" and a featured artist (feat.) no longer stop the track from being found.",
         "Riconoscimento del titolo: \"The\", \"Original Mix\" e l'artista ospite (feat.) non impediscono più di trovare il brano."),
    ]),
    ("0.5.9", [
        ("Waveform: the player shows the track in three bands (lows, mids, highs) and a click jumps to that point.",
         "Forma d'onda: il player mostra il brano in tre bande (bassi, medi, alti) e un clic porta in quel punto."),
    ]),
    ("0.5.8", [
        ("Track sheet: a single view instead of Automatic and Manual; every field shows its value after Apply and changes with a click.",
         "Scheda del brano: un'unica vista al posto di Automatica e Manuale; ogni campo mostra il valore dopo Applica e si cambia con un clic."),
        ("Keep the original: leaves a field as it is in the file, with the suggestion still available.",
         "Tieni l'originale: lascia un campo com'è nel file, con la proposta sempre disponibile."),
        ("File name: can be typed by hand.",
         "Nome file: si può scrivere a mano."),
        ("Last folder: at launch the app opens the folder used last time.",
         "Ultima cartella: all'avvio l'app riapre la cartella usata l'ultima volta."),
        ("Fill from: store search, recognition by sound and reading from the file name in a single menu.",
         "Riempi da: ricerca sullo store, riconoscimento dal suono e lettura dal nome del file in un solo menu."),
        ("Settings: fewer items; one switch each for the ID3 format, tag cleanup and text cleanup; store data is always used when you search for it, and its ID is no longer written to the file.",
         "Impostazioni: meno voci; un solo interruttore per il formato ID3, per la pulizia del tag e per quella del testo, i dati dello store si usano sempre quando li cerchi e il loro ID non si scrive più nel file."),
        ("Fixed: Organize no longer creates a folder with the same name inside the destination.",
         "Corretto: Organizza non crea più dentro la destinazione una cartella con lo stesso nome."),
        UI,
    ]),
    ("0.5.7", [
        ("Organize: copies or moves the tracks to another folder, in subfolders by genre, artist, label, year or key, with a preview of the folders and Undo.",
         "Organizza: copia o sposta i brani in un'altra cartella, in sottocartelle per genere, artista, etichetta, anno o key, con l'anteprima delle cartelle e Annulla."),
        ("Undo and Redo: every action is undone with ⌘Z or ↶ at the top, and redone with ⇧⌘Z. Works for Freaky, manual edits, store data, covers, Apply and Organize. After each action the message has Undo.",
         "Annulla e Ripeti: ogni azione si annulla con ⌘Z o con ↶ in alto, e si ripete con ⇧⌘Z. Vale per Freaky, modifiche a mano, dati dagli store, copertine, Applica e Organizza. Dopo ogni azione il messaggio ha Annulla."),
        ("Reset track: brings the track back to the automatic optimizations only, from any tab.",
         "Ripristina brano: riporta il brano alle sole ottimizzazioni automatiche, da qualsiasi scheda."),
        UI,
    ]),
    ("0.5.6", [
        ("Icon: new app icon matching the logo, with the macOS dark, tinted and clear variants.",
         "Icona: nuova icona dell'app, uguale al logo, con le varianti scura, colorata e trasparente di macOS."),
    ]),
    ("0.5.5", [
        ("Columns: sort the list by clicking a column header and change its width by dragging its edge.",
         "Colonne: ordina la lista cliccando l'intestazione di una colonna e cambiane la larghezza trascinandone il bordo."),
        ("Speed: reading the folder, preview and writing the files are much faster in large folders.",
         "Velocità: lettura della cartella, anteprima e scrittura dei file molto più rapide nelle cartelle grandi."),
        UI,
    ]),
    ("0.5.4", [
        ("Metadata source: choose in Settings where a track's data comes from (Beatport, Traxsource, Apple Music or Deezer); all fields come from that source, never mixed.",
         "Fonte dei metadati: scegli in Impostazioni da dove arrivano i dati di un brano (Beatport, Traxsource, Apple Music o Deezer); tutti i campi vengono da quella fonte, mai mescolati."),
        ("Data from Beatport and Traxsource: the site opens in a window, open the right track and press “Use this track's data” to take everything, cover included.",
         "Dati da Beatport e Traxsource: il sito si apre in una finestra, apri il brano giusto e premi “Usa i dati di questo brano” per prendere tutto, copertina compresa."),
        UI,
    ]),
    ("0.5.3", [
        ("Freaky: edit tags or remove the cover by writing what you want (e.g. “remove the year and bpm from all tracks”); the changes go into the preview before Apply.",
         "Freaky: modifica i tag o togli la copertina scrivendo cosa vuoi (es. “togli l'anno e i bpm a tutte le tracce”); le modifiche vanno nell'anteprima prima di Applica."),
        ("Duplicate tracks: finds the same track appearing more than once in the folder; the Duplicates filter shows up only when there are some.",
         "Brani duplicati: trova lo stesso brano presente più volte nella cartella; il filtro Duplicati compare solo se ce ne sono."),
        ("Search data online: looking up BPM, key, label and other data on the stores starts only when you press the button.",
         "Cerca dati online: la ricerca di BPM, key, etichetta e altri dati sugli store parte solo quando premi il pulsante."),
        UI,
    ]),
    ("0.5.2", [
        ("Icon: new layered icon that follows the appearance chosen in macOS (light, dark, tinted, clear).",
         "Icona: nuova icona a livelli che segue l'aspetto scelto in macOS (chiaro, scuro, colorato, trasparente)."),
        ("Fixed: a track no longer disappears from the list when you remove its last change.",
         "Corretto: un brano non scompare più dalla lista quando togli la sua ultima modifica."),
        UI,
    ]),
    ("0.5.1", [
        ("Automatic data search: when a folder opens, tracks with empty fields are looked up on the stores in the background (can be turned off in Settings → Online stores).",
         "Ricerca automatica dei dati: all'apertura di una cartella i brani con campi vuoti vengono cercati sugli store in sottofondo (disattivabile in Impostazioni → Store online)."),
        ("Progress in the dock: running searches show their status and percentage.",
         "Avanzamento nel dock: le ricerche in corso mostrano stato e percentuale."),
        ("What's new: after every update the version's news is shown; the history is in Settings → What's new.",
         "Novità: dopo ogni aggiornamento vengono mostrate le novità della versione; lo storico è in Impostazioni → Novità."),
        UI,
    ]),
    ("0.5.0", [
        ("MusicBrainz: fourth source for data and covers, with the official artist names.",
         "MusicBrainz: quarta fonte per dati e copertine, con i nomi ufficiali degli artisti."),
        ("Recognize track: identifies title and artist from the audio (needs the AcoustID key in Settings → Online stores).",
         "Riconosci brano: identifica titolo e artista dall'audio (richiede la chiave AcoustID in Impostazioni → Store online)."),
        ("The app is now called cratefreak. Macs with Apple silicon only.",
         "Il nome dell'app diventa cratefreak. Supporto solo per Mac con chip Apple."),
        UI,
    ]),
    ("0.4.3", [
        ("Columns: choose the columns shown in the track list.",
         "Colonne: scelta delle colonne visibili nell'elenco dei brani."),
    ]),
    ("0.4.0", [
        ("Rename file: files are named \"Artist - Title\", with a pattern you can change in Settings → File name.",
         "Rinomina file: i file prendono il nome \"Artista - Titolo\", con modello modificabile in Impostazioni → Nome file."),
        ("Suggestions: artist, genre, label and other fields complete with values already used.",
         "Suggerimenti: completamento di artista, genere, etichetta e altri campi con i valori già usati."),
        UI,
    ]),
]


def _ver(v: str) -> tuple:
    nums = [int(n) for n in re.findall(r"\d+", v.split("-")[0])[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def has(version: str) -> bool:
    return any(v == version for v, _ in CHANGES)


def _entry(version: str, lines: list[tuple[str, str]], lang: str) -> dict:
    col = 1 if lang == "it" else 0
    return {"version": version, "items": [line[col] for line in lines]}


def since(seen: str, current: str, lang: str | None = None) -> list[dict]:
    """Entries newer than `seen` and not newer than `current`, newest first."""
    lang = lang or i18n.current()
    return [_entry(v, lines, lang) for v, lines in CHANGES if _ver(seen) < _ver(v) <= _ver(current)]


def all_entries(lang: str | None = None) -> list[dict]:
    lang = lang or i18n.current()
    return [_entry(v, lines, lang) for v, lines in CHANGES]
