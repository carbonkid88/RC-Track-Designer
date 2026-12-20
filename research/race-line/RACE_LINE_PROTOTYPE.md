# Kurvenorientierter Race-Line-Prototyp

Der Prototyp verwendet die geordnete Streckenmittellinie und die zugehörigen Elemente. Direkt verbundene gleichgerichtete Bögen werden zusammengefasst. Zwischen zwei Bögen mit höchstens 1,5 Fahrbahnbreiten Abstand entsteht eine gemeinsame Gruppe. So werden Haarnadeln, gleichgerichtete Kombinationen und Richtungswechsel auch über Bauteilgrenzen hinweg erfasst. Gruppierung und Interpolation berücksichtigen den Übergang geschlossener Strecken.

Pro Gruppe werden Leitpunkte auf der Anfahrt und Ausfahrt sowie je zusammenhängendem Bogen ein Scheitel gesetzt. Eine gegenläufige Kombination erhält einen gemeinsamen Seitenwechsel. Fünf Varianten testen unterschiedlich tiefe Scheitel, eine mittige sowie spiegelbildlich frühere und spätere Positionen und unterschiedliche Außenanteile. Jede Variante wird zunächst für die gesamte Strecke geprüft. Danach erfolgt ein begrenzter gruppenweiser Austausch bei unveränderten übrigen Varianten. Lange Geraden bekommen keine regelmäßigen Zwischenstützpunkte.

Der seitliche Versatz wird kubisch mit Nullsteigung an den Leitpunkten interpoliert. Dadurch bleibt er zwischen den beiden vorgegebenen Werten. Die Linie folgt dabei der metrischen Referenz statt einer freien Catmull-Rom-Kurve, die bei weit auseinanderliegenden Punkten abschneiden kann. Geschlossene Übergänge verwenden dieselbe Interpolation. Eine freie Zentimeterkorrektur an einzelnen Abtastpunkten entfällt.

Alle Kandidaten werden im Abstand von höchstens 3,5 cm entlang der Referenzstation geprüft. Die bestehende Punkt-zu-Element-Mittellinien-Distanz wird nur gegen das an der Station zugeordnete Element geprüft. Damit kann eine benachbarte Fahrspur eine Abweichung nicht versehentlich bestätigen. Die Prüfung verwendet den vorhandenen Sicherheitsabstand. Fehlende zulässige Kandidaten führen zu einer Fehlermeldung. Die Prüfung ist abtastbasiert und verwendet das Distanzmodell mit gerundeten Enden, also keinen exakten Flächennachweis an Elementstößen.

Die Bewertung minimiert die Länge plus gewichtete Krümmungsintegrale. Verwendet werden 0,07 für quadrierte Krümmung, zusätzlich 0,12 für quadrierte Überschreitungen von 1 m⁻¹ und 0,012 für die integrierte quadrierte Krümmungsänderung. Die Krümmung wird auf einer annähernd 15 cm gleichmäßigen Abtastung bestimmt. Leitpunkte strukturieren die Kandidaten, die Kosten wählen zwischen ihnen. Länge hat Gewicht 1. Radien und Glätte wirken als Gegenpol zum Kurvenschneiden.

## Herrenhaide

Erkannte Gruppen in numerischer Durchlaufrichtung, mit Startstation und Bogenwinkeln in Grad:

| Start | Bogenwinkel |
|---:|---|
| 19,0 m | −180, +130, −170 |
| 38,7 m | +40 |
| 43,4 m | +165 |
| 51,3 m | −165 |
| 68,0 m | −90, −90, +90, +90, −90, −90 |

| Linie | Länge | Griffe | Betrag Versatz Mittel / Max. | Krümmung RMS / Max. | Rechenzeit |
|---|---:|---:|---:|---:|---:|
| Mittellinie | 82,95 m | – | 0 / 0 m | 0,508 / 1,068 m⁻¹ | – |
| Bisherige Automatik | 82,93 m | 30 | 0,001 / 0,012 m | 0,508 / 1,077 m⁻¹ | 2,50 s |
| Manuelle Referenz | 72,88 m | 21 | 0,216 / 0,781 m | 0,563 / 4,120 m⁻¹ | – |
| Prototyp | 77,32 m | 26 | 0,104 / 0,630 m | 0,534 / 1,521 m⁻¹ | 0,68 s |

Die Versatzmessung verwendet die nächstgelegene Referenzstation und ist in engen Parallelpassagen mehrdeutig. Die Mittelwerte unterscheiden sich wegen der gleichmäßigeren metrischen Abtastung vom früheren Referenzbericht. Der Prototyp ist 5,61 m kürzer als die bisherige Automatik, liegt aber 4,44 m über der manuellen Referenz. Die höhere Spitzenkrümmung gegenüber der Automatik zeigt den Zielkonflikt zwischen Einkürzen und lokalen Radien. Die Scheitel werden innerhalb der zusammengefassten Bögen gewählt. In gegenläufigen Gruppen verläuft der Seitenwechsel durch die Mitte, während die manuelle Referenz den Wechsel freier vorziehen oder verzögern kann.

Die SVGs liegen in `artifacts/race-line-prototype/`. Alle drei Dateien verwenden dieselbe Darstellung in metrischen Koordinaten. Die graue Fahrbahn ist eine maßstäbliche visuelle Annäherung mit Mittellinienstrichen. Reproduzierbar mit `research/race-line/compare_race_line_prototype.py` und dem Pfad zur Herrenhaide-Projektdatei sowie dem Ausgabeordner als Argumenten. Das Skript lädt das Projekt nur in den Arbeitsspeicher.

## Herrenhaide2 und Fahrtrichtung

Herrenhaide2 bleibt eine qualitative Referenz. Seine 17 Stützpunkte verteilen sich auf eine obere Passage mit einem Abstand von 17 m und enge Übergänge mit Abständen ab 0,90 m. Das stützt die Verwendung weniger Leitpunkte auf langen Geraden. Aus den Barrieren wird keine Fahrtrasse rekonstruiert.

Die Kandidaten verwenden frühe und späte Scheitel symmetrisch. Die numerische Durchlaufrichtung ist keine Aussage zur Rennrichtung. Eine explizite Richtung wäre besonders für Schikanen mit kurzem Zwischenstück nützlich, wenn der Ausgang der zweiten Kurve Vorrang vor dem ersten Scheitel haben soll. Die gruppenweise Suche kann bei Gleichstand von der numerischen Reihenfolge abhängen. Eine Richtungsumkehr-Invarianz wurde nicht nachgewiesen.

## Integration

Zuerst die SVGs visuell prüfen und zusätzliche Strecken mit wechselnder Breite und dicht benachbarten Fahrbahnen messen. Danach Ein- und Ausfahrtprofile sowie tangentiale Glätte an Referenzbauteilgrenzen genauer prüfen. Die Kurve ist derzeit entlang der abgetasteten Referenz aufgebaut. Die Stützpunkte allein speichern die interpolierte Geometrie noch nicht reproduzierbar im Editorformat. Vor der Integration muss geklärt werden, wie stationierte Leitpunkte und freie nachträgliche Bearbeitung zusammen gespeichert und abgetastet werden.
