# -*- coding: utf-8 -*-
"""ggg-lo-mcp: MCP-Server (stdio), mit dem ein Agent Word-Dateien live in LibreOffice bearbeitet.

Laeuft mit dem Python von LibreOffice, braucht keine Zusatzpakete und oeffnet KEINEN Netzwerk-Port:
Hermes startet ihn je Person; er spricht nur das eigene LibreOffice ueber eine private Pipe an.
Alle Textaenderungen werden als nachverfolgte Aenderungen aufgezeichnet; das Original wird nie
ueberschrieben.

Ideen und Werkzeugzuschnitt angelehnt an mcp-libre (MIT, github.com/jwingnut/mcp-libre).
"""
import difflib
import json
import os
import re
import subprocess
import sys
import time
import traceback
import unicodedata
import zipfile

import uno
from com.sun.star.beans import PropertyValue

def _benutzer():
    try:
        import pwd
        return pwd.getpwuid(os.getuid()).pw_name
    except Exception:
        return os.environ.get("USER", "ggg")


PIPE = "ggg_lo_%s" % _benutzer()
HIER = os.path.dirname(os.path.abspath(__file__))
STARTER = os.path.join(HIER, "ggg-libreoffice")
FN = ""
AUTOR = "KI-Assistent"
TOKEN = re.compile(r"|\s+|\w+|[^\w\s]")


class Hinweis(Exception):
    """Fehler mit verstaendlicher Erklaerung fuer Agent und Mensch."""


ZUSTAND = {"doc": None, "pfad": None, "basis": None, "aufgabe": "frei", "offen_bis": None, "stil": None,
           "bilanz": {"ok": [], "nicht": [], "kommentare": 0}, "eigene": set(), "nochmal": False,
           "bereich": None, "bereich_fn": None, "gemahnt": False}
FUSSNOTE_AB = 9000  # Fussnote n hat die Nummer 9000 + n


def log(*a):
    print(*a, file=sys.stderr)
    sys.stderr.flush()


def pv(name, wert):
    p = PropertyValue()
    p.Name, p.Value = name, wert
    return p


# ------------------------------------------------------------------ LibreOffice
def desktop():
    lc = uno.getComponentContext()
    res = lc.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", lc)
    for versuch in range(180):
        try:
            ctx = res.resolve("uno:pipe,name=%s;urp;StarOffice.ComponentContext" % PIPE)
            return ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        except Exception:
            if versuch == 0:
                subprocess.Popen([STARTER], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
            time.sleep(0.5)
    raise Hinweis("LibreOffice startet nicht. Bitte das Hermes-Fenster schliessen und 'Hermes Agent' noch einmal starten.")


def doc():
    d = ZUSTAND["doc"]
    if d is None:
        raise Hinweis("Noch kein Dokument offen. Zuerst dokument_oeffnen mit dem Dateipfad aufrufen.")
    try:
        d.getURL()
    except Exception:
        ZUSTAND["doc"] = None
        raise Hinweis("Das Dokument wurde inzwischen geschlossen. Bitte dokument_oeffnen erneut aufrufen.")
    return d


def absaetze(d):
    erg, e = [], d.Text.createEnumeration()
    while e.hasMoreElements():
        p = e.nextElement()
        if p.supportsService("com.sun.star.text.Paragraph"):
            erg.append(p)
    return erg


def bereich(portion):
    """Gehoert der Kommentar zu einer markierten Textstelle? Dann sitzt sein unsichtbares Zeichen an deren ENDE
    (AnnotationEnd), auch wenn das in einem spaeteren Absatz liegt."""
    try:
        return bool(portion.TextField.Anchor.String)
    except Exception:
        return False


def sichtbar(p):
    """Sichtbarer Absatztext (ohne als geloescht markierten Text) und fuer jedes sichtbare Zeichen
    seine Cursor-Position im Dokument. Fussnoten/Felder = ein Zeichen FN; Kommentare unsichtbar.
    Felder von Zotero/Citavi/Mendeley: ihr Text ist sichtbar, ihre Anfangs-, Trenn- und Endmarken belegen je eine Position."""
    teile, pos, stand = [], [], {"off": 0, "del": 0}

    def lauf(quelle):
        e = quelle.createEnumeration()
        while e.hasMoreElements():
            t = e.nextElement()
            typ = t.TextPortionType
            if typ == "Redline":
                try:
                    if t.RedlineType == "Delete":
                        stand["del"] += 1 if t.IsStart else -1
                except Exception:
                    pass
            elif typ == "Text":
                s = t.String
                if stand["del"] <= 0:
                    teile.append(s)
                    pos.extend(range(stand["off"], stand["off"] + len(s)))
                stand["off"] += len(s)
            elif typ in ("Footnote", "TextField", "Frame"):
                if stand["del"] <= 0:
                    teile.append(FN)
                    pos.append(stand["off"])
                stand["off"] += 1
            elif typ in ("AnnotationEnd", "TextFieldStart", "TextFieldSeparator", "TextFieldEnd", "TextFieldStartEnd"):
                stand["off"] += 1
            elif typ == "ContentControl":  # z. B. Citavi: Huelle mit eigenem Text
                stand["off"] += 1
                lauf(t.ContentControl)
                stand["off"] += 1
            elif typ == "Annotation" and not bereich(t):
                stand["off"] += 1
    lauf(p)
    pos.append(stand["off"])  # Position hinter dem letzten Zeichen
    return "".join(teile), pos


def lokal(p):
    return sichtbar(p)[0]


def fussnote(n):
    """Erster Absatz der Fussnote n (1..)."""
    alle = doc().Footnotes
    if not 1 <= n <= alle.Count:
        raise Hinweis("Fussnote %d gibt es nicht; das Dokument hat %d Fussnoten." % (n, alle.Count))
    ps = []
    e = alle.getByIndex(n - 1).createEnumeration()
    while e.hasMoreElements():
        ps.append(e.nextElement())
    return next((p for p in ps if lokal(p).strip()), ps[0])


def absatz(nr):
    ps = absaetze(doc())
    try:
        nr = int(nr)
    except (TypeError, ValueError):
        raise Hinweis("absatz muss eine Zahl sein (siehe Nummern in [..] von absaetze_lesen).")
    if nr > FUSSNOTE_AB:
        return fussnote(nr - FUSSNOTE_AB)
    if not 1 <= nr <= len(ps):
        raise Hinweis("Absatz %s gibt es nicht; das Dokument hat %d Absaetze." % (nr, len(ps)))
    return ps[nr - 1]


def cursor(p, a, b, pos=None):
    """Markiert die sichtbaren Zeichen a..b (b exklusiv) des Absatzes."""
    pos = pos or sichtbar(p)[1]
    start = pos[a]
    ende = pos[b - 1] + 1 if b > a else start
    c = p.Text.createTextCursorByRange(p.Start)
    c.goRight(start, False)
    c.goRight(ende - start, True)
    return c


def anzeigen(t):
    return "".join(" " if c in LEER else c for c in t).replace(FN, "[FN]")


LEER = "\u00a0\u2009\u200a\u202f\u2007\u2002\u2003\t"
ANF = "„“”\"«»‚‘’'`´"
STRICH = "–—‐‑−"


def norm_zeichen(ch):
    if ch in LEER:
        return " "
    if ch in ANF:
        return '"'
    if ch in STRICH:
        return "-"
    return ch


def normal(text):
    """Toleranter Vergleichstext + Indexzuordnung zum Original (weiche Trennstriche entfallen)."""
    aus, idx = [], []
    for i, ch in enumerate(text):
        if ch == "\u00ad":
            continue
        aus.append(norm_zeichen(ch))
        idx.append(i)
    return "".join(aus), idx


def finde(text, stelle):
    """Sucht 'stelle' im Absatz; tolerant bei Leerzeichen-, Anfuehrungs- und Strichvarianten."""
    stelle = (stelle or "").replace("[FN]", FN).replace("...", "…").strip()
    if not stelle:
        return None
    k = text.find(stelle)
    if k >= 0:
        return k, k + len(stelle)
    nt, idx = normal(text)
    ns = normal(stelle)[0]
    woerter = [w for w in TOKEN.findall(ns) if not w.isspace()]
    if not woerter:
        return None
    m = re.search(r"\s*".join(re.escape(w) for w in woerter), nt)
    if not m:
        return None
    return idx[m.start()], idx[m.end() - 1] + 1


def angleichen(alt, neu):
    """Wo das Modell nur die 'einfache' Variante eines Zeichens schreibt (Leerzeichen, gerade
    Anfuehrungszeichen, Bindestrich), wird das typografische Originalzeichen beibehalten."""
    na, nb = normal(alt)[0], normal(neu)[0]
    if len(na) != len(alt) or len(nb) != len(neu):
        return neu  # weiche Trennstriche: lieber nichts angleichen
    erg = list(neu)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, na, nb, autojunk=False).get_opcodes():
        if tag != "equal":
            continue
        for k in range(i2 - i1):
            a_ch, b_ch = alt[i1 + k], neu[j1 + k]
            if a_ch != b_ch and b_ch in " \"'-":
                erg[j1 + k] = a_ch
    return "".join(erg)


