# Sviluppare cratefreak

[English](CONTRIBUTING.md) · **Italiano**

## Avviare da sorgente

Serve Python 3.10 o più recente (quello di macOS è troppo vecchio): `brew install python@3.12 chromaprint`
(chromaprint dà `fpcalc`, per Riconosci brano).

```bash
git clone https://github.com/francescocolombo/cratefreak.git
cd cratefreak
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m cratefreak                 # apre la finestra (titolo "cratefreak 0.0.0-dev")
python -m cratefreak ~/Music/Promo   # apre già una cartella
python -m cratefreak --browser       # nel browser invece che nella finestra
```

- **Modifiche all'interfaccia** (`cratefreak/ui/`: `index.html`, `app.css`, `app.js`): salva il file e ricarica,
  senza riavviare. Nella finestra: tasto destro → *Ricarica* (c'è anche *Ispeziona elemento*); nel browser ⌘R.
- **Modifiche al codice Python** (`cratefreak/*.py`): chiudi e rilancia `python -m cratefreak`.
- Per aggiornare il codice: `git pull`. Per la prossima release, aggiungi le novità in
  `cratefreak/changelog.py` (il workflow si ferma se manca la versione).
- Da sorgente usa le stesse impostazioni e la stessa cartella di backup dell'app installata, e Applica
  scrive davvero nei file: prova su una cartella di copie.
- Da sorgente né l'introduzione né la scheda Novità si aprono da sole. Metti `CRATEFREAK_SHOW_INTRO=1` o
  `CRATEFREAK_SHOW_NEWS=1` davanti a `python -m cratefreak` per vederle come al primo avvio o dopo un
  aggiornamento; l'introduzione è anche in Impostazioni → *Informazioni*.

## Test

```bash
pip install pytest
python -m pytest -q tests    # serve ffmpeg
```

Per misurare le prestazioni su una libreria finta (mai sulla musica vera) ci sono gli
strumenti in `tools/bench/`: vedi `CLAUDE.md`.

## Codice

`cratefreak/formats.py` (lettura/scrittura per formato), `cratefreak/rules.py` (regole e anteprima),
`cratefreak/core.py` (scansione, proposta, applicazione), `cratefreak/sources.py` (store e copertine),
`cratefreak/app.py` + `cratefreak/ui/` (interfaccia). L'interfaccia usa i web component di `@ui-sdk/web`
(copiati in `cratefreak/ui/vendor/`). Le traduzioni sono in `cratefreak/locales/it.json` (vedi
*Translations* in [CONTRIBUTING.md](CONTRIBUTING.md#translations)).

### Regole dell'interfaccia

I componenti si usano come indica la documentazione di [UI SDK](https://www.npmjs.com/package/@ui-sdk/web), e il vetro in
`app.css` segue le regole di impaginazione di [liquid-glass](https://github.com/bilalgursen/liquid-glass). Quel kit è
fatto per React, quindi l'app ne applica le regole, non il codice.

- **Vetro** solo sui controlli e su ciò che sta sospeso (dock, finestre, menu, notifiche). Pannelli, righe e note sono
  semplici, e non c'è mai vetro sopra altro vetro.
- **Una sola altezza per riga** (32 px), almeno 8 px tra pulsanti separati. Le azioni sulla stessa cosa stanno in un
  unico pezzo di vetro: una `ui-toolbar`, che per il tasto Tab conta come una sola tappa.
- **I pulsanti con la sola icona** hanno un `aria-label` e il suggerimento condiviso `#tip`. Il trigger del suggerimento
  sta *fuori* dal componente: `<ui-tooltip-trigger for="tip" payload="Testo"><ui-button><button>…`. La × che chiude
  qualcosa tiene un semplice `title`, altrimenti Esc chiuderebbe prima il suggerimento.
- **Disattivato** si imposta sul componente (`<ui-button disabled>`, `setEnabled()` in `app.js`), mai simulato con
  l'opacità. Con `focusable-when-disabled` il pulsante resta raggiungibile e il suggerimento dice perché è spento.
- **Le domande** che aspettano una risposta sono un `ui-alert-dialog`; tutto il resto è un `ui-dialog`.
- **I campi** sono un `ui-field` con etichetta e descrizione.
- La **modalità scura** parte da un quasi nero, `#0E0E10`, mai dal nero puro. Ciò che è più vicino è più
  chiaro: finestra `#0E0E10`, menu e finestre di dialogo `#1E1E21`, passaggio del mouse e binari `#27272B`. Usa le variabili di
  `app.css`, non colori fissi, e tieni i testi almeno a 4,5:1 su tutti e tre i livelli (7:1 per i testi normali sulla finestra) e i bordi
  dei controlli a 3:1.
- **Il movimento** segue le [regole di Emil Kowalski](https://github.com/emilkowalski/skills): prima chiediti se deve
  proprio muoversi, e più spesso una cosa si vede, meno si muove. Il disco del logo (`logo.js`) gira solo in due
  punti: in alto a sinistra mentre una ricerca va avanti in secondo piano, e nella finestra che scrive i file (l'introduzione,
  `onboarding.js`, mostra lo stesso disco in fondo alla sua scheda). Gira a
  velocità costante e si raddrizza a lavoro finito; dopo un errore lascia il posto a un avviso. Tutto il resto che deve
  mostrare un avanzamento ha una barra o un'icona Lucide, come la freccia della finestra di Beatport. Con *Riduci
  movimento* sfumano invece di muoversi.

Per aggiornare UI SDK, sostituisci `web/`, `web.js` e `web.css` in `cratefreak/ui/vendor/ui-sdk/` con quelli in `browser/`
del pacchetto npm, e `LICENSE` con la sua; cambia `VERSION`, poi riguarda tutta l'app.

## Pubblicare una versione

1. Aggiungi la versione in cima a `cratefreak/changelog.py`, in inglese e in italiano. Le stesse righe riempiono
   la scheda *Novità* e la pagina della release; `python tools/release_notes.py 0.6.1` stampa la pagina.
2. Su GitHub, *Actions → Release app → Run workflow* e scrivi il numero (es. `0.6.1`), oppure crea un tag `v0.6.1`.
   Il workflow fa i test, costruisce l'app per i Mac con chip Apple e la pubblica nelle
   [release](https://github.com/francescocolombo/cratefreak/releases) di questo repository, con il tag sul suo sorgente. Non serve nessun segreto.
   L'icona compilata si prende dall'ultima release e si ricompila solo se da allora sono cambiati
   `packaging/CrateFreak.icon`, `packaging/freaky` o `packaging/compile_icon.sh`.

