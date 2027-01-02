"""Dutch message catalogue."""

MESSAGES = {
    "app": {
        "tagline": "Bewaar gesprekken.",
    },
    "nav": {
        "archive": "Archief",
        "tasks": "Taken",
        "settings": "Instellingen",
    },
    "tags": {
        "add": "Voeg een label toe",
        "failed": "De labels konden niet worden aangepast: {error}",
        "filter": "Filter op label",
        "all": "Alle labels",
    },
    "common": {
        "cancel": "Annuleren",
        "save": "Opslaan",
        "delete": "Verwijderen",
        "close": "Sluiten",
        "unknown": "Onbekend",
        "ok": "OK",
        "thousands_separator": ".",
    },
    "settings": {
        "title": "Instellingen",
        "subtitle": "Voorkeuren voor deze machine en werkruimte.",
        "appearance": {
            "title": "Weergave",
            "dark_mode": "Donkere werkruimte",
            "dark_mode_description": (
                "Een gedempte interface voor het lezen van lange transcripten."
            ),
            "language": "Taal van de interface",
            "language_description": "De taal waarin Chronicler zijn eigen labels toont.",
        },
        "workspace": {
            "title": "Werkruimte",
            "local": "Lokale werkruimte",
            "not_configured": "Niet ingesteld",
            "not_used_thin": "Niet in gebruik als thin client.",
            "choose": "Kies een werkruimtemap",
            "changed": "Werkruimte ingesteld op {path}. Herstart Chronicler om hem te gebruiken.",
        },
        "connection": {
            "title": "Verbinding",
            "change": "Wijzigen",
            "components_busy": "Wacht tot de onderdelen zijn geïnstalleerd of verwijderd.",
            "remote_server": "Externe server",
            "service_layer": "Servicelaag",
            "local_ready": "Lokale services zijn klaar voor gebruik.",
            "thin_client": "Thin client",
            "server_side": (
                "Transcriptie, normalisatie en samenvattingen draaien op de server, "
                "met de instellingen daar."
            ),
            "full_stack": "Volledige installatie",
        },
        "autostart": {
            "title": "Starten met Windows",
            "description": (
                "Opent Chronicler geminimaliseerd als je je aanmeldt, zodat het delen na een "
                "herstart doorgaat."
            ),
        },
        "sharing": {
            "title": "Deze werkruimte delen",
            "description": (
                "Andere computers in je netwerk kunnen die dan gebruiken, zolang Chronicler "
                "hier openstaat."
            ),
            "warning": (
                "De verbinding is niet versleuteld, dus deel alleen op een netwerk dat je "
                "vertrouwt, zoals thuis. Windows kan vragen of Chronicler (of Python) het "
                "netwerk mag gebruiken: sta privénetwerken toe."
            ),
            "enter_there": (
                "Open op de andere computer Instellingen > Verbinding > Wijzigen, kies Thin "
                "client en vul in:"
            ),
            "several": (
                "Deze computer heeft meerdere adressen. Kies een ander als de andere computer "
                "geen verbinding krijgt."
            ),
            "no_network": "Deze computer is niet verbonden met een netwerk.",
            "new_key": "Nieuwe sleutel",
            "new_key_confirm": (
                "Elke verbonden computer raakt de verbinding kwijt tot je daar de nieuwe "
                "sleutel invult."
            ),
            "key_is_fixed": (
                "Deze sleutel komt uit CHRONICLER_API_KEY. Wijzig hem daar en start Chronicler "
                "daarna opnieuw."
            ),
            "copy": "Kopiëren",
            "copied": "Gekopieerd",
            "copy_failed": "Kopiëren is mislukt: {error}",
            "failed": "De werkruimte kon niet worden gedeeld: {error}",
            "on": "Gedeeld in je netwerk",
            "not_now": "Nu niet gedeeld",
            "not_now_description": (
                "Deze werkruimte werd gedeeld, en Chronicler deelt hem bij de volgende start "
                "weer. Zet de schakelaar hierboven aan om het nu te proberen."
            ),
            "forget": "Niet meer delen",
        },
        "transcription": {
            "title": "Standaardwaarden transcriptie",
            "subtitle": (
                "De startwaarden voor een transcriptietaak. Elke waarde is per taak aan te passen."
            ),
            "language": "Taal van de opname",
            "language_description": "Laat leeg om de taal per opname te laten detecteren.",
            "model_size": "Whisper-model",
            "model_size_description": "Grotere modellen zijn nauwkeuriger en langzamer.",
            "no_speech_threshold": "Stiltedrempel",
            "no_speech_threshold_description": (
                "Hoe zeker het model moet zijn dat een fragment stilte is voordat het "
                "wordt weggelaten. Verlaag dit als er verzonnen zinnen verschijnen."
            ),
            "skip_silence": "Stilte overslaan",
            "skip_silence_description": (
                "Zoek eerst de spraak en transcribeer alleen die. Voorkomt verzonnen "
                "tekst en geeft de regels betere tijden. "
                "Zet dit uit als heel zachte spraak ontbreekt."
            ),
            "normalize_first": "Audio normaliseren voor transcriptie",
            "normalize_first_description": (
                "Egaliseer elke opname eerst. Al genormaliseerde opnames worden overgeslagen."
            ),
        },
        "extras": {
            "title": "Optionele onderdelen",
            "checking": "Controleren...",
            "waiting": "Wacht...",
            "installing": "Installeren...",
            "installed": "Geïnstalleerd",
            "outdated": "Update beschikbaar",
            "updated": "Bijgewerkt na een herstart",
            "update": "Bijwerken",
            "update_title": "De onderdelen bijwerken?",
            "update_confirm": (
                "Alle geïnstalleerde onderdelen worden samen bijgewerkt. Dit downloadt "
                "maximaal {size}. De nieuwe versies werken na een herstart."
            ),
            "removing": "Verwijderen...",
            "removed": "Verwijderd na een herstart",
            "remove": "Verwijderen",
            "undo": "Ongedaan maken",
            "remove_title": "{name} verwijderen?",
            "remove_confirm": (
                "Het blijft werken tot Chronicler opnieuw start. "
                "Je kunt het altijd weer installeren."
            ),
            "by_hand": (
                "Chronicler kan in deze Python-omgeving geen pakketten installeren. In een "
                "terminal:"
            ),
            "confirm_title": "{name} installeren?",
            "confirm": "Dit downloadt {size}. Je kunt ondertussen doorwerken.",
            "auto_install": "Installeren zonder te vragen",
            "auto_install_description": (
                "Download en installeer een optioneel onderdeel zodra een functie "
                "het nodig heeft, in plaats van eerst te bevestigen."
            ),
        },
        "cleaning": {
            "title": "Opschonen",
            "hallucination_phrases": "Gehallucineerde zinnen",
            "hallucination_phrases_description": (
                "Whisper verzint deze tijdens stilte, zoals de aftiteling van video's waarvan "
                "het heeft geleerd. Eén per regel. Opschonen verwijdert een regel waarin "
                "verder niets staat."
            ),
            "hallucination_match": "Zinvergelijking",
            "hallucination_match_description": (
                "Hoe zinnen worden vergeleken: normalized negeert hoofdletters en leestekens, "
                "regex leest de zinnen die je zelf toevoegt als patronen."
            ),
            "repetition_window": "Herhaalvenster (seconden)",
            "repetition_window_description": (
                "Een regel vervalt als die binnen dit venster de vorige van die spreker herhaalt."
            ),
            "strip_patterns": "Verwijderpatronen",
            "strip_patterns_description": (
                "Reguliere expressies die uit elke regel worden verwijderd. Eén per regel."
            ),
        },
        "restore_defaults": "Standaardwaarden herstellen",
        "llm": {
            "title": "Taalmodel",
            "provider": "Aanbieder",
            "provider_description": "Waar samenvattingen worden gemaakt.",
            "provider_none": "Uitgeschakeld",
            "provider_openai_compatible": "OpenAI-compatibele server",
            "provider_llama_cpp": "Lokaal modelbestand",
            "base_url": "Server-URL",
            "base_url_description": "Bijvoorbeeld http://localhost:8080/v1",
            "api_key": "API-sleutel",
            "model": "Standaardmodel",
            "model_description": "Vooraf gekozen in het samenvattingsvenster. Optioneel.",
            "api_key_description": "Laat leeg voor een gateway die er geen nodig heeft.",
            "model_path_description": "Het .gguf-bestand dat geladen wordt.",
            "model_path": "Modelbestand (.gguf)",
            "test": "Verbinding testen",
            "test_ok": "Verbonden met {model}.",
            "test_failed": "Kan het model niet bereiken: {error}",
            "testing": "Bezig met controleren...",
            "test_empty": "Verbonden, maar er werden geen modellen gevonden.",
            "not_configured": "Niet ingesteld",
        },
        "saved": "Instellingen opgeslagen.",
        "save_failed": "Kan instellingen niet opslaan: {error}",
    },
    "forms": {
        "regex_hint": "bijv. ^([A-Z]+):\\s+(.*)$",
        "chronicle_title": "Titel van de Chronicle",
        "create_title": "Nieuwe Chronicle maken",
        "create": "Maken",
        "title": "Titel",
        "description": "Beschrijving",
        "kind": "Soort",
        "kind_hint": "bijv. Podcast, D&D-sessie, Vergadering",
        "duration": "Duur",
        "duration_hint": "bijv. 1u 24m",
        "edit_title": "Chronicle bewerken",
        "regex": "Regelpatroon",
        "speaker_group": "Groepsindex spreker",
        "text_group": "Groepsindex tekst",
        "timestamp_group": "Groepsindex tijdcode (optioneel)",
        "timestamp_group_hint": "Laat leeg als het bestand geen tijdcodes heeft",
        "select_and_import": "Bestand kiezen en importeren",
    },
    "archive": {
        "subtitle": "Je zelfstandige gespreksprojecten.",
        "import_into": "Importeren in deze Chronicle",
        "no_description": "Geen beschrijving",
        "link": "Externe Chronicle koppelen",
        "load_failed": "Fout bij laden van Chronicles: {error}",
        "title": "Archief",
        "empty": "Nog geen Chronicles.",
        "search": "Zoek in Chronicles en wat erin gezegd is",
        "new": "Nieuwe Chronicle",
        "import": "Importeren",
        "speakers": "{count} sprekers",
        "no_tags": "Geen labels",
        "unknown_duration": "Onbekende duur",
        "in_transcripts": "Gezegd in",
        "more_matches": "Meer regels komen overeen - zoek in de Chronicle om ze allemaal te zien.",
        "transcript_search_failed": "Kon de transcripten niet doorzoeken: {error}",
    },
    "tasks": {
        "heading": "Taken verwerken",
        "subtitle": "Scribes werken door, ook als je Chronicler sluit.",
        "search": "Taken zoeken",
        "hide_completed": "Voltooide taken verbergen",
        "clear_finished": "Afgeronde taken wissen",
        "clear_title": "Afgeronde taken wissen?",
        "clear_message": (
            "Voltooide taken verdwijnen uit de lijst. "
            "Mislukte taken houden hun fout, tenzij je ze ook wist."
        ),
        "clear_cancel": "Annuleren",
        "clear_done_only": "Alleen voltooide",
        "clear_with_failed": "Voltooide en mislukte",
        "cleared": "{count} taken gewist",
        "retry_tooltip": "Deze taak opnieuw uitvoeren",
        "cancel_tooltip": "Deze taak annuleren",
        "cancelled": "Taak geannuleerd",
        "not_cancelled": "De taak was al klaar of kan niet worden gestopt",
        "requeued": "Taak opnieuw in de wachtrij gezet",
        "load_failed": "Taken laden mislukt: {error}",
        "status": "Status: {status}",
        "created": "Aangemaakt {time}",
        "next_attempt": "Volgende poging {time}",
        "started": "Gestart {time}",
        "completed": "Voltooid {time}",
        "empty": "Nog geen taken.",
        "queued_normalize": "Normalisatie van '{name}' in de wachtrij",
        "queued_transcribe": "Transcriptie van '{name}' als {speaker} in de wachtrij",
    },
    "transcript": {
        "edit": "Transcript bewerken",
        "done": "Bewerken afronden",
        "add_speaker": "Spreker '{name}' toevoegen",
        "empty_line": "(lege regel)",
        "delete_line": "Deze regel verwijderen",
        "line_window": "Regels {first}-{last} van {total}",
        "line_window_timed": "Regels {first}-{last} van {total} · {start}-{end}",
        "first_lines": "Eerste regels",
        "previous_lines": "Vorige regels",
        "next_lines": "Volgende regels",
        "last_lines": "Laatste regels",
        "fullscreen": "Volledig scherm",
        "fullscreen_exit": "Volledig scherm verlaten",
        "delete_line_title": "Deze regel verwijderen?",
        "delete_line_message": (
            'Dit verwijdert "{excerpt}" uit het transcript. Dit kan niet worden teruggedraaid.'
        ),
        "save_failed": "Kan de wijziging niet opslaan: {error}",
        "line_save_failed": "Kan de regel op {time} niet opslaan: {error}",
        "title": "Transcript",
        "loading": "Transcript laden...",
        "empty": "Transcript is leeg of wordt nog verwerkt.",
        "error": "Fout bij laden van transcript: {error}",
        "find": "Zoek in transcript",
        "no_matches": "Geen regel bevat '{query}'.",
        "match_count": "{count} regels gevonden",
        "match_count_capped": "De eerste {count} gevonden regels. Typ meer om te verfijnen.",
        "newer_version": (
            "Deze Chronicle is gemaakt door een nieuwere versie van Chronicler. Werk "
            "Chronicler bij om haar te openen. Het bestand is niet gewijzigd."
        ),
        "show_timestamps": "Tijdcodes tonen",
        "chronicle": "Chronicle",
        "speakers": "Sprekers",
        "speakers_identified": "{count} herkend",
        "tags": "Labels",
    },
    "actions": {
        "import_audio": "Audio importeren",
        "import_transcript": "Transcript importeren",
        "clean": "Transcript opschonen",
        "clean_queued": "Opschoontaak in de wachtrij",
        "restore": "Vorige versie herstellen",
        "restore_title": "Een vorige versie herstellen?",
        "restore_message": (
            "Vervangt het huidige transcript van '{title}' door een kopie van vóór een "
            "opschoning, een import of een nieuwe transcriptie. De huidige versie wordt eerst "
            "bewaard, dus dit kan ongedaan worden gemaakt."
        ),
        "restore_option": "{kind} - {time}",
        "snapshot_kind": {
            "clean": "Vóór opschonen",
            "import": "Vóór een import",
            "transcribe": "Vóór opnieuw transcriberen",
            "restore": "Vóór een herstel",
        },
        "no_snapshots": "Er is nog geen eerdere versie om te herstellen.",
        "restored": "Vorige versie hersteld",
        "audio_added": "Audiobron '{name}' toegevoegd",
        "audio_created": "'{title}' aangemaakt en audiobron toegevoegd",
        "import_created": "'{title}' aangemaakt en transcriptimport in de wachtrij gezet",
        "append_queued": "Transcript toevoegen staat in de wachtrij",
        "import_queued": "Transcriptimport staat in de wachtrij",
        "linked": "'{title}' gekoppeld - {count} spreker(s)",
        "clean_title": "Transcript opschonen?",
        "clean_message": (
            "Opschonen van '{title}' verwijdert opvulling en herhaalde regels en voegt "
            "opeenvolgende beurten samen. Eerst wordt een kopie bewaard in de map snapshots."
        ),
        "identify_speakers": "Sprekers herkennen",
        "speakers_found": "{count} spreker(s) gevonden",
        "summarize": "Samenvatting maken",
        "summarize_unavailable": "Stel een AI-model in om samenvattingen te gebruiken",
        "edit": "Chronicle bewerken",
        "updated": "Chronicle bijgewerkt",
        "gone": "Deze Chronicle bestaat niet meer.",
        "delete": "Chronicle verwijderen",
        "delete_title": "Chronicle verwijderen?",
        "delete_message": (
            "Dit verwijdert '{title}', het transcript en alle taken in de wachtrij "
            "definitief. Dit kan niet worden teruggedraaid."
        ),
        "deleted": "'{title}' verwijderd",
        "delete_failed": "Kon de kroniek niet verwijderen: {error}",
        "failed": "Fout: {error}",
        "link_not_found": "Kan {path} niet koppelen: het bestand is niet gevonden",
        "link_not_chronicler": "Kan {path} niet koppelen: het is geen Chronicler-database",
        "link_newer_version": (
            "Kan {path} niet koppelen: het is gemaakt door een nieuwere versie van Chronicler"
        ),
        "link_unreadable": "Kan {path} niet koppelen: het kon niet worden gelezen ({detail})",
        "link_not_allowed": (
            "Kan {path} niet koppelen: het staat buiten de mappen waarin de server "
            "Chronicles toestaat"
        ),
        "transcript_exists_title": "Er is al een transcript",
        "transcript_exists_message": (
            "Deze Chronicle heeft al een geimporteerd transcript. Overschrijven met het "
            "nieuwe bestand, of de regels eraan toevoegen?"
        ),
        "append": "Toevoegen",
        "overwrite": "Overschrijven",
    },
    "sources": {
        "title": "Bronnen",
        "empty": "Nog geen audiobronnen.",
        "load_failed": "Fout bij laden van audiobronnen: {error}",
        "not_registered": "Nog niet geregistreerd",
        "unread": "Database bezet, vernieuw voor details",
        "no_speaker": "Geen spreker",
        "missing": "Ontbreekt",
        "missing_cannot_transcribe": "'{name}' staat niet meer op schijf.",
        "transcribed": "Getranscribeerd",
        "transcribing": "Transcriberen",
        "normalize": "Dit spoor normaliseren",
        "normalize_unavailable": "Volumenormalisatie is hier niet beschikbaar",
        "transcribe_unavailable": "Transcriptie is hier niet beschikbaar",
        "normalized": "Genormaliseerd",
        "failed": "Mislukt",
        "record": "Nieuwe bron opnemen",
        "speaker_saved": "Spreker ingesteld op {speaker}",
    },
    "transcribe": {
        "title": "{name} transcriberen",
        "message": (
            "Deze waarden gelden alleen voor deze run; de standaarden staan in Instellingen."
        ),
        "speaker": "Spreker",
        "speaker_required": "Kies of typ een sprekernaam",
        "language": "Taal",
        "model": "Whisper-model",
        "threshold": "Stiltedrempel",
        "threshold_invalid": "Voer een getal tussen 0 en 1 in",
        "skip_silence": "Stilte overslaan",
        "skip_silence_hint": "Zet dit uit en transcribeer opnieuw als zachte spraak ontbreekt.",
        "normalize_first": "Eerst audio normaliseren",
        "already_normalized": "Er is al een genormaliseerde kopie; die wordt gebruikt.",
        "save_speaker": "Alleen spreker opslaan",
        "start": "Transcriptie starten",
        "start_again": "Opnieuw transcriberen",
        "start_offset": "Startverschuiving (seconden)",
        "start_offset_invalid": "Voer een aantal seconden in, 0 of meer",
        "replaces_edits": (
            "Dit spoor is al getranscribeerd. "
            "Opnieuw transcriberen vervangt de regels ervan, ook als je ze hebt bewerkt."
        ),
    },
    "recording": {
        "no_devices": "Geen audio-invoerapparaten gevonden. Op WSL is WSLg nodig voor invoer.",
        "title": "Bron opnemen",
        "device": "Invoerapparaat",
        "name": "Bestandsnaam",
        "default_name": "opname.wav",
        "ready": "Klaar om op te nemen.",
        "recording": "Bezig met opnemen...",
        "recorded": "{seconds}s opgenomen.",
        "start": "Starten",
        "stop": "Stoppen",
        "save": "Opslaan in Chronicle",
        "saved": "'{name}' toegevoegd aan deze Chronicle",
        "failed": "Kan de opname niet opslaan: {error}",
        "unavailable": "Opnemen is niet beschikbaar in deze sessie.",
    },
    "summaries": {
        "title": "Samenvattingen",
        "empty": "Nog geen samenvattingen.",
        "generate": "Genereer een samenvatting",
        "generate_action": "Genereren",
        "generate_message": "Laat de instructie leeg voor de ingestelde standaard.",
        "queued": "Samenvattingstaak in de wachtrij",
        "read": "Lees deze samenvatting",
        "untitled": "Naamloos",
        "model": "Model",
        "name": "Naam",
        "prompt": "Instructie",
        "prompt_hint": "Hoe moet deze samenvatting geschreven worden?",
        "delete_title": "Samenvatting verwijderen",
        "delete_message": (
            "Samenvatting {number} verwijderen? Dit kan niet ongedaan worden gemaakt."
        ),
        "read_transcript": "Lees het volledige transcript",
        "open_folder": "Open de Chronicles map",
        "folder_failed": "Kan de map niet openen: {error}",
    },
    "export": {
        "menu": "Exporteren",
        "tooltip": "Transcript exporteren",
        "plaintext": "Platte tekst (.txt)",
        "plaintext_timestamps": "Platte tekst met tijdcodes (.txt)",
        "srt": "Ondertitels (.srt)",
        "html": "HTML (.html)",
        "pdf": "PDF (.pdf)",
        "zip": "Chronicle-archief (.zip)",
        "zip_title": "Chronicle-archief exporteren",
        "zip_message": (
            "Het archief bevat de eigen database van deze chronicle - het transcript, de sprekers "
            "en de samenvattingen - zodat je hem elders als gekoppelde chronicle kunt openen. "
            "Audio is veel groter dan de rest en blijft eruit tenzij je erom vraagt."
        ),
        "zip_include_sources": "Audiobronnen meenemen",
        "zip_confirm": "Exporteren",
        "saved": "Geëxporteerd naar {path}",
        "failed": "Fout bij exporteren: {error}",
        "write_failed": "Fout bij schrijven van bestand: {error}",
        "no_picker": "Bestandskiezer niet beschikbaar.",
        "plaintext_title": "Transcript exporteren als platte tekst",
    },
    "extras": {
        "not_installed": (
            "{name} is niet geïnstalleerd. Je kunt dit installeren in Instellingen, "
            "onder Optionele onderdelen."
        ),
        "not_now": "Niet nu",
        "install": "Installeren",
        "installing": "{name} wordt geïnstalleerd ({size})...",
        "installed": "{name} is klaar voor gebruik",
        "install_failed": (
            "{name} kon niet worden geïnstalleerd: {error}\n"
            "De volledige reden staat in Instellingen, onder Optionele onderdelen."
        ),
        "updated": (
            "De onderdelen zijn bijgewerkt. Start Chronicler opnieuw voor de nieuwe versies."
        ),
        "removed": "{name} is weg zodra Chronicler opnieuw start",
        "remove_failed": (
            "{name} kon niet worden verwijderd: {error}\n"
            "De volledige reden staat in Instellingen, onder Optionele onderdelen."
        ),
        "system_library": (
            "Opnemen heeft ook PortAudio nodig, en dat kan Chronicler niet installeren. "
            "In een terminal:"
        ),
        "names": {
            "transcription": "Transcriptie",
            "normalization": "Normalisatie",
            "recording": "Opnemen",
            "server": "Server",
        },
        "purposes": {
            "transcription": "Audio transcriberen met Whisper",
            "normalization": "Het volume van een audiobron normaliseren",
            "llm": "Een lokaal GGUF-taalmodel draaien voor samenvattingen",
            "recording": "Audio opnemen met een microfoon",
            "server": "Chronicler als server draaien",
        },
        "notes": {
            "transcription": "Het Whisper-model wordt apart gedownload bij het eerste gebruik.",
        },
    },
    "wizard": {
        "title": "Welkom bij Chronicler",
        "subtitle": "Een paar vragen en je archief staat klaar.",
        "back": "Terug",
        "next": "Doorgaan",
        "finish": "Voltooien",
        "step": "Stap {number} van {total}",
        "changing": {
            "title": "Verbinding wijzigen",
            "subtitle": "Je huidige instellingen blijven gelden tot de nieuwe werken.",
            "not_moved": (
                "Dit verplaatst geen chronicles. Die blijven op de computer waar ze zijn gemaakt."
            ),
            "task_title": "Er loopt een taak",
            "task_running": (
                "Als je de verbinding wijzigt, stopt die. De taak begint opnieuw zodra deze "
                "werkruimte weer wordt geopend."
            ),
            "switch": "Wijzigen",
        },
        "language": {
            "title": "Kies je taal",
            "description": (
                "Wordt gebruikt voor Chroniclers eigen labels en als standaard voor nieuwe "
                "transcripties."
            ),
            "label": "Taal",
        },
        "mode": {
            "title": "Hoe moet Chronicler draaien?",
            "description": "Je kunt dit later aanpassen bij Instellingen.",
            "full_stack": "Volledig lokaal",
            "full_stack_description": "Alles op deze machine opslaan en verwerken.",
            "thin_client": "Thin client",
            "thin_client_description": "Verbinden met een Chronicler Server die het werk doet.",
            "server_note": (
                "Wil je deze computer door andere laten gebruiken, kies dan Volledig lokaal en "
                "zet Deze werkruimte delen aan bij Instellingen."
            ),
        },
        "workspace": {
            "title": "Kies een werkmap",
            "description": "Je chronicles, opnames en databases worden hier bewaard.",
            "label": "Werkmap",
            "browse": "Bladeren",
            "picker_title": "Kies een werkmap",
            "required": "Kies een map om door te gaan.",
            "not_writable": "Chronicler kan niet naar deze map schrijven. Kies een andere.",
        },
        "api_key": {
            "title": "API-sleutel",
            "description": (
                "Alleen nodig om deze machine vanaf een andere Chronicler-client te bereiken. "
                "Sla dit over als je dit archief alleen gebruikt."
            ),
            "label": "API-sleutel",
            "generate": "Nieuwe sleutel genereren",
            "skip": "Overslaan",
        },
        "server": {
            "title": "Verbind met je server",
            "description": "Chronicler gebruikt deze server voor opslag en verwerking.",
            "url_label": "Serveradres",
            "url_hint": "http://localhost:8000",
            "url_required": "Een serveradres is verplicht.",
            "key_label": "API-sleutel",
            "key_description": (
                "De andere computer toont die bij Instellingen, onder Deze werkruimte delen. "
                "Vraag die bij een server zonder scherm aan wie hem heeft ingesteld."
            ),
            "key_required": "Een API-sleutel is verplicht.",
        },
        "checking": {
            "title": "Verbinding proberen",
        },
        "saving": {
            "failed": "De instellingen konden niet worden opgeslagen: {error}",
            "title": "Je werkmap wordt ingericht",
            "saved": "Configuratie opgeslagen in {path}",
        },
    },
    "closing": {
        "title": "Deze werkruimte wordt gedeeld",
        "message": (
            "Als je Chronicler sluit, raken andere computers de verbinding kwijt. Het delen "
            "gaat verder zodra je Chronicler weer opent."
        ),
        "close": "Sluiten",
        "minimize": "Minimaliseren",
    },
    "startup": {
        "failed": "Chronicler kon niet starten",
        "hint": (
            "Controleer of Chronicler op de andere computer draait en of beide op hetzelfde "
            "netwerk zitten. Probeer het daarna opnieuw."
        ),
        "connecting": "Verbinden met {url}...",
        "retry": "Opnieuw proberen",
        "change": "Verbinding wijzigen",
        "server_unreachable": "Er antwoordt geen Chronicler-server op {url}.",
        "server_key": "De server op {url} accepteert deze API-sleutel niet.",
        "server_version": (
            "Op deze computer draait Chronicler {client} en op de server {server}. Beide moeten "
            "dezelfde versie hebben: werk de oudste bij."
        ),
        "workspace_locked": (
            "De werkruimte in {path} is al geopend in een ander Chronicler-venster of een "
            "andere server."
        ),
        "workspace_locked_hint": "Sluit die eerst en probeer het daarna opnieuw.",
        "workspace_lock_unavailable": (
            "Chronicler kon de werkruimte in {path} niet vergrendelen: {reason}."
        ),
        "workspace_lock_unavailable_hint": (
            "Het bestandssysteem ondersteunt mogelijk geen bestandsvergrendeling, zoals "
            "sommige netwerk- en FUSE-koppelingen. Kies een werkruimte op een lokale schijf "
            "en start Chronicler daarna opnieuw."
        ),
        "workspace_not_writable": (
            "Chronicler kan niet schrijven naar de werkruimte in {path}: {reason}."
        ),
        "workspace_not_writable_hint": (
            "Controleer de rechten van de map of kies een andere werkruimte en start "
            "Chronicler daarna opnieuw."
        ),
        "workspace_newer_version": (
            "De werkruimte in {path} is gemaakt door een nieuwere versie van Chronicler."
        ),
        "workspace_newer_version_hint": (
            "Werk Chronicler bij om haar te openen. Er is niets in de werkruimte gewijzigd."
        ),
    },
}