def sitzt(p, pos, text, i):
    """Steht an der berechneten Position wirklich das erwartete Zeichen? (Schutz vor unbekannten Word-Elementen)"""
    if i < 0 or i >= len(text) or text[i] == FN:
        return True
    return cursor(p, i, i + 1, pos).String == text[i]


def nachverfolgt_ersetzen(p, alt, neu):
    """Ersetzt den Absatztext alt -> neu wortweise; jede Abweichung wird eine eigene Aenderung."""
    neu = angleichen(alt, neu)
    a, b = TOKEN.findall(alt), TOKEN.findall(neu)
    # unsichtbare Leerzeichen-Varianten (geschuetztes Leerzeichen usw.) nicht als Aenderung werten
    an = ["".join(" " if c in LEER else c for c in t) for t in a]
    bn = ["".join(" " if c in LEER else c for c in t) for t in b]
    if a.count(FN) != b.count(FN):
        raise Hinweis("Die Fussnotenzeichen [FN] muessen erhalten bleiben (vorher %d, nachher %d)."
                      % (a.count(FN), b.count(FN)))
    ops = [o for o in difflib.SequenceMatcher(None, an, bn, autojunk=False).get_opcodes() if o[0] != "equal"]
    if any(FN in a[i1:i2] for _, i1, i2, _, _ in ops):
        raise Hinweis("Die Aenderung wuerde ein Fussnotenzeichen [FN] verschieben; bitte [FN] an seiner Stelle lassen.")
    grenzen = [0]
    for t in a:
        grenzen.append(grenzen[-1] + len(t))
    text, pos = sichtbar(p)
    for _, i1, i2, _, _ in ops:  # erst alles pruefen, dann aendern
        if not all(sitzt(p, pos, text, i) for i in (grenzen[i1] - 1, grenzen[i1], grenzen[i2] - 1, grenzen[i2])):
            raise Hinweis("Diese Stelle liegt an einem besonderen Word-Element (z. B. Feld oder Textfeld) und laesst sich nicht "
                          "sicher aendern. Nichts geaendert; bitte stattdessen einen Kommentar setzen.")
    n = 0
    for op, i1, i2, j1, j2 in reversed(ops):
        text, pos = sichtbar(p)
        if text[grenzen[i1]:grenzen[i2]] != "".join(a[i1:i2]):
            continue
        neu = "".join(b[j1:j2])
        if i1 == i2:  # reines Einfuegen: an der Stelle vor Zeichen i1
            c = p.Text.createTextCursorByRange(p.Start)
            c.goRight(pos[grenzen[i1]], False)
            c.String = neu
        else:
            c = cursor(p, grenzen[i1], grenzen[i2], pos)
            c.String = neu
        n += 1
    return n


# ------------------------------------------------------------------ Werkzeuge
AUFGABEN = ["korrigieren", "kommentieren", "hausstil", "lesen", "frei"]
STILE = ["zfdg", "njw"]


def stilblatt(name):
    name = str(name or "").strip().lower()
    datei = os.path.join(HIER, "stile", name + ".md")
    if name not in STILE or not os.path.isfile(datei):
        raise Hinweis("Fuer aufgabe=hausstil bitte hausstil angeben. Moeglich: %s." % ", ".join(STILE))
    with open(datei, encoding="utf-8") as f:
        return f.read()


def vergleichsname(name):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", name)).strip().lower()


def w_dokument_oeffnen(pfad, aufgabe="frei", hausstil=None):
    aufgabe = str(aufgabe).strip().lower()
    regeln = stilblatt(hausstil) if aufgabe == "hausstil" else ""
    ZUSTAND["stil"] = str(hausstil).strip().lower() if regeln else None
    ZUSTAND.update(aufgabe=aufgabe if aufgabe in AUFGABEN else "frei", offen_bis=None, nochmal=False,
                   bereich=None, bereich_fn=None, gemahnt=False,
                   bilanz={"ok": [], "nicht": [], "kommentare": 0})
    pfad = os.path.abspath(os.path.expanduser(str(pfad)))
    if not os.path.isfile(pfad):
        ordner = os.path.dirname(pfad)
        da = [f for f in os.listdir(ordner) if f.lower().endswith((".docx", ".odt", ".doc"))] \
            if os.path.isdir(ordner) else []
        gleich = [f for f in da if vergleichsname(f) == vergleichsname(os.path.basename(pfad))]
        if len(gleich) == 1:
            return w_dokument_oeffnen(os.path.join(ordner, gleich[0]), aufgabe, hausstil)
        raise Hinweis("Datei nicht gefunden: %s%s" % (pfad, ("\nIm Ordner liegen: " + ", ".join(da[:20])) if da else ""))
    if not pfad.lower().endswith((".docx", ".odt", ".doc")):
        raise Hinweis("Nur Word- oder LibreOffice-Dateien (.docx, .odt, .doc).")
    desk = desktop()
    url = uno.systemPathToFileUrl(pfad)
    e = desk.Components.createEnumeration()
    while e.hasMoreElements():  # schon offen? dann dieses Fenster nehmen
        c = e.nextElement()
        try:
            if c.getURL() == url:
                ZUSTAND.update(doc=c, pfad=pfad)
                break
        except Exception:
            pass
    else:
        d = desk.loadComponentFromURL(url, "_blank", 0, ())
        if d is None or not hasattr(d, "Text"):
            raise Hinweis("Die Datei liess sich nicht als Textdokument oeffnen.")
        ZUSTAND.update(doc=d, pfad=pfad)
    d = ZUSTAND["doc"]
    if ZUSTAND.get("basis_fuer") != pfad:  # Vergleichsstand fuer die Selbstpruefung, vor jeder Aenderung
        import tempfile
        basis = os.path.join(tempfile.mkdtemp(prefix="ggglo_"), "basis.docx")
        try:
            d.storeToURL(uno.systemPathToFileUrl(basis), (pv("FilterName", "MS Word 2007 XML"),))
            ZUSTAND.update(basis=basis, basis_fuer=pfad)
        except Exception:
            ZUSTAND.update(basis=None, basis_fuer=pfad)
    d.RecordChanges = True
    ps = absaetze(d)
    voll = [i for i, p in enumerate(ps, 1) if p.String.strip()]
    glied = gliederung_text(koepfe(ps))
    umfang = sum(len(p.String) for p in ps) // ABSCHNITT + 1
    extra = []
    for was, zahl in (("Tabellen", d.TextTables.Count), ("Textfelder", d.TextFrames.Count), ("Endnoten", d.Endnotes.Count)):
        if zahl:
            extra.append("%d %s" % (zahl, was))
    if extra:
        glied += "\nNICHT lesbar fuer dieses Werkzeug (im Bericht erwaehnen): " + ", ".join(extra) + "."
    if umfang > 25 and aufgabe in SCHRITTWEISE:
        glied += ("\nSEHR LANGER TEXT (rund %d Abschnitte). Wenn kein Kapitel genannt ist: nicht anfangen, sondern fragen, "
                  "welches Kapitel bearbeitet werden soll." % umfang)
    return ("Geoeffnet: %s\n%d Absaetze (davon %d mit Text), %d Fussnoten, %d nachverfolgte Aenderungen schon vorhanden.\n"
            "'Aenderungen aufzeichnen' ist EIN - jede Aenderung wird markiert.\n"
            "%sNaechster Schritt: absaetze_lesen - ganzer Text: von=1; nur ein Kapitel: kapitel=\"Name des Kapitels\".%s" % (
                os.path.basename(pfad), len(ps), len(voll), d.Footnotes.Count, d.Redlines.Count,
                "Gliederung:\n" + glied.strip() + "\n" if glied else "",
                ("\n\n" + regeln + "\nARBEITSWEISE: je Abschnitt EIN Aufruf korrekturen_eintragen (Aenderungen in korrekturen, "
                 "Anmerkungen in kommentare). Danach ueberschriften_nummerieren, dann speichern_unter.") if regeln else ""))


ABSCHNITT = 6000  # Zeichen je Leseabschnitt
SCHRITTWEISE = ("korrigieren", "kommentieren", "hausstil")


def ende_text():
    if ZUSTAND["stil"]:
        return "Jetzt ueberschriften_nummerieren, danach speichern_unter aufrufen."
    return "Jetzt speichern_unter aufrufen."


# ---- Kapitel: gezielt in langen Texten arbeiten
VERZEICHNIS = re.compile(r"^(.*?[^\s.…])\s*(?:\t|\.{3,}|…|(?:\. ){3,})[\s.…]*(\d{1,4}|[ivxlc]{1,7})$")


