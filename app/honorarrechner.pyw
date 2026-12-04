"""Lokale Desktop-Oberfläche für Honorarkalkulationen."""

import sys
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, font, messagebox, ttk

from html_export import html_erstellen
from pdf_export import pdf_erstellen
from rechner import (
    atomar_schreiben, berechnen, cent, deutsch, euro, preisdifferenzen,
    profil_lesen, profil_pfad, profil_schreiben, standardpreise, zahl,
)
from tarife import ABSCHLUESSE, BERATUNG, BERATUNGEN, EINKOMMEN, FESTSTELLUNG, LOHN, MODULE, OPTIONEN, PREISE

HINTERGRUND = "#eef4f3"
WEISS = "#ffffff"
DUNKEL = "#15313b"
AKZENT = "#08675f"
GRAU = "#47616a"
LINIE = "#d3e2e0"

def preis_text(wert):
    text = deutsch(wert, 6)
    ganz, rest = text.split(",")
    return ganz + "," + rest.rstrip("0").ljust(2, "0")

class App:
    def __init__(self, root):
        self.root = root
        self.root.title("Honorarrechner")
        self.logo = tk.PhotoImage(master=root, file=str(Path(__file__).with_name("logo.png")))
        self.root.iconphoto(True, self.logo)
        self.root.geometry("1120x790")
        self.root.minsize(890, 625)
        self.root.configure(bg=HINTERGRUND)
        familien = set(font.families(root))
        bevorzugt = ("Segoe UI", "Arial") if sys.platform == "win32" else ("Helvetica Neue", "Helvetica") if sys.platform == "darwin" else ("DejaVu Sans", "Liberation Sans")
        self.schrifttyp = next((name for name in bevorzugt if name in familien), font.nametofont("TkDefaultFont").actual("family"))
        self.preise = standardpreise()
        self.profil = profil_pfad()
        self.eingaben = {}
        self.zusatz = {}
        self.entwurf = {}
        self.aktuelle_form = None
        self.aktualisierung = None
        self.fokus_preis = None
        self.status = tk.StringVar()
        try:
            if self.profil.exists():
                self.preise = profil_lesen(self.profil)
        except (OSError, ValueError) as fehler:
            self.status.set(f"Das lokale Preisprofil konnte nicht geladen werden. {fehler}")
        self.stile()
        kopf = tk.Frame(root, bg=DUNKEL, padx=27, pady=16)
        kopf.pack(fill="x")
        tk.Label(kopf, image=self.logo, bg=DUNKEL, borderwidth=0).pack(side="left", padx=(0, 12))
        tk.Label(kopf, text="Honorarrechner", font=(self.schrifttyp, 23, "bold"),
                 bg=DUNKEL, fg=WEISS).pack(side="left")
        tk.Label(kopf, text="Version 1.0", font=(self.schrifttyp, 10),
                 bg=DUNKEL, fg=WEISS).pack(side="right")
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(expand=True, fill="both", padx=22, pady=(17, 7))
        self.rechner_tab = ttk.Frame(self.tabs, padding=14)
        self.optionen_tab = ttk.Frame(self.tabs, padding=14)
        self.tabs.add(self.rechner_tab, text="  Kalkulation  ")
        self.tabs.add(self.optionen_tab, text="  Optionen  ")
        ttk.Label(root, textvariable=self.status, style="Hinweis.TLabel", wraplength=825).pack(fill="x", padx=26, pady=(2, 10))
        self.rechner_ansicht()
        self.optionen_ansicht()
        root.bind("<Control-s>", lambda _event: self.aktion_speichern())
        root.bind("<Command-s>", lambda _event: self.aktion_speichern())

    def stile(self):
        stil = ttk.Style(self.root)
        stil.theme_use("clam")
        stil.configure(".", font=(self.schrifttyp, 10), foreground=DUNKEL,
                       background=HINTERGRUND, troughcolor=HINTERGRUND, bordercolor=LINIE)
        stil.configure("TNotebook", borderwidth=0)
        stil.configure("TNotebook.Tab", padding=(14, 7), background="#e1ecea")
        stil.map("TNotebook.Tab", padding=[("selected", (22, 11))],
                 background=[("selected", WEISS)], foreground=[("selected", AKZENT)])
        stil.configure("Karte.TFrame", background=WEISS)
        stil.configure("Karte.TLabel", background=WEISS)
        stil.configure("Karte.TCheckbutton", background=WEISS, padding=(0, 3))
        stil.configure("Titel.TLabel", font=(self.schrifttyp, 14, "bold"), background=WEISS)
        stil.configure("Hinweis.TLabel", foreground=GRAU)
        stil.configure("TButton", padding=(10, 7), background=WEISS)
        stil.map("TButton", background=[("active", "#dcefeb")])
        stil.configure("Akzent.TButton", background=AKZENT, foreground=WEISS)
        stil.map("Akzent.TButton", background=[("active", "#0c8074"), ("disabled", LINIE)])
        stil.configure("TEntry", padding=4)
        stil.configure("TCombobox", padding=4)
        stil.map("TCombobox", fieldbackground=[("readonly", WEISS)], selectforeground=[("readonly", DUNKEL)],
                 selectbackground=[("readonly", WEISS)])
        stil.configure("Treeview", background=WEISS, fieldbackground=WEISS, rowheight=27, borderwidth=1)
        stil.configure("Treeview.Heading", padding=(8, 6), font=(self.schrifttyp, 10, "bold"))
        stil.map("Treeview", background=[("selected", "#cfe9e2")], foreground=[("selected", DUNKEL)])

    def rechner_ansicht(self):
        self.rechner_tab.columnconfigure(0, weight=3, uniform="teile")
        self.rechner_tab.columnconfigure(1, weight=2, uniform="teile")
        self.rechner_tab.rowconfigure(0, weight=1)
        links = ttk.Frame(self.rechner_tab, style="Karte.TFrame", padding=15)
        links.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        links.columnconfigure(0, weight=1)
        links.rowconfigure(2, weight=1)
        ttk.Label(links, text="Leistung und Angaben", style="Titel.TLabel").grid(sticky="w", pady=(0, 8))
        self.modul = tk.StringVar(value=EINKOMMEN)
        modulwahl = ttk.Combobox(links, textvariable=self.modul, values=MODULE, state="readonly")
        modulwahl.grid(sticky="ew", pady=(0, 10))
        modulwahl.bind("<<ComboboxSelected>>", self.form_aufbauen)
        bereich = ttk.Frame(links, style="Karte.TFrame")
        bereich.grid(sticky="nsew")
        self.canvas = tk.Canvas(bereich, borderwidth=0, highlightthickness=0, bg=WEISS)
        scrollbar = ttk.Scrollbar(bereich, orient="vertical", command=self.canvas.yview)
        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.form = ttk.Frame(self.canvas, style="Karte.TFrame", padding=(0, 0, 9, 0))
        fenster = self.canvas.create_window((0, 0), window=self.form, anchor="nw")
        self.form.columnconfigure(0, weight=1)
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(fenster, width=event.width))
        self.form.bind("<Configure>", lambda _event: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.root.bind_all("<MouseWheel>", self.form_scroll)
        self.root.bind_all("<Button-4>", self.form_scroll)
        self.root.bind_all("<Button-5>", self.form_scroll)

        rechts = ttk.Frame(self.rechner_tab, style="Karte.TFrame", padding=16)
        rechts.grid(row=0, column=1, sticky="nsew")
        rechts.columnconfigure(0, weight=1)
        rechts.rowconfigure(2, weight=1)
        self.ergebnis_titel = ttk.Label(rechts, text="Honorar", style="Titel.TLabel")
        self.ergebnis_titel.grid(sticky="w", pady=(0, 8))
        self.summe = tk.Label(rechts, text="-", bg="#e4f3ef", fg=AKZENT, justify="left",
                              anchor="w", padx=13, pady=10, font=(self.schrifttyp, 12, "bold"))
        self.summe.grid(sticky="ew", pady=(0, 12))
        details = ttk.Frame(rechts, style="Karte.TFrame")
        details.grid(sticky="nsew")
        bar = ttk.Scrollbar(details)
        bar.pack(side="right", fill="y")
        self.details = tk.Text(details, wrap="word", height=5, width=25, relief="flat",
                               borderwidth=0, highlightthickness=0, bg=WEISS, fg=DUNKEL,
                               font=(self.schrifttyp, 10), yscrollcommand=bar.set)
        bar.configure(command=self.details.yview)
        self.details.pack(side="left", expand=True, fill="both")
        self.details.configure(state="disabled")
        knoepfe = ttk.Frame(rechts, style="Karte.TFrame")
        knoepfe.grid(sticky="ew", pady=(12, 0))
        pdf = ttk.Button(knoepfe, text="PDF speichern...", style="Akzent.TButton",
                         command=self.pdf_speichern, state="disabled")
        html = ttk.Button(knoepfe, text="HTML speichern...",
                          command=self.html_speichern, state="disabled")
        rechenweg = ttk.Button(knoepfe, text="PDF mit Rechenweg...",
                               command=self.rechenweg_speichern, state="disabled")
        knoepfe.columnconfigure(0, weight=1)
        pdf.grid(row=0, column=1, padx=(0, 8))
        html.grid(row=0, column=2)
        rechenweg.grid(row=1, column=1, columnspan=2, sticky="e", pady=(8, 0))
        self.export_buttons = pdf, html, rechenweg
        self.form_aufbauen()

    def form_scroll(self, event):
        widget = self.root.winfo_containing(event.x_root, event.y_root)
        if widget == self.canvas or str(widget).startswith(str(self.form) + ".") or widget == self.form:
            richtung = -1 if event.num == 4 or event.delta > 0 else 1
            self.canvas.yview_scroll(richtung * 2, "units")

    def feld(self, zeile, name, var, auswahl=()):
        ttk.Label(self.form, text=name, style="Karte.TLabel", wraplength=292).grid(row=zeile, column=0, sticky="w", pady=4, padx=(0, 9))
        if auswahl:
            widget = ttk.Combobox(self.form, textvariable=var, values=auswahl, state="readonly", width=19)
        else:
            widget = ttk.Entry(self.form, textvariable=var, width=19)
        widget.grid(row=zeile, column=1, sticky="ew", pady=4)
        return widget

    def form_aufbauen(self, _event=None):
        modul = self.modul.get()
        if self.aktuelle_form is not None:
            self.entwurf[self.aktuelle_form] = {
                name: var.get() for name, var in (*self.eingaben.items(), *self.zusatz.items())
            }
        self.aktuelle_form = modul
        for widget in self.form.winfo_children():
            widget.destroy()
        self.eingaben = {}
        self.zusatz = {}
        vorlage = self.entwurf.get(modul, {})

        def eintrag(key, name, zeile, start="", auswahl=()):
            var = tk.StringVar(value=vorlage.get(key, start))
            self.eingaben[key] = var
            return self.feld(zeile, name, var, auswahl)

        if modul == BERATUNG:
            beratung = eintrag("beratung", "Beratungsleistung", 0, next(iter(BERATUNGEN)), tuple(BERATUNGEN))
            self.basisnamen = [BERATUNGEN[self.eingaben["beratung"].get()][0]]
            beratung.bind("<<ComboboxSelected>>", self.beratung_geaendert)
            eintrag("basis1", self.basisnamen[0], 1)
        else:
            if modul == LOHN:
                self.basisnamen = ["Beschäftigte"]
            elif modul in (EINKOMMEN, FESTSTELLUNG):
                self.basisnamen = ["Summe der Einnahmen (EUR)"]
            elif modul in ABSCHLUESSE and modul.startswith("Bilanz"):
                self.basisnamen = ["Bilanzsumme (EUR)", "Jahresumsatz (EUR)"]
            else:
                self.basisnamen = ["Jahresumsatz (EUR)"]
            for i, name in enumerate(self.basisnamen, 1):
                eintrag(f"basis{i}", name, i)

        zeile = 2 if len(self.basisnamen) == 1 else 3
        if OPTIONEN.get(modul):
            ttk.Separator(self.form).grid(row=zeile, columnspan=2, sticky="ew", pady=(9, 7))
            zeile += 1
        for option in OPTIONEN.get(modul, []):
            if option.auswahl:
                var = tk.StringVar(value=vorlage.get(option.key, option.auswahl[0]))
                self.feld(zeile, option.name, var, option.auswahl)
            elif option.art == "betrag":
                var = tk.StringVar(value=vorlage.get(option.key, ""))
                self.feld(zeile, f"{option.name} (EUR)", var)
            else:
                var = tk.BooleanVar(value=vorlage.get(option.key, option.key == "nur_lohn"))
                ttk.Checkbutton(self.form, text=option.name, variable=var, style="Karte.TCheckbutton").grid(
                    row=zeile, columnspan=2, sticky="w")
            self.zusatz[option.key] = var
            zeile += 1

        ttk.Separator(self.form).grid(row=zeile, columnspan=2, sticky="ew", pady=(9, 7))
        zeile += 1
        for key, name in (
            ("korrektur", "Manuelle Korrektur (EUR)"),
            ("grund", "Bezeichnung der Korrektur"),
            ("mandant", "Firma / Name (optional)"),
            ("strasse", "Straße und Hausnummer (optional)"),
            ("ort", "PLZ und Ort (optional)"),
            ("jahr", "Leistungsjahr (optional)"),
        ):
            eintrag(key, name, zeile, str(date.today().year) if key == "jahr" else "")
            zeile += 1
        for var in (*self.eingaben.values(), *self.zusatz.values()):
            var.trace_add("write", self.neu_berechnen)
        self.canvas.yview_moveto(0)
        self.neu_berechnen()

    def beratung_geaendert(self, _event):
        self.eingaben["basis1"].set("")
        self.form_aufbauen()

    def neu_berechnen(self, *_args):
        if self.aktualisierung is None:
            self.aktualisierung = self.root.after_idle(self.live_auswerten)

    def live_auswerten(self):
        self.aktualisierung = None
        self.auswerten()

    def detail_text(self, text):
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", text.replace("€", "EUR"))
        self.details.configure(state="disabled")

    def auswerten(self):
        modul = self.modul.get()
        basis = []
        zusatz = {}
        try:
            for i, name in enumerate(self.basisnamen, 1):
                eingabe = self.eingaben[f"basis{i}"].get()
                if not eingabe.strip():
                    raise ValueError(f"{name}: Bitte einen Wert eingeben.")
                wert = zahl(eingabe, name)
                if (modul == LOHN or name == "Minuten") and (wert < 1 or wert % 1):
                    raise ValueError(f"{name}: Bitte eine positive ganze Zahl eingeben.")
                basis.append(cent(wert))
            for option in OPTIONEN.get(modul, ()):
                wert = self.zusatz[option.key].get()
                if option.auswahl:
                    wert = option.auswahl.index(wert)
                elif option.art == "betrag":
                    wert = cent(zahl(wert, option.name, optional=True))
                zusatz[option.key] = wert
            korrektur = cent(zahl(self.eingaben["korrektur"].get(), "Manuelle Korrektur", optional=True, negativ=True))
            beratung = self.eingaben["beratung"].get() if modul == BERATUNG else None
            ergebnis = berechnen(modul, basis, zusatz, korrektur, self.eingaben["grund"].get().strip(),
                                 self.preise, beratung)
        except ValueError as fehler:
            self.ergebnis_titel.configure(text="Honorar")
            self.summe.configure(text="-")
            self.detail_text(str(fehler))
            for button in self.export_buttons:
                button.state(["disabled"])
            return None
        self.ergebnis_titel.configure(text=f"Honorar {ergebnis.zeitraum}")
        self.summe.configure(text="\n".join(f"{name}  {wert.replace('€', 'EUR')}" for name, wert in ergebnis.zeilen()))
        info = [f"{name}\n{euro(wert)}" for name, wert in ergebnis.positionen]
        if ergebnis.monat is not None:
            info.append(f"Gerundeter Monatsbetrag\n{euro(ergebnis.monat)} netto")
        self.detail_text("\n\n".join(info))
        for button in self.export_buttons:
            button.state(["!disabled"])
        return ergebnis

    def pdf_speichern(self):
        self.kalkulation_speichern("PDF", pdf_erstellen)

    def html_speichern(self):
        self.kalkulation_speichern("HTML", html_erstellen)

    def rechenweg_speichern(self):
        self.kalkulation_speichern("PDF", lambda ergebnis, mandant: pdf_erstellen(ergebnis, mandant, rechenweg=True),
                                   dateiname="Honorarkalkulation-Rechenweg")

    def kalkulation_speichern(self, formatname, erstellen, dateiname="Honorarkalkulation"):
        ergebnis = self.auswerten()
        if ergebnis is None:
            return
        endung = "." + formatname.lower()
        ziel = filedialog.asksaveasfilename(parent=self.root, title="Honorarkalkulation speichern",
                                            initialfile=f"{dateiname}-{date.today().isoformat()}{endung}",
                                            defaultextension=endung,
                                            filetypes=[(f"{formatname}-Dokument", f"*{endung}")])
        if not ziel:
            return
        mandant = [(name, self.eingaben[key].get().strip()) for key, name in
                   (("mandant", "Firma / Name"), ("strasse", "Straße"), ("ort", "PLZ und Ort"), ("jahr", "Leistungsjahr"))]
        try:
            atomar_schreiben(Path(ziel), erstellen(ergebnis, mandant))
        except (OSError, ValueError) as fehler:
            messagebox.showerror(f"{formatname} speichern", str(fehler), parent=self.root)
            return
        self.status.set(f"{formatname} gespeichert · {ziel}")

    def optionen_ansicht(self):
        seite = self.optionen_tab
        seite.columnconfigure(0, weight=1)
        seite.rowconfigure(2, weight=1)
        filterleiste = ttk.Frame(seite)
        filterleiste.grid(sticky="ew", pady=(0, 10))
        ttk.Label(filterleiste, text="Tarifbereich").pack(side="left", padx=(0, 8))
        gruppen = tuple(dict.fromkeys(definition.gruppe for definition in PREISE.values()))
        self.gruppe = tk.StringVar(value="Alle Bereiche")
        ttk.Combobox(filterleiste, textvariable=self.gruppe, state="readonly",
                     values=("Alle Bereiche", *gruppen), width=34).pack(side="left", padx=(0, 14))
        ttk.Label(filterleiste, text="Suchen").pack(side="left", padx=(0, 7))
        self.suche = tk.StringVar()
        ttk.Entry(filterleiste, textvariable=self.suche).pack(side="left", fill="x", expand=True, padx=(0, 12))
        self.nur_geaendert = tk.BooleanVar()
        ttk.Checkbutton(filterleiste, text="Nur geänderte", variable=self.nur_geaendert).pack(side="left")
        self.preis_anzahl = ttk.Label(seite, style="Hinweis.TLabel")
        self.preis_anzahl.grid(sticky="w", pady=(0, 5))
        rahmen = ttk.Frame(seite)
        rahmen.grid(sticky="nsew")
        bar = ttk.Scrollbar(rahmen, orient="vertical")
        bar.pack(side="right", fill="y")
        self.liste = ttk.Treeview(rahmen, columns=("gruppe", "name", "wert", "initial"),
                                  show="headings", selectmode="browse", yscrollcommand=bar.set)
        for key, titel, breite in (
            ("gruppe", "Tarifbereich", 275), ("name", "Preis / Staffelgrenze", 310),
            ("wert", "Aktuell", 110), ("initial", "Initialdaten", 110),
        ):
            zahlen = key in ("wert", "initial")
            self.liste.heading(key, text=titel, anchor="e" if zahlen else "w")
            self.liste.column(key, width=breite, minwidth=90 if zahlen else 125,
                              stretch=not zahlen, anchor="e" if zahlen else "w")
        self.liste.tag_configure("geaendert", foreground=AKZENT, background="#eaf7f0")
        self.liste.pack(side="left", expand=True, fill="both")
        bar.configure(command=self.liste.yview)
        self.liste.bind("<<TreeviewSelect>>", self.preis_auswahl)
        self.liste.bind("<Double-1>", lambda _event: self.preis_eingabe.focus_set())
        editor = ttk.Frame(seite)
        editor.grid(sticky="ew", pady=10)
        ttk.Label(editor, text="Neuer Wert").pack(side="left", padx=(0, 8))
        self.preis_eingabe = ttk.Entry(editor, width=17, state="disabled")
        self.preis_eingabe.pack(side="left", padx=(0, 8))
        self.preis_eingabe.bind("<Return>", lambda _event: self.preis_anwenden())
        self.uebernehmen = ttk.Button(editor, text="Preis übernehmen", style="Akzent.TButton",
                                     command=self.preis_anwenden, state="disabled")
        self.uebernehmen.pack(side="left", padx=(0, 8))
        self.einzeln_reset = ttk.Button(editor, text="Ausgewählten Preis zurücksetzen",
                                       command=self.preis_zuruecksetzen, state="disabled")
        self.einzeln_reset.pack(side="left")
        werkzeuge = ttk.Frame(seite)
        werkzeuge.grid(sticky="ew")
        ttk.Button(werkzeuge, text="Preise importieren...", command=self.preise_importieren).pack(side="left", padx=(0, 8))
        ttk.Button(werkzeuge, text="Preise exportieren...", command=self.preise_exportieren).pack(side="left")
        ttk.Button(werkzeuge, text="Initialdaten", command=self.initialdaten_anzeigen).pack(side="right")
        for variable in (self.gruppe, self.suche, self.nur_geaendert):
            variable.trace_add("write", self.preisliste_anzeigen)
        self.preisliste_anzeigen()

    def preisliste_anzeigen(self, *_args):
        auswahl = self.liste.selection()
        y = self.liste.yview()
        self.liste.delete(*self.liste.get_children())
        gruppe = self.gruppe.get()
        suche = self.suche.get().casefold().split()
        geaenderte = preisdifferenzen(self.preise)
        anzahl = 0
        for index, (key, p) in enumerate(PREISE.items()):
            if gruppe != "Alle Bereiche" and p.gruppe != gruppe:
                continue
            if self.nur_geaendert.get() and key not in geaenderte:
                continue
            beschreibung = f"{p.gruppe} {p.name} {key}".casefold()
            if any(wort not in beschreibung for wort in suche):
                continue
            einheit = p.einheit.replace("€", "EUR")
            self.liste.insert("", "end", iid=str(index), values=(
                p.gruppe, p.name, f"{preis_text(self.preise[key])} {einheit}",
                f"{preis_text(p.wert)} {einheit}"), tags=("geaendert",) if key in geaenderte else ())
            anzahl += 1
        if auswahl and self.liste.exists(auswahl[0]):
            self.liste.selection_set(*auswahl)
            self.liste.yview_moveto(y[0])
        self.preis_anzahl.configure(text=f"{anzahl} Preise angezeigt · {len(geaenderte)} geändert")
        self.preis_auswahl()

    def preis_auswahl(self, _event=None):
        auswahl = self.liste.selection()
        self.fokus_preis = tuple(PREISE)[int(auswahl[0])] if auswahl else None
        self.preis_eingabe.configure(state="normal")
        self.preis_eingabe.delete(0, "end")
        if self.fokus_preis:
            self.preis_eingabe.insert(0, preis_text(self.preise[self.fokus_preis]))
            self.uebernehmen.state(["!disabled"])
            self.einzeln_reset.state(["!disabled"] if self.preise[self.fokus_preis] != PREISE[self.fokus_preis].wert else ["disabled"])
        else:
            self.preis_eingabe.configure(state="disabled")
            self.uebernehmen.state(["disabled"])
            self.einzeln_reset.state(["disabled"])

    def preis_anwenden(self):
        if self.fokus_preis is None:
            return
        key = self.fokus_preis
        try:
            wert = zahl(self.preis_eingabe.get(), PREISE[key].name)
            self.preise_speichern({**self.preise, key: wert}, "Preis geändert und lokal gespeichert.")
        except (OSError, ValueError) as fehler:
            messagebox.showerror("Preis übernehmen", str(fehler), parent=self.root)

    def preis_zuruecksetzen(self):
        key = self.fokus_preis
        if key:
            try:
                self.preise_speichern({**self.preise, key: PREISE[key].wert}, "Ausgewählten Preis zurückgesetzt.")
            except (OSError, ValueError) as fehler:
                messagebox.showerror("Preis zurücksetzen", str(fehler), parent=self.root)

    def initialdaten_anzeigen(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Initialdaten")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        inhalt = ttk.Frame(dialog, padding=18)
        inhalt.pack(fill="both", expand=True)
        ttk.Label(inhalt, text="Quelle: PBS-Honorarrechner\nAbgerufen am 03.12.2026\npb-steuern.de/honorarrechner/",
                  justify="left").pack(anchor="w")
        knoepfe = ttk.Frame(inhalt)
        knoepfe.pack(fill="x", pady=(14, 0))
        ttk.Button(knoepfe, text="Initialdaten wiederherstellen",
                   command=lambda: self.initialdaten_wiederherstellen(dialog)).pack(side="left", padx=(0, 8))
        schliessen = ttk.Button(knoepfe, text="Schließen", command=dialog.destroy)
        schliessen.pack(side="right")
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.wait_visibility()
        dialog.grab_set()
        schliessen.focus_set()

    def initialdaten_wiederherstellen(self, dialog):
        if not preisdifferenzen(self.preise):
            self.status.set("Das Preisprofil entspricht bereits dem ursprünglichen Stand.")
            dialog.destroy()
            return
        if messagebox.askyesno("Initialdaten wiederherstellen", "Alle Änderungen am Preisprofil zurücksetzen?",
                               parent=dialog, default=messagebox.NO):
            try:
                self.preise_speichern(standardpreise(), "Preisprofil zurückgesetzt.")
            except (OSError, ValueError) as fehler:
                messagebox.showerror("Initialdaten wiederherstellen", str(fehler), parent=dialog)
            else:
                dialog.destroy()

    def preise_speichern(self, neu, status):
        self.profil.parent.mkdir(parents=True, exist_ok=True)
        profil_schreiben(self.profil, neu, vollstaendig=False)
        self.preise = neu
        self.preisliste_anzeigen()
        self.neu_berechnen()
        self.status.set(status)

    def preise_importieren(self):
        name = filedialog.askopenfilename(parent=self.root, title="Preisprofil öffnen",
                                          filetypes=[("Preisprofil", "*.json"), ("Alle Dateien", "*")])
        if name:
            try:
                neu = profil_lesen(Path(name))
                if neu != self.preise and preisdifferenzen(self.preise):
                    if not messagebox.askyesno("Preise importieren", "Aktuelles Preisprofil durch die ausgewählte Datei ersetzen?", parent=self.root):
                        return
                self.preise_speichern(neu, f"Preisprofil importiert · {Path(name).name}")
            except (OSError, ValueError) as fehler:
                messagebox.showerror("Preise importieren", str(fehler), parent=self.root)

    def preise_exportieren(self):
        ziel = filedialog.asksaveasfilename(parent=self.root, initialfile="Honorarrechner-Preise.json",
                                            title="Preisprofil speichern", defaultextension=".json",
                                            filetypes=[("Preisprofil", "*.json")])
        if ziel:
            try:
                profil_schreiben(Path(ziel), self.preise)
                self.status.set(f"Preisprofil exportiert · {ziel}")
            except (OSError, ValueError) as fehler:
                messagebox.showerror("Preise exportieren", str(fehler), parent=self.root)

    def aktion_speichern(self):
        if self.tabs.select() == str(self.optionen_tab):
            self.preise_exportieren()
        else:
            self.pdf_speichern()

if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
