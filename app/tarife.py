"""Initialdaten aus der öffentlichen PBS-Kalkulation, Stand 03.12.2026."""

import csv
from bisect import bisect_left
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

D = Decimal
NICHTS = "Keine"
EINKOMMEN = "Einkommensteuer"
FESTSTELLUNG = "Feststellung von Überschusseinkünften"
ABSCHLUESSE = {
    "Einnahmen-Überschussrechnung": ("3.025", 500),
    "Bilanz · Einzelunternehmen": ("5.082", 900),
    "Bilanz · GmbH": ("5.929", 1200),
    "Bilanz · GmbH & Co. KG": ("6.292", 1500),
    "Bilanz · Personengesellschaft": ("5.082", 1500),
}
LOHN = "Lohnbuchhaltung"
FIBU = "Finanzbuchhaltung"
BERATUNG = "Beratung"
MODULE = (EINKOMMEN, *ABSCHLUESSE, FESTSTELLUNG, LOHN, FIBU, BERATUNG)
FRISTEN = (NICHTS, "Innerhalb eines Monats", "Innerhalb von zwei Monaten")
TAKTE = ("Monatlich", "14-tägig", "Wöchentlich")
BERATUNGEN = {
    "Rechtsformberatung": ("Minuten", 50, 50, 750),
    "Internationales Steuerrecht · Unternehmen": ("Minuten", 70, 70, 2000),
    "Internationales Steuerrecht · Privatperson": ("Minuten", 70, 70, 1000),
    "Businessplan": ("Geplanter Jahresumsatz", 1, 2.5, 2000),
    "Finanzierung": ("Darlehenssumme", .25, 1.5, 1250),
    "Unternehmensberatung": ("Jahresumsatz", .5, 1.5, 2500),
    "Umstrukturierung": ("Jahresumsatz", .5, 1.5, 2500),
    "Unternehmenskauf oder -verkauf": ("Kaufpreis", .5, 2, 3500),
    "Immobilienrentabilität": ("Immobilienwert", .5, 1, 1000),
    "Erbschaftsteuerberatung": ("Vermögenswert", .5, 1, 1500),
}

@dataclass(frozen=True)
class Preis:
    gruppe: str
    name: str
    wert: Decimal
    einheit: str

PREISE = {}
TABELLEN = {}
OPTIONEN = {}

def preis(key, gruppe, name, wert, einheit="€"):
    PREISE[key] = Preis(gruppe, name, D(str(wert)), einheit)
    return key

def staffel(key, gruppe, stufen, beschriftung="Bis", einheit="€"):
    grenzen, schluessel = [], []
    for grenze, wert in stufen:
        grenzen.append(grenze)
        name = f"{beschriftung} {grenze:,}".replace(",", ".")
        schluessel.append(preis(f"{key}.{grenze}", gruppe, name, wert, einheit))
    TABELLEN[key] = (grenzen, schluessel)

def tarifstufe(key, wert):
    grenzen, schluessel = TABELLEN[key]
    index = bisect_left(grenzen, wert)
    if index == len(grenzen):
        raise ValueError(f"Oberhalb der höchsten Tarifstufe ({grenzen[-1]:,}). Individuelles Honorar erforderlich.".replace(",", "."))
    return schluessel[index]

with Path(__file__).with_name("tarife.csv").open(encoding="utf-8", newline="") as datei:
    zeilen = list(csv.DictReader(datei))
for key, name in (("einkommen", "Einkommensteuer · Gebührentabelle"),
                  ("abschluss", "Jahresabschluss · Gebührentabelle"),
                  ("buchfuehrung", "Finanzbuchhaltung · Gebührentabelle")):
    staffel(key, name, [(int(z["Obergrenze"]), z["Tabellenbetrag"])
                        for z in zeilen if z["Tarif"] == key])

preis("ust", "Allgemein", "Umsatzsteuer", 19, "%")
preis("rundung", "Allgemein", "Aufrundung auf volle Euro-Schritte", 10)
preis("abschluss.gewicht_bilanzsumme", "Jahresabschluss · Gegenstandswert", "Gewicht der Bilanzsumme", 1, "×")
preis("abschluss.gewicht_umsatz", "Jahresabschluss · Gegenstandswert", "Gewicht des Jahresumsatzes", 1, "×")
preis("abschluss.monatsraten", "Jahresabschluss · Gegenstandswert", "Monatsraten je Jahreshonorar", 12, "Raten")
preis("beratung.minuten", BERATUNG, "Minuten je Abrechnungseinheit", 15, "Min.")
for key, gruppe, minimum, regulär, international in (
    ("est", EINKOMMEN, 250, 18, 24), ("fest", FESTSTELLUNG, 0, 20, 27),
):
    preis(f"{key}.grundminimum", gruppe, "Mindestpreis Grundpaket", minimum)
    preis(f"{key}.minimum", gruppe, "Mindesthonorar", 400)
    preis(f"{key}.normal", gruppe, "Anteil Tabellengebühr · Inland", regulär, "%")
    preis(f"{key}.international", gruppe, "Anteil Tabellengebühr · international", international, "%")
