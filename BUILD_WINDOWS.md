# Windows-Pakete für v0.5.0 bauen

Das Skript erzeugt standardmäßig das portable ZIP. Mit dem separat
bereitgestellten Inno Setup 6.7.4 wird zusätzlich der Installer für den
aktuellen Windows-Benutzer erzeugt:

```powershell
.\build_windows.ps1 -InstallerCompiler "C:\Pfad\zu\ISCC.exe"
```

Der Installer übernimmt ausschließlich den PyInstaller-Programmordner.
Seine Ausgabe lautet `artifacts\RC-Track-Designer_v0.5.0_Setup_win64.exe`.
Für beide Pakete legt das Skript SHA-256-Dateien an. Die portable Beta 2
kann parallel bestehen bleiben. Beide Versionen verwenden dieselbe
Qt-Anwendungskennung für Benutzereinstellungen.

Die Windows-Distribution wird mit PyInstaller im One-Folder-Modus erzeugt. Die
Anwendung und sämtliche Qt-Bibliotheken bleiben dabei in einem gemeinsamen
portablen Programmordner, der als Grundlage für beide Pakete dient.

## Voraussetzungen

- Windows 10 oder 11, 64 Bit
- 64-Bit-Python 3.11 oder neuer in `.venv`
- installierte Projekt- und Testabhängigkeiten

```powershell
.venv\Scripts\python.exe -m pip install -e ".[test]"
.venv\Scripts\python.exe -m pip install -r requirements-build.txt
```

## Build

```powershell
.\build_windows.ps1
```

Das Skript führt standardmäßig alle Tests aus, leert ausschließlich die
projektspezifischen PyInstaller-Ausgaben, baut die One-Folder-Distribution,
prüft die erforderlichen Ressourcen und erzeugt anschließend:

`artifacts\RC-Track-Designer_v0.5.0_win64.zip`

Zusätzlich wird eine gleichnamige `.sha256`-Datei geschrieben. Für einen rein
technischen Wiederholungsbuild nach einem bereits erfolgreichen Testlauf kann
`-SkipTests` angegeben werden.

Die ZIP-Erzeugung verwendet das in Windows 10/11 enthaltene `tar.exe`, damit
auch die verschachtelte PyInstaller-Datei `base_library.zip` zuverlässig
verarbeitet wird.

## Enthaltene Ressourcen

- deutsche und englische JSON-Sprachdateien
- SVG-Schaltflächensymbole und Einpassen-Symbol
- carbonKID-Logo
- RC-Track-Designer-Anwendungssymbol als Mehrgrößen-ICO
- `LICENSE.txt`
- `START_HERE.txt`
- deutsche und englische Bedienungsinformationen in `README.md`
- `CHANGELOG.md`

PyInstaller legt Laufzeitdateien im Unterordner `_internal` ab. Lizenz und
Startanleitung werden zusätzlich gut sichtbar in den Programmordner kopiert.

## Versionsprüfung

Das Skript bricht ab, wenn die Paketversion nicht exakt `0.5.0` ist oder
eine erforderliche Ressource fehlt. Vor der Veröffentlichung müssen die ZIP und
die zugehörige SHA-256-Datei gemeinsam bereitgestellt werden. Die Version kann
parallel zur v0.3.0 Beta entpackt werden, da Ordner- und ZIP-Namen eindeutig
versioniert sind.

## Schreiborte zur Laufzeit

Die Anwendung schreibt keine Einstellungen in den Programmordner. `QSettings`
verwendet das Windows-Benutzerprofil beziehungsweise die Registry. Zusätzliche
Sprachdateien liegen unter dem von Qt ermittelten benutzerspezifischen
AppData-Verzeichnis. Projektdateien werden ausschließlich am im Dateidialog
gewählten Ort gespeichert.

## Externe Verifikation

Vor einer öffentlichen Beta sollte ein späterer Release-Build zusätzlich auf einem frischen
Windows-10- und Windows-11-64-Bit-System ohne Python und ohne PySide6 getestet
werden. Der Build ist nicht digital signiert; Windows SmartScreen kann daher
eine Warnung anzeigen.
