---
name: libreoffice-dokumente
description: Word-Dokumente (.docx) live in LibreOffice lektorieren, korrigieren, ueberarbeiten oder mit Feedback-Kommentaren versehen - mit nachverfolgten Aenderungen. Verwenden, sobald jemand eine .docx-Datei pruefen, korrigieren, umformatieren, kommentieren oder an die Vorgaben einer Zeitschrift (ZfdG, NJW) anpassen lassen moechte.
---
# Word-Dokumente bearbeiten (LibreOffice)

Nur die Werkzeuge des MCP-Servers `ggg-libreoffice` nutzen. Keine eigenen Skripte, keine .docx entpacken.
Sparsam arbeiten: Jeder Werkzeugaufruf verbraucht Kontingent.

1. `dokument_oeffnen` mit passender `aufgabe` (korrigieren, kommentieren, hausstil, lesen, frei), dann `absaetze_lesen`:
   - Ganzer Text: von=1.
   - Nur ein Kapitel oder eine Stelle gewuenscht (z. B. "nur das Fazit"): `absaetze_lesen` mit kapitel="Fazit". Die Gliederung
     steht in der Antwort von `dokument_oeffnen`. Nur dieses Kapitel bearbeiten, dann speichern.
   - Stelle unbekannt: `text_suchen`. Zeilen des Inhaltsverzeichnisses sind nicht das Kapitel selbst.
   - "NICHT AUSGEFUEHRT" ist keine Stoerung: Hinweis lesen, Aufruf anpassen, weitermachen.
2. Abschnitt Satz fuer Satz pruefen und ALLES dazu in EINEM Aufruf eintragen, mit `weiter_ab` (Nummer steht am
   Abschnittsende). Der naechste Abschnitt kommt dann automatisch. So weiter bis zum Ende.
   - Lektorat: `korrekturen_eintragen`. Nur echte Fehler, keine Geschmacksfragen:
     Wortwahl, Inhalt, Namen, Zahlen, Literaturangaben und woertliche Zitate bleiben. Besonders auf das/dass und
     Kommas vor Nebensaetzen achten.
   - Feedback: `kommentare_setzen`. Konkret, begruendet, mit Vorschlag; keine Quellen erfinden.
   - Hausstil einer Zeitschrift: `dokument_oeffnen` mit aufgabe=hausstil und hausstil=zfdg oder njw liefert die Regeln.
     Nur diese Regeln anwenden. Je Abschnitt EIN Aufruf `korrekturen_eintragen` mit korrekturen UND kommentare.
     Am Ende `ueberschriften_nummerieren`. Fehlendes nur anmerken, keine Quellen, Abstracts oder Angaben erfinden.
   - Fussnoten haben die Nummern 9001, 9002, ... und kommen nach dem Haupttext.
   - Umformulieren auf Wunsch: `absatz_neu_schreiben`.
3. Nicht eingetragene Korrekturen hoechstens einmal wiederholen, dann weitermachen.
4. `speichern_unter` mit neuem Namen. Kurz auf Deutsch berichten: NUR was unter
   FUER DEN BERICHT steht, und was unsicher ist. Das Fenster zeigt danach schon die neue Datei, nicht erneut oeffnen.