def kopf_name(t):
    """Ueberschrift ohne Nummer, Satzzeichen und Gross/Klein - zum Vergleichen."""
    t = normal(t.replace(FN, ""))[0].strip().lower()
    t = re.sub(r"^((kapitel|teil|abschnitt)\s+)?([\divxlc]+(\.[\da-z]+)*[.):]*|[a-z][.)])\s+(?=\S)", "", t)
    return re.sub(r"[\W_]+", " ", t).strip()


def ist_verzeichnis(p):
    return re.match(r"(Contents|TOC|toc|Verzeichnis|Inhaltsverzeichnis|Table of|User Index|Illustration Index)", p.ParaStyleName) is not None


def koepfe(ps):
    """Alle Ueberschriften als (Absatznummer, Ebene, Text). Ohne Formatvorlagen: ueber die Zeilen des Inhaltsverzeichnisses."""
    erg = []
    for i, p in enumerate(ps, 1):
        ebene = p.OutlineLevel
        if ebene and not ist_verzeichnis(p):
            t = lokal(p).replace(FN, "").strip()
            if t:
                nr = (getattr(p, "ListLabelString", "") or "").strip()
                erg.append((i, ebene, anzeigen((nr + " " + t).strip())))
    if len(erg) > 1:
        return erg
    texte = [p.String.strip() for p in ps]
    zeilen = [(i, m.group(1)) for i, t in enumerate(texte, 1) if len(t) < 250 for m in [VERZEICHNIS.match(t)] if m]
    if len(zeilen) < 2:
        return erg
    ende, gesucht = zeilen[0][0], {}
    for i, t in zeilen:
        if i - ende > 5:  # das Verzeichnis ist ein zusammenhaengender Block
            break
        ende = i
        m = re.match(r"\s*(\d+(?:\.\d+)*)", t)
        gesucht.setdefault(kopf_name(t), m.group(1).count(".") + 1 if m else 1)
    aus_verz = [(i, gesucht[kopf_name(t)], anzeigen(t)) for i, t in enumerate(texte, 1)
                if i > ende and t and len(t) < 250 and kopf_name(t) in gesucht]
    return aus_verz or erg


def gliederung_text(ks, hoechstens=60):
    ebene = 9
    while ebene > 1 and len([k for k in ks if k[1] <= ebene]) > hoechstens:
        ebene -= 1
    zeigen = [k for k in ks if k[1] <= ebene]
    text = "\n".join("%s[%d] %s" % ("  " * (k[1] - 1), k[0], k[2][:100]) for k in zeigen[:hoechstens])
    if len(zeigen) < len(ks) or len(zeigen) > hoechstens:
        text += "\n(gekuerzt: %d von %d Ueberschriften)" % (min(len(zeigen), hoechstens), len(ks))
    return text


def kapitel_bereich(name, ps):
    """Findet ein Kapitel ueber Name, Kapitelnummer oder Absatznummer der Ueberschrift -> (erster, letzter Absatz, Text, Zusatz)."""
    ks, zusatz = koepfe(ps), ""
    if not ks:
        raise Hinweis("Das Dokument hat keine erkennbaren Ueberschriften. Mit text_suchen die Stelle finden und dann "
                      "absaetze_lesen mit von=Absatznummer aufrufen.")
    roh = str(name).strip().strip("[]„“\"'»«")
    ziel = kopf_name(roh)
    treffer = [k for k in ks if str(name).strip() == "[%d]" % k[0]]
    nummer = re.match(r"(?:kapitel|teil|abschnitt)?\s*([\divxlc]+(?:\.\d+)*)\.?$", roh, re.I)
    if not treffer and nummer:
        treffer = [k for k in ks if re.match(r"(?:(?:kapitel|teil|abschnitt)\s+)?%s[.):]*(\s|$)" % re.escape(nummer.group(1)), k[2], re.I)]
    if not treffer:
        treffer = [k for k in ks if roh == str(k[0])]
    if not treffer and ziel:
        treffer = [k for k in ks if kopf_name(k[2]) == ziel]
    if not treffer and len(ziel) > 2:
        treffer = [k for k in ks if re.search(r"\b%s\b" % re.escape(ziel), kopf_name(k[2]))]
    if not treffer and len(ziel) > 2:
        treffer = [k for k in ks if ziel in kopf_name(k[2])
                   or difflib.SequenceMatcher(None, ziel, kopf_name(k[2])).ratio() > 0.8]
    if not treffer:
        raise Hinweis("Kein Kapitel \"%s\" gefunden. Vorhanden:\n%s" % (roh, gliederung_text(ks)))
    if len(treffer) > 1:
        oben = [k for k in treffer if k[1] == min(x[1] for x in treffer)]
        if len(oben) > 1:
            raise Hinweis("Mehrere Kapitel passen zu \"%s\". Bitte mit der Nummer in [..] waehlen, z. B. kapitel=\"[%d]\":\n%s" % (
                roh, treffer[0][0], gliederung_text(treffer)))
        zusatz = "\n(Es gibt auch: %s)" % "; ".join("[%d] %s" % (k[0], k[2][:60]) for k in treffer if k is not oben[0])[:400]
        treffer = oben
    a, ebene, titel = treffer[0]
    b = next((k[0] - 1 for k in ks if k[0] > a and k[1] <= ebene), len(ps))
    lit = literatur_ab(ps)
    if lit and a < lit <= b:
        b = lit - 1
    return a, b, titel, zusatz


def fussnoten_in(ps, a, b):
    """Nummern (erste, letzte) der Fussnoten zwischen Absatz a und b oder None."""
    d = doc()
    fn, text = d.Footnotes, d.Text
    start, ende = ps[a - 1].Start, ps[b - 1].End

    def davor(n, grenze):  # steht Fussnote n (0..) vor der Stelle?
        return text.compareRegionStarts(fn.getByIndex(n).Anchor.Start, grenze) > 0

    def zaehle(grenze):
        lo, hi = 0, fn.Count
        while lo < hi:
            m = (lo + hi) // 2
            if davor(m, grenze):
                lo = m + 1
            else:
                hi = m
        return lo
    try:
        x, y = zaehle(start), zaehle(ende)
    except Exception:  # z. B. Fussnote in einer Tabelle: dann lieber keine Angabe
        return None
    return (x + 1, y) if y > x else None


def ende_kapitel():
    f = ZUSTAND["bereich_fn"]
    if f and ZUSTAND["aufgabe"] in ("korrigieren", "hausstil"):
        return "Ende des Kapitels. Es folgen seine Fussnoten %d bis %d: weiter_ab=%d." % (f[0], f[1], FUSSNOTE_AB + f[0])
    return "Ende des Kapitels.%s %s" % (
        " Seine Fussnoten haben die Nummern %d bis %d (bei Bedarf mit absaetze_lesen)." % (FUSSNOTE_AB + f[0], FUSSNOTE_AB + f[1]) if f else "",
        "Nach diesem Abschnitt: speichern_unter." if ZUSTAND["aufgabe"] != "lesen" else "")


def w_text_suchen(text):
    such = normal(str(text or "").strip())[0].lower()
    if len(such) < 2:
        raise Hinweis("Bitte mindestens zwei Zeichen angeben.")
    ps = absaetze(doc())
    ks, zeilen, zahl = koepfe(ps), [], 0
    for i, p in enumerate(ps, 1):
        if such not in normal(p.String)[0].lower():
            continue
        t = anzeigen(lokal(p))
        k = normal(t)[0].lower().find(such)
        if k < 0:
            continue
        zahl += 1
        if len(zeilen) < 20:
            kap = next((x[2][:50] for x in reversed(ks) if x[0] <= i), "")
            zeilen.append("[%d]%s …%s…%s" % (i, " (Inhaltsverzeichnis)" if ist_verzeichnis(p) or VERZEICHNIS.match(p.String.strip()) else "",
                                              t[max(0, k - 60):k + len(such) + 80], "  | Kapitel: " + kap if kap else ""))
    if not zahl:
        return "Nicht gefunden (Haupttext, ohne Fussnoten)."
    return "%d Absaetze gefunden%s:\n%s" % (zahl, ", die ersten 20" if zahl > 20 else "", "\n".join(zeilen))


