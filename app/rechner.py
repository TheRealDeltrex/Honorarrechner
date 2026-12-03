"""Honorarberechnung und Austausch der Preisprofile."""

import json
import os
import re
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from pathlib import Path
from tempfile import NamedTemporaryFile

from tarife import (
    ABSCHLUESSE, BERATUNG, BERATUNGEN, D, EINKOMMEN, FESTSTELLUNG, FIBU,
    LOHN, OPTIONEN, PREISE, aus_tabelle,
)

CENT = D("0.01")
PROFIL_FORMAT = "Honorarrechner-Preise"
PROFILE_VERSION = 1

def zahl(text, name, optional=False, negativ=False):
    text = text.strip().replace(" ", "").replace("\u00a0", "").replace("\u202f", "")
    if optional and not text:
        return D(0)
    if re.fullmatch(r"[+-]?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,6})?", text):
        text = text.replace(".", "").replace(",", ".")
    elif not re.fullmatch(r"[+-]?\d+\.\d{1,6}", text):
        raise ValueError(f"{name}: Bitte eine Zahl eingeben, z. B. 12.500,00.")
    wert = D(text)
    if abs(wert) > 1_000_000_000 or (wert < 0 and not negativ):
        raise ValueError(f"{name}: Der Betrag liegt außerhalb des zulässigen Bereichs.")
    return wert

def cent(wert):
    return D(wert).quantize(CENT, rounding=ROUND_HALF_UP)

def deutsch(wert, stellen=2):
    return f"{wert:,.{stellen}f}".translate(str.maketrans(",.", ".,"))

def euro(wert):
    return f"{deutsch(wert)} €"

def standardpreise():
    return {key: preis.wert for key, preis in PREISE.items()}

def preisdifferenzen(preise):
    return {key: str(wert) for key, wert in preise.items() if wert != PREISE[key].wert}

def validiere_preise(preise):
    if set(preise) != set(PREISE):
        raise ValueError("Das Preisprofil enthält fehlende oder unbekannte Preise.")
    for key, wert in preise.items():
        limit = D(1_000_000_000)
        if key in {"ust", "fibu.rabatt"} or key.endswith(".fibu"):
            limit = D(100)
        if not wert.is_finite() or not 0 <= wert <= limit or wert.as_tuple().exponent < -6:
            raise ValueError(f"Ungültiger Preis für „{PREISE[key].name}“.")
    if preise["rundung"] != cent(preise["rundung"]):
        raise ValueError("Der Rundungsschritt muss in ganzen Cent angegeben werden.")
    for name in BERATUNGEN:
        if preise[f"{name}.niedrig"] > preise[f"{name}.hoch"]:
            raise ValueError(f"{name}: Der untere Satz muss kleiner oder gleich dem oberen Satz sein.")

def profil_lesen(pfad):
    if pfad.stat().st_size > 2_000_000:
        raise ValueError("Die Preisdatei ist zu groß.")
    daten = json.loads(pfad.read_text(encoding="utf-8-sig"))
    if not isinstance(daten, dict) or daten.get("format") != PROFIL_FORMAT or daten.get("version") != PROFILE_VERSION:
        raise ValueError("Die Datei ist kein unterstütztes Preisprofil.")
    werte = daten.get("preise")
    if not isinstance(werte, dict) or any(
        key not in PREISE or not isinstance(wert, str) or not re.fullmatch(r"\d{1,10}(?:\.\d{1,6})?", wert)
        for key, wert in werte.items()
    ):
        raise ValueError("Die Preisdatei enthält ungültige Einträge.")
    preise = standardpreise()
    preise.update({key: D(wert) for key, wert in werte.items()})
    validiere_preise(preise)
    return preise

def atomar_schreiben(pfad, inhalt):
    temporaer = None
    try:
        with NamedTemporaryFile(dir=pfad.parent, delete=False) as datei:
            temporaer = Path(datei.name)
            datei.write(inhalt)
        os.replace(temporaer, pfad)
    finally:
        if temporaer is not None:
            temporaer.unlink(missing_ok=True)

