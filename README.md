# Turnier-Timer 🥏

Zeitnehmer und Ansagen-Automat für Frisbee-Turniere (und alles andere, was in Spiel-/Pausen-Takten
läuft). Der Laptop spielt Musik über Spotify. Der Timer zählt Spielzeit und Pausen herunter,
spielt an festgelegten Zeitpunkten Ansagen und Jingles ab und dreht die Musik währenddessen
automatisch leiser.

![Dashboard](docs/dashboard.png)

**Was er kann**

- Spiel → Pause → Spiel … im Loop, endlos oder mit fester Rundenzahl
- optionale **Mittagspause** nach Spiel N und ein **Ende**-Block mit eigenen Ansagen
- **automatischer Start** zu einer Uhrzeit, mit Zeitplan-Vorschau und Prognose des Turnierendes
- **Ansagen an frei definierbaren Zeitpunkten**, z. B. „Noch 3 Minuten", „Halbzeit", „Pause endet in 1 Minute"
- **Spotify-Ducking**: Musik wird für jede Ansage leiser gedreht (oder pausiert) und danach wieder hochgeblendet
- **Soundboard** für spontane Sounds, eigene MP3s einfach per Drag & Drop
- **Jingle-Baukasten**: Sounds und gesprochene Texte (7 Offline-Stimmen) zu neuen Jingles zusammensetzen
- übersteht Abstürze und Neustarts: Der Timer macht dort weiter, wo er war
- läuft komplett **offline** im Browser; kein Standby, solange er läuft

---

## Inhalt

