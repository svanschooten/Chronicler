"""German message catalogue."""

MESSAGES = {
    "app": {
        "name": "Chronicler",
        "tagline": "Gespräche bewahren.",
    },
    "nav": {
        "archive": "Archiv",
        "tasks": "Aufgaben",
        "settings": "Einstellungen",
    },
    "tags": {
        "add": "Schlagwort hinzufügen",
        "failed": "Die Schlagwörter konnten nicht geändert werden: {error}",
        "filter": "Nach Schlagwort filtern",
        "all": "Alle Schlagwörter",
    },
    "common": {
        "cancel": "Abbrechen",
        "save": "Speichern",
        "delete": "Löschen",
        "close": "Schließen",
        "unknown": "Unbekannt",
        "ok": "OK",
        "thousands_separator": ".",
    },
    "settings": {
        "title": "Einstellungen",
        "subtitle": "Einstellungen für diesen Rechner und Arbeitsbereich.",
        "appearance": {
            "title": "Darstellung",
            "dark_mode": "Dunkler Arbeitsbereich",
            "dark_mode_description": "Eine gedämpfte Oberfläche zum Lesen langer Transkripte.",
            "language": "Sprache der Oberfläche",
            "language_description": (
                "Die Sprache, in der Chronicler seine eigenen Beschriftungen anzeigt."
            ),
        },
        "workspace": {
            "title": "Arbeitsbereich",
            "local": "Lokaler Arbeitsbereich",
            "not_configured": "Nicht eingerichtet",
            "not_used_thin": "Wird als Thin Client nicht verwendet.",
            "choose": "Ordner für den Arbeitsbereich wählen",
            "changed": "Arbeitsbereich auf {path} gesetzt. Starten Sie Chronicler neu.",
        },
        "connection": {
            "title": "Verbindung",
            "change": "Ändern",
            "components_busy": "Warte, bis die Komponenten installiert oder entfernt sind.",
            "remote_server": "Entfernter Server",
            "service_layer": "Dienstschicht",
            "local_ready": "Lokale Dienste sind bereit.",
            "thin_client": "Thin Client",
            "server_side": (
                "Transkription, Normalisierung und Zusammenfassungen laufen auf dem Server, "
                "mit dessen Konfiguration."
            ),
            "full_stack": "Vollinstallation",
        },
        "autostart": {
            "title": "Mit Windows starten",
            "description": (
                "Öffnet Chronicler minimiert, wenn du dich anmeldest, damit die Freigabe nach "
                "einem Neustart weiterläuft."
            ),
        },
        "sharing": {
            "title": "Diesen Arbeitsbereich freigeben",
            "description": (
                "Andere Computer in deinem Netzwerk können ihn dann nutzen, solange Chronicler "
                "hier geöffnet ist."
            ),
            "warning": (
                "Die Verbindung ist nicht verschlüsselt. Gib ihn nur in einem Netzwerk frei, "
                "dem du vertraust, etwa zu Hause. Windows fragt möglicherweise, ob Chronicler "
                "(oder Python) das Netzwerk nutzen darf: Erlaube private Netzwerke."
            ),
            "enter_there": (
                "Öffne auf dem anderen Computer Einstellungen > Verbindung > Ändern, wähle Thin "
                "Client und gib ein:"
            ),
            "several": (
                "Dieser Computer hat mehrere Adressen. Wähle eine andere, wenn der andere "
                "Computer keine Verbindung bekommt."
            ),
            "no_network": "Dieser Computer ist mit keinem Netzwerk verbunden.",
            "new_key": "Neuer Schlüssel",
            "new_key_confirm": (
                "Jeder verbundene Computer verliert die Verbindung, bis du dort den neuen "
                "Schlüssel eingibst."
            ),
            "key_is_fixed": (
                "Dieser Schlüssel kommt aus CHRONICLER_API_KEY. Ändere ihn dort und starte "
                "Chronicler dann erneut."
            ),
            "copy": "Kopieren",
            "copied": "Kopiert",
            "copy_failed": "Kopieren fehlgeschlagen: {error}",
            "failed": "Der Arbeitsbereich konnte nicht freigegeben werden: {error}",
            "on": "Im Netzwerk freigegeben",
            "not_now": "Zurzeit nicht freigegeben",
            "not_now_description": (
                "Dieser Arbeitsbereich war freigegeben, und Chronicler gibt ihn beim nächsten "
                "Start wieder frei. Schalte oben ein, um es jetzt zu versuchen."
            ),
            "forget": "Nicht mehr freigeben",
        },
        "transcription": {
            "title": "Standardwerte für Transkription",
            "subtitle": (
                "Die Startwerte einer Transkriptionsaufgabe. Jeder Wert ist pro Aufgabe änderbar."
            ),
            "language": "Sprache der Aufnahme",
            "language_description": "Leer lassen, um die Sprache je Aufnahme zu erkennen.",
            "model_size": "Whisper-Modell",
            "model_size_description": "Größere Modelle sind genauer und langsamer.",
            "no_speech_threshold": "Stilleschwelle",
            "no_speech_threshold_description": (
                "Wie sicher das Modell sein muss, dass ein Abschnitt Stille ist, bevor er "
                "verworfen wird. Senken Sie den Wert bei erfundenen Sätzen."
            ),
            "skip_silence": "Stille überspringen",
            "skip_silence_description": (
                "Zuerst die Sprache suchen und nur diese transkribieren. Verhindert "
                "erfundenen Text und gibt den Zeilen genauere Zeiten. "
                "Ausschalten, wenn sehr leise Sprache fehlt."
            ),
            "normalize_first": "Audio vor der Transkription normalisieren",
            "normalize_first_description": (
                "Jede Aufnahme zuerst angleichen. Bereits normalisierte Aufnahmen werden "
                "übersprungen."
            ),
        },
        "extras": {
            "title": "Optionale Komponenten",
            "checking": "Wird geprüft...",
            "waiting": "Wartet...",
            "installing": "Wird installiert...",
            "installed": "Installiert",
            "outdated": "Update verfügbar",
            "updated": "Nach einem Neustart aktualisiert",
            "update": "Aktualisieren",
            "update_title": "Die Komponenten aktualisieren?",
            "update_confirm": (
                "Alle installierten Komponenten werden zusammen aktualisiert. Dabei werden "
                "bis zu {size} heruntergeladen. Die neuen Versionen gelten nach einem Neustart."
            ),
            "removing": "Wird entfernt...",
            "removed": "Nach einem Neustart entfernt",
            "remove": "Entfernen",
            "undo": "Rückgängig",
            "remove_title": "{name} entfernen?",
            "remove_confirm": (
                "Funktioniert weiter, bis Chronicler neu startet. "
                "Eine erneute Installation ist jederzeit möglich."
            ),
            "by_hand": (
                "Chronicler kann in dieser Python-Umgebung keine Pakete installieren. In "
                "einem Terminal:"
            ),
            "confirm_title": "{name} installieren?",
            "confirm": "Dabei werden {size} heruntergeladen. Du kannst solange weiterarbeiten.",
            "auto_install": "Ohne Rückfrage installieren",
            "auto_install_description": (
                "Eine optionale Komponente herunterladen und installieren, sobald "
                "eine Funktion sie braucht, statt vorher zu bestätigen."
            ),
        },
        "cleaning": {
            "title": "Bereinigung",
            "hallucination_phrases": "Halluzinierte Phrasen",
            "hallucination_phrases_description": (
                "Whisper erfindet sie bei Stille, etwa den Abspann der untertitelten Videos, "
                "mit denen es trainiert wurde. Eine pro Zeile. Die Bereinigung entfernt eine "
                "Zeile, in der sonst nichts steht."
            ),
            "hallucination_match": "Phrasenvergleich",
            "hallucination_match_description": (
                "Wie Phrasen verglichen werden: normalized ignoriert Groß- und Kleinschreibung "
                "sowie Satzzeichen, regex liest selbst hinzugefügte Phrasen als Muster."
            ),
            "repetition_window": "Wiederholungsfenster (Sekunden)",
            "repetition_window_description": (
                "Eine Zeile entfällt, wenn sie in diesem Fenster die vorige Zeile derselben "
                "Person wiederholt."
            ),
            "strip_patterns": "Entfernungsmuster",
            "strip_patterns_description": (
                "Reguläre Ausdrücke, die aus jeder Zeile entfernt werden. Einer pro Zeile."
            ),
        },
        "restore_defaults": "Standardwerte wiederherstellen",
        "llm": {
            "title": "Sprachmodell",
            "provider": "Anbieter",
            "provider_description": "Wo Zusammenfassungen erzeugt werden.",
            "provider_none": "Deaktiviert",
            "provider_openai_compatible": "OpenAI-kompatibler Server",
            "provider_llama_cpp": "Lokale Modelldatei",
            "base_url": "Server-URL",
            "base_url_description": "Zum Beispiel http://localhost:8080/v1",
            "api_key": "API-Schlüssel",
            "model": "Standardmodell",
            "model_description": "Im Zusammenfassungsdialog vorausgewaehlt. Optional.",
            "api_key_description": "Leer lassen, wenn das Gateway keinen braucht.",
            "model_path_description": "Die zu ladende .gguf-Datei.",
            "model_path": "Modelldatei (.gguf)",
            "test": "Verbindung testen",
            "test_ok": "Mit {model} verbunden.",
            "test_failed": "Modell nicht erreichbar: {error}",
            "testing": "Wird geprueft...",
            "test_empty": "Verbunden, aber es wurden keine Modelle aufgelistet.",
            "not_configured": "Nicht eingerichtet",
        },
        "saved": "Einstellungen gespeichert.",
        "save_failed": "Einstellungen konnten nicht gespeichert werden: {error}",
    },
    "forms": {
        "regex_hint": "z. B. ^([A-Z]+):\\s+(.*)$",
        "chronicle_title": "Titel der Chronicle",
        "create_title": "Neue Chronicle anlegen",
        "create": "Anlegen",
        "title": "Titel",
        "description": "Beschreibung",
        "kind": "Art",
        "kind_hint": "z. B. Podcast, D&D-Sitzung, Besprechung",
        "duration": "Dauer",
        "duration_hint": "z. B. 1h 24m",
        "edit_title": "Chronicle bearbeiten",
        "regex": "Zeilenmuster",
        "speaker_group": "Gruppenindex Sprecher",
        "text_group": "Gruppenindex Text",
        "timestamp_group": "Gruppenindex Zeitstempel (optional)",
        "timestamp_group_hint": "Leer lassen, wenn die Datei keine Zeitstempel hat",
        "select_and_import": "Datei waehlen und importieren",
    },
    "archive": {
        "subtitle": "Deine eigenstaendigen Gespraechsprojekte.",
        "import_into": "In diese Chronicle importieren",
        "no_description": "Keine Beschreibung",
        "link": "Externe Chronicle verknuepfen",
        "load_failed": "Fehler beim Laden der Chronicles: {error}",
        "title": "Archiv",
        "empty": "Noch keine Chronicles.",
        "search": "Chronicles und das darin Gesagte durchsuchen",
        "new": "Neue Chronicle",
        "import": "Importieren",
        "speakers": "{count} Sprecher",
        "no_tags": "Keine Schlagwörter",
        "unknown_duration": "Unbekannte Dauer",
        "in_transcripts": "Gesagt in",
        "more_matches": "Weitere Zeilen passen - suche in der Chronik, um alle zu sehen.",
        "transcript_search_failed": "Die Transkripte konnten nicht durchsucht werden: {error}",
    },
    "tasks": {
        "heading": "Aufgaben verarbeiten",
        "subtitle": "Scribes arbeiten weiter, auch wenn du Chronicler schliesst.",
        "search": "Aufgaben suchen",
        "hide_completed": "Erledigte Aufgaben ausblenden",
        "clear_finished": "Abgeschlossene Aufgaben löschen",
        "clear_title": "Abgeschlossene Aufgaben löschen?",
        "clear_message": (
            "Erledigte Aufgaben werden aus der Liste entfernt. "
            "Fehlgeschlagene behalten ihren Fehler, außer du löschst sie auch."
        ),
        "clear_cancel": "Abbrechen",
        "clear_done_only": "Nur erledigte",
        "clear_with_failed": "Erledigte und fehlgeschlagene",
        "cleared": "{count} Aufgaben gelöscht",
        "retry_tooltip": "Diese Aufgabe erneut ausfuehren",
        "cancel_tooltip": "Diese Aufgabe abbrechen",
        "cancelled": "Aufgabe abgebrochen",
        "not_cancelled": "Die Aufgabe war bereits fertig oder kann nicht gestoppt werden",
        "requeued": "Aufgabe erneut eingereiht",
        "load_failed": "Fehler beim Laden der Aufgaben: {error}",
        "status": "Status: {status}",
        "created": "Erstellt {time}",
        "next_attempt": "Nächster Versuch {time}",
        "started": "Gestartet {time}",
        "completed": "Abgeschlossen {time}",
        "empty": "Noch keine Aufgaben.",
        "queued_normalize": "Normalisierung von '{name}' eingereiht",
        "queued_transcribe": "Transkription von '{name}' als {speaker} eingereiht",
    },
    "transcript": {
        "edit": "Transkript bearbeiten",
        "done": "Bearbeitung beenden",
        "add_speaker": "Sprecher '{name}' hinzufügen",
        "empty_line": "(leere Zeile)",
        "delete_line": "Diese Zeile loeschen",
        "line_window": "Zeilen {first}-{last} von {total}",
        "line_window_timed": "Zeilen {first}-{last} von {total} · {start}-{end}",
        "first_lines": "Erste Zeilen",
        "previous_lines": "Vorherige Zeilen",
        "next_lines": "Nächste Zeilen",
        "last_lines": "Letzte Zeilen",
        "fullscreen": "Vollbild",
        "fullscreen_exit": "Vollbild verlassen",
        "delete_line_title": "Diese Zeile loeschen?",
        "delete_line_message": (
            'Damit wird "{excerpt}" aus dem Transkript entfernt. '
            "Das kann nicht rueckgaengig gemacht werden."
        ),
        "save_failed": "Aenderung konnte nicht gespeichert werden: {error}",
        "line_save_failed": "Die Zeile bei {time} konnte nicht gespeichert werden: {error}",
        "title": "Transkript",
        "loading": "Transkript wird geladen...",
        "empty": "Transkript ist leer oder wird noch verarbeitet.",
        "error": "Fehler beim Laden des Transkripts: {error}",
        "find": "Im Transkript suchen",
        "no_matches": "Keine Zeile enthält '{query}'.",
        "match_count": "{count} passende Zeilen",
        "match_count_capped": (
            "Die ersten {count} passenden Zeilen. Weitere Wörter grenzen die Suche ein."
        ),
        "newer_version": (
            "Diese Chronik wurde mit einer neueren Chronicler-Version erstellt. Aktualisiere "
            "Chronicler, um sie zu öffnen. Die Datei wurde nicht geändert."
        ),
        "show_timestamps": "Zeitstempel anzeigen",
        "chronicle": "Chronicle",
        "speakers": "Sprecher",
        "speakers_identified": "{count} erkannt",
        "tags": "Schlagwörter",
    },
    "actions": {
        "import_audio": "Audio importieren",
        "import_transcript": "Transkript importieren",
        "clean": "Transkript bereinigen",
        "clean_queued": "Bereinigungsaufgabe eingereiht",
        "restore": "Vorherige Version wiederherstellen",
        "restore_title": "Eine vorherige Version wiederherstellen?",
        "restore_message": (
            "Ersetzt das aktuelle Transkript von '{title}' durch eine Kopie von vor einer "
            "Bereinigung, einem Import oder einer erneuten Transkription. Die aktuelle Version "
            "wird zuerst gesichert, das lässt sich also rückgängig machen."
        ),
        "restore_option": "{kind} - {time}",
        "snapshot_kind": {
            "clean": "Vor dem Bereinigen",
            "import": "Vor einem Import",
            "transcribe": "Vor erneutem Transkribieren",
            "restore": "Vor einer Wiederherstellung",
        },
        "no_snapshots": "Es gibt noch keine frühere Version zum Wiederherstellen.",
        "restored": "Vorherige Version wiederhergestellt",
        "audio_added": "Audioquelle '{name}' hinzugefügt",
        "audio_created": "'{title}' erstellt und Audioquelle hinzugefügt",
        "import_created": "'{title}' erstellt und Transkriptimport eingereiht",
        "append_queued": "Anhängen des Transkripts eingereiht",
        "import_queued": "Transkriptimport eingereiht",
        "linked": "'{title}' verknüpft - {count} Sprecher",
        "clean_title": "Transkript bereinigen?",
        "clean_message": (
            "Beim Bereinigen von '{title}' werden Füllzeilen und Wiederholungen entfernt und "
            "aufeinanderfolgende Beiträge zusammengeführt. Vorher wird eine Kopie im Ordner "
            "snapshots gespeichert."
        ),
        "identify_speakers": "Sprecher erkennen",
        "speakers_found": "{count} Sprecher gefunden",
        "summarize": "Zusammenfassung erstellen",
        "summarize_unavailable": "KI-Modell einrichten, um Zusammenfassungen zu nutzen",
        "edit": "Chronicle bearbeiten",
        "updated": "Chronicle aktualisiert",
        "gone": "Diese Chronicle existiert nicht mehr.",
        "delete": "Chronicle loeschen",
        "delete_title": "Chronicle loeschen?",
        "delete_message": (
            "Damit werden '{title}', ihr Transkript und alle eingereihten Aufgaben "
            "endgueltig geloescht. Das kann nicht rueckgaengig gemacht werden."
        ),
        "deleted": "'{title}' geloescht",
        "delete_failed": "Chronik konnte nicht geloescht werden: {error}",
        "failed": "Fehler: {error}",
        "link_not_found": "{path} kann nicht verknüpft werden: Die Datei wurde nicht gefunden",
        "link_not_chronicler": "{path} kann nicht verknüpft werden: Keine Chronicler-Datenbank",
        "link_newer_version": (
            "{path} kann nicht verknüpft werden: Mit einer neueren Chronicler-Version erstellt"
        ),
        "link_unreadable": ("{path} kann nicht verknüpft werden: Nicht lesbar ({detail})"),
        "link_not_allowed": (
            "{path} kann nicht verknüpft werden: Liegt außerhalb der Ordner, die der Server "
            "für Chroniken erlaubt"
        ),
        "transcript_exists_title": "Es gibt schon ein Transkript",
        "transcript_exists_message": (
            "Diese Chronicle hat bereits ein importiertes Transkript. Mit der neuen Datei "
            "ueberschreiben oder deren Zeilen anhaengen?"
        ),
        "append": "Anhaengen",
        "overwrite": "Ueberschreiben",
    },
    "sources": {
        "title": "Quellen",
        "empty": "Noch keine Audioquellen.",
        "load_failed": "Fehler beim Laden der Audioquellen: {error}",
        "not_registered": "Noch nicht registriert",
        "unread": "Datenbank belegt, für Details aktualisieren",
        "no_speaker": "Kein Sprecher",
        "missing": "Fehlt",
        "missing_cannot_transcribe": "'{name}' liegt nicht mehr auf der Festplatte.",
        "transcribed": "Transkribiert",
        "transcribing": "Wird transkribiert",
        "normalize": "Diese Spur normalisieren",
        "normalize_unavailable": "Lautheitsnormalisierung ist hier nicht verfuegbar",
        "transcribe_unavailable": "Transkription ist hier nicht verfuegbar",
        "normalized": "Normalisiert",
        "failed": "Fehlgeschlagen",
        "record": "Neue Quelle aufnehmen",
        "speaker_saved": "Sprecher auf {speaker} gesetzt",
    },
    "transcribe": {
        "title": "{name} transkribieren",
        "message": (
            "Diese Werte gelten nur fuer diesen Lauf; die Standardwerte "
            "stehen in den Einstellungen."
        ),
        "speaker": "Sprecher",
        "speaker_required": "Sprechernamen waehlen oder eingeben",
        "language": "Sprache",
        "model": "Whisper-Modell",
        "threshold": "Stilleschwelle",
        "threshold_invalid": "Zahl zwischen 0 und 1 eingeben",
        "skip_silence": "Stille überspringen",
        "skip_silence_hint": "Ausschalten und erneut transkribieren, wenn leise Sprache fehlt.",
        "normalize_first": "Audio zuerst normalisieren",
        "already_normalized": "Eine normalisierte Kopie ist vorhanden und wird verwendet.",
        "save_speaker": "Nur Sprecher speichern",
        "start": "Transkription starten",
        "start_again": "Erneut transkribieren",
        "start_offset": "Startversatz (Sekunden)",
        "start_offset_invalid": "Eine Anzahl Sekunden eingeben, 0 oder mehr",
        "replaces_edits": (
            "Diese Spur ist bereits transkribiert. "
            "Erneutes Transkribieren ersetzt ihre Zeilen, auch bearbeitete."
        ),
    },
    "recording": {
        "no_devices": "Keine Audioeingabegeräte gefunden. Unter WSL wird dafür WSLg benötigt.",
        "title": "Quelle aufnehmen",
        "device": "Eingabegerät",
        "name": "Dateiname",
        "default_name": "aufnahme.wav",
        "ready": "Bereit zur Aufnahme.",
        "recording": "Nimmt auf...",
        "recorded": "{seconds}s aufgenommen.",
        "start": "Starten",
        "stop": "Stoppen",
        "save": "In Chronicle speichern",
        "saved": "'{name}' zur Chronicle hinzugefügt",
        "failed": "Aufnahme konnte nicht gespeichert werden: {error}",
        "unavailable": "Aufnahme ist in dieser Sitzung nicht verfügbar.",
    },
    "summaries": {
        "title": "Zusammenfassungen",
        "empty": "Noch keine Zusammenfassungen.",
        "generate": "Zusammenfassung erzeugen",
        "generate_action": "Erzeugen",
        "generate_message": "Lassen Sie die Anweisung leer, um die Voreinstellung zu verwenden.",
        "queued": "Zusammenfassung eingereiht",
        "read": "Diese Zusammenfassung lesen",
        "untitled": "Ohne Titel",
        "model": "Modell",
        "name": "Name",
        "prompt": "Anweisung",
        "prompt_hint": "Wie soll diese Zusammenfassung geschrieben werden?",
        "delete_title": "Zusammenfassung löschen",
        "delete_message": (
            "Zusammenfassung {number} löschen? Das kann nicht rückgängig gemacht werden."
        ),
        "read_transcript": "Vollständiges Transkript lesen",
        "open_folder": "Chronicle ordner öffnen",
        "folder_failed": "Ordner konnte nicht geöffnet werden: {error}",
    },
    "export": {
        "menu": "Exportieren",
        "tooltip": "Transkript exportieren",
        "plaintext": "Klartext (.txt)",
        "plaintext_timestamps": "Klartext mit Zeitstempeln (.txt)",
        "srt": "Untertitel (.srt)",
        "html": "HTML (.html)",
        "pdf": "PDF (.pdf)",
        "zip": "Chronicle-Archiv (.zip)",
        "zip_title": "Chronicle-Archiv exportieren",
        "zip_message": (
            "Das Archiv enthält die eigene Datenbank dieser Chronicle - Transkript, Sprecher und "
            "Zusammenfassungen -, sodass sie anderswo als verknüpfte Chronicle geöffnet werden "
            "kann. Audio ist deutlich größer als der Rest und bleibt außen vor, sofern nicht "
            "angefordert."
        ),
        "zip_include_sources": "Audioquellen einbeziehen",
        "zip_confirm": "Exportieren",
        "saved": "Exportiert nach {path}",
        "failed": "Fehler beim Exportieren: {error}",
        "write_failed": "Fehler beim Schreiben der Datei: {error}",
        "no_picker": "Dateiauswahl nicht verfügbar.",
        "plaintext_title": "Transkript als reinen Text exportieren",
    },
    "extras": {
        "not_installed": (
            "{name} ist nicht installiert. Die Installation ist in den Einstellungen "
            "unter Optionale Komponenten möglich."
        ),
        "not_now": "Jetzt nicht",
        "install": "Installieren",
        "installing": "{name} wird installiert ({size})...",
        "installed": "{name} ist einsatzbereit",
        "install_failed": (
            "{name} konnte nicht installiert werden: {error}\n"
            "Der vollständige Grund steht in den Einstellungen unter Optionale Komponenten."
        ),
        "updated": (
            "Die Komponenten sind aktualisiert. Starte Chronicler neu für die neuen Versionen."
        ),
        "removed": "{name} ist weg, sobald Chronicler neu startet",
        "remove_failed": (
            "{name} konnte nicht entfernt werden: {error}\n"
            "Der vollständige Grund steht in den Einstellungen unter Optionale Komponenten."
        ),
        "system_library": (
            "Die Aufnahme braucht auch PortAudio, das Chronicler nicht installieren "
            "kann. In einem Terminal:"
        ),
        "names": {
            "transcription": "Transkription",
            "normalization": "Normalisierung",
            "recording": "Aufnahme",
            "server": "Server",
        },
        "purposes": {
            "transcription": "Audio mit Whisper transkribieren",
            "normalization": "Die Lautstärke einer Audioquelle normalisieren",
            "llm": "Ein lokales GGUF-Sprachmodell für Zusammenfassungen ausführen",
            "recording": "Audio mit einem Mikrofon aufnehmen",
            "server": "Chronicler als Server ausführen",
        },
        "notes": {
            "transcription": "Das Whisper-Modell wird beim ersten Start separat heruntergeladen.",
        },
    },
    "wizard": {
        "title": "Willkommen bei Chronicler",
        "subtitle": "Ein paar Fragen und dein Archiv ist bereit.",
        "back": "Zurück",
        "next": "Weiter",
        "finish": "Fertigstellen",
        "step": "Schritt {number} von {total}",
        "changing": {
            "title": "Verbindung ändern",
            "subtitle": "Deine jetzige Einrichtung bleibt, bis die neue funktioniert.",
            "not_moved": (
                "Dabei werden keine Chronicles verschoben. Sie bleiben auf dem Computer, auf "
                "dem sie erstellt wurden."
            ),
            "task_title": "Eine Aufgabe läuft",
            "task_running": (
                "Wenn du die Verbindung änderst, wird sie angehalten. Sie beginnt neu, sobald "
                "dieser Arbeitsbereich wieder geöffnet wird."
            ),
            "switch": "Ändern",
        },
        "language": {
            "title": "Sprache wählen",
            "description": (
                "Wird für Chroniclers eigene Beschriftungen und als Standard für neue "
                "Transkriptionen verwendet."
            ),
            "label": "Sprache",
        },
        "mode": {
            "title": "Wie soll Chronicler laufen?",
            "description": "Das lässt sich später in den Einstellungen ändern.",
            "full_stack": "Vollständig lokal",
            "full_stack_description": "Alles auf diesem Rechner speichern und verarbeiten.",
            "thin_client": "Thin Client",
            "thin_client_description": (
                "Mit einem Chronicler-Server verbinden, der die Arbeit übernimmt."
            ),
            "server_note": (
                "Damit andere Computer diesen nutzen können, wähle Vollständig lokal und "
                "schalte in den Einstellungen Diesen Arbeitsbereich freigeben ein."
            ),
        },
        "workspace": {
            "title": "Arbeitsordner wählen",
            "description": "Deine Chronicles, Aufnahmen und Datenbanken liegen hier.",
            "label": "Arbeitsordner",
            "browse": "Durchsuchen",
            "picker_title": "Arbeitsordner wählen",
            "required": "Wähle einen Ordner, um fortzufahren.",
            "not_writable": (
                "Chronicler kann nicht in diesen Ordner schreiben. Wähle einen anderen."
            ),
        },
        "api_key": {
            "title": "API-Schlüssel",
            "description": (
                "Nur nötig, um diesen Rechner von einem anderen Chronicler-Client zu "
                "erreichen. Überspringe ihn, wenn du dieses Archiv allein nutzt."
            ),
            "label": "API-Schlüssel",
            "generate": "Neuen Schlüssel erzeugen",
            "skip": "Überspringen",
        },
        "server": {
            "title": "Mit deinem Server verbinden",
            "description": "Chronicler nutzt diesen Server für Speicherung und Verarbeitung.",
            "url_label": "Serveradresse",
            "url_hint": "http://localhost:8000",
            "url_required": "Eine Serveradresse ist erforderlich.",
            "key_label": "API-Schlüssel",
            "key_description": (
                "Der andere Computer zeigt ihn in den Einstellungen unter Diesen Arbeitsbereich "
                "freigeben. Frage bei einem Server ohne Bildschirm die Person, die ihn "
                "eingerichtet hat."
            ),
            "key_required": "Ein API-Schlüssel ist erforderlich.",
        },
        "checking": {
            "title": "Verbindung wird geprüft",
        },
        "saving": {
            "failed": "Die Konfiguration konnte nicht gespeichert werden: {error}",
            "title": "Arbeitsordner wird eingerichtet",
            "saved": "Konfiguration gespeichert unter {path}",
        },
    },
    "closing": {
        "title": "Dieser Arbeitsbereich ist freigegeben",
        "message": (
            "Wenn du Chronicler schließt, verlieren andere Computer die Verbindung. Die "
            "Freigabe läuft weiter, sobald du Chronicler wieder öffnest."
        ),
        "close": "Schließen",
        "minimize": "Minimieren",
    },
    "startup": {
        "failed": "Chronicler konnte nicht starten",
        "hint": (
            "Prüfe, ob Chronicler auf dem anderen Computer läuft und beide im selben Netzwerk "
            "sind. Versuche es dann erneut."
        ),
        "connecting": "Verbindung zu {url} wird hergestellt...",
        "retry": "Erneut versuchen",
        "change": "Verbindung ändern",
        "server_unreachable": "Unter {url} antwortet kein Chronicler-Server.",
        "server_key": "Der Server unter {url} akzeptiert diesen API-Schlüssel nicht.",
        "server_version": (
            "Auf diesem Computer läuft Chronicler {client}, auf dem Server {server}. Beide "
            "brauchen dieselbe Version: Aktualisiere die ältere."
        ),
        "workspace_locked": (
            "Der Arbeitsbereich unter {path} ist bereits in einem anderen Chronicler-Fenster "
            "oder Server geöffnet."
        ),
        "workspace_locked_hint": "Schließe diesen zuerst und versuche es dann erneut.",
        "workspace_lock_unavailable": (
            "Chronicler konnte den Arbeitsbereich unter {path} nicht sperren: {reason}."
        ),
        "workspace_lock_unavailable_hint": (
            "Das Dateisystem unterstützt möglicherweise keine Dateisperren, wie manche "
            "Netzwerk- und FUSE-Einbindungen. Wähle einen Arbeitsbereich auf einem lokalen "
            "Laufwerk und starte Chronicler dann erneut."
        ),
        "workspace_not_writable": (
            "Chronicler kann nicht in den Arbeitsbereich unter {path} schreiben: {reason}."
        ),
        "workspace_not_writable_hint": (
            "Prüfe die Berechtigungen des Ordners oder wähle einen anderen Arbeitsbereich und "
            "starte Chronicler dann erneut."
        ),
        "workspace_newer_version": (
            "Der Arbeitsbereich unter {path} wurde mit einer neueren Chronicler-Version erstellt."
        ),
        "workspace_newer_version_hint": (
            "Aktualisiere Chronicler, um ihn zu öffnen. Im Arbeitsbereich wurde nichts geändert."
        ),
    },
}
