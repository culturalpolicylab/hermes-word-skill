import os, sys, json
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H + "/stub")
ns = {"__file__": H + "/../werkzeug/ggg_lo_mcp.py", "__name__": "x"}
exec(open(H + "/../werkzeug/ggg_lo_mcp.py").read(), ns)
print([w["name"] for w in ns["werkzeugliste"]()])
print(json.dumps(ns["werkzeugliste"]()[2]["inputSchema"])[:300])
class P:
    ParaStyleName = "Text"
    def __init__(s, t): s.t = t
    String = property(lambda s: s.t)
    OutlineLevel = 0
ps = [P("Absatz %d " % i + "x" * 900) for i in range(1, 21)]
ns["doc"] = lambda: type("D", (), {"Footnotes": type("F", (), {"Count": 0})}); ns["absaetze"] = lambda d: ps; ns["lokal"] = lambda p: p.t
def te(nr, alt, neu):
    if alt == "fehlt": raise ns["Hinweis"]("nicht gefunden")
    return "Absatz: 1 Stelle(n)"
ns["w_text_ersetzen"] = te
k = ns["w_korrekturen_eintragen"]
r = k('[{"absatz_nr":1,"alt":"a","neu":"b"},{"absatz_nr":2,"alt":"fehlt","neu":"b"},{"absatz_nr":3}]', 8)
print(r[:330]); print(r[-260:]); print(k([], 21)); print(ns["w_absaetze_lesen"](18)[-80:])
print("--- schrittweise")
ns["ZUSTAND"].update(aufgabe="korrigieren", offen_bis=None); L = ns["w_absaetze_lesen"]
print(L(1)[-120:])
try: print(L(9)[:60])
except ns["Hinweis"] as x: print("GESPERRT:", x)
print(k([], 15)[:75].replace("\n", " "), "| offen bis", ns["ZUSTAND"]["offen_bis"])
