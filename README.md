# METAR/TAF Flugwetter – Custom Integration für Home Assistant

Liest METAR (aktuelle Wetterbeobachtung) und TAF (Vorhersage) für einen
beliebigen ICAO-Flugplatzcode über die öffentliche, unauthentifizierte
[NOAA Aviation Weather API](https://aviationweather.gov/data/api/) aus
und stellt die Werte als Sensor-Entities in Home Assistant bereit.

Voreingestellt ist **EDHL** (Lübeck-Blankensee), es kann aber jeder
gültige ICAO-Code eingerichtet werden.

## Installation via HACS (empfohlen)

1. In Home Assistant **HACS → oben rechts die drei Punkte →
   Benutzerdefinierte Repositories** öffnen.
2. Repository-URL eintragen: `https://github.com/jetlon/metar-taf-flugwetter`
3. Kategorie **Integration** auswählen → **Hinzufügen**.
4. Danach in HACS nach **„METAR/TAF Flugwetter"** suchen und
   herunterladen.
5. Home Assistant **vollständig neu starten** (ein YAML-Reload reicht bei
   neuen Custom Integrations nicht).
6. **Einstellungen → Geräte & Dienste → Integration hinzufügen** →
   „METAR/TAF Flugwetter" suchen → hinzufügen (siehe Schritt 3 unten für
   die Konfiguration).

Updates erscheinen künftig automatisch in HACS, sobald ein neuer
GitHub-Release/Tag im Repo veröffentlicht wird.

## Installation (manuell, ohne HACS)

1. Den Ordner `custom_components/metar_taf` in dein Home Assistant
   `config`-Verzeichnis kopieren:

   ```
   /config/custom_components/metar_taf/
       __init__.py
       config_flow.py
       const.py
       coordinator.py
       manifest.json
       sensor.py
       weather.py
       strings.json
       translations/de.json
   ```

2. Home Assistant **vollständig neu starten** (ein einfaches YAML-Reload
   reicht bei neuen Custom Integrations nicht).

3. **Einstellungen → Geräte & Dienste → Integration hinzufügen** →
   "METAR/TAF Flugwetter" suchen → hinzufügen. Dabei werden der
   **ICAO-Code** (Standard: EDHL) und das **Abfrageintervall in
   Minuten** (Standard: 15) abgefragt. Beides lässt sich später über
   **Konfigurieren** ändern (ICAO-Code nur durch Neueinrichtung).

4. Es erscheint ein Gerät mit folgenden Entities:

   **Sensoren:**
   - Temperatur (°C)
   - Taupunkt (°C)
   - Windrichtung – als Himmelsrichtung (z. B. "NW"), Gradzahl als
     Attribut "grad"; bei variablem Wind Zustand "Variabel"
   - Windgeschwindigkeit (km/h)
   - Windböen (km/h) – nur vorhanden, wenn im METAR gemeldet
   - Sichtweite (km) – mit Attribut "mindestens" (bei Cap wie ">6 SM")
   - Luftdruck / QNH (hPa)
   - Bewölkung – dichteste Schicht als ausgeschriebener deutscher Text
     (z. B. "Bedeckte Wolken" statt "OVC"), Rohcode sowie alle Schichten
     (Bedeckungsgrad + Höhe) als Attribut
   - Flugkategorie (VFR/MVFR/IFR/LIFR) – mit Roh-METAR-Text als Attribut
   - Wetterphänomene – vereinfacht ins Deutsche übersetzt (z. B.
     "Schauer Regen"), Rohcode als Attribut
   - Beobachtungszeit (Diagnose-Sensor)
   - TAF gültig bis – Zustand ist der Gültigkeitsende-Zeitpunkt der
     aktuellen Vorhersage, alle Vorhersage-Zeitfenster (Wind, Sicht,
     Wolken, Wetter, Änderungstyp wie TEMPO/BECMG/PROB30) sowie der
     Roh-TAF-Text liegen als Attribut "vorhersage" vor

   **Weather-Entity** (nutzbar für die Standard-Wetterkarte in Lovelace):
   - Zustand (sunny/cloudy/rainy/snowy/fog/lightning/... nach
     Home-Assistant-Standard, inkl. Tag/Nacht-Unterscheidung über die
     Sonnenstand-Entity), Temperatur, Luftdruck, rel. Luftfeuchtigkeit
     (aus Temperatur/Taupunkt berechnet), Windgeschwindigkeit/-böen/
     -richtung, Sichtweite
   - Stündliche Vorhersage aus den TAF-Zeitfenstern (Zustand, Wind,
     Sicht) – abrufbar über `weather.get_forecasts` bzw. automatisch in
     der Wetterkarte

