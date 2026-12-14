import os, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H + "/stub")
ns = {"__file__": H + "/../werkzeug/ggg_lo_mcp.py", "__name__": "x"}
exec(open(H + "/../werkzeug/ggg_lo_mcp.py").read(), ns)
class P:
    ParaStyleName = "Text"
    def __init__(s, t): s.t = t
def probe(text, alt, neu):
    ps = [P(text)]; erg = {}
    ns["absatz"] = lambda nr: ps[0]; ns["lokal"] = lambda p: p.t
    def ne(p, a, b): erg["neu"] = ns["angleichen"](a, b); return 1 if a != b else 0
    ns["nachverfolgt_ersetzen"] = ne
    try: ns["w_text_ersetzen"](1, alt, neu); return erg["neu"]
    except ns["Hinweis"] as x: return "ABGELEHNT: " + str(x)[:75]
for f in [("das „Zitat“ hier", "„Zitat“", "»Zitat«"), ("das „Wort“ hier", "„Wort“", "›Wort‹"), ("Kunst/Kultur ist", "Kunst/Kultur", "Kunst / Kultur"),
          ("S. 15-16 zeigt", "15-16", "15–16"), ("Warum Kulturpolitik", "Warum Kulturpolitik", "1. Warum Kulturpolitik"),
          ("mit 3 Jahren", "3 Jahren", "drei Jahren"), ("rund 75% der", "75%", "75 %"), ("ist z.B. so", "z.B.", "z. B."), ("die Autor:innen sind", "Autor:innen", "Autor*innen")]:
    print(f, "=>", probe(*f))