def fussnoten_lesen(von):
    """Fussnoten ab Nummer 'von' (9001...) als eigener Abschnitt."""
    anzahl, zeilen, hinweise, zeichen, n = doc().Footnotes.Count, [], [], 0, 0
    if ZUSTAND["bereich_fn"]:
        anzahl = min(anzahl, ZUSTAND["bereich_fn"][1])
    for n in range(von - FUSSNOTE_AB, anzahl + 1):
        t = anzeigen(lokal(fussnote(n)))
        zeilen.append("[%d] (Fussnote %d) %s" % (FUSSNOTE_AB + n, n, t.strip()))
        hinweise += auffaellig(FUSSNOTE_AB + n, t)
        zeichen += len(t)
        if zeichen > ABSCHNITT:
            break
    if ZUSTAND["aufgabe"] in SCHRITTWEISE:
        ZUSTAND["offen_bis"] = FUSSNOTE_AB + n
    if hinweise:
        zeilen.append("--- Automatisch aufgefallen (bitte beurteilen): " + "; ".join(hinweise[:25]))
    zeilen.append("--- Fussnoten bis %d von %d. Alles in EINEM Aufruf mit weiter_ab=%d. ---" % (n, anzahl, FUSSNOTE_AB + n + 1))
    return "\n".join(zeilen)


def w_absaetze_lesen(von=1, bis=None, kapitel=None):
    ps = absaetze(doc())
    schritt, kopf = ZUSTAND["aufgabe"] in SCHRITTWEISE, ""
    von = max(1, int(von or 1))
    if kapitel not in (None, ""):
        a, b, titel, zusatz = kapitel_bereich(kapitel, ps)
        ZUSTAND.update(bereich=(a, b), bereich_fn=fussnoten_in(ps, a, b), offen_bis=None, gemahnt=False)
        von, bis = (von if a < von <= b else a), None
        kopf = "Kapitel \"%s\": Absatz %d bis %d.%s" % (titel, a, b, zusatz)
    offen = ZUSTAND["offen_bis"]
    if schritt and offen and von > offen and not ZUSTAND["gemahnt"]:
        ZUSTAND["gemahnt"] = True  # nur EINMAL erinnern, nie dauerhaft sperren
        raise Hinweis("Der Abschnitt bis Absatz %d ist noch offen. Soll der ganze Text bearbeitet werden: %s mit weiter_ab=%d "
                      "aufrufen, auch mit leerer Liste; der naechste Abschnitt kommt dann automatisch. Geht es nur um eine bestimmte "
                      "Stelle: absaetze_lesen mit kapitel=\"...\" aufrufen oder diesen Aufruf wiederholen." % (
                          offen, "kommentare_setzen" if ZUSTAND["aufgabe"] == "kommentieren" else "korrekturen_eintragen",
                          offen + 1))
    ZUSTAND["gemahnt"] = False
    grenze, fgrenze = ZUSTAND["bereich"], ZUSTAND["bereich_fn"]
    if von > FUSSNOTE_AB:
        if fgrenze and not fgrenze[0] <= von - FUSSNOTE_AB <= fgrenze[1]:
            ZUSTAND.update(bereich=None, bereich_fn=None)
        fussnote(von - FUSSNOTE_AB)
        return fussnoten_lesen(von)
    if von > len(ps):
        raise Hinweis("Das Dokument hat nur %d Absaetze." % len(ps))
    if grenze and not grenze[0] <= von <= grenze[1]:  # bewusst woanders weitergelesen
        ZUSTAND.update(bereich=None, bereich_fn=None)
        grenze = None
    lit = literatur_ab(ps)
    bis = min(len(ps), int(bis or (grenze[1] if grenze else lit - 1 if lit and von < lit else len(ps))))
    zeilen, zeichen, i, hinweise = [], 0, von - 1, []
    for i in range(von, bis + 1):
        p = ps[i - 1]
        t = anzeigen(lokal(p))
        if not t.strip():
            continue
        stil = p.ParaStyleName
        zeilen.append("[%d]%s %s" % (i, " (%s)" % stil if stil.startswith(("Heading", "Title", "Überschrift")) else "", t))
        hinweise += auffaellig(i, t)
        zeichen += len(t)
        if zeichen > ABSCHNITT:
            break
    if schritt:
        ZUSTAND["offen_bis"] = max(i, offen or 0)
    if not zeilen:
        return "In diesem Bereich steht kein Text (das Dokument hat %d Absaetze)." % len(ps)
    if kopf:
        zeilen.insert(0, kopf)
    if hinweise:
        zeilen.append("--- Automatisch aufgefallen (bitte beurteilen): " + "; ".join(hinweise[:25]))
    if grenze and i >= grenze[1]:
        zeilen.append("--- %s ---" % ende_kapitel())
    elif i < len(ps) and not schritt:
        zeilen.append("--- Absatz %d von %d. Weiterlesen: absaetze_lesen mit von=%d. ---" % (i, len(ps), i + 1))
    elif i < len(ps):
        zeilen.append("--- Abschnitt bis Absatz %d von %d. Erst DIESEN Abschnitt fertig bearbeiten: alles in EINEM Aufruf "
                      "(korrekturen_eintragen oder kommentare_setzen) mit weiter_ab=%d - dann kommt der naechste "
                      "Abschnitt automatisch. ---" % (i, len(ps), i + 1))
    else:
        fn = doc().Footnotes.Count
        zeilen.append("--- Ende des Haupttexts. %s ---" % (
            "Es folgen %d Fussnoten: weiter_ab=%d." % (fn, FUSSNOTE_AB + 1) if fn else "Nach diesem Abschnitt: " + ende_text()))
    return "\n".join(zeilen)


def aehnlichste(text, stelle, cutoff=0.6, ausser=None):
    """Die Textstelle im Absatz, die 'stelle' am aehnlichsten ist (gleiche Wortzahl), und ob sie eindeutig ist."""
    w = text.split()
    n = max(1, len(str(stelle).split()))
    kand = [" ".join(w[i:i + n]) for i in range(0, max(1, len(w) - n + 1))]
    if re.match(r"\w", str(stelle)[:1]) and re.match(r"\w", str(stelle)[-1:]):  # Satzzeichen am Rand ignorieren
        kand = [re.sub(r"^\W+|\W+$", "", k) for k in kand]
        kand = [k for k in kand if k]
    q = normal(str(stelle))[0]
    aus = normal(str(ausser))[0].strip(" .,;:") if ausser else None
    werte = sorted(((difflib.SequenceMatcher(None, q, normal(k)[0]).ratio(), k) for k in kand
                    if not aus or normal(k)[0].strip(" .,;:") != aus), reverse=True)
    if not werte or werte[0][0] < cutoff:
        return None, False
    eindeutig = len(werte) == 1 or werte[1][0] < werte[0][0] - 0.05 or werte[1][1] == werte[0][1]
    return werte[0][1], eindeutig


ZAHLWORT = [r"\bein(s|e[nmrs]?)?\b", r"\bzwei", r"\bdrei", r"\bvier", r"\bfünf", r"\bsechs", r"\bsieben", r"\bacht",
            r"\bneun", r"\bzehn", r"\belf", r"\bzwölf"]


ANFUEHRUNG = {"zfdg": ("»«", "›‹"), "njw": ("„“", "‚‘")}
RAND = re.compile(r"^([^\w\s%s]*)(.*?)([^\w\s%s]*)$" % (FN, FN), re.S)


def rand_wie_im_text(stelle, alt, neu):
    """Unscharf gefundene Stelle: Satzzeichen am Rand bleiben wie im Dokument, wenn das Modell sie nicht aendern wollte."""
    a, n, s = (list(RAND.match(str(x).strip()).groups()) for x in (alt, neu, stelle))
    if a[0] == n[0]:
        n[0] = s[0]
    if a[2] == n[2]:
        n[2] = s[2]
    return "".join(n)


def anfuehrung_nach_stil(stelle, neu):
    """Neu eingefuehrte Anfuehrungszeichen bekommen immer die Form des Hausstils."""
    if ZUSTAND["stil"] not in ANFUEHRUNG:
        return neu
    (da, dz), (ea, ez) = ANFUEHRUNG[ZUSTAND["stil"]]
    for muster, a, z in ((r"»([^«»]*)«", da, dz), (r"„([^„“”\"]*)[“”\"]", da, dz), (r"“([^“”]*)”", da, dz),
                         (r'"([^"]*)"', da, dz), (r"›([^‹›]*)‹", ea, ez), (r"‚([^‚‘’']*)[‘’']", ea, ez)):
        def form(m):
            return m.group(0) if m.group(0) in stelle and m.group(0)[0] + m.group(0)[-1] != '""' else a + m.group(1) + z
        neu = re.sub(muster, form, neu)
    return neu


