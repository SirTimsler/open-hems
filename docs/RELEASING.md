# Open HEMS veröffentlichen

Die Dateien und Links gehen von `SirTimsler/open-hems` mit dem Standardbranch `main` aus. Wenn der Repository-Name oder Eigentümer wechselt, passe die URLs im Manifest und in der Dokumentation sowie die Codeowner an.

## Vor dem ersten Upload

1. Lizenz und Repository-Namen bestätigen. Das Paket enthält die MIT-Lizenz als Vorschlag.
2. Auf einer Testinstanz einen vollständigen Durchlauf mit den vorgesehenen Eingängen machen. Prüfe PV- und Netzvorzeichen, Batterieentladung, die Waschmaschinen-Empfehlung sowie eine Eingangsfreigabe mit gültigem und fehlendem Eingang. Prüfe die neuen Funktionen am Hausanschluss mit Überlast, fehlenden Phasenmesswerten, einer gesperrten Ladefreigabe und fehlenden Tarifintervallen. Für bestehende 0.2-Installationen gelten die Update-Schritte in der [Anleitung](ANLEITUNG.md).
3. Die entpackten Dateien einschliesslich `.github/` versionieren. Prüfe vor dem Commit mit `git status --short`, dass nur Projektdateien enthalten sind.

## Öffentliches GitHub-Repository einrichten

| Einstellung | Wert |
| --- | --- |
| Name | `open-hems` |
| Sichtbarkeit | Public |
| Standardbranch | `main` |
| Description | Solar energy, per-phase load management and tariff scheduling for Home Assistant |
| Topics | `home-assistant`, `hacs`, `home-energy-management`, `solar-energy` |
| Funktionen | Issues, Actions und privates Melden von Schwachstellen aktivieren |

Diese Befehle führen den ersten Upload aus, sobald das Projekt zur Veröffentlichung freigegeben ist. Sie setzen ein leeres Ziel und die Anmeldung bei GitHub CLI voraus.

```sh
git init -b main
git add .
git commit -m "Prepare Open HEMS for HACS"
gh repo create SirTimsler/open-hems --public --source=. --remote=origin --push \
  --description "Solar energy, per-phase load management and tariff scheduling for Home Assistant"
gh repo edit SirTimsler/open-hems --enable-issues \
  --add-topic home-assistant,hacs,home-energy-management,solar-energy
```

Kontrolliere in **Actions** die beiden Home-Assistant-Testläufe, **Hassfest** und **HACS**. Die GitHub-Checks lesen unter anderem die Beschreibung, Topics und Lizenz vom veröffentlichten Repository. Die HACS-Prüfung läuft ohne übersprungene Checks. Wenn der erste Push die Prüfung vor dem Setzen der Topics startet, führe den Workflow danach mit `gh workflow run validate.yml --ref main` erneut aus.

## Release erstellen und über HACS prüfen

1. Passe bei späteren Versionen zuerst `version` in `custom_components/open_hems/manifest.json`, das Changelog und die Release-Notiz an. Die HACS-Mindestversion für Home Assistant steht in `hacs.json` und muss zur getesteten Mindestversion passen.
2. Markiere den geprüften Commit. Für 0.12.0 lauten die Befehle am geprüften Commit wie folgt.

   ```sh
   git tag -a v0.12.0 -m "Open HEMS 0.12.0"
   git push origin v0.12.0
   gh release create v0.12.0 --verify-tag --draft \
     --title "Open HEMS 0.12.0" --notes-file docs/releases/v0.12.0.md
   ```

3. Den Release-Entwurf auf GitHub prüfen und veröffentlichen. HACS lädt die Integration aus `custom_components/open_hems/` im Repository-Stand dieses Tags. Diese Struktur braucht kein separates Release-ZIP.
4. Auf einer Testinstanz mit älteren Wirkungsgradprofilen das Update und die Bereinigung prüfen. Danach eine Formel anlegen und ihren Sensor sowie die Anzeige in der Systemübersicht prüfen.
5. Das öffentliche Repository in einer Home-Assistant-Testinstanz über HACS als benutzerdefiniertes Repository vom Typ **Integration** hinzufügen. Prüfe, ob HACS die Release-Version anbietet, sie installiert und Open HEMS nach dem Neustart als Integration hinzugefügt werden kann.

[HACS-Anforderungen für Integrationen](https://www.hacs.xyz/docs/publish/integration/) · [GitHub-CLI für Releases](https://cli.github.com/manual/gh_release_create)

## Aufnahme in den HACS-Standardkatalog beantragen

Sobald Installation, CI und der öffentliche GitHub-Release geprüft sind, kann der Eigentümer oder ein Hauptmitwirkender den Eintrag beantragen.

1. [hacs/default](https://github.com/hacs/default) mit einem persönlichen GitHub-Konto forken. In einem neuen Branch ab `master` in der Datei `integration` den Eintrag `SirTimsler/open-hems` alphabetisch einfügen.
2. Den Pull Request als bearbeitbar eröffnen und die aktuelle Vorlage vollständig ausfüllen. Verwende dabei die tatsächlichen Links zum Repository, zum veröffentlichten Release und zu den erfolgreichen HACS- und Hassfest-Läufen.
3. Die Veröffentlichung über das benutzerdefinierte Repository funktioniert bereits nach erfolgreicher Installation. Die Aufnahme in den Standardkatalog erfolgt nach dem HACS-Review und Merge.

Vorgeschlagener PR-Titel

> Add Open HEMS integration

Kurzbeschreibung für die Vorlage

> Open HEMS monitors PV, grid and battery power in Home Assistant. It recommends washing-machine start windows, monitors the main fuse and manages EV charging and flexible loads based on available current and electricity tariffs.

[Offizielle HACS-Aufnahmebedingungen](https://www.hacs.xyz/docs/publish/include/)
