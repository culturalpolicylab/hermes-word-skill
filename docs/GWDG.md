# Hinweise für die GWDG: Word-Skill standardmäßig anbieten

Stand: 14.12.2026. Beobachtet im Desktop „AI Agents → KDE → CPU“ (Rocky Linux 8.10, glibc 2.28).

## Vorschlag

| Was | Wo | Warum |
|---|---|---|
| LibreOffice ins Image „AI Agents“ aufnehmen (getestet: 25.8.7.3 mit deutschem Sprachpaket) | z. B. `/opt/libreoffice25.8` | Sonst lädt jede Person rund 260 MB und belegt rund 800 MB im Home. `installieren.sh` findet `/opt/libreoffice*` selbst. |
| `werkzeug/` ins Image legen, dazu eine Datei `libreoffice-pfad` mit dem Pfad zu LibreOffice | z. B. `/opt/hermes-word-skill` | Der MCP-Server braucht keine weiteren Pakete, nur das Python von LibreOffice. |
| `SKILL.md` als vorinstallierten Skill ausliefern | `$HERMES_HOME/skills/dokumente/libreoffice-dokumente/` | Dann entfällt die Einrichtung pro Person. |
| Hermes-Vorgaben ergänzen (siehe unten) | Vorlage der `config.yaml` | Ohne sie bleibt Hermes bei MCP-Werkzeugen leicht hängen. |
| `.docx`, `.doc`, `.odt` mit LibreOffice verknüpfen | `mimeapps.list` des Desktops | Derzeit öffnet ein Doppelklick das Archivprogramm Ark. |

```yaml
tools:
  tool_search:
    enabled: "off"
tool_loop_guardrails:
  hard_stop_enabled: true
mcp_servers:
  ggg-libreoffice:
    command: /opt/libreoffice25.8/program/python
    args: ["/opt/hermes-word-skill/ggg_lo_mcp.py"]
    timeout: 300
```

Ein reiner Zwischenschritt wäre schon hilfreich: Ist nur LibreOffice im Image, dauert die Installation pro Person wenige Sekunden.

## Aufbau und Sicherheit

- MCP-Server über stdio, **kein Netzwerk-Port**. Hermes startet ihn je Person.
- Verbindung zu LibreOffice über eine private Pipe je Benutzer (`ggg_lo_<Benutzer>`).
- Der Server selbst ruft keine Dienste im Netz auf. Die Texte gehen nur über Hermes an das gewählte Modell.
- Änderungen werden nachverfolgt, das Original wird nicht überschrieben, geänderte Ziffern werden beim Korrigieren abgelehnt.

## Stolpersteine

| Problem | Ursache | Lösung |
|---|---|---|
| LibreOffice 26.x startet nicht (`GLIBC_2.34 not found`) | glibc 2.28 im Image | Reihe 25.8 nutzen |
| Hermes gerät in eine Schleife (67 Anfragen in 2 Minuten) | `tools.tool_search` versteckt MCP-Werkzeuge hinter `tool_call`; Anführungszeichen machen das verschachtelte JSON ungültig | `tool_search` aus, `hard_stop_enabled` an |
| LibreOffice fragt nach einem neuen Job, ob es fortfahren soll | Sperrdatei vom alten Knoten | Starter `ggg-libreoffice` räumt sie weg |
| LibreOffice startet unsichtbar | Bildschirmnummer wechselt je Job (`:2`, `:4`, …) | Starter erkennt den Bildschirm selbst |
| Word-Zuordnung wirkt nicht | Login-Shell setzt eigene XDG-Ordner, der KDE-Desktop nicht | `installieren.sh` übernimmt die Umgebung von `plasmashell` |
| Desktop-Symbole fehlen bei manchen Personen | `ai-desktop-icons.sh` läuft vermutlich erst mit der ersten Login-Shell | Einmal „Konsole“ öffnen; noch nicht mit einem frischen Konto bestätigt |
| SAIA meldet 429 | beobachtete Grenzen: 10 Anfragen/10 s, 400/Stunde, 800/Tag je Konto | Für Kurse Kontingent einplanen |

## Was getestet ist

- Auf dem HPC mit einem Konto: dieselbe Konfiguration und derselbe MCP-Server mit LibreOffice im Projektordner (Zusammenfassen, Kommentieren, Lektorat).
- In einem Rocky-Linux-8-Container: `installieren.sh` mit eigenem LibreOffice, wiederholte Ausführung, Fehlerfall, Entfernen und ein Word-Durchlauf ohne KI. Hermes war dort durch eine Attrappe ersetzt.
- **Noch offen:** `installieren.sh` aus diesem Repository auf dem HPC und mit einem zweiten Konto.

Tests ohne LibreOffice: `for t in tests/t_*.py; do python3 $t; done`. Sie geben Ergebnisse zum Ansehen aus und brechen nicht bei Abweichungen ab.