## Warum nicht direkt metar-taf.com auslesen?

metar-taf.com ist durch eine Cloudflare Managed Challenge geschützt;
einfache HTTP-Requests (auch von Home Assistant aus) erhalten nur eine
JavaScript-Challenge-Seite statt der eigentlichen Daten. Die NOAA
Aviation Weather API liefert dieselben METAR/TAF-Rohdaten offiziell,
kostenlos und ohne Bot-Schutz.

## Wie oft aktualisieren sich die Daten?

- **METAR** wird an den meisten Flugplätzen stündlich zur vollen Stunde
  ausgegeben; automatisierte Stationen (im Rohtext an "AUTO" erkennbar,
  wie bei EDHL) melden meist **alle 30 Minuten**. Bei signifikanten
  Wetteränderungen kommt dazwischen eine SPECI-Sondermeldung.
- **TAF** wird nur **4× täglich** (00/06/12/18 UTC) neu herausgegeben
  und gilt jeweils 24–30 Stunden; bei größeren Abweichungen gibt es
  TAF-Amendments (TAF AMD).
- Das in dieser Integration einstellbare **Abfrageintervall** (Standard
  15 Minuten, änderbar über "Konfigurieren") bestimmt nur, wie oft
  *diese Integration* bei der NOAA-API nachfragt – nicht, wie oft sich
  die Daten dort selbst ändern. 15 Minuten sind ausreichend, um keine
  METAR-Aktualisierung zu verpassen, ohne die kostenlose API unnötig
  oft abzufragen.

## Mehrere Flugplätze

Die Integration unterstützt mehrere Instanzen – einfach über
"Integration hinzufügen" einen weiteren ICAO-Code einrichten.

## Repository

- GitHub: https://github.com/jetlon/metar-taf-flugwetter
- Releases: https://github.com/jetlon/metar-taf-flugwetter/releases
- Issues/Bugs: https://github.com/jetlon/metar-taf-flugwetter/issues

## Haftungsausschluss

Diese Integration dient ausschließlich privaten Zwecken (z. B.
Home-Assistant-Dashboards, Automationen, allgemeines Wetterinteresse)
und **nicht der Flugvorbereitung, Flugplanung oder sonstigen
sicherheitsrelevanten Nutzung im Luftverkehr**. Für die Flugplanung
sind ausschließlich die offiziellen, vom Luftfahrt-Wetterdienst (z. B.
DWD) freigegebenen METAR-/TAF-Meldungen sowie NOTAMs über zugelassene
Quellen (z. B. AIP, DWD AVIMET, offizielle Briefing-Systeme) zu
verwenden.

Die Daten stammen von der öffentlichen NOAA Aviation Weather API und
werden unverändert bzw. automatisiert umgerechnet/übersetzt
übernommen. Es besteht keine Kontrolle über Richtigkeit,
Vollständigkeit, Aktualität oder Verfügbarkeit dieser Quelle;
Übersetzungs- und Umrechnungsfehler in dieser Integration sind nicht
auszuschließen. Nutzung auf eigene Verantwortung, ohne jegliche
Gewährleistung.
