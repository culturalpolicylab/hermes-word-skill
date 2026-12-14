#!/bin/bash
# Word-Skill für Hermes auf JupyterHPC (GWDG/KISSKI). Einmal pro Person, ohne Adminrechte, ohne gemeinsamen Ordner.
#   bash installieren.sh                 alles einrichten; mehrmals ausführen schadet nicht
#   bash installieren.sh --pruefen       nur nachsehen, nichts ändern
#   bash installieren.sh --entfernen     Skill und Werkzeug wieder austragen
# Umgebungsvariablen (optional):
#   GGG_LO=/pfad/libreoffice   vorhandenes LibreOffice nutzen statt herunterladen
#   GGG_ZIEL=/pfad             Installationsordner (Vorgabe: ~/.local/share/hermes-word-skill)
HIER=$(cd "$(dirname "$0")" && pwd)
ZIEL=${GGG_ZIEL:-$HOME/.local/share/hermes-word-skill}
H="${HERMES_HOME:-${AI_STATE_HOME:-$HOME/jupyter-agent}/state/hermes}"
C="$H/config.yaml"; SK="$H/skills/dokumente/libreoffice-dokumente"; TEXTE="$HOME/Meine Texte"
V=25.8.7.3   # letzte Reihe, die mit glibc 2.28 (Rocky Linux 8) läuft; 26.x braucht 2.34
URL=${GGG_URL:-https://downloadarchive.documentfoundation.org/libreoffice/old/$V/rpm/x86_64}
P1=LibreOffice_${V}_Linux_x86-64_rpm.tar.gz;             S1=1b2d640d648c10ea7582c68ebc17fbb5f2551790deae40d2d9e4033fa2464d72
P2=LibreOffice_${V}_Linux_x86-64_rpm_langpack_de.tar.gz; S2=592b6335017096979161d5a1be67cd247a51c20aeef6f6ad9c15a9eafc71880b
umask 077
sag(){ echo "[$(date +%H:%M:%S)] $*"; }
ende(){ echo "ABBRUCH: $*" >&2; exit 1; }
uno_ok(){ [ -x "$1/program/soffice" ] && [ -x "$1/program/python" ] && "$1/program/python" -c "import uno" >/dev/null 2>&1; }

# Eintrag in config.yaml: "ein" ergänzt den Server, "aus" entfernt ihn. Alle anderen Zeilen bleiben, wie sie sind.
eintrag(){ python3 - "$1" "$C" "$2" "$3" <<'P'
import io, re, sys
modus, datei, py, srv = sys.argv[1:]
z = io.open(datei, encoding="utf-8").read().splitlines()
alt = [i for i, l in enumerate(z) if re.match(r"\s+ggg-libreoffice:\s*$", l)]
if alt:                                           # alten Eintrag samt Unterzeilen herausnehmen
    i = alt[0]; tiefe = len(z[i]) - len(z[i].lstrip()); j = i + 1
    while j < len(z) and z[j].strip() and len(z[j]) - len(z[j].lstrip()) > tiefe:
        j += 1
    del z[i:j]
kopf = [i for i, l in enumerate(z) if re.match(r"mcp_servers:", l)]
if len(kopf) > 1:
    sys.exit(3)
if kopf:
    i = kopf[0]
    rest = z[i][len("mcp_servers:"):].split("#")[0].strip()
    if rest not in ("", "{}", "null", "~"):
        sys.exit(3)                               # unbekannte Schreibweise: lieber nicht ändern
    folge = [l for l in z[i + 1:] if l.strip() and not l.strip().startswith("#")]
    if folge and folge[0].startswith(("-", "\t")):
        sys.exit(3)
    leer = not (folge and folge[0].startswith(" "))
    e = "  " if leer else re.match(r" *", folge[0]).group()
    z[i] = "mcp_servers: {}" if leer and modus == "aus" else "mcp_servers:"
elif modus == "ein":
    z.append("mcp_servers:"); i = len(z) - 1; e = "  "
if modus == "ein":
    q = lambda s: '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"')
    z[i + 1:i + 1] = [e + "ggg-libreoffice:", e * 2 + "command: " + q(py), e * 2 + "args: [%s]" % q(srv), e * 2 + "timeout: 300"]
io.open(datei, "w", encoding="utf-8").write("\n".join(z) + "\n")
P
}
sichern(){ S="$C.vor_word_skill.$(date +%Y%m%d_%H%M%S)"; cp -p "$C" "$S" || ende "Sicherung der Hermes-Einstellungen hat nicht geklappt. Nichts geändert."; }
zurueck(){ cp -p "$S" "$C"; ende "$1 Die alten Hermes-Einstellungen sind wiederhergestellt."; }

