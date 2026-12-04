"""Erstellt eine eigenständige HTML-Datei mit der Honorarkalkulation."""

from datetime import date
from html import escape

from rechner import cent, euro


def _tabelle(titel, zeilen):
    zeilen_html = "".join(
        f'<tr><th scope="row">{escape(name)}</th><td>{escape(wert)}</td></tr>'
        for name, wert in zeilen
    )
    return f"<section><h2>{escape(titel)}</h2><table><tbody>{zeilen_html}</tbody></table></section>"


def html_erstellen(ergebnis, mandant):
    abschnitte = []
    daten = [eintrag for eintrag in mandant if eintrag[1]]
    if daten:
        abschnitte.append(_tabelle("Mandatsdaten", daten))
    abschnitte.append(_tabelle("Berechnungsgrundlage", ergebnis.eingaben))
    if ergebnis.positionen:
        titel = "Tarifangaben" if ergebnis.zeitraum == "pro Auftrag" else "Positionen"
        abschnitte.append(_tabelle(titel, [(name, euro(wert)) for name, wert in ergebnis.positionen]))
    abschnitte.append(_tabelle(f"Honorar {ergebnis.zeitraum}", ergebnis.zeilen()))
    if ergebnis.monat is not None:
        brutto = ergebnis.monat + cent(ergebnis.monat * ergebnis.ust_satz / 100)
        abschnitte.append(
            f"<p>Gerundeter Monatsbetrag · {euro(ergebnis.monat)} netto · {euro(brutto)} brutto</p>"
        )

    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Honorarkalkulation – {escape(ergebnis.modul)}</title>
  <style>
    body {{ margin: 0; color: #143039; background: #f5f8f8; font: 1rem/1.5 system-ui, sans-serif; }}
    main {{ max-width: 46rem; margin: 0 auto; padding: clamp(1rem, 5vw, 3rem); background: white; }}
    h1, h2 {{ line-height: 1.15; }}
    h1 {{ font-size: clamp(1.75rem, 5vw, 2.5rem); margin-block: 0 .4rem; }}
    h2 {{ font-size: 1.1rem; margin-block: 1.5rem .5rem; }}
    header p {{ margin: .25rem 0; }}
    table {{ width: 100%; table-layout: fixed; border-collapse: collapse; }}
    th, td {{ padding: .5rem .625rem; vertical-align: top; overflow-wrap: anywhere; }}
    th {{ width: 55%; text-align: left; font-weight: normal; }}
    td {{ text-align: right; }}
    tr:nth-child(odd) {{ background: #f5f8f8; }}
    section:last-of-type tr:last-child {{ background: #edf7f4; font-weight: bold; }}
    section:last-of-type tr:last-child th {{ font-weight: inherit; }}
    @media print {{
      body {{ background: white; }}
      main {{ padding: 0; }}
      h2 {{ break-after: avoid; }}
      tr {{ break-inside: avoid; }}
    }}
  </style>
</head>
<body>
<main>
  <header>
    <h1>Honorarkalkulation</h1>
    <p>{escape(ergebnis.modul)} · {escape(ergebnis.zeitraum)}</p>
    <p>Erstellt am {date.today():%d.%m.%Y}</p>
  </header>
  {"".join(abschnitte)}
</main>
</body>
</html>
""".encode("utf-8")