preis("fibu.grundminimum", FIBU, "Mindestpreis Grundpaket", 210)
preis("fibu.anteil", FIBU, "Anteil Tabellengebühr", 90.75, "%")
preis("fibu.rabatt", FIBU, "Gründungsrabatt", 10, "%")
preis("lohn.minimum", LOHN, "Mindesthonorar bei ausschließlicher Lohnbuchhaltung", 120)
staffel("lohn", "Lohn · Gebühr je Beschäftigtem", [(5, 22), (10, 21), (15, 20), (20, 19), (50, 18), (100, 17), (1_000_000, 15)], "Bis Beschäftigte")

GRENZEN_N = (30000, 60000, 90000, 120000, 150000, 180000, 210000, 300000,
             350000, 400000, 500000, 750000, 1000000, 2000000)
for key, name, werte in (
    ("spezial", "Spezialbereich", (99.825, 133.1, 166.375, 199.65, 232.925, 266.2, 299.475, 332.75, 465.85, 532.4, 665.5, 798.6, 1064.8, 1331)),
    ("n1", "Anlage N · 1 Inland", (90.75, 121, 151.25, 181.5, 211.75, 242, 272.25, 302.5, 423.5, 484, 605, 726, 968, 1210)),
    ("n2", "Anlage N · 2 Inland", (136.13, 181.5, 226.88, 272.25, 317.02, 363, 408.375, 453.75, 635.25, 726, 907.5, 1098, 1452, 1815)),
    ("intl1", "Anlage N · 1 international", (123.75, 165, 206.25, 247.5, 288.2, 330, 371.25, 412.5, 577.5, 660, 825, 990, 1320, 1650)),
    ("intl2", "Anlage N · 2 international", (165, 220, 275, 330, 385, 440, 495, 550, 770, 880, 1100, 1320, 1760, 2200)),
):
    staffel(f"est.{key}", f"Einkommensteuer · {name}", zip(GRENZEN_N, werte))

for key, name, stufen in (
    ("aag", "AAG-Anträge", [(10, 1.5), (25, 1), (1_000_000, .5)]),
    ("anmeldung", "An- und Abmeldungen", [(10, 3.5), (15, 2.5), (20, 2), (30, 1.5), (1_000_000, 1)]),
    ("bg", "Meldung Berufsgenossenschaft", [(5, 6.5), (10, 3), (15, 1), (1_000_000, .5)]),
):
    staffel(f"lohn.{key}", f"Lohn · {name}", stufen, "Bis Beschäftigte")

@dataclass(frozen=True)
class Option:
    key: str
    name: str
    auswahl: tuple = ()
    preis: str = ""
    art: str = "fix"

def optionen(modul):
    felder = []
    OPTIONEN[modul] = felder

    def feld(key, name, betrag=None, *, art="fix", auswahl=()):
        einheit = "%" if art in {"grundpreis", "tabelle"} else "€"
        schluessel = f"{modul}.{key}"
        if isinstance(betrag, tuple):
            for index, wert in enumerate(betrag, 1):
                preis(f"{schluessel}.{index}", modul, f"{name} · {auswahl[index]}", wert, einheit)
        elif betrag is not None:
            preis(schluessel, modul, name, betrag, einheit)
        felder.append(Option(key, name, auswahl, schluessel, art))
    return feld

def anzahl(maximum):
    return (NICHTS, *(str(i) for i in range(1, maximum + 1)))

for modul in (EINKOMMEN, FESTSTELLUNG):
    f = optionen(modul)
    est = modul == EINKOMMEN
    f("international", "Internationales Mandat", art="parameter")
    if est:
        f("u", "Anlage U · Unterhalt", 181.5)
        f("wa", "Anlage WA-ESt", 220)
        f("spezial", "Spezialbereich (z. B. Luftfahrt oder Expats)", art="est_staffel")
        f("n", "Anlage N · Arbeitseinkünfte", art="est_n", auswahl=anzahl(2))
        f("naus", "Anlage N-AUS", 220)
        f("dhf", "Anlage N-DHF · Doppelte Haushaltsführung", 100)
        f("r", "Anlage R · Renten", 100, art="anzahl", auswahl=anzahl(2))
    f("v", "Anlage V · Vermietung", 250 if est else 275, art="anzahl", auswahl=anzahl(10))
    f("einheiten", "Weitere vermietete Einheiten", 50 if est else 55, art="anzahl", auswahl=anzahl(20))
    f("anschaffung", "Ermittlung der Anschaffungs-/Herstellungskosten", 250 if est else 275, art="anzahl", auswahl=anzahl(10))
    f("kap", "Anlage KAP · Individueller Preis", art="betrag")
    if est:
        f("aus", "Anlage AUS", 200)
    f("sonstiges", "Weitere Leistungen · Individueller Preis", art="betrag")
    f("frist", "Dringliche Fertigstellung", (250, 150) if est else (275, 165), auswahl=FRISTEN)
    f("bescheid", "Bescheidprüfung", 60 if est else 80)
    f("drittland", "Ohne Umsatzsteuer (Drittland)", art="parameter")