pruefen(){
  local f=0 LO; LO=$(cat "$ZIEL/libreoffice-pfad" 2>/dev/null)
  if uno_ok "$LO"; then echo "OK      LibreOffice: $LO"; else echo "FEHLT   LibreOffice"; f=1; fi
  if [ -s "$SK/SKILL.md" ]; then echo "OK      Skill libreoffice-dokumente"; else echo "FEHLT   Skill"; f=1; fi
  if grep -qE '^\s+ggg-libreoffice:' "$C" 2>/dev/null; then echo "OK      Werkzeug in der Hermes-Konfiguration"; else echo "FEHLT   Werkzeug in der Hermes-Konfiguration"; f=1; fi
  if [ $f = 0 ]; then
    # Server starten und nach seinen Werkzeugen fragen: ohne KI, ohne SAIA-Anfrage
    local n; n=$(echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | "$LO/program/python" "$ZIEL/ggg_lo_mcp.py" 2>/dev/null | grep -o '"inputSchema"' | wc -l)
    if [ "$n" -gt 0 ]; then echo "OK      Werkzeug antwortet ($n Funktionen)"; else echo "FEHLT   Werkzeug antwortet nicht"; f=1; fi
  fi
  return $f
}

case "${1:-}" in
  --pruefen) pruefen; exit $? ;;
  --entfernen)
    if [ -s "$C" ]; then sichern; eintrag aus - - || zurueck "Austragen hat nicht geklappt."; fi
    rm -f "$SK/SKILL.md"; rmdir "$SK" 2>/dev/null
    echo "Ausgetragen. Deine Texte bleiben. Das Programm selbst liegt noch in $ZIEL und kann gelöscht werden."; exit 0 ;;
  "") ;;
  *) ende "Unbekannte Option: $1" ;;
esac

[ -s "$C" ] || ende "Hermes ist noch nicht eingerichtet. Zuerst 'Setup SAIA API Key' anklicken, 'Hermes Agent' einmal starten, dann erneut versuchen. (Gesucht: $C)"
command -v hermes >/dev/null || ende "Der Befehl 'hermes' wurde nicht gefunden. Bitte im Desktop 'AI Agents' von JupyterHPC ausführen."
mkdir -p "$ZIEL" || ende "Kann $ZIEL nicht anlegen."
exec 9>"$ZIEL/.laeuft"; if command -v flock >/dev/null; then flock -n 9 || ende "Die Installation läuft schon. Bitte warten, nicht doppelt starten."; fi

# 1. LibreOffice: vorhandenes nehmen, sonst herunterladen und ohne Adminrechte auspacken
LO=""
for k in "$GGG_LO" "$(cat "$ZIEL/libreoffice-pfad" 2>/dev/null)" "$ZIEL/libreoffice" /opt/libreoffice*; do
  [ -n "$k" ] && uno_ok "$k" && { LO=$k; break; }