def schutz(text, t, neu, nr=0):
    """Faengt typische Fehler kleiner Modelle ab: erfundene Zahlen, doppelte Satzzeichen, falsche Zeichen."""
    stelle = text[t[0]:t[1]]
    neu = neu.replace("[FN]", FN)
    if re.search(r"\s" + FN, neu) and not re.search(r"\s" + FN, stelle):
        neu = re.sub(r"\s+" + FN, FN, neu)  # vor dem Fussnotenzeichen steht nie ein Leerzeichen
        if normal(neu)[0] == normal(stelle)[0]:
            raise Hinweis("Vor dem Fussnotenzeichen [FN] steht kein Leerzeichen - hier ist nichts zu tun.")
    neu = anfuehrung_nach_stil(stelle, neu)
    if neu == stelle:
        raise Hinweis("Die Stelle entspricht schon dem Hausstil - hier ist nichts zu tun.")
    if int(nr or 0) > FUSSNOTE_AB and any(j not in neu for j in re.findall(r"\d{4}/\d{2,4}", stelle)):
        raise Hinweis("Jahresangaben in Titeln (z. B. 2023/24) sind feste bibliografische Angaben und bleiben unveraendert.")
    vorher, nachher = re.findall(r"\d+", stelle), re.findall(r"\d+", neu)
    if ZUSTAND["stil"] == "zfdg":
        for z in list(vorher):
            if vorher != nachher and z.isdigit() and 1 <= int(z) <= 12 and z not in nachher \
                    and re.search(ZAHLWORT[int(z) - 1], neu, re.I) and not re.search(ZAHLWORT[int(z) - 1], stelle, re.I):
                vorher.remove(z)
    if vorher != nachher:
        raise Hinweis("Zahlen duerfen beim Korrigieren nicht veraendert werden - weglassen.")
    danach = text[t[1]:].lstrip()[:1]
    letztes = neu.rstrip()[-1:]
    if letztes and letztes in ".,;:" and danach and danach in ".,;:)" and not stelle.rstrip().endswith(letztes):
        neu = neu.rstrip()[:-1]
        if normal(neu)[0] == normal(stelle)[0]:
            raise Hinweis("Das Satzzeichen steht dort schon - hier ist nichts zu tun.")
    return neu


def auffaellig(nr, t):
    """Mechanische Pruefung ohne KI: Hinweise, die das Modell dann beurteilt."""
    h = []
    for m in re.finditer(r"\b(\w{2,})\s+\1\b", t, re.I):
        h.append("[%d] doppeltes Wort '%s'?" % (nr, m.group(0)))
    for m in re.finditer(r"\S+[ \u00a0]{2,}\S+", t):
        h.append("[%d] doppeltes Leerzeichen: '%s'" % (nr, m.group(0)))
    for m in re.finditer(r'"[^"]{1,60}"', t):
        h.append("[%d] gerade Anfuehrungszeichen: '%s'" % (nr, m.group(0)))
    if not ZUSTAND["stil"]:
        return h
    ohne_url = re.sub(r"(https?://|www\.|doi:?\s*10\.|10\.\d{4,}/)\S+", lambda m: "#" * len(m.group(0)), t, flags=re.I)
    if "#" in ohne_url and nr < FUSSNOTE_AB:
        h.append("[%d] URL im Text" % nr)
    for was, muster in SUCHE[ZUSTAND["stil"]]:
        for m in re.finditer(muster, ohne_url):
            h.append("[%d] %s: '%s'" % (nr, was, t[max(0, m.start() - 12):m.end() + 12].strip()))
    if nr > FUSSNOTE_AB and ZUSTAND["stil"] == "zfdg" and t.strip() and not re.search(r"[.!?][«“”\"‹)]*$", t.strip()):
        h.append("[%d] Fussnote ohne Punkt am Ende" % nr)
    return h


SUCHE = {
    "zfdg": [("Anfuehrungszeichen", "[„“”]"), ("von-bis mit Bindestrich", r"\d\s?-\s?\d"),
             ("Schraegstrich ohne Leerzeichen", r"[^\W\d]/[^\W\d]"), ("Abkuerzung ohne Leerzeichen", r"\b(z\.B\.|d\.h\.|u\.a\.|o\.ä\.)"),
             ("Prozent ohne Leerzeichen", r"\d%"), ("Gendern ohne Stern", r"\w[:_]in(nen)?\b|\w[a-zäöü]Innen\b"),
             ("nur maennliche Form, Stern pruefen", r"\b(Kollegen|Autoren|Lesern?|Nutzern?|Forschern?|Wissenschaftlern?|Künstlern?|"
              r"Studenten|Teilnehmern?|Mitarbeitern?|Bürgern?|Experten|\w*[Aa]kteuren?)\b"),
             ("nicht erlaubt", r"\b([Ee]bd\.|a\. ?a\. ?O\.|[Ss]iehe\b|ff?\.(?=[\s,;)]|$))")],
    "njw": [("Anfuehrungszeichen", "[»«›‹]"), ("gerades Schlusszeichen", r'„[^„“"]{1,80}"'), ("Abkuerzung mit Leerzeichen", r"\b(z\. B\.|d\. h\.|u\. a\.)"),
            ("Schraegstrich mit Leerzeichen", r"\w / \w"), ("nicht erlaubt", r"\b(a\. ?a\. ?O\.|aaO|[Ss]\. oben|[Ss]iehe oben|Fn\. ?\d)")],
}


def roemisch(n):
    erg = ""
    for w, z in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= w:
            erg, n = erg + z, n - w
    return erg


def w_ueberschriften_nummerieren(muster):
    muster = str(muster).strip()
    if muster not in ("1.1", "I.1.a"):
        raise Hinweis('muster muss "1.1" oder "I.1.a" sein.')
    koepfe = []
    for i, p in enumerate(absaetze(doc()), 1):
        m = re.match(r"(?:Heading|Überschrift) (\d)$", p.ParaStyleName)
        if m and lokal(p).strip():
            koepfe.append((i, p, int(m.group(1))))
    if not koepfe:
        raise Hinweis("Keine Absaetze mit Ueberschriften-Formatvorlage gefunden; erst formatvorlage_setzen benutzen.")
    if len(koepfe) > 1 and koepfe[0][2] < min(k[2] for k in koepfe[1:]) and koepfe[0][0] <= 3:
        koepfe = koepfe[1:]  # die erste, einzige Ueberschrift der obersten Ebene ist der Titel
    stufen = sorted({k[2] for k in koepfe})
    if len(stufen) > 3:
        raise Hinweis("Mehr als drei Ueberschriftenebenen - das sieht keiner der Hausstile vor.")
    z, zeilen = [0, 0, 0], []
    for i, p, s in koepfe:
        e = stufen.index(s)
        z[e] += 1
        z[e + 1:] = [0] * (2 - e)
        if muster == "1.1":
            nr = ("%d." % z[0] if e == 0 else ".".join(str(max(1, x)) for x in z[:e + 1]))
        else:
            nr = (roemisch(z[0]) + ".", "%d." % z[1], "%s)" % chr(96 + min(26, max(1, z[2]))))[e]
        text, pos = sichtbar(p)
        alt = re.match(r"\s*((\d+(\.\d+)*\.?|[IVX]+\.|[a-z]\))\s+)?", text).group(0)
        if alt.strip() != nr:
            if alt:
                cursor(p, 0, len(alt), pos).String = nr + " "
            else:
                c = p.Text.createTextCursorByRange(p.Start)
                c.goRight(pos[0], False)
                c.String = nr + " "
        zeilen.append("[%d] %s" % (i, anzeigen(lokal(p))))
    ZUSTAND["bilanz"]["ok"].append("%d Ueberschriften nummeriert" % len(zeilen))
    return "Ueberschriften nummeriert (nachverfolgt):\n" + "\n".join(zeilen)


