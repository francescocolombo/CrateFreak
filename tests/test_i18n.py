"""Interface languages: English by default, Italian when the Mac (or Settings) says so."""
import pytest
from cratefreak import core, freaky, i18n, organize, tokens
from cratefreak.i18n import T, Tn


def test_italian_catalog_is_complete():
    """Every string in the code has its Italian translation, with the same placeholders."""
    assert i18n.check("it") == []


@pytest.mark.parametrize("tag, lang", [("it-IT", "it"), ("it_CH.UTF-8", "it"), ("IT", "it"),
                                       ("en-US", "en"), ("de-DE", "en"), ("fr", "en"), ("", "en")])
def test_mac_language_maps_to_english_or_italian(tag, lang):
    assert i18n.match(tag) == lang


def test_settings_choice_wins_over_the_mac(monkeypatch):
    monkeypatch.delenv("CRATEFREAK_LANG")
    monkeypatch.setattr(i18n, "system_language", lambda: "it")
    assert i18n.resolve("auto") == "it"
    assert i18n.resolve("en") == "en"
    assert i18n.resolve(None) == "it"
    monkeypatch.setattr(i18n, "system_language", lambda: "en")
    assert i18n.resolve("it") == "it"


@pytest.fixture
def italian(monkeypatch):
    monkeypatch.setenv("CRATEFREAK_LANG", "it")
    i18n.set_language("auto")
    yield
    monkeypatch.setenv("CRATEFREAK_LANG", "en")
    i18n.set_language("en")


def test_english_by_default():
    assert T("Cover from {source}", source="Beatport") == "Cover from Beatport"
    assert Tn(1, "Organize: 1 track moved", "Organize: {n} tracks moved") == "Organize: 1 track moved"


def test_translate_fill_and_plural(italian):
    assert T("Cover from {source}", source="Beatport") == "Copertina da Beatport"
    assert Tn(1, "Organize: 1 track moved", "Organize: {n} tracks moved") == "Organizza: 1 brano spostato"
    assert Tn(4, "Organize: 1 track moved", "Organize: {n} tracks moved") == "Organizza: 4 brani spostati"
    assert T("Not in the catalog {x}") == "Not in the catalog {x}"      # unknown text: English as is
    assert i18n.messages()["lang"] == "it"


def test_braces_that_are_not_parameters_survive():
    assert i18n.fill("Pattern {artist} - {title} for {who}", {"who": "you"}) == "Pattern {artist} - {title} for you"


def test_tokens_accept_both_languages():
    assert tokens.canonical("artista") == tokens.canonical("artist") == "artist"
    assert tokens.localize("{artist} - {title}", "it") == "{artista} - {titolo}"
    assert tokens.localize("{artista} - {titolo}", "en") == "{artist} - {title}"


def test_analysis_and_commands_in_italian(italian, make, tmp_path):
    make(".mp3")
    [e] = core.scan(tmp_path)
    assert any("copertine" in i for i in e.issues)                      # "2 copertine"
    [plan] = core.propose([e])
    assert "Versione tag" in {c.what for c in plan.changes}
    assert organize.missing_name("genre") == "Senza genere"
    cmd = freaky.parse("svuota anno e bpm a tutte")
    assert freaky.summary(cmd["actions"], 3) == "Svuota Anno e BPM su 3 brani."