for i, (modul, (faktor, minimum)) in enumerate(ABSCHLUESSE.items()):
    preis(f"{modul}.faktor", modul, "Multiplikator der Tabellengebühr", faktor, "×")
    preis(f"{modul}.minimum", modul, "Mindesthonorar", minimum)
    preis(f"{modul}.fibu", modul, "Rabatt bei Finanzbuchhaltung durch die Kanzlei", 10, "%")
    preis(f"{modul}.berichtminimum", modul, "Mindestpreis Erläuterungsbericht", 400)
    f = optionen(modul)
    f("exemplare", "Gebundene Exemplare", (150, 200, 250, 300, 350), auswahl=anzahl(5))
    if i >= 2:
        f("steuerbilanz", "Steuerbilanz", 18.15, art="grundpreis")
    f("gespraech", "Abschlussgespräch", 181.5)
    if i in (2, 3):
        f("offenlegung", "Offenlegung oder Hinterlegung", 181.5)
    if i == 0:
        f("gewerbe", "Gewerbesteuererklärung", 24.2, art="grundpreis")
    else:
        f("analyse", "Bilanzanalyse und Präsentation", 302.5)
    f("vergleich", "Branchenvergleich", 242)
    if i <= 1:
        f("feststellung", "Feststellungserklärung", 30.25 if i == 0 else 24.2, art="grundpreis")
    f("bericht", "Erläuterungsbericht", 24.2, art="grundpreis")
    if i > 0:
        f("plausibel", "Plausibilitätsbeurteilung", 24.2, art="grundpreis")
    if i >= 3:
        f("konten", "Kapitalkontenentwicklung", (181.5, 302.5, 484), auswahl=(NICHTS, "2-Konten-Modell", "3-Konten-Modell", "4-Konten-Modell"))
        f("sonderbilanz", "Sonderbilanzen", 363, art="anzahl", auswahl=anzahl(10))
        f("ergaenzung", "Ergänzungsbilanzen", 363, art="anzahl", auswahl=anzahl(10))
    frist = (145.2, 96.8) if i >= 2 else (121, 84.7)
    f("frist", "Dringliche Fertigstellung", frist, art="tabelle", auswahl=FRISTEN)
    f("fibu", "Rabatt bei Buchführung durch dieselbe Kanzlei", art="parameter")

f = optionen(LOHN)
f("nur_lohn", "Ausschließlich Lohnbuchhaltung", art="parameter")
f("aag", "AAG-Anträge", art="lohn_staffel")
f("anmeldung", "An- und Abmeldungen", art="lohn_staffel")
f("online", "Arbeitnehmer online", .5)
f("vorerfassung", "Ohne Lohnvorerfassung", 1.5)
f("probe", "Probeabrechnungen", 1)
f("bg", "Meldung Berufsgenossenschaft", art="lohn_staffel")
f("bau", "Baulohn", 7.5)
f("urlaub", "Urlaubsstatistik", 2)

f = optionen(FIBU)
preis("fibu.takt0", FIBU, "Buchungsrhythmus · Monatlich", 0)
f("takt", "Buchungsrhythmus", (60.5, 121), auswahl=TAKTE)
for key, name, wert in (
    ("it", "IT- und Servicepauschale", 40), ("support", "Telefon- und E-Mail-Support", 60.5),
    ("bargeld", "Bargeldintensive Buchführung", 150), ("oss", "OSS-Erklärung", 100),
    ("herbst", "Herbstgespräch", 18.15), ("quartal", "Quartalsgespräche", 72.6),
    ("sollist", "Soll-Ist-Vergleich", 12.1), ("report", "Controlling-Bericht", 18.15),
    ("abholung", "Abhol- und Zustellservice", 36.3),
):
    f(key, name, wert)
f("frist", "Ohne Dauerfristverlängerung", 12.1, art="grundpreis")
f("scan", "Scanservice", (33, 66, 99), auswahl=(NICHTS, "Bis 75 Belege", "76 bis 150 Belege", "Ab 151 Belegen"))
for key, name in (("zahlung", "Zahlungsverkehr"), ("mahnung", "Mahnwesen")):
    f(key, name, (60.5, 90.75, 121), auswahl=(NICHTS, *TAKTE))
f("rabatt", "Gründungsrabatt", art="parameter")

for name, (basis, niedrig, hoch, minimum) in BERATUNGEN.items():
    einheit = "€ / Einheit" if basis == "Minuten" else "%"
    preis(f"{name}.niedrig", BERATUNG, f"{name} · Unterer Satz", niedrig, einheit)
    preis(f"{name}.hoch", BERATUNG, f"{name} · Oberer Satz", hoch, einheit)
    preis(f"{name}.minimum", BERATUNG, f"{name} · Mindesthonorar", minimum)