def w_text_ersetzen(absatz_nr, alt, neu):
    p = absatz(absatz_nr)
    text = lokal(p)
    t = None if str(alt) == str(neu) else finde(text, alt)
    ersatz_hinweis = ""
    if not t:
        # Haeufig schreibt das Modell den Tippfehler beim Zitieren schon richtig ab. Dann die eindeutig
        # aehnlichste Stelle im Absatz nehmen, die sich von der Korrektur unterscheidet.
        vorschlag, eindeutig = aehnlichste(text, alt, 0.7, ausser=neu)
        if vorschlag and str(alt) == str(neu):
            # nur echte Buchstabendreher zulassen (gleiche Buchstaben, andere Reihenfolge)
            gleich = sorted(normal(vorschlag)[0].replace(" ", "")) == sorted(normal(str(neu))[0].replace(" ", ""))
            eindeutig = eindeutig and gleich
        if vorschlag:
            v, a_, n_ = (normal(str(x))[0] for x in (vorschlag, alt, neu))
            nah = difflib.SequenceMatcher(None, v, n_).ratio() >= 0.8 and abs(len(v) - len(n_)) <= 3
            if not nah or v.lower() == a_.lower():  # andere Stelle (z. B. nur Gross/klein verschieden)
                eindeutig = False
        if vorschlag and eindeutig and len(str(alt)) >= 4:
            t = finde(text, vorschlag)
            neu = rand_wie_im_text(text[t[0]:t[1]], alt, neu)
            ersatz_hinweis = " (im Text stand: '%s')" % vorschlag
    if not t and str(alt) == str(neu):
        raise Hinweis("'alt' und 'neu' sind gleich und im Absatz steht keine aehnliche fehlerhafte Stelle - "
                      "hier ist nichts zu korrigieren.")
    if not t:
        if len(str(neu)) > 3 and finde(text, neu):
            raise Hinweis("In Absatz %s steht bereits die korrigierte Fassung - hier ist nichts zu tun." % absatz_nr)
        vorschlag, _ = aehnlichste(text, alt)
        raise Hinweis("'%s' steht nicht woertlich in Absatz %s.%s" % (
            alt, absatz_nr, (" Aehnlichste Stelle im Text: '%s' - falls gemeint, genau diese als 'alt' verwenden."
                             % vorschlag) if vorschlag else " Bitte den Text genau aus absaetze_lesen kopieren."))
    neu = schutz(text, t, str(neu), absatz_nr)
    if text.count(text[t[0]:t[1]]) > 1:
        hinweis = " (kam mehrfach vor; die erste Stelle wurde geaendert)"
    else:
        hinweis = ""
    neu = ohne_kennung(text, str(neu), absatz_nr) if t[0] == 0 else str(neu)
    neu_text = text[:t[0]] + neu.replace("[FN]", FN) + text[t[1]:]
    n = nachverfolgt_ersetzen(p, text, neu_text)
    if n == 0:
        return ("Absatz %s: keine sichtbare Aenderung (nur Leerzeichen-Varianten oder schon korrekt) - weiter "
                "mit dem naechsten Fehler." % absatz_nr)
    ort = "Fussnote %d" % (int(absatz_nr) - FUSSNOTE_AB) if int(absatz_nr) > FUSSNOTE_AB else "Absatz %s" % absatz_nr
    ZUSTAND["bilanz"]["ok"].append("%s: %s -> %s" % (ort, anzeigen(text[t[0]:t[1]])[:60], anzeigen(neu)[:60]))
    return "Absatz %s: %d Stelle(n) nachverfolgt geaendert%s%s." % (absatz_nr, n, hinweis, ersatz_hinweis)


def ohne_kennung(alt, neu, nr):
    """Entfernt versehentlich mitkopierte Anzeige-Kennungen wie '[12]' oder '(Heading 1)' am Anfang."""
    neu = re.sub(r"^\s*\[%s\]\s*" % nr, "", neu)
    m = re.match(r"^\s*\((Heading|Title|Überschrift)[^)]*\)\s*", neu)
    if m and not alt.startswith(m.group(0).strip()):
        neu = neu[m.end():]
    return neu


def w_absatz_neu_schreiben(absatz_nr, neuer_text):
    p = absatz(absatz_nr)
    alt = lokal(p)
    neu = ohne_kennung(alt, str(neuer_text).replace("[FN]", FN), absatz_nr)
    if normal(neu.strip())[0] == normal(alt.strip())[0] and neu.count('"') == 0:
        return "Absatz %s: keine Aenderung noetig." % absatz_nr
    if len(neu) < 0.5 * len(alt):
        raise Hinweis("Der neue Text ist viel kuerzer als der alte. Bitte den VOLLSTAENDIGEN Absatz angeben.")
    n = nachverfolgt_ersetzen(p, alt, neu)
    return "Absatz %s: %d Stelle(n) nachverfolgt geaendert (nur die Unterschiede sind markiert)." % (absatz_nr, n)


def w_kommentar_setzen(absatz_nr, textstelle, kommentar):
    d = doc()
    p = absatz(absatz_nr)
    text = lokal(p)
    if not str(kommentar or "").strip():
        raise Hinweis("Der Kommentar ist leer.")
    if int(absatz_nr) > FUSSNOTE_AB:  # Word erlaubt keine Kommentare in Fussnoten: ans Fussnotenzeichen im Text
        n = int(absatz_nr) - FUSSNOTE_AB
        k = d.createInstance("com.sun.star.text.textfield.Annotation")
        k.Author, k.Initials, k.Content = AUTOR, "KI", "Zu Fußnote %d: %s" % (n, str(kommentar).strip())
        rec, anker = d.RecordChanges, d.Footnotes.getByIndex(n - 1).Anchor
        d.RecordChanges = False
        try:
            anker.Text.insertTextContent(anker.Text.createTextCursorByRange(anker.End), k, False)
        finally:
            d.RecordChanges = rec
        return "Kommentar zu Fussnote %d am Fussnotenzeichen gesetzt." % n
    t = finde(text, textstelle)
    k = d.createInstance("com.sun.star.text.textfield.Annotation")
    k.Author, k.Initials, k.Content = AUTOR, "KI", str(kommentar).strip()
    rec = d.RecordChanges
    d.RecordChanges = False  # Kommentare sind keine Textaenderung
    try:
        if t and FN not in text[t[0]:t[1]] and all(sitzt(p, sichtbar(p)[1], text, i) for i in (t[0], t[1] - 1)):
            p.Text.insertTextContent(cursor(p, t[0], t[1]), k, True)
            ort = "an „%s“" % text[t[0]:t[1]][:50]
        else:
            p.Text.insertTextContent(p.Text.createTextCursorByRange(p.Start), k, False)
            ort = "am Absatzanfang (Textstelle nicht gefunden)"
    finally:
        d.RecordChanges = rec
    return "Kommentar in Absatz %s %s gesetzt." % (absatz_nr, ort)


