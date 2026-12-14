# Word-Skill für Hermes auf JupyterHPC

Mit diesem Skill kann **Hermes Agent** auf [JupyterHPC](https://jupyter.hpc.gwdg.de) (GWDG/KISSKI) Word-Dateien bearbeiten: zusammenfassen, kommentieren, lektorieren und an einen Zeitschriftenstil anpassen. Alle Textänderungen erscheinen als nachverfolgte Änderungen, das Original bleibt unverändert.

Entstanden in den KI-Sessions der GGG (Universität Göttingen). **Das ist ein Prototyp**, kein offizielles Angebot der GWDG.

*English: A skill and MCP server that let the Hermes agent on GWDG's JupyterHPC edit Word files live in LibreOffice, with tracked changes. No root, no shared folder, no open port. Run `bash installieren.sh`. Tool messages and documentation are in German.*

## Voraussetzungen

- JupyterHPC-Server mit **AI Agents → KDE → CPU**
- eigener SAIA-Schlüssel, eingetragen über „Setup SAIA API Key“
- „Hermes Agent“ wurde einmal gestartet und wieder geschlossen
- etwa 2,5 GB freier Platz im eigenen Home-Verzeichnis (dauerhaft belegt werden rund 800 MB)

## Installieren

**Weg 1: Hermes macht es.** Diesen Text in Hermes einfügen:

> Installiere den Word-Skill in meinem eigenen Bereich. Führe genau diese Befehle aus und schreibe keine eigenen Skripte:
> 1. `git clone https://github.com/culturalpolicylab/hermes-word-skill.git ~/hermes-word-skill`
> 2. `nohup bash ~/hermes-word-skill/installieren.sh > ~/hermes-word-skill.log 2>&1 &`
> 3. Sieh jede Minute mit `tail -n 8 ~/hermes-word-skill.log` nach, bis dort FERTIG oder ABBRUCH steht. Starte die Installation nicht ein zweites Mal.
>
> Nenne mir dann die letzten Zeilen.

**Weg 2: selbst im Terminal** (Programm „Konsole“):

```bash
git clone https://github.com/culturalpolicylab/hermes-word-skill.git ~/hermes-word-skill
bash ~/hermes-word-skill/installieren.sh
```

Danach **alle Hermes-Fenster schließen und „Hermes Agent“ neu starten**.

## Ausprobieren

Im Ordner „Meine Texte“ liegt ein erfundener Übungstext mit absichtlichen Fehlern.

```text
Nutze den Skill libreoffice-dokumente. Öffne „Meine Texte/Übungstext.docx“ und fasse den Text in drei Sätzen zusammen. Ändere nichts.
```

```text
Nutze den Skill libreoffice-dokumente. Schreibe höchstens fünf Kommentare an den Rand von „Meine Texte/Übungstext.docx“. Achte auf die Argumentation. Ändere nichts am Text. Speichere als Übungstext_Feedback.docx.
```

```text
Nutze den Skill libreoffice-dokumente. Korrigiere Rechtschreibung, Grammatik und Zeichensetzung in „Meine Texte/Übungstext.docx“. Speichere als Übungstext_Lektorat.docx.
```

```text
Nutze den Skill libreoffice-dokumente. Passe „Meine Texte/Übungstext.docx“ an den Hausstil der ZfdG an. Speichere als Übungstext_ZfdG.docx.
```

## Was die Installation macht

1. Sie lädt LibreOffice 25.8.7.3 von der Document Foundation, prüft die Prüfsumme und packt es ohne Adminrechte aus. Ein vorhandenes LibreOffice lässt sich mit `GGG_LO=/pfad` nutzen.
2. Sie legt Werkzeug und LibreOffice in `~/.local/share/hermes-word-skill` und den Skill in den eigenen Hermes-Ordner.
3. Sie sichert die Hermes-Konfiguration, ändert dort zwei Einstellungen und trägt das Werkzeug ein. Schlägt das fehl, stellt sie die Sicherung wieder her.
4. Sie sorgt dafür, dass Word-Dateien per Doppelklick in LibreOffice statt im Archivprogramm Ark aufgehen.

```bash
bash ~/hermes-word-skill/installieren.sh --pruefen     # nur nachsehen
bash ~/hermes-word-skill/installieren.sh --entfernen   # Skill und Werkzeug wieder austragen
```

`--entfernen` lässt die zwei Einstellungen, die Word-Zuordnung, das Programm und die eigenen Texte stehen.

## Grenzen

- **Ergebnis immer selbst prüfen.** Im Test fand das Standardmodell etwa die Hälfte der eingebauten Fehler. Es hält sich nicht immer an Vorgaben, zum Beispiel an die Zahl der Kommentare.
- Tabellen, Textfelder und Endnoten kann Hermes mit diesem Werkzeug nicht lesen.
- Die Stilregeln für ZfdG und NJW sind eine eigene Auswahl (`werkzeug/stile/`), keine offizielle Fassung der Zeitschriften.
- Jede Anfrage zählt auf das SAIA-Kontingent der eigenen Person.
- Der Text geht zur Verarbeitung an das in Hermes gewählte Modell. Vertrauliche Texte nur nach den Regeln der eigenen Einrichtung verwenden.
- Den SAIA-Schlüssel nie in Chats, Screenshots oder dieses Repository stellen.

## Für die GWDG

Vorschlag zur standardmäßigen Einrichtung und bekannte Stolpersteine: [docs/GWDG.md](docs/GWDG.md)

## Herkunft

Der Werkzeugzuschnitt ist angelehnt an [mcp-libre](https://github.com/jwingnut/mcp-libre) (MIT). LibreOffice wird nicht mitgeliefert, sondern beim Installieren von der Document Foundation geladen.
