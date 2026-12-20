# Race-Line-Forschung / Race Line Research

Die Automatik wurde nach fünf Forschungsphasen vorerst eingestellt. Dieses Archiv enthält die damalige Geometrie, den kurvenorientierten Prototyp und dessen Vergleichsskript und Tests. Der letzte Stand der manuellen Race Line liegt als Quelltext und Tests unter [manual-snapshot](manual-snapshot/). Der Snapshot dient der Dokumentation und ist kein eigenes startbares Paket.

This archive preserves automatic and manual Race Line development separately from the v0.5.0 editor and its Windows package.

- [Kurvenorientierter Prototyp](RACE_LINE_PROTOTYPE.md) und [untersuchte Referenzen](RACE_LINE_REFERENCES.md)
- [Gesamtvergleich und Phase 1](artifacts/external-raceline-results/BERICHT.md)
- [Phase 2 mit Desktop- und Rust-Benchmark](artifacts/external-raceline-results/RACELINECALC.md)
- [Phase 3 mit geometrischen Grenzfällen](artifacts/external-raceline-results/phase3/BERICHT.md)
- [Phase 4 mit analytischem Fahrkorridor](artifacts/external-raceline-results/phase4/BERICHT.md)
- [Phase 5 mit Korridorgrenzen für Optimierer](artifacts/external-raceline-results/phase5/BERICHT.md)

Das [Ergebnisarchiv](research-results.7z) enthält Messdaten, Grafiken, Skripte und frühere Ergebnisarchive. Entpacke es in diesen Forschungsordner, um den Ordner `artifacts/` und die oben verlinkten Berichte zu erhalten. Die Vergleichsläufe verwendeten separate externe Installationen unter Windows. Das Archiv enthält deren Ergebnisse und Adapter.

Die archivierten Prototyptests lassen sich separat mit `python -m pytest research/race-line/test_race_line_prototype.py` aus dem Repository ausführen.
