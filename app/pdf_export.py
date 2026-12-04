"""Erstellt die Honorarübersicht als A4-PDF."""

from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from pathlib import Path
import reportlab

from rechner import euro

DUNKEL = colors.HexColor("#143039")
AKZENT = colors.HexColor("#0c665d")
GRAU = colors.HexColor("#476069")
LINIE = colors.HexColor("#dce6e6")
HELL = colors.HexColor("#edf7f4")
SCHRIFTEN = Path(reportlab.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("Vera", str(SCHRIFTEN / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("VeraBold", str(SCHRIFTEN / "VeraBd.ttf")))

def pdf_erstellen(ergebnis, mandant, *, rechenweg=False):
    puffer = BytesIO()
    doc = SimpleDocTemplate(puffer, pagesize=(595.28, 841.89), leftMargin=48,
                            rightMargin=48, topMargin=46, bottomMargin=57,
                            title=f"Honorarkalkulation – {ergebnis.modul}", author="Honorarrechner")
    normal = ParagraphStyle("Normal", fontName="Vera", fontSize=9, leading=14, textColor=DUNKEL)
    klein = ParagraphStyle("Klein", parent=normal, fontSize=8, leading=12, textColor=GRAU)
    rechter_rand = ParagraphStyle("Betrag", parent=normal, alignment=2)
    betont = ParagraphStyle("Summe", parent=rechter_rand, fontName="VeraBold", textColor=AKZENT)
    heading = ParagraphStyle("Titel", parent=normal, fontName="VeraBold",
                             fontSize=27, leading=35, spaceAfter=2)
    abschnitt = ParagraphStyle("Abschnitt", parent=normal, fontName="VeraBold",
                               fontSize=12, leading=16, spaceAfter=7, keepWithNext=True)
    label = ParagraphStyle("Label", parent=normal, fontName="VeraBold", textColor=AKZENT)

    def p(text, stil=normal):
        return Paragraph(escape(str(text)).replace("\n", "<br/>"), stil)

    def tabelle(zeilen, kopf=False, summe=False, details=False):
        wertstil = normal if details else rechter_rand
        werte = [[p(links, label if kopf and i == 0 else normal),
                  p(rechts, betont if summe and i == len(zeilen) - 1 else wertstil)]
                 for i, (links, rechts) in enumerate(zeilen)]
        t = Table(werte, colWidths=(165, 334) if details else (305, 194),
                  repeatRows=int(kopf), hAlign="LEFT", splitInRow=int(details))
        regeln = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4 if details else 6),
            ("TOPPADDING", (0, 0), (-1, -1), 4 if details else 6),
            ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, colors.HexColor("#f5f8f8")]),
        ]
        if kopf:
            regeln.append(("LINEBELOW", (0, 0), (-1, 0), .6, LINIE))
        if summe:
            regeln.append(("BACKGROUND", (0, -1), (-1, -1), HELL))
        t.setStyle(TableStyle(regeln))
        return t

    heute = date.today().strftime("%d.%m.%Y")
    inhalt = [
        p("HONORARÜBERSICHT", label), Spacer(1, 6), p("Honorarkalkulation", heading),
        p(f"{ergebnis.modul} · {ergebnis.zeitraum}"), Spacer(1, 8),
        p(f"Erstellt am {heute}", klein),
    ]
    daten = [eintrag for eintrag in mandant if eintrag[1]]
    if daten:
        inhalt += [Spacer(1, 17), p("Mandatsdaten", abschnitt), tabelle(daten)]
    inhalt += [Spacer(1, 17), p("Berechnungsgrundlage", abschnitt), tabelle(ergebnis.eingaben)]
    if ergebnis.positionen:
        titel = "Tarifangaben" if ergebnis.zeitraum == "pro Auftrag" else "Positionen"
        inhalt += [Spacer(1, 17), p(titel, abschnitt),
                   tabelle([("Leistung", "Netto")] + [(k, euro(v)) for k, v in ergebnis.positionen], kopf=True)]
    inhalt += [Spacer(1, 17), p(f"Honorar {ergebnis.zeitraum}", abschnitt),
               tabelle(ergebnis.zeilen(), summe=True)]
    if ergebnis.monat is not None:
        monat_brutto = ergebnis.monat + ergebnis.steuer_auf(ergebnis.monat)
        inhalt += [Spacer(1, 9), p(f"Gerundeter Monatsbetrag · {euro(ergebnis.monat)} netto · {euro(monat_brutto)} brutto", klein)]
    if rechenweg:
        zeilen = [(name, f"{formel}\nQuelle: {quelle}" if quelle else formel)
                  for name, formel, quelle in ergebnis.rechenweg]
        inhalt += [Spacer(1, 17), p("Rechenweg", abschnitt),
                   p("Beträge in EUR, sofern keine andere Einheit angegeben ist. Die Tarifwerte stammen aus dem aktiven Preisprofil.", klein),
                   Spacer(1, 6), tabelle([("Schritt", "Berechnung und Herkunft")] + zeilen, kopf=True, details=True)]

    def fuss(canvas, dokument):
        canvas.setStrokeColor(LINIE)
        canvas.line(48, 42, 547, 42)
        canvas.setFillColor(GRAU)
        canvas.setFont("Vera", 8)
        canvas.drawString(48, 27, "Honorarkalkulation")
        canvas.drawRightString(547, 27, f"Seite {dokument.page}")

    doc.build(inhalt, onFirstPage=fuss, onLaterPages=fuss)
    return puffer.getvalue()
