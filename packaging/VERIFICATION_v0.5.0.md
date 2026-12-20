# Technische Verifikation v0.5.0

- Ausgangspunkt auf develop: `a24ead3832df4c74d374f97d264a81602f00b44a`.
- Windows 10 x64 (19045), Python 3.14.0, PyInstaller 6.22.3 und portabel bereitgestelltes Inno Setup 6.7.4.
- 296 Anwendungstests bestanden. Beide Modi, Sprachen, Designs und Maßsysteme sowie Projektkompatibilität, Druckrenderer und PDF-Export sind durch die Anwendungstests abgedeckt.
- One-Folder-Build und Installer erfolgreich erstellt. Beide tragen Version 0.5.0 in den Windows-Dateieigenschaften. Das ZIP enthält 215 geprüfte Einträge. Paketinhalt aus dem Programmordner geprüft, einschließlich Qt, Icons, Übersetzungen, Lizenz und Release Notes.
- Beta-2-ZIP und Release-ZIP separat entpackt und gestartet. Der Release-Fenstertitel meldete v0.5.0. Der Installer wurde in einem separaten temporären Programmordner im aktuellen Benutzerkonto installiert. Die installierte EXE entsprach der portablen EXE und startete. Nach Deinstallation waren EXE und Test-Deinstallationseintrag entfernt.
- Beta 2 hatte keinen Installer. Der getestete Umstieg bestand aus paralleler Installation neben der portablen Testkopie. Deren EXE und eine separate Testprojektdatei blieben bytegleich. Die drei vorhandenen Einstellungen für Sprache, Design und Maßsystem behielten ihre Werte.
- Offen bleiben der vollständige manuelle Funktionsdurchlauf mit der installierten EXE, ein physischer Windows-Drucktest und die Verifikation auf einem separaten Windows-11-PC ohne Entwicklungsumgebung. Die Pakete sind unsigniert.
