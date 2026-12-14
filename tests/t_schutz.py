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
for f in [("Sie dauerten 15 Minuten.", "15 Minuten", "60 bis 90 Minuten"), ("Es wurde veröffentlicht wurde. Den", "wurde. Den", "wurde. Den"),
          ("im Handelsblatt), die", "Handelsblatt)", "Handelsblatt),"), ("wurde gezeigt. Den Entwurf", "gezeigt", "gezeigt."),
          ("dass Gesellschaften aufgehört", "Gesellschafter:innen1", "Gesellschafter:innen"), ("vorzulegen. Dass damit nun", "dass damit", "dass damit nun"),
          ("ist gperägt von", "geprägt", "geprägt"), ("ist gperägt von", "gperägt", "geprägt"), ("wirkt dem entggeen, wie", "entgegen", "entgegen"), ("an zentraeln Orten", "zentraler", "zentralen"), ("die Unternehmer zahlen", "Unternehmen", "Unternehmen"),
          ("zeigt, das die Analyse", "das die Analyse", "dass die Analyse"), ('das "Zitat" hier', '"Zitat"', "„Zitat“"), ("Pos.  12 gilt", "Pos.  12", "Pos. 12")]:
    print(f, "=>", probe(*f))
print(ns["auffaellig"](3, 'Das das Wort  hier ist "gerade" und und gut'))