def literatur_ab(ps):
    """Nummer der Ueberschrift des Literaturverzeichnisses (letzte passende Ueberschrift, nicht im ersten Fuenftel) oder None."""
    for i in range(len(ps), len(ps) // 5, -1):
        if len(ps[i - 1].String) < 60 and re.match(r"^[\d.\s]*(Literatur|Literatur- und Quellenverzeichnis|Quellen- und Literaturverzeichnis|Literaturverzeichnis|Quellenverzeichnis|Bibliogra(ph|f)ie|Bibliography|Works Cited|References)\s*:?$",
                    lokal(ps[i - 1]).strip(), re.I):
            return i
    return None


def als_liste(wert):
    if isinstance(wert, str):  # manche Modelle schicken die Liste als JSON-Text
        try:
            wert = json.loads(wert)
        except ValueError:
            raise Hinweis("Die Liste ist kein gueltiges JSON.")
    if isinstance(wert, dict):
        wert = [wert]
    if not isinstance(wert, list):
        raise Hinweis("Es wird eine Liste erwartet.")
    return wert


def stapel(eintraege, funktion, felder, was, weiter_ab):
    ok, probleme, kaputt = 0, [], 0
    for e in als_liste(eintraege):
        try:
            erg = funktion(*[e[f] for f in felder])
            if "keine sichtbare Aenderung" in erg:
                probleme.append(erg)
            else:
                ok += 1
        except Hinweis as x:
            probleme.append("Absatz %s: %s" % (e.get("absatz_nr", "?"), x))
        except (KeyError, TypeError, AttributeError):
            kaputt += 1
            probleme.append("Eintrag unvollstaendig, noetig sind: " + ", ".join(felder))
    if was == "Kommentare":
        ZUSTAND["bilanz"]["kommentare"] += ok
    if probleme:
        ZUSTAND["bilanz"]["nicht"].append("%d %s" % (len(probleme), was))
    text = "%d %s eingetragen, %d nicht." % (ok, was, len(probleme))
    if probleme:
        text += "\nNicht eingetragen (nur wiederholen, wenn es ein echter Fehler im Text ist):\n- " + "\n- ".join(probleme)
    if kaputt and weiter_ab and not ZUSTAND["nochmal"]:  # nicht weitergehen, sonst geht die Korrektur verloren
        ZUSTAND["nochmal"] = True
        return text + ("\n\nACHTUNG: %d Eintrag/Eintraege kamen beschaedigt an (meist wegen gerader Anfuehrungszeichen im Text). "
                       "Dieser Abschnitt ist noch offen: nur die fehlenden Eintraege noch einmal als Liste schicken (Kommentare "
                       "nicht wiederholen), wieder mit weiter_ab=%s." % (kaputt, weiter_ab))
    ZUSTAND["nochmal"] = False
    if weiter_ab:
        if ZUSTAND["offen_bis"]:  # keinen Abschnitt ueberspringen
            weiter_ab = min(int(weiter_ab), ZUSTAND["offen_bis"] + 1)
        ZUSTAND.update(offen_bis=None, gemahnt=False)
        ps = absaetze(doc())
        lit = literatur_ab(ps)
        ziel, fn = int(weiter_ab), doc().Footnotes.Count
        grenze, fgrenze = ZUSTAND["bereich"], ZUSTAND["bereich_fn"]
        if grenze:  # nur dieses Kapitel: danach hoechstens noch seine Fussnoten
            if ziel <= FUSSNOTE_AB and ziel > grenze[1]:
                ziel = FUSSNOTE_AB + (fgrenze[0] if fgrenze and ZUSTAND["aufgabe"] in ("korrigieren", "hausstil") else fn + 1)
            if ziel > FUSSNOTE_AB and not (fgrenze and ziel - FUSSNOTE_AB <= fgrenze[1]):
                return text + "\n\nEnde des Kapitels erreicht. Jetzt speichern_unter aufrufen."
        if ziel <= FUSSNOTE_AB and ((lit and ziel >= lit) or ziel > len(ps)):
            if lit:
                text += "\n\nAb Absatz %d folgt das Literaturverzeichnis - das bleibt unveraendert." % lit
            ziel = FUSSNOTE_AB + 1
        if ziel > FUSSNOTE_AB and ziel - FUSSNOTE_AB > fn:
            text += "\n\nEnde des Dokuments erreicht. " + ende_text()
        elif ziel > FUSSNOTE_AB:
            text += "\n\nNaechster Abschnitt - Fussnoten:\n" + fussnoten_lesen(ziel)
        else:
            text += "\n\nNaechster Abschnitt:\n" + w_absaetze_lesen(ziel)
    return text


def w_korrekturen_eintragen(korrekturen, weiter_ab=None, kommentare=None):
    if kommentare:
        vorab = w_kommentare_setzen(kommentare)
        return vorab + "\n" + w_korrekturen_eintragen(korrekturen, weiter_ab)
    return stapel(korrekturen, w_text_ersetzen, ("absatz_nr", "alt", "neu"), "Korrekturen", weiter_ab)


def w_kommentare_setzen(kommentare, weiter_ab=None):
    return stapel(kommentare, w_kommentar_setzen, ("absatz_nr", "textstelle", "kommentar"), "Kommentare", weiter_ab)


def w_formatvorlage(absatz_nr, vorlage):
    namen = {"ueberschrift 1": "Heading 1", "ueberschrift 2": "Heading 2", "ueberschrift 3": "Heading 3",
             "überschrift 1": "Heading 1", "überschrift 2": "Heading 2", "überschrift 3": "Heading 3",
             "standard": "Text Body", "text": "Text Body"}
    v = namen.get(str(vorlage).strip().lower(), str(vorlage).strip())
    p = absatz(absatz_nr)
    stile = doc().StyleFamilies.getByName("ParagraphStyles")
    if not stile.hasByName(v):
        raise Hinweis("Formatvorlage '%s' gibt es nicht. Moeglich: Heading 1, Heading 2, Heading 3, Text Body." % vorlage)
    p.ParaStyleName = v
    return "Absatz %s hat jetzt die Formatvorlage %s (Hinweis: Vorlagenwechsel zeigt Word nicht als Aenderung an)." % (absatz_nr, v)


def w_schrift_setzen(name="Arial", groesse=11):
    d = doc()
    if d.Redlines.Count:
        raise Hinweis("Die Schrift laesst sich nur VOR den Textaenderungen setzen; es gibt schon markierte Aenderungen.")
    n = 0
    for p in absaetze(d):
        if p.ParaStyleName.startswith(("Heading", "Title")):
            continue
        p.CharFontName, p.CharHeight = str(name), float(groesse)
        n += 1
    return "Schrift %s %s pt fuer %d Absaetze gesetzt (Ueberschriften ausgenommen)." % (name, groesse, n)


def w_aenderungen_anzeigen():
    d = doc()
    r = d.Redlines
    arten = {}
    for i in range(r.Count):
        typ = r.getByIndex(i).RedlineType
        arten[typ] = arten.get(typ, 0) + 1
    komm, e = 0, d.TextFields.createEnumeration()
    while e.hasMoreElements():
        if e.nextElement().supportsService("com.sun.star.text.textfield.Annotation"):
            komm += 1
    return "Nachverfolgte Aenderungen: %d %s; Kommentare: %d." % (r.Count, arten or "", komm)


def _xml_texte(pfad, abgelehnt):
    erg = []
    with zipfile.ZipFile(pfad) as z:
        for teil in ("word/document.xml", "word/footnotes.xml"):
            if teil not in z.namelist():
                continue
            x = z.read(teil).decode("utf-8")
            if abgelehnt:
                x = re.sub(r"<w:ins\b[^>]*/>", "", x)
                x = re.sub(r"<w:ins\b[^>]*>.*?</w:ins>", "", x, flags=re.S)
                x = x.replace("<w:delText", "<w:t").replace("</w:delText>", "</w:t>")
            x = re.sub(r"<w:comment\b.*?</w:comment>", "", x, flags=re.S)
            erg.append(re.sub(r"\s+", "", "".join(re.findall(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>", x))))
    return erg


def bilanz_text():
    b = ZUSTAND["bilanz"]
    z = ["\n\nFUER DEN BERICHT - nur das ist wirklich passiert, nichts anderes nennen:", "Kommentare gesetzt: %d" % b["kommentare"],
         "Aenderungen eingetragen: %d" % len(b["ok"])] + ["- " + x for x in b["ok"][:30]]
    if len(b["ok"]) > 30:
        z.append("- ... und %d weitere" % (len(b["ok"]) - 30))
    if b["nicht"]:
        z.append("Vom Werkzeug abgelehnt (nicht im Dokument): " + ", ".join(b["nicht"]))
    return "\n".join(z)


def w_speichern_unter(neuer_name):
    d = doc()
    orig = ZUSTAND["pfad"]
    ziel = os.path.expanduser(str(neuer_name))
    if not os.path.isabs(ziel):
        ziel = os.path.join(os.path.dirname(orig), ziel)
    ziel = os.path.abspath(ziel)
    if not ziel.lower().endswith(".docx"):
        ziel += ".docx"
    if ziel == orig and ziel not in ZUSTAND["eigene"]:
        raise Hinweis("Bitte einen NEUEN Dateinamen waehlen - das Original bleibt unveraendert.")
    if os.path.exists(ziel) and ziel not in ZUSTAND["eigene"]:
        raise Hinweis("Die Datei %s gibt es schon. Bitte einen anderen Namen waehlen." % os.path.basename(ziel))
    # storeAsURL: das Fenster zeigt danach die NEUE Datei. Strg+S kann das Original nicht mehr ueberschreiben.
    d.storeAsURL(uno.systemPathToFileUrl(ziel), (pv("FilterName", "MS Word 2007 XML"),))
    ZUSTAND["eigene"].add(ziel)
    ZUSTAND.update(pfad=ziel, basis_fuer=ziel)
    pruef = ""
    if ZUSTAND.get("basis"):
        try:
            ok = _xml_texte(ZUSTAND["basis"], True) == _xml_texte(ziel, True)
            pruef = ("\nSelbstpruefung bestanden: 'Alle Aenderungen ablehnen' ergibt den Originaltext." if ok else
                     "\nACHTUNG Selbstpruefung: Ablehnen aller Aenderungen ergibt NICHT exakt den Originaltext. "
                     "Moeglicherweise wurde Text ohne Markierung veraendert - bitte das Ergebnis pruefen.")
        except Exception:
            pass
    return "Gespeichert als %s (Word-Format, mit allen Aenderungen und Kommentaren). Original unveraendert. Das Fenster zeigt jetzt die neue Datei.%s%s" % (
        ziel, pruef, bilanz_text())


WERKZEUGE = {
    "dokument_oeffnen": (w_dokument_oeffnen,
        "Oeffnet eine Word-Datei sichtbar in LibreOffice und schaltet 'Aenderungen aufzeichnen' ein. Immer zuerst aufrufen.",
        {"pfad": ("string", "Pfad zur .docx-Datei, z. B. ~/Meine Texte/kapitel1.docx"),
         "aufgabe": ("string", "korrigieren = Lektorat; kommentieren = Feedback am Rand; lesen = nur Fragen beantworten; "
                     "hausstil = an Vorgaben einer Zeitschrift anpassen; frei = alles andere", AUFGABEN),
         "hausstil": ("string", "nur bei aufgabe=hausstil: zfdg oder njw", STILE)}, ["pfad", "aufgabe"]),
    "absaetze_lesen": (w_absaetze_lesen,
        "Zeigt Absaetze mit Nummer [n]. [FN] = Fussnotenzeichen; Fussnotentexte ab Nummer 9001. Geht es nur um ein Kapitel "
        "(z. B. Fazit), kapitel angeben: springt direkt dorthin und bleibt bis zum Ende in diesem Kapitel.",
        {"kapitel": ("string", "Name, Kapitelnummer oder [Nummer] der Ueberschrift, z. B. Fazit; nur wenn ein einzelnes Kapitel gewuenscht ist"),
         "von": ("integer", "erster Absatz (Standard 1)"), "bis": ("integer", "letzter Absatz (meist weglassen)")}, []),
    "text_suchen": (w_text_suchen,
        "Sucht ein Wort oder eine Wortfolge im ganzen Haupttext und nennt die Absatznummern.",
        {"text": ("string", "gesuchter Text")}, ["text"]),
    "korrekturen_eintragen": (w_korrekturen_eintragen,
        "Traegt ALLE Korrekturen eines Abschnitts auf einmal ein (nachverfolgt) und liefert mit weiter_ab gleich den "
        "naechsten Abschnitt. Nur echte Fehler (Rechtschreibung, Grammatik, Kommas, das/dass, doppelte Woerter); "
        "Wortwahl und Zahlen nicht aendern. Stellen ohne Fehler weglassen. Kein Fehler im Abschnitt: leere Liste.",
        {"korrekturen": ("array", "Liste der Korrekturen", {
            "absatz_nr": ("integer", "Absatznummer"),
            "alt": ("string", "fehlerhafte Stelle, buchstabengetreu wie im Dokument (2-6 Woerter)"),
            "neu": ("string", "dieselbe Stelle korrigiert")}),
         "kommentare": ("array", "nur bei aufgabe=hausstil: Anmerkungen zum selben Abschnitt", {
            "absatz_nr": ("integer", "Absatznummer"),
            "textstelle": ("string", "kurzes woertliches Stueck (3-12 Woerter)"),
            "kommentar": ("string", "welche Regel betroffen ist und was zu tun waere")}),
         "weiter_ab": ("integer", "erste Absatznummer des naechsten Abschnitts")}, ["korrekturen"]),
    "ueberschriften_nummerieren": (w_ueberschriften_nummerieren,
        "Nummeriert alle Ueberschriften nach Hausstil (nachverfolgt). Einmal, nach allen Korrekturen.",
        {"muster": ("string", "1.1 (ZfdG) oder I.1.a (NJW)", ["1.1", "I.1.a"])}, ["muster"]),
    "absatz_neu_schreiben": (w_absatz_neu_schreiben,
        "Ersetzt einen ganzen Absatz durch die ueberarbeitete Fassung; nur die Unterschiede werden als "
        "Aenderungen markiert. Gut fuer Lektorat. [FN] unbedingt an Ort und Stelle lassen.",
        {"absatz_nr": ("integer", "Absatznummer"), "neuer_text": ("string", "vollstaendiger neuer Absatztext")},
        ["absatz_nr", "neuer_text"]),
    "kommentare_setzen": (w_kommentare_setzen,
        "Setzt ALLE Randkommentare eines Abschnitts auf einmal, ohne den Text zu aendern, und liefert mit weiter_ab "
        "gleich den naechsten Abschnitt. Fuer Feedback.",
        {"kommentare": ("array", "Liste der Kommentare", {
            "absatz_nr": ("integer", "Absatznummer"),
            "textstelle": ("string", "kurzes woertliches Stueck (3-12 Woerter)"),
            "kommentar": ("string", "das Feedback")}),
         "weiter_ab": ("integer", "erste Absatznummer des naechsten Abschnitts")}, ["kommentare"]),
    "formatvorlage_setzen": (w_formatvorlage,
        "Gibt einem Absatz eine Formatvorlage, z. B. 'Heading 1' fuer Kapitelueberschriften.",
        {"absatz_nr": ("integer", "Absatznummer"), "vorlage": ("string", "Heading 1, Heading 2, Heading 3 oder Text Body")},
        ["absatz_nr", "vorlage"]),
    "schrift_setzen": (w_schrift_setzen,
        "Setzt Schriftart und -groesse fuer den Fliesstext (Standard Arial 11). VOR Textaenderungen aufrufen.",
        {"name": ("string", "Schriftart, z. B. Arial"), "groesse": ("number", "Punkt, z. B. 11")}, []),
    "aenderungen_anzeigen": (w_aenderungen_anzeigen,
        "Zaehlt nachverfolgte Aenderungen und Kommentare im offenen Dokument.", {}, []),
    "speichern_unter": (w_speichern_unter,
        "Speichert das Ergebnis als NEUE Word-Datei (Original bleibt). Am Ende immer aufrufen.",
        {"neuer_name": ("string", "z. B. kapitel1_ueberarbeitet.docx (gleicher Ordner wie das Original)")},
        ["neuer_name"]),
}


def schema(params, pflicht):
    eig = {}
    for k, v in params.items():
        eig[k] = {"type": v[0], "description": v[1]}
        if v[0] == "array":
            eig[k]["items"] = schema(v[2], list(v[2]))
        elif len(v) > 2:
            eig[k]["enum"] = v[2]
    return {"type": "object", "properties": eig, "required": pflicht}


def werkzeugliste():
    return [{"name": n, "description": b, "inputSchema": schema(p, pf)} for n, (_, b, p, pf) in WERKZEUGE.items()]


# ------------------------------------------------------------------ MCP (JSON-RPC ueber stdio)
PROTOKOLL = os.environ.get("GGG_LO_PROTOKOLL", os.path.expanduser("~/.ggg_lo_mcp_protokoll.log"))


def protokoll(name, args, text, fehler, art=None):
    """Kurzes Aufrufprotokoll (nur Werkzeugname, Absatznummern, Laengen, Ergebnis) - kein Dokumenttext."""
    try:
        if name in ("absaetze_lesen", "text_suchen") and not fehler and not art:
            ergebnis = "<%d Zeilen>" % len(text.splitlines())
        else:
            ergebnis = re.sub(r"„[^“]*“|'[^']*'", "<…>", text.splitlines()[0] if text else "")[:140]
        kurz = {k: (v if isinstance(v, (int, float)) else "<%d Zeichen>" % len(str(v))) for k, v in args.items()}
        with open(PROTOKOLL, "a", encoding="utf-8") as f:
            f.write("%s %s %s %s -> %s\n" % (time.strftime("%H:%M:%S"), art or ("FEHLER" if fehler else "ok"), name,
                                             json.dumps(kurz), ergebnis))
    except Exception:
        pass
def antwort(id_, result=None, error=None):
    m = {"jsonrpc": "2.0", "id": id_}
    if error is not None:
        m["error"] = error
    else:
        m["result"] = result
    sys.stdout.write(json.dumps(m, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def bearbeite(msg):
    methode, id_ = msg.get("method"), msg.get("id")
    if id_ is None:  # Benachrichtigung, keine Antwort
        return
    if methode == "initialize":
        version = (msg.get("params") or {}).get("protocolVersion", "2024-11-05")
        antwort(id_, {"protocolVersion": version, "capabilities": {"tools": {}},
                      "serverInfo": {"name": "ggg-libreoffice", "version": "1.0"},
                      "instructions": "Word-Dateien live in LibreOffice bearbeiten: dokument_oeffnen -> "
                                      "absaetze_lesen (von=1 oder kapitel=Name) -> je Abschnitt EIN Aufruf korrekturen_eintragen bzw. "
                                      "kommentare_setzen mit weiter_ab -> am Ende speichern_unter."})
    elif methode == "ping":
        antwort(id_, {})
    elif methode == "tools/list":
        antwort(id_, {"tools": werkzeugliste()})
    elif methode == "tools/call":
        p = msg.get("params") or {}
        name, args = p.get("name"), p.get("arguments") or {}
        if name not in WERKZEUGE:
            antwort(id_, {"content": [{"type": "text", "text": "Unbekanntes Werkzeug: %s" % name}], "isError": True})
            return
        funk, _, params, _ = WERKZEUGE[name]
        args = {k: v for k, v in args.items() if k in params}
        art = None
        try:
            text, fehler = funk(**args), False
        except Hinweis as x:  # Ablehnung mit Erklaerung. Nicht als Stoerung melden, sonst sperrt Hermes den ganzen Server
            text, fehler, art = "NICHT AUSGEFUEHRT: %s" % x, False, "HINWEIS"
        except (TypeError, ValueError) as x:
            text, fehler, art = "NICHT AUSGEFUEHRT: Angaben fehlen oder passen nicht (%s)." % x, False, "HINWEIS"
        except Exception as x:
            log(traceback.format_exc())
            text, fehler = "FEHLER: Unerwartetes Problem (%s: %s). Das Original ist unveraendert." % (
                type(x).__name__, str(x)[:300]), False
            art = "FEHLER"
        protokoll(name, args, text, fehler, art)
        antwort(id_, {"content": [{"type": "text", "text": text}], "isError": fehler})
    elif methode in ("resources/list", "prompts/list"):
        antwort(id_, {methode.split("/")[0]: []})
    else:
        antwort(id_, error={"code": -32601, "message": "Methode nicht unterstuetzt: %s" % methode})


def main():
    for zeile in sys.stdin:
        zeile = zeile.strip()
        if not zeile:
            continue
        try:
            msg = json.loads(zeile)
        except ValueError:
            continue
        try:
            bearbeite(msg)
        except Exception:
            log(traceback.format_exc())
            if msg.get("id") is not None:
                antwort(msg["id"], error={"code": -32603, "message": "interner Fehler"})


if __name__ == "__main__":
    main()
