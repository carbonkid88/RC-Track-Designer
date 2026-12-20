# Race-Line-Referenzen Herrenhaide und Herrenhaide2

Die Projekte wurden aus `C:\Users\Administrator\Documents\RaceTracks\Herrenhaide.rct.json` und `C:\Users\Administrator\Documents\RaceTracks\Herrenhaide2.rct.json` geladen. Die Vergleichsautomatik lief auf einer Kopie im Arbeitsspeicher. Die Originaldateien wurden nicht gespeichert.

| Merkmal | Herrenhaide | Herrenhaide2 |
|---|---|---|
| Modus und Fläche | Streckenmodus, 25 × 12 m | Hallenmodus, 25 × 12 m |
| Elemente | 12 Geraden, 7 Links- und 11 Rechtskurven | 11 gerade und 6 gekrümmte Begrenzungen |
| Breite | 2,00 m Fahrbahn | 0,10 m Begrenzungen |
| Manueller Verlauf | Geschlossen, 21 Stützpunkte, 72,88 m | Geschlossen, 17 Stützpunkte, 68,16 m |
| Validierung im Editor | Gültig | Keine erkannten Kollisionen, Korridor nicht vollständig prüfbar |
| Startmarkierungen | Keine | Start/Ziel bei (7,79; 10,94) m, 179,32°; fünf Startplätze mit jeweils 0° |

Die fünf Startplätze liegen in Erzeugungsreihenfolge bei x = 8,70 / 10,27 / 12,22 / 14,06 / 15,97 m. Sie stehen abwechselnd bei y ≈ 11,56 m und 10,45 m. Die Nummerierung gibt die Platzierungsreihenfolge an. Die Orientierung ist ein Hinweis auf die Fahrzeuge, enthält aber keine verbindliche Fahrtrichtung. Eine Start-/Ziellinie kann in beiden Richtungen überquert werden. Ebenso lässt sich die Reihenfolge der Stützpunkte eines geschlossenen Rings umkehren. Die Fahrtrichtung ist damit in keinem der Projekte eindeutig festgelegt.

## Vergleich in metrischen Projektkoordinaten

| Herrenhaide | Länge | Stützpunkte | Seitlicher Versatz (min. bis max.) | Mittlerer Betrag |
|---|---:|---:|---:|---:|
| Referenzmittellinie | 82,95 m | – | 0 m | 0 m |
| Aktuelle Automatik | 82,93 m | 30 | −0,002 bis +0,011 m | 0,001 m |
| Manuelle Referenz | 72,88 m | 21 | −0,786 bis +0,690 m | 0,245 m |

Die Versätze wurden durch Projektion auf die Normale der jeweils nächstgelegenen Referenzstation geschätzt. Die Vorzeichen beziehen sich auf die numerische Durchlaufrichtung. Bei eng benachbarten Streckenabschnitten und dort, wo die manuelle Linie quer zur Mittellinie verläuft, ist diese Zuordnung nicht eindeutig. Die Werte sind abtastpunktgewichtet und keine garantierten Abstände zur Fahrbahnkante.

Die manuelle Linie bleibt auf der langen oberen Geraden nahe der Mitte und nutzt an mehreren Bögen deutlich die Innenseite. Bei Referenzstation 20,5 m liegt sie etwa 0,77 m in Richtung des Kurveninneren. Im gegenläufigen Bogen bei 24,8 m wechselt sie auf die andere Seite (ca. 0,63 m nach innen), um 28,8 m wieder zurück (ca. 0,54 m nach innen). Dazwischen liegt die Linie bei 22,4 m wieder nahe der Mitte. Auf der unteren Geraden liegen mehrere Messstationen bei einem ähnlichen Versatz von ca. 0,18 m. Auf der gut 18 m langen oberen Geraden der manuellen Linie gibt es keinen dazwischenliegenden Stützpunkt, in Kurvenkombinationen dagegen Abstände bis hinunter zu 0,74 m. Die Automatik nimmt an beiden Kurvenrichtungen fast dieselbe Position wie die Mittellinie ein. Ein exakter Beginn der Einlenkbewegung lässt sich aus dieser Nächste-Nachbar-Auswertung ohne bestätigte Fahrtrichtung nicht bestimmen.

Herrenhaide2 zeigt dieselbe ungleiche Verteilung der Griffe: 17,00 m zwischen den beiden Stützpunkten auf der oberen Passage und 0,90 m zwischen den zwei aufeinanderfolgenden Punkten im engen oberen rechten Übergang. Der Verlauf verbindet dort Richtungsänderungen mit wenigen Punkten und bildet die Barrieren nicht als parallele Offsetlinie nach. Eine eindeutige geometrische Mittellinie oder prozentuale Korridorausnutzung lässt sich aus dieser Begrenzungsanordnung nicht ableiten. Deshalb wurde dort keine Automatik erzeugt.

Die diskrete Spitzenkrümmung beträgt für Herrenhaide ca. 1,00 m⁻¹ auf der Mittellinie, 1,01 m⁻¹ in der Automatik und 5,15 m⁻¹ manuell, für Herrenhaide2 manuell 2,38 m⁻¹. Das entspricht lokalen Stichprobenradien von rund 1,00 / 0,99 / 0,19 bzw. 0,42 m. Die Werte entstehen auf den jeweiligen Abtastgittern und reagieren stark auf einzelne enge Übergänge und die lokale Glättung. Eine kurze manuelle Linie kann also mit höheren punktuellen Krümmungsspitzen einhergehen. Ein globales Minimum der Spitzenkrümmung als einziges Leitbild kann diese Referenzen nicht reproduzieren.

## Empfehlung für die nächste Implementierung

1. Im Streckenmodus aus der geordneten Geometrie Kurvengruppen und ihre Verbindungsgeraden ableiten. Bogenrichtung und Kurvenwechsel sind aussagekräftiger als die isolierte Winkelgröße einzelner Bauteile.
2. Pro Gruppe mehrere zulässige Leitpunktfolgen aus Eingang, Scheitel und Ausgang erzeugen. Einen Richtungswechsel in einer Schikane gemeinsam planen. Auf langen Geraden wenige Punkte genügen lassen. Ohne gesicherte Fahrtrichtung beide Orientierungen betrachten oder richtungsneutrale Kandidaten priorisieren.
3. Kandidaten kontrolliert interpolieren und metrisch gegen Fahrbahn und Sicherheitsabstand prüfen. Überlappungen und enge Parallelpassagen erfordern eine Zuordnung zum richtigen Korridorabschnitt statt einer globalen Nächste-Nachbar-Suche. Ungültige Teilstücke lokal nacharbeiten.
4. Erst dann eine begrenzte Feinoptimierung für Übergänge und übermäßige Krümmung einsetzen. Auch Scheitelposition, Wechsel zwischen Bögen und Länge berücksichtigen. Beide Referenzen zur visuellen und metrischen Prüfung nutzen, zusätzliche Layouts gegen Überanpassung heranziehen.

Wiederverwendbar sind die Streckentopologie, metrische Referenz und Normalen, die Korridorprüfung als Ausgangspunkt, lokale Stützpunktverfeinerung, manuelle Bearbeitung, Projektformat und das gemeinsame Sampling für Anzeige, Länge und Druck. Für den Hallenmodus ist eine automatische Korridorrekonstruktion ein eigenständiges Problem. Seine manuelle Linie liefert Hinweise zur Leitpunktverteilung und Glättung, aber keinen verlässlichen Trainingswert für den seitlichen Abstand zur Mitte.