done
[ -n "$GGG_LO" ] && [ "$LO" != "$GGG_LO" ] && ende "Unter GGG_LO=$GGG_LO liegt kein nutzbares LibreOffice mit Python."
if [ -z "$LO" ]; then
  [ "$(uname -m)" = x86_64 ] || ende "Nur für x86_64-Rechner vorgesehen."
  for b in curl tar rpm2cpio cpio sha256sum; do command -v $b >/dev/null || ende "Es fehlt das Programm $b."; done
  frei=$(df -Pk "$ZIEL" | awk 'NR==2{print int($4/1024)}'); [ "$frei" -ge 2500 ] || ende "Zu wenig Platz: $frei MB frei, nötig sind 2500 MB."
  D="$ZIEL/download"; mkdir -p "$D"
  hole(){ # Datei Prüfsumme
    if ! echo "$2  $D/$1" | sha256sum -c --status 2>/dev/null; then
      sag "Lade $1"; curl -fsSL --retry 3 -o "$D/$1" "$URL/$1" || ende "Download hat nicht geklappt: $URL/$1"
      echo "$2  $D/$1" | sha256sum -c --status || { rm -f "$D/$1"; ende "Prüfsumme stimmt nicht: $1. Datei gelöscht."; }
    fi; }
  hole "$P1" "$S1"; hole "$P2" "$S2"
  sag "Packe LibreOffice aus (dauert einige Minuten)"
  rm -rf "$ZIEL/auspacken"; mkdir -p "$ZIEL/auspacken/wurzel"
  tar xzf "$D/$P1" -C "$ZIEL/auspacken" && tar xzf "$D/$P2" -C "$ZIEL/auspacken" || ende "Auspacken hat nicht geklappt."
  ( cd "$ZIEL/auspacken/wurzel" && set -o pipefail && for r in ../LibreOffice_*/RPMS/*.rpm; do rpm2cpio "$r" | cpio -idm --quiet || exit 1; done ) || ende "Auspacken der RPM-Pakete hat nicht geklappt."
  rm -rf "$ZIEL/libreoffice"; mv "$ZIEL"/auspacken/wurzel/opt/libreoffice* "$ZIEL/libreoffice" || ende "LibreOffice ließ sich nicht ablegen."
  rm -rf "$ZIEL/auspacken" "$D"; LO="$ZIEL/libreoffice"
  cat > "$LO/share/registry/ggg.xcd" <<'X'
<?xml version="1.0" encoding="UTF-8"?>
<oor:data xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:oor="http://openoffice.org/2001/registry"><dependency file="main"/>
<oor:component-data oor:package="org.openoffice.Office" oor:name="Linguistic"><node oor:name="General"><prop oor:name="UILocale"><value>de-DE</value></prop><prop oor:name="DefaultLocale"><value>de-DE</value></prop></node></oor:component-data>
</oor:data>
X
  uno_ok "$LO" || ende "LibreOffice ist ausgepackt, startet hier aber nicht."
fi
sag "LibreOffice: $LO"

# 2. Werkzeug und Skill ablegen
cp -Rf "$HIER"/werkzeug/. "$ZIEL/" && chmod 700 "$ZIEL/ggg-libreoffice" && echo "$LO" > "$ZIEL/libreoffice-pfad" || ende "Werkzeug ließ sich nicht ablegen."
sichern
mkdir -p "$SK" "$TEXTE" && cp -f "$HIER/werkzeug/SKILL.md" "$SK/SKILL.md" || zurueck "Skill ließ sich nicht ablegen."
[ -e "$TEXTE/Übungstext.docx" ] || cp "$HIER/werkzeug/Uebungstext.docx" "$TEXTE/Übungstext.docx"

# 3. Hermes einstellen. Ohne die ersten beiden Werte bleibt Hermes bei den Word-Werkzeugen hängen (siehe docs/GWDG.md)
hermes config set tools.tool_search.enabled off >/dev/null 2>&1 || zurueck "Einstellung tools.tool_search hat nicht geklappt."
hermes config set tool_loop_guardrails.hard_stop_enabled true >/dev/null 2>&1 || zurueck "Einstellung tool_loop_guardrails hat nicht geklappt."
eintrag ein "$LO/program/python" "$ZIEL/ggg_lo_mcp.py" || zurueck "Das Werkzeug ließ sich nicht eintragen (ungewohnte Schreibweise von mcp_servers)."
sag "Hermes eingestellt. Sicherung: $S"

# 4. Word-Dateien per Doppelklick mit LibreOffice öffnen (sonst nimmt der Desktop das Archivprogramm Ark). Klappt es nicht, läuft der Rest trotzdem.
(
  # Die Login-Shell hat eigene XDG-Ordner, der laufende Desktop nicht. Maßgeblich ist der Desktop.
  P=$(pgrep -u "$(id -u)" -x plasmashell | head -1)
  unset XDG_DATA_HOME XDG_CACHE_HOME XDG_DATA_DIRS
  [ -n "$P" ] && while IFS= read -r -d '' v; do case $v in XDG_*=*|DBUS_SESSION_BUS_ADDRESS=*|LANG=*|LANGUAGE=*|LC_*=*) export "$v";; esac; done < "/proc/$P/environ"
  APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"; mkdir -p "$APPS"
  M1=application/vnd.openxmlformats-officedocument.wordprocessingml.document; M2=application/msword; M3=application/vnd.oasis.opendocument.text
  printf '%s\n' "[Desktop Entry]" "Type=Application" "Name=LibreOffice Writer" "Exec=/bin/bash \"$ZIEL/ggg-libreoffice\" --writer %F" "Icon=x-office-document" "MimeType=$M1;$M2;$M3;" "Terminal=false" > "$APPS/ggg-writer.desktop"
  update-desktop-database "$APPS"
  xdg-mime default ggg-writer.desktop $M1 $M2 $M3
  kbuildsycoca6 || kbuildsycoca5
) >/dev/null 2>&1 9>&-

pruefen || ende "Es fehlt noch etwas, siehe oben."
echo "FERTIG. Bitte alle Hermes-Fenster schließen und 'Hermes Agent' neu starten."