1. [Voraussetzungen](#voraussetzungen)
2. [Installation](#installation)
3. [Am Turniertag – Kurzanleitung](#am-turniertag--kurzanleitung)
4. [Das Dashboard im Detail](#das-dashboard-im-detail)
5. [Ansagen („Kacheln")](#ansagen-kacheln)
6. [Soundboard](#soundboard)
7. [Jingle-Baukasten](#jingle-baukasten)
8. [Lautstärke & Spotify](#lautstärke--spotify)
9. [Eigene Audios schneiden](#eigene-audios-schneiden)
10. [Testen vor dem Turnier](#testen-vor-dem-turnier)
11. [Dateien & Ordner](#dateien--ordner)
12. [Fehlerbehebung](#fehlerbehebung)
13. [Rechtliches zu Musik](#rechtliches-zu-musik)
14. [Lizenz](#lizenz)

---

## Voraussetzungen

- **Linux mit PipeWire** (Standard bei Ubuntu ab 22.10, Linux Mint 22, Fedora, Debian 12 …).
  Benötigt werden `pw-play` und `pactl` (Version 16 oder neuer).
- **Python 3.8+**. Der Timer selbst braucht nur die Standardbibliothek.
- Ein **Browser** (Firefox, Chrome …)
- Optional: die **Spotify-Desktop-App** für die Musik. Ohne Spotify funktioniert alles außer dem
  automatischen Leiserdrehen.
- Für den Jingle-Baukasten: `python3-venv` und etwa 300 MB Platz (1 Stimme) oder 700 MB (alle 7 Stimmen)

## Installation

```bash
git clone https://github.com/AndyDamm/Jingle_organizer.git
cd Jingle_organizer
./setup.sh                  # Grundausstattung mit Stimme „Thorsten"
# oder
./setup.sh --alle-stimmen   # zusätzlich 6 weitere Stimmen (Deutsch & Englisch)
./setup.sh --ohne-sprache   # nur der Timer, ohne Jingle-Baukasten
```

`setup.sh`
- prüft, ob alle nötigen Programme vorhanden sind, und sagt dir, was fehlt,
- richtet die Offline-Sprachsynthese ([Piper](https://github.com/OHF-Voice/piper1-gpl)) in `.venv/` ein,
- lädt die Stimmen nach `voices/`,
- legt den Startmenü-Eintrag „Turnier-Timer" an.

Das Skript kann jederzeit erneut ausgeführt werden, z. B. um weitere Stimmen nachzuladen.

## Am Turniertag – Kurzanleitung

1. Laptop ans Netz, Lautsprecher anschließen, **Spotify starten** und eine Playlist abspielen.
2. **Turnier-Timer starten**: im Startmenü oder mit `./start.sh`. Der Browser öffnet sich automatisch.
3. Unter **Ablauf** eintragen: Spielzeit, Pause, Rundenzahl, ggf. Mittagspause und die Uhrzeit
   des ersten Spiels.
4. Rechts im **Zeitplan** die gelb umrandete Vorschau prüfen. Dort steht auch, wann das Turnier
   voraussichtlich endet.
5. **„✔ Ablauf aktivieren"** drücken. Der Timer wartet nun und startet zur eingetragenen Uhrzeit
   von selbst („⏰ startet automatisch um …"). Ohne Uhrzeit startest du mit **„▶ Jetzt starten"**.
6. Fertig. Ab jetzt laufen alle Ansagen automatisch.

**Beenden:** Browser-Tab schließen oder „⏻ Timer beenden" drücken. Das Programm beendet sich und
Spotify bekommt seine normale Lautstärke zurück. Läuft das Turnier noch, fragt der Browser vorher nach.

## Das Dashboard im Detail

### Countdown (oben)

Großer Countdown des laufenden Blocks. Die Farbe zeigt die Phase: **grün** = Spiel,
**orange** = Pause, **blau** = Mittagspause, **lila** = Ende, **grau** = Warten auf die Startzeit. Darunter stehen die nächsten Ansagen
mit Restzeit. Während die Uhr angehalten ist, blinkt der Countdown gelb.

### Steuerknöpfe

| Knopf | Taste | Wirkung |
|---|---|---|
| ▶ Jetzt starten | | Turnier sofort mit Spiel 1 starten (ignoriert eine eingetragene Uhrzeit) |
| ⏸ Pause / ▶ Weiter | Leertaste | Uhr anhalten, z. B. bei Gewitter oder Verletzung. Beim Fortsetzen verschiebt sich der restliche Plan |
| −1 min / +1 min | | laufenden Block kürzen oder verlängern |
| ⏱ Restzeit stellen | | Countdown auf einen Wert setzen, z. B. `16:00`, wenn ein Spiel 4 Minuten zu spät angefangen hat. Ansagen kommen trotzdem zur richtigen Zeit |
| ⏭ Nächster Block | N | laufenden Block beenden und den nächsten sofort starten |
| 🔇 Jingle stopp | S | laufenden Sound abbrechen |

Die Tastenkürzel sind abgeschaltet, solange der Cursor in einem Eingabe- oder Auswahlfeld steht
(z. B. beim Tippen eines Kachelnamens oder im Baukasten).

### Ablauf

| Feld | Bedeutung |
|---|---|
| Spiel (min) | Spielzeit pro Spiel |
| Pause (min) | Pause zwischen zwei Spielen |
| Runden | Anzahl Spiele. **0 = endlos**: dann gibt es kein Turnierende und keinen Ende-Block |
| Mittagspause nach Spiel | nach diesem Spiel kommt statt der normalen Pause die Mittagspause (0 = keine) |
| Mittagspause (min) | Dauer der Mittagspause |
| Erstes Spiel um | Uhrzeit für den automatischen Start (leer = Start von Hand) |

Änderungen sind zuerst nur ein **Entwurf**: Die Felder werden gelb umrandet und der Zeitplan zeigt
eine Vorschau. Erst **„Ablauf aktivieren"** übernimmt die Werte, „Verwerfen" nimmt sie zurück.
Läuft das Turnier schon, fragt „Ablauf aktivieren“ zuerst, ob der Timer zurückgesetzt werden soll
(zurück auf Spiel 1, Start zur eingetragenen Uhrzeit). Wer nicht zurücksetzt, bekommt die neuen Zeiten
ab dem nächsten Block. Eine geänderte oder gelöschte Startzeit setzt einen laufenden Timer immer zurück.

**„⟲ Neu ab Startzeit"** (z. B. nach einem Testlauf, nur bei laufendem oder beendetem Turnier): Der Zeitplan zeigt zuerst als Vorschau, wie es
neu aussehen würde. Nach der Bestätigung stoppt der laufende Timer, alles geht zurück auf Spiel 1
und das Turnier startet automatisch zur eingetragenen Uhrzeit. Ist die Uhrzeit schon vorbei, geht es
nur zurück auf Spiel 1 und du startest mit „Jetzt starten".

### Zeitplan (rechts)

Alle Blöcke mit Uhrzeiten und das voraussichtliche Turnierende. Ein Klick auf eine Zeile springt
zu diesem Block und startet ihn sofort, falls der Plan mal komplett durcheinandergeraten ist.

### Protokoll

Was wann passiert ist: gestartete Blöcke, abgespielte Ansagen, Fehler. „Reset" setzt das Turnier
auf Spiel 1 zurück.

## Ansagen („Kacheln")

![Ansagen, Soundboard, Baukasten](docs/dashboard_komplett.png)

Jede Kachel ist eine Ansage, die zu einem bestimmten Zeitpunkt in einer Phase abgespielt wird.
Die Kacheln sind nach Phasen gruppiert und innerhalb einer Phase nach Zeitpunkt sortiert. So
siehst du den „Rhythmus" auf einen Blick.

| Phase | wann |
|---|---|
| **Spiel** | in jedem Spiel |
| **Pause** | in jeder normalen Pause |
| **Mittagspause** | nur in der Mittagspause (wenn unter „Ablauf" eingeschaltet) |
| **Ende** | nach dem letzten Spiel (nur mit fester Rundenzahl), z. B. „Danke an alle Teams", „Siegerehrung in 10 Minuten" |

Pro Kachel einstellbar:
- **Name**: hineinklicken und tippen
- **Zeitpunkt**: X Minuten *nach Beginn* oder *vor Ende* des Blocks (0 = genau bei Beginn/Ende,
  0,5 = 30 Sekunden). Beim Ende-Block: Minuten nach Turnierende.
- **Phase**: in welchem Block die Ansage kommt

Unter dem Namen steht, welche Datei die Kachel abspielt (der Name aus dem Soundboard bzw. der
hochgeladenen Datei).

Knöpfe: ▶ anhören · ✕ Datei entfernen (Kachel bleibt, es läuft dort aber nichts) · 📁 Datei
auswählen · 🗑 Kachel löschen. **„＋ Ansage"** legt eine neue Kachel in der jeweiligen Phase an.
**„Standard wiederherstellen"** setzt alle Kacheln und ihre Dateien auf den Ausgangszustand zurück.

**Eine Datei auf eine Kachel legen**, auf drei Wegen:
1. MP3/WAV aus dem Dateimanager auf die Kachel ziehen
2. einen Soundboard-Knopf auf die Kachel ziehen
3. 📁 klicken und eine Datei auswählen

Ist ein Block kürzer als der Zeitpunkt einer Ansage (z. B. „noch 5 min" bei einem 3-Minuten-Spiel),
wird diese Ansage übersprungen. Ansagen, die mehr als 15 Sekunden verpasst wurden (etwa nach einem
Neustart), werden nicht nachgeholt.

Mitgeliefert sind fertige Ansagen auf Deutsch (Spielstart, Noch 1/2/3/4/5/10 Minuten, Spielende,
Cap, Pausenstart, Pausenende, Mittagspause, Turnierende) sowie Fanfare, Gong, Horn und ein
10-Sekunden-Countdown.

## Soundboard

Jede Audiodatei in `jingles/` erscheint als Knopf. Ein Klick spielt sie sofort ab (Spotify wird
dabei leiser).
- **Hinzufügen**: Dateien auf das Soundboard ziehen, „＋ Dateien hinzufügen…" klicken oder direkt
  in den Ordner `jingles/` kopieren. Der Knopf erscheint nach etwa einer Sekunde.
- **Löschen**: mit der Maus über den Knopf fahren und ✕ klicken.
- Formate: **MP3, WAV, OGG, FLAC, OPUS** (M4A/AAC vorher umwandeln, z. B. mit Audacity)

## Jingle-Baukasten

Setzt beliebig viele Bausteine zu einem neuen Jingle zusammen:

| Baustein | Einstellungen |
|---|---|
| 🗣 Text sprechen | Text, Stimme, Stimmung (bei „Thorsten emotional": belustigt, wütend, flüsternd, verschlafen, betrunken …), Tempo |
| ♪ Sound | eine Datei aus dem Soundboard, auch eigene MP3s. Soundboard-Knöpfe lassen sich direkt in den Baukasten ziehen |
| ⏸ Stille | Pause in Sekunden |

Mit ↑↓ änderst du die Reihenfolge. **„▶ Vorhören"** spielt das Ergebnis ab, ohne es zu speichern.
**„💾 Ins Soundboard speichern"** legt eine WAV in `jingles/` an. Über das Auswahlfeld daneben setzt
du sie auf Wunsch gleich als Ansage auf eine Kachel. Sprache wird automatisch auf „Radio-Lautstärke"
gebracht. Der Inhalt des Baukastens bleibt im Browser gespeichert.

**Stimmen** (alle offline, über `./setup.sh --alle-stimmen`):

| Stimme | Sprache |
|---|---|
| Thorsten | Deutsch, männlich, beste Qualität (Standard) |
| Thorsten emotional | Deutsch, 8 Stimmungen |
| Karlsson | Deutsch, männlich |
| Kerstin, Ramona | Deutsch, weiblich |
| Alan | Englisch (UK), männlich |
| Lessac | Englisch (US), weiblich |

Weitere Stimmen: `.onnx` und `.onnx.json` von
[huggingface.co/rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices) nach `voices/`
legen und die Seite neu laden.

Die mitgelieferten Standard-Jingles erzeugt `tools/make_jingles.py`. Um Texte zu ändern, die
Liste `JINGLES` darin bearbeiten und `.venv/bin/python tools/make_jingles.py` ausführen.

## Lautstärke & Spotify

| Regler | Wirkung |
|---|---|
| 🔊 Jingles | Lautstärke aller Ansagen und Soundboard-Sounds (75–150 %). Wirkt auch auf einen Jingle, der gerade läuft |
| 🎵 Musik normal | Spotify-Lautstärke |
| 🎵 Musik während Jingle | so laut bleibt Spotify während einer Ansage (z. B. 15 %) |

Grob mit dem Schieberegler, fein mit dem Wert rechts daneben: Zahl eintippen und Enter, oder −/+ für
1-%-Schritte (gedrückt halten läuft weiter).

Modus: **Musik leiser drehen** (Standard), **Musik pausieren** oder **Musik nicht anfassen**.
„▶ Probe" spielt einen Gong zum Einpegeln. Am besten vorher mit der echten Anlage einstellen.

Technisch: Der Timer findet den Spotify-Stream in PipeWire und regelt dessen App-Lautstärke
(wie im Lautstärkemixer). Andere Player lassen sich in `turnier.py` (Klasse `Spotify`) ergänzen.

## Eigene Audios schneiden

Empfehlung: **Audacity** (`sudo apt install audacity` oder als Flatpak
`flatpak install flathub org.audacityteam.Audacity`).
- Ausschnitt markieren → *Bearbeiten → Entfernen spezial → Audio außerhalb der Auswahl entfernen*
- Ein- und Ausblenden: *Effekt → Einblenden/Ausblenden*
- Gleich laute Jingles: *Effekt → Lautheit normalisieren* auf etwa **−14 LUFS**
- *Datei → Exportieren* als MP3 oder WAV → aufs Soundboard oder eine Kachel ziehen

Für schnelles Zuschneiden ohne Neukodierung: **LosslessCut**.

## Testen vor dem Turnier

```bash
./test.sh          # 30-facher Zeitraffer: ein 20-Minuten-Spiel dauert 40 Sekunden
./test.sh --mute   # dasselbe ohne Ton
```

Der Test nutzt Port 8766 und einen eigenen Spielstand. Einstellungen und Kacheln teilt er sich
mit dem normalen Timer.

Checkliste:
- [ ] Ansagen über die echte Anlage anhören und Lautstärken einstellen
- [ ] Probelauf mit `./test.sh` bei laufendem Spotify
- [ ] Playlist in Spotify offline verfügbar machen (Funknetz auf dem Platz!)
- [ ] Laptop-Energieeinstellungen: Bildschirm darf aus, aber kein Standby (`start.sh` verhindert
      Standby automatisch, sofern `systemd-inhibit` vorhanden ist)
- [ ] Bluetooth-Box? Manche verschlucken den Anfang eines Sounds. Lieber ein Kabel nehmen

## Dateien & Ordner

| Pfad | Inhalt |
|---|---|
| `turnier.py` | das Programm (Webserver, Timer, Audio). Nur Python-Standardbibliothek |
| `ui.html` | die Oberfläche |
| `start.sh` | Start ohne Standby, Meldungen ohne Terminal in `turnier.log` |
| `test.sh` | Zeitraffer-Test |
| `setup.sh` | Einrichtung |
| `jingles/` | Soundboard, mitgelieferte und eigene Sounds |
| `slots/` | Dateien der Ansage-Kacheln (wird beim ersten Start angelegt) |
| `settings.json` | deine Einstellungen und Kacheln (wird beim ersten Start angelegt) |
| `tools/make_jingles.py` | erzeugt die Standard-Jingles |
| `tools/compose.py` | Generator für den Jingle-Baukasten |
| `voices/`, `.venv/` | Stimmen und Sprachsynthese (von `setup.sh` angelegt) |

`settings.json`, `slots/`, `voices/` und `.venv/` sind persönlich bzw. groß und stehen in `.gitignore`.

Kommandozeile: `python3 turnier.py --help` (Optionen `--port`, `--speed`, `--sim-start HH:MM`,
`--fresh` = gespeicherten Turnierstand verwerfen, `--mute`, `--no-browser`).

## Fehlerbehebung

| Problem | Lösung |
|---|---|
| Roter Balken „ALTE Version" | Ein älteres Timer-Programm läuft noch: alle Timer-Fenster schließen oder `pkill -f turnier.py`, dann neu starten |
| „Keine Verbindung zum Timer-Programm" | Das Programm wurde beendet. Neu starten, der Turnierstand bleibt erhalten |
| „Spotify spielt nicht" | Spotify muss gerade abspielen, damit sein Audio-Stream existiert |
| Jingles zu leise oder zu laut | Regler „Jingles" anpassen. Eigene Dateien in Audacity auf −14 LUFS normalisieren |
| Kein Ton bei Jingles | Systemlautstärke und Ausgabegerät prüfen; Fehlermeldungen stehen im Protokoll bzw. in `turnier.log` |
| Baukasten: „Sprachsynthese nicht eingerichtet" | `./setup.sh` ausführen |
| Port belegt | Der Timer läuft schon. Der Browser öffnet dann einfach die laufende Instanz |

## Rechtliches zu Musik

Die Spotify-Nutzungsbedingungen erlauben nur die private Nutzung. Musik bei öffentlichen
Veranstaltungen ist in Deutschland in der Regel GEMA-pflichtig. Kläre das mit dem Veranstalter.
Für Jingles eignen sich lizenzfreie Quellen wie Pixabay, freesound.org (CC-Lizenz beachten) oder
die YouTube Audio Library.

Die mitgelieferten Ansagen wurden mit der Piper-Stimme „Thorsten" erzeugt (Datensatz unter CC0).

## Lizenz

[PolyForm Noncommercial 1.0.0](LICENSE.md): Nutzen, Verändern und Weitergeben ist für **nicht-kommerzielle
Zwecke** erlaubt, also privat, in Vereinen, Schulen und gemeinnützigen Organisationen. Kommerzielle
Nutzung, etwa ein Verkauf oder ein Einsatz in einem gewinnorientierten Unternehmen, ist nicht erlaubt.
Bei Weitergabe muss der Copyright-Hinweis erhalten bleiben.

---

© Dr. Andreas Damm
