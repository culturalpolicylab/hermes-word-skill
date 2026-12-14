# Die konkreten Fehler aus dem Hermes-Lauf vom 13.12.2026 (Bildlegende, Fussnoten), ohne LibreOffice
import os, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H + "/stub")
ns = {"__file__": H + "/../werkzeug/ggg_lo_mcp.py", "__name__": "x"}
exec(open(H + "/../werkzeug/ggg_lo_mcp.py", encoding="utf-8").read(), ns)
Z, FN = ns["ZUSTAND"], ns["FN"]
def probe(stil, text, alt, neu, nr=1):
    Z["stil"] = stil; text = text.replace("[FN]", FN); erg = {}
    ns["absatz"] = lambda n: text; ns["lokal"] = lambda p: p
    def ne(p, a, b): erg["neu"] = ns["angleichen"](a, b); return int(a != erg["neu"])
    ns["nachverfolgt_ersetzen"] = ne
    try: r = ns["w_text_ersetzen"](nr, alt, neu); return erg["neu"].replace(FN, "[FN]") if "keine sichtbare" not in r else "NICHTS"
    except ns["Hinweis"] as x: return "NEIN: " + str(x)
L = "nach Georg Nees’ „Schotter\" (1968). Algorithmische"
F7 = "Markus Hilgert: „Kulturpolitik der Resilienz“, in: Politik"
F1 = "Simon Sievers / Sophie Pfaff / Katherine Heid (Hrsg.): Jahrbuch für Kulturpolitik 2023/24. Kultur"
D = "Fokus der kulturpolitischen Debatte[FN], ohne dass"
faelle = [
 ("zfdg", L, "'Georg Nees' „Schotter\" (1968)", "'Georg Nees' »Schotter« (1968)", 1, "nach Georg Nees’ »Schotter« (1968). Algorithmische"),
 ("njw", L, "„Schotter\"", "»Schotter«", 1, "nach Georg Nees’ „Schotter“ (1968). Algorithmische"),
 ("zfdg", F7, "„Kulturpolitik der Resilienz\"", "»Kulturpolitik der Resilienz«", 9007, F7.replace("„", "»").replace("“", "«")),
 ("njw", F7, "„Kulturpolitik der Resilienz\"", "»Kulturpolitik der Resilienz«", 9007, "NEIN"),
 ("zfdg", F1, "Kulturpolitik 2023/24", "Kulturpolitik 2023 / 24", 9001, "NEIN"),
 ("njw", F1, "Simon Sievers / Sophie Pfaff / Katherine Heid", "Simon Sievers/Sophie Pfaff/Katherine Heid", 9001, F1.replace(" / ", "/")),
 ("zfdg", D, "Debatte[FN]", "Debatte [FN]", 7, "NEIN"),
 ("njw", D, "kulturpolitischen Debatte[FN]", "kulturpolitischen Debatte [FN]", 7, "NEIN"),
 ("zfdg", "derzeit mit Kollegen aus der", "mit Kollegen aus", "mit Kolleg*innen aus", 1, "derzeit mit Kolleg*innen aus der"),
 ("zfdg", "das „Wort“ hier", "„Wort“", "›Wort‹", 1, "das ›Wort‹ hier"),
 ("njw", "das „Wort“ ist falsh", "„Wort“ ist falsh", "„Wort“ ist falsch", 1, "das „Wort“ ist falsch"),
 (None, "das \"Wort\" hier", "\"Wort\"", "„Wort“", 1, "das „Wort“ hier"),
 (None, "ist gperägt von", "geprägt", "geprägt", 1, "ist geprägt von"),
]
gut = 0
for s, t, a, n, nr, soll in faelle:
    ist = probe(s, t, a, n, nr); ok = ist.startswith("NEIN") if soll == "NEIN" else ist == soll; gut += ok
    print("ok  " if ok else "FEHL", s, "|", a, "->", n, "=>", ist)
print(gut, "von", len(faelle))
Z["stil"] = "njw"; print(ns["auffaellig"](4, L)); Z["stil"] = "zfdg"; print(ns["auffaellig"](12, "mit Kollegen, Kulturakteure"), ns["auffaellig"](9001, F1))
# beschaedigter Eintrag: Abschnitt bleibt offen
Z.update(offen_bis=9007, nochmal=False, stil="njw"); k = ns["w_korrekturen_eintragen"]
print(k([{"absatz_nr": 9001, "alt": "x"}], 9008)[-210:], "| offen", Z["offen_bis"]); print(ns["bilanz_text"]())