def profil_schreiben(pfad, preise, vollstaendig=True):
    validiere_preise(preise)
    werte = preise if vollstaendig else preisdifferenzen(preise)
    daten = {"format": PROFIL_FORMAT, "version": PROFILE_VERSION,
             "preise": {key: format(D(wert), "f") for key, wert in werte.items()}}
    atomar_schreiben(pfad, (json.dumps(daten, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

def profil_pfad():
    if os.name == "nt":
        basis = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif os.sys.platform == "darwin":
        basis = Path.home() / "Library" / "Application Support"
    else:
        basis = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return basis / "Honorarrechner" / "preise.json"

@dataclass
class Ergebnis:
    modul: str
    zeitraum: str
    eingaben: list = field(default_factory=list)
    positionen: list = field(default_factory=list)
    netto: Decimal = D(0)
    ust_satz: Decimal = D(0)
    netto_bis: Decimal | None = None
    monat: Decimal | None = None

    @property
    def ust(self):
        return cent(self.netto * self.ust_satz / 100)

    @property
    def brutto(self):
        return self.netto + self.ust

    @property
    def brutto_bis(self):
        return self.netto_bis + cent(self.netto_bis * self.ust_satz / 100)

    def zeilen(self):
        satz = deutsch(self.ust_satz, 6).rstrip("0").rstrip(",")
        if self.netto_bis is not None:
            return [
                ("Netto", f"{euro(self.netto)} bis {euro(self.netto_bis)}"),
                (f"Umsatzsteuer ({satz} %)",
                 f"{euro(self.ust)} bis {euro(self.brutto_bis - self.netto_bis)}"),
                ("Brutto", f"{euro(self.brutto)} bis {euro(self.brutto_bis)}"),
            ]
        return [
            ("Netto", euro(self.netto)),
            (f"Umsatzsteuer ({satz} %)", euro(self.ust)),
            ("Brutto", euro(self.brutto)),
        ]

def berechnen(modul, basis, zusatz, korrektur, grund, preise, beratungsart=None):
    schritt = preise["rundung"]

    def runden(wert):
        if not schritt:
            return cent(wert)
        return cent((wert / schritt).to_integral_value(rounding=ROUND_CEILING) * schritt)

    def prozent(key, betrag):
        return preise[key] * betrag / 100

    e = Ergebnis(modul, "pro Jahr", ust_satz=preise["ust"])
    def position(name, wert):
        e.positionen.append((name, cent(wert)))

    if modul == BERATUNG:
        bezeichnung = BERATUNGEN[beratungsart][0]
        e.zeitraum = "pro Auftrag"
        e.eingaben = [("Beratungsleistung", beratungsart),
                      (bezeichnung, deutsch(basis[0], 0) if bezeichnung == "Minuten" else euro(basis[0]))]
        if bezeichnung == "Minuten":
            einheiten = (basis[0] / 15).to_integral_value(rounding=ROUND_CEILING)
            e.eingaben.append(("Angefangene Viertelstunden", str(einheiten)))
        else:
            einheiten = basis[0] / 100
        minimum = preise[f"{beratungsart}.minimum"]
        position("Mindesthonorar", minimum)
        niedrig = cent(max(minimum, einheiten * preise[f"{beratungsart}.niedrig"] + korrektur))
        hoch = cent(max(minimum, einheiten * preise[f"{beratungsart}.hoch"] + korrektur))
        if korrektur:
            position(grund or "Manuelle Korrektur", korrektur)
        e.netto = niedrig
        e.netto_bis = hoch if hoch != niedrig else None
        return e

    wert = sum(basis) / len(basis)
    tabelle = D(0)
    minimum = D(0)
    if modul in (EINKOMMEN, FESTSTELLUNG):
        key = "est" if modul == EINKOMMEN else "fest"
        tabelle = aus_tabelle(preise, "einkommen", int(wert))
        variante = "international" if zusatz.get("international") else "normal"
        e.eingaben = [("Summe der Einnahmen", euro(basis[0])),
                      ("Internationales Mandat", "Ja" if variante == "international" else "Nein")]
        grundpreis = runden(max(preise[f"{key}.grundminimum"], prozent(f"{key}.{variante}", tabelle)))
        minimum = preise[f"{key}.minimum"]
        if zusatz.get("drittland"):
            e.ust_satz = D(0)
            e.eingaben.append(("Umsatzsteuer", "Drittland · ohne USt."))
    elif modul in ABSCHLUESSE:
        wert = sum(map(int, basis)) / D(len(basis))
        tabelle = aus_tabelle(preise, "abschluss", wert)
        grundpreis = runden(tabelle * preise[f"{modul}.faktor"])
        minimum = preise[f"{modul}.minimum"]
        e.eingaben = ([("Bilanzsumme", euro(basis[0])), ("Jahresumsatz", euro(basis[1])),
                       ("Gegenstandswert", euro(wert))] if len(basis) == 2 else [("Jahresumsatz", euro(basis[0]))])
    elif modul == FIBU:
        e.zeitraum = "pro Monat"
        tabelle = aus_tabelle(preise, "buchfuehrung", int(wert))
        grundpreis = runden(max(preise["fibu.grundminimum"], prozent("fibu.anteil", tabelle)))
        e.eingaben = [("Jahresumsatz", euro(basis[0]))]
        for name in ("zahlung", "mahnung"):
            if zusatz[name] > zusatz["takt"] + 1:
                raise ValueError("Der Takt für Zahlungsverkehr und Mahnwesen darf den Buchungsrhythmus nicht überschreiten.")
    else:
        e.zeitraum = "pro Monat"
        e.eingaben = [("Beschäftigte", deutsch(wert, 0)),
                      ("Ausschließlich Lohnbuchhaltung", "Ja" if zusatz.get("nur_lohn") else "Nein")]
        grundpreis = aus_tabelle(preise, "lohn", wert)
        if zusatz.get("nur_lohn"):
            minimum = preise["lohn.minimum"]

    faktor = wert if modul == LOHN else D(1)
    position("Grundpaket" + (f" ({deutsch(faktor, 0)} × {euro(grundpreis)})" if modul == LOHN else ""), grundpreis * faktor)
    for option in OPTIONEN[modul]:
        auswahl = zusatz[option.key]
        if option.art == "parameter" or (not auswahl and option.key != "takt"):
            continue
        label = option.name
        if option.auswahl:
            label += f" · {option.auswahl[auswahl]}"
        key = f"{option.preis}.{auswahl}" if option.auswahl and option.art != "anzahl" else option.preis
        if option.art == "betrag":
            betrag = auswahl
        elif option.art == "est_n":
            staffel = "intl" if zusatz["international"] else "n"
            betrag = aus_tabelle(preise, f"est.{staffel}{auswahl}", int(wert))
        elif option.art == "est_staffel":
            betrag = aus_tabelle(preise, "est.spezial", int(wert))
        elif option.art == "lohn_staffel":
            betrag = aus_tabelle(preise, f"lohn.{option.key}", wert)
        elif option.art == "grundpreis":
            betrag = prozent(key, grundpreis)
            if option.key == "bericht":
                betrag = max(betrag, preise[f"{modul}.berichtminimum"])
        elif option.art == "tabelle":
            betrag = prozent(key, tabelle)
        elif option.art == "anzahl":
            betrag = preise[key] * auswahl
        else:
            betrag = preise["fibu.takt0" if option.key == "takt" and not auswahl else key]
        if modul != LOHN and option.art != "betrag":
            betrag = runden(betrag)
        position(label, betrag * faktor)

    summe = sum(betrag for _, betrag in e.positionen)
    if modul in (EINKOMMEN, FESTSTELLUNG) and summe < minimum:
        aufschlag = runden(minimum - summe)
        position("Aufschlag zum Mindesthonorar", aufschlag)
        summe += aufschlag
    if modul in (EINKOMMEN, FESTSTELLUNG):
        gerundet = runden(summe)
        if gerundet != summe:
            position("Aufrundung der Bemessungsgrundlage", gerundet - summe)
            summe = gerundet
    if modul in ABSCHLUESSE and zusatz["fibu"]:
        rabatt = runden(-prozent(f"{modul}.fibu", summe))
        position("Rabatt für Buchführung", rabatt)
        summe += rabatt
    if modul == FIBU and zusatz["rabatt"]:
        rabatt = runden(-prozent("fibu.rabatt", summe))
        position("Gründungsrabatt", rabatt)
        summe += rabatt
    if modul == LOHN:
        ziel = max(minimum, runden(summe))
    else:
        ziel = summe
    if ziel != summe:
        position("Mindesthonorar / Aufrundung", ziel - summe)
    if korrektur:
        position(grund or "Manuelle Korrektur", korrektur)
    korrigiert = ziel + korrektur
    if modul != LOHN:
        endsumme = max(minimum, runden(korrigiert))
        if endsumme != korrigiert:
            position("Mindesthonorar / Aufrundung", endsumme - korrigiert)
    else:
        endsumme = korrigiert
    if endsumme < 0:
        raise ValueError("Die Korrektur führt zu einem negativen Honorar.")
    e.netto = cent(endsumme)
    if modul in ABSCHLUESSE:
        e.monat = runden(e.netto / 12)
    return e
