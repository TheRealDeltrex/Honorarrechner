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
    LOHN, OPTIONEN, PREISE, tarifstufe,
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
    if not (preise["abschluss.gewicht_bilanzsumme"] or preise["abschluss.gewicht_umsatz"]):
        raise ValueError("Mindestens ein Gewicht für den Gegenstandswert muss größer als null sein.")
    raten = preise["abschluss.monatsraten"]
    if raten < 1 or raten != raten.to_integral_value():
        raise ValueError("Die Anzahl der Monatsraten muss eine positive ganze Zahl sein.")
    if preise["beratung.minuten"] <= 0:
        raise ValueError("Die Minuten je Abrechnungseinheit müssen größer als null sein.")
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
    rechenweg: list = field(default_factory=list)

    @property
    def ust(self):
        return self.steuer_auf(self.netto)

    def steuer_auf(self, betrag):
        return cent(betrag * self.ust_satz / 100)

    @property
    def brutto(self):
        return self.netto + self.ust

    @property
    def brutto_bis(self):
        return self.netto_bis + self.steuer_auf(self.netto_bis)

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
    e = Ergebnis(modul, "pro Jahr", ust_satz=preise["ust"])
    rundungsschritt = preise["rundung"]
    korrektur_name = grund or "Manuelle Korrektur"

    def z(wert):
        """Zeigt bei Zwischenergebnissen auch Nachkommastellen unterhalb eines Cents."""
        return deutsch(wert, 12).rstrip("0").rstrip(",")

    def quelle(key):
        option = PREISE[key]
        return f"Optionen · {option.gruppe} · {option.name}"

    def spur(name, formel, wert, herkunft=""):
        e.rechenweg.append((name, f"{formel} = {z(wert)}", herkunft))
        return wert

    def runden(name, wert):
        if not rundungsschritt:
            return spur(name, f"{z(wert)} kaufmännisch auf Cent runden", cent(wert), quelle("rundung"))
        gerundet = cent((wert / rundungsschritt).to_integral_value(rounding=ROUND_CEILING) * rundungsschritt)
        return spur(name, f"Aufrunden({z(wert)} ÷ {z(rundungsschritt)}) × {z(rundungsschritt)}",
                    gerundet, quelle("rundung"))

    def prozent(name, key, betrag, vorzeichen=1):
        satz = preise[key] * vorzeichen
        return spur(name, f"{z(betrag)} × {z(satz)} %", satz * betrag / 100, quelle(key))

    def mindestwert(name, wert, minimum, key=None):
        herkunft = quelle(key) if key else "Für diese Auswahl gilt kein Mindesthonorar."
        return spur(name, f"Größerer Wert aus {z(wert)} und {z(minimum)}", max(wert, minimum), herkunft)

    def tabellenpreis(name, key, wert, ganzzahlig=False):
        suche = int(wert) if ganzzahlig else wert
        stufe = tarifstufe(key, suche)
        suchtext = f"Erste passende Obergrenze für {z(suche)} auswählen"
        if suche != wert:
            suchtext = f"{z(wert)} ohne Nachkommastellen: {suchtext}"
        return spur(name, suchtext, preise[stufe], quelle(stufe))

    def position(name, wert):
        gerundet = spur(name, f"{z(wert)} kaufmännisch auf Cent runden", cent(wert))
        e.positionen.append((name, gerundet))

    def ausgleich(name, vorher, nachher):
        if nachher != vorher:
            differenz = spur(name, f"{z(nachher)} - {z(vorher)}", nachher - vorher)
            position(name, differenz)

    def fertig(steuerfrei=False):
        steuerquelle = "Eingabe · Ohne Umsatzsteuer (Drittland)" if steuerfrei else quelle("ust")
        summen = [("Honorar", e.netto)]
        if e.netto_bis is not None:
            summen = [("Unteres Honorar", e.netto), ("Oberes Honorar", e.netto_bis)]
        if e.monat is not None:
            summen.append(("Monatsbetrag", e.monat))
        for name, netto in summen:
            ust = spur(f"{name} · Umsatzsteuer", f"{z(netto)} × {z(e.ust_satz)} %, auf Cent gerundet",
                       e.steuer_auf(netto), steuerquelle)
            spur(f"{name} · Brutto", f"{z(netto)} netto + {z(ust)} Umsatzsteuer", netto + ust)
        return e

    if modul == BERATUNG:
        bezeichnung = BERATUNGEN[beratungsart][0]
        zeitbasiert = bezeichnung == "Minuten"
        e.zeitraum = "pro Auftrag"
        e.eingaben = [("Beratungsleistung", beratungsart),
                      (bezeichnung, deutsch(basis[0], 0) if zeitbasiert else euro(basis[0]))]
        if zeitbasiert:
            minuten = preise["beratung.minuten"]
            einheiten = spur("Abrechnungseinheiten", f"{z(basis[0])} Minuten ÷ {z(minuten)} Minuten, auf ganze Einheiten aufgerundet",
                             (basis[0] / minuten).to_integral_value(rounding=ROUND_CEILING),
                             quelle("beratung.minuten"))
            e.eingaben.append((f"Abrechnungseinheiten zu {z(minuten)} Min.", deutsch(einheiten, 0)))
        minimum_key = f"{beratungsart}.minimum"
        minimum = preise[minimum_key]
        position("Mindesthonorar", minimum)

        def beratungsbetrag(label, grenze):
            key = f"{beratungsart}.{grenze}"
            if zeitbasiert:
                betrag = spur(label, f"{z(einheiten)} Einheiten × {z(preise[key])} EUR", einheiten * preise[key], quelle(key))
            else:
                betrag = prozent(label, key, basis[0])
            korrigiert = spur(f"{label} · nach Korrektur", f"{z(betrag)} + ({z(korrektur)})",
                              betrag + korrektur, f"Eingabe · {korrektur_name}")
            nach_minimum = mindestwert(f"{label} · Mindesthonorar", korrigiert, minimum, minimum_key)
            return spur(f"{label} · Netto", f"{z(nach_minimum)} kaufmännisch auf Cent runden", cent(nach_minimum))

        niedrig = beratungsbetrag("Unterer Satz", "niedrig")
        hoch = beratungsbetrag("Oberer Satz", "hoch")
        if korrektur:
            position(korrektur_name, korrektur)
        e.netto = niedrig
        e.netto_bis = hoch if hoch != niedrig else None
        return fertig()

    wert = sum(basis) / len(basis)
    tabelle = D(0)
    minimum_key = None
    steuerfrei = False
    if modul in (EINKOMMEN, FESTSTELLUNG):
        key = "est" if modul == EINKOMMEN else "fest"
        tabelle = tabellenpreis("Tabellengebühr", "einkommen", wert, ganzzahlig=True)
        variante = "international" if zusatz.get("international") else "normal"
        e.eingaben = [("Summe der Einnahmen", euro(basis[0])),
                      ("Internationales Mandat", "Ja" if variante == "international" else "Nein")]
        anteil = prozent("Anteil der Tabellengebühr", f"{key}.{variante}", tabelle)
        grundminimum = f"{key}.grundminimum"
        grundpreis = runden("Grundpaket aufrunden", mindestwert("Mindestpreis Grundpaket", anteil, preise[grundminimum], grundminimum))
        minimum_key = f"{key}.minimum"
        steuerfrei = bool(zusatz.get("drittland"))
        if steuerfrei:
            e.ust_satz = D(0)
            e.eingaben.append(("Umsatzsteuer", "Drittland · ohne USt."))
    elif modul in ABSCHLUESSE:
        if len(basis) == 2:
            bilanz_key = "abschluss.gewicht_bilanzsumme"
            umsatz_key = "abschluss.gewicht_umsatz"
            bilanz_gewicht, umsatz_gewicht = preise[bilanz_key], preise[umsatz_key]
            bilanz, umsatz = map(int, basis)
            wert = spur("Gegenstandswert", f"({z(bilanz)} × {z(bilanz_gewicht)} + {z(umsatz)} × {z(umsatz_gewicht)}) ÷ "
                        f"({z(bilanz_gewicht)} + {z(umsatz_gewicht)})",
                        (bilanz * bilanz_gewicht + umsatz * umsatz_gewicht) / (bilanz_gewicht + umsatz_gewicht),
                        f"Eingabe · Bilanzsumme und Jahresumsatz in vollen Euro. {quelle(bilanz_key)}. {quelle(umsatz_key)}")
            e.eingaben = [("Bilanzsumme", euro(basis[0])), ("Jahresumsatz", euro(basis[1])),
                          ("Gegenstandswert", euro(wert))]
        else:
            e.eingaben = [("Jahresumsatz", euro(basis[0]))]
        tabelle = tabellenpreis("Tabellengebühr", "abschluss", wert, ganzzahlig=len(basis) == 1)
        key = f"{modul}.faktor"
        grundpreis = runden("Grundpaket aufrunden", spur("Grundpaket mit Tabellenfaktor",
                             f"{z(tabelle)} × {z(preise[key])}", tabelle * preise[key], quelle(key)))
        minimum_key = f"{modul}.minimum"
    elif modul == FIBU:
        e.zeitraum = "pro Monat"
        tabelle = tabellenpreis("Tabellengebühr", "buchfuehrung", wert, ganzzahlig=True)
        anteil = prozent("Anteil der Tabellengebühr", "fibu.anteil", tabelle)
        grundpreis = runden("Grundpaket aufrunden", mindestwert("Mindestpreis Grundpaket", anteil,
                             preise["fibu.grundminimum"], "fibu.grundminimum"))
        e.eingaben = [("Jahresumsatz", euro(basis[0]))]
        for name in ("zahlung", "mahnung"):
            if zusatz[name] > zusatz["takt"] + 1:
                raise ValueError("Der Takt für Zahlungsverkehr und Mahnwesen darf den Buchungsrhythmus nicht überschreiten.")
    else:
        e.zeitraum = "pro Monat"
        e.eingaben = [("Beschäftigte", deutsch(wert, 0)),
                      ("Ausschließlich Lohnbuchhaltung", "Ja" if zusatz.get("nur_lohn") else "Nein")]
        grundpreis = tabellenpreis("Gebühr je Beschäftigtem", "lohn", wert)
        if zusatz.get("nur_lohn"):
            minimum_key = "lohn.minimum"

    minimum = preise[minimum_key] if minimum_key else D(0)
    grundtitel = "Grundpaket"
    grundbetrag = grundpreis
    if modul == LOHN:
        grundtitel += f" ({deutsch(wert, 0)} × {euro(grundpreis)})"
        grundbetrag = spur("Grundpaket für alle Beschäftigten", f"{z(grundpreis)} × {z(wert)}",
                           grundpreis * wert, "Eingabe · Anzahl Beschäftigte")
    position(grundtitel, grundbetrag)
    for option in OPTIONEN[modul]:
        auswahl = zusatz[option.key]
        if option.art == "parameter" or (not auswahl and option.key != "takt"):
            continue
        label = option.name
        if option.auswahl:
            label += f" · {option.auswahl[auswahl]}"
        key = f"{option.preis}.{auswahl}" if option.auswahl and option.art != "anzahl" else option.preis
        if option.art == "betrag":
            betrag = spur(label, "Direkt eingegebener Betrag", auswahl, f"Eingabe · {option.name}")
        elif option.art == "est_n":
            staffel = "intl" if zusatz["international"] else "n"
            betrag = tabellenpreis(label, f"est.{staffel}{auswahl}", wert, ganzzahlig=True)
        elif option.art == "est_staffel":
            betrag = tabellenpreis(label, "est.spezial", wert, ganzzahlig=True)
        elif option.art == "lohn_staffel":
            betrag = tabellenpreis(label, f"lohn.{option.key}", wert)
        elif option.art == "grundpreis":
            betrag = prozent(f"{label} · Anteil am Grundpaket", key, grundpreis)
            if option.key == "bericht":
                bericht_minimum = f"{modul}.berichtminimum"
                betrag = mindestwert(f"{label} · Mindestpreis", betrag, preise[bericht_minimum], bericht_minimum)
        elif option.art == "tabelle":
            betrag = prozent(f"{label} · Anteil an der Tabellengebühr", key, tabelle)
        elif option.art == "anzahl":
            betrag = spur(label, f"{z(preise[key])} je Einheit × {z(auswahl)} Einheiten",
                          preise[key] * auswahl, f"{quelle(key)}. Eingabe · Gewählte Anzahl")
        else:
            key = "fibu.takt0" if option.key == "takt" and not auswahl else key
            betrag = spur(label, "Festpreis aus dem aktiven Preisprofil", preise[key], quelle(key))
        if modul == LOHN:
            betrag = spur(f"{label} · für alle Beschäftigten", f"{z(betrag)} × {z(wert)}",
                          betrag * wert, "Eingabe · Anzahl Beschäftigte")
        elif option.art != "betrag":
            betrag = runden(f"{label} · Aufrundung", betrag)
        position(label, betrag)

    betraege = [betrag for _, betrag in e.positionen]
    summe = spur("Summe der Positionen", " + ".join(f"({z(betrag)})" for betrag in betraege), sum(betraege))
    if modul in (EINKOMMEN, FESTSTELLUNG) and summe < minimum:
        differenz = spur("Differenz zum Mindesthonorar", f"{z(minimum)} - {z(summe)}",
                         minimum - summe, quelle(minimum_key))
        aufschlag = runden("Aufschlag zum Mindesthonorar", differenz)
        position("Aufschlag zum Mindesthonorar", aufschlag)
        summe = spur("Summe nach Mindestaufschlag", f"{z(summe)} + {z(aufschlag)}", summe + aufschlag)
    if modul in (EINKOMMEN, FESTSTELLUNG):
        gerundet = runden("Bemessungsgrundlage aufrunden", summe)
        ausgleich("Aufrundung der Bemessungsgrundlage", summe, gerundet)
        summe = gerundet
    rabatt_key = None
    rabatt_name = ""
    if modul in ABSCHLUESSE and zusatz["fibu"]:
        rabatt_key, rabatt_name = f"{modul}.fibu", "Rabatt für Buchführung"
    if modul == FIBU and zusatz["rabatt"]:
        rabatt_key, rabatt_name = "fibu.rabatt", "Gründungsrabatt"
    if rabatt_key:
        rabatt = runden(f"{rabatt_name} · Aufrundung", prozent(rabatt_name, rabatt_key, summe, vorzeichen=-1))
        position(rabatt_name, rabatt)
        summe = spur("Summe nach Rabatt", f"{z(summe)} + ({z(rabatt)})", summe + rabatt)
    ziel = summe
    if modul == LOHN:
        ziel = mindestwert("Mindesthonorar", runden("Summe aufrunden", summe), minimum, minimum_key)
    ausgleich("Mindesthonorar / Aufrundung", summe, ziel)
    if korrektur:
        position(korrektur_name, korrektur)
    korrigiert = spur("Summe nach Korrektur", f"{z(ziel)} + ({z(korrektur)})",
                      ziel + korrektur, f"Eingabe · {korrektur_name}")
    endsumme = korrigiert
    if modul != LOHN:
        endsumme = mindestwert("Mindesthonorar", runden("Endsumme aufrunden", korrigiert), minimum, minimum_key)
        ausgleich("Mindesthonorar / Aufrundung", korrigiert, endsumme)
    if endsumme < 0:
        raise ValueError("Die Korrektur führt zu einem negativen Honorar.")
    e.netto = spur("Nettohonorar", f"{z(endsumme)} kaufmännisch auf Cent runden", cent(endsumme))
    if modul in ABSCHLUESSE:
        raten = preise["abschluss.monatsraten"]
        ungerundet = spur("Monatsbetrag vor Rundung", f"{z(e.netto)} ÷ {z(raten)}",
                          e.netto / raten, quelle("abschluss.monatsraten"))
        e.monat = runden("Monatsbetrag netto", ungerundet)
    return fertig(steuerfrei)
