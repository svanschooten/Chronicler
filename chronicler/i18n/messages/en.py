"""English message catalogue, and the reference every other locale is checked against."""

MESSAGES = {
    "app": {
        "name": "Chronicler",
        "tagline": "Preserve conversations.",
    },
    "nav": {
        "archive": "Archive",
        "tasks": "Tasks",
        "settings": "Settings",
    },
    "tags": {
        "add": "Add a tag",
        "failed": "Could not change the tags: {error}",
        "filter": "Filter by tag",
        "all": "All tags",
    },
    "common": {
        "cancel": "Cancel",
        "save": "Save",
        "delete": "Delete",
        "close": "Close",
        "unknown": "Unknown",
        "ok": "OK",
        "thousands_separator": ",",
    },
    "settings": {
        "title": "Settings",
        "subtitle": "Preferences for this machine and workspace.",
        "appearance": {
            "title": "Appearance",
            "dark_mode": "Dark workspace",
            "dark_mode_description": "Use a low-light interface while reviewing long transcripts.",
            "language": "Interface language",
            "language_description": "The language Chronicler's own labels are shown in.",
        },
        "workspace": {
            "title": "Workspace",
            "local": "Local workspace",
            "not_configured": "Not configured",
            "not_used_thin": "Not used in Thin Client mode.",
            "choose": "Choose a workspace folder",
            "changed": "Workspace set to {path}. Restart Chronicler to use it.",
        },
        "connection": {
            "title": "Connection",
            "change": "Change",
            "components_busy": "Wait until the components are installed or removed.",
            "remote_server": "Remote server",
            "service_layer": "Service layer",
            "local_ready": "Local desktop services are ready to connect.",
            "thin_client": "Thin Client",
            "server_side": (
                "Transcription, normalisation and summaries run on the server, "
                "using its own configuration."
            ),
            "full_stack": "Full Stack",
        },
        "autostart": {
            "title": "Start with Windows",
            "description": (
                "Opens Chronicler minimized when you sign in, so sharing goes on after a restart."
            ),
        },
        "sharing": {
            "title": "Share this workspace",
            "description": (
                "Other computers on your network can then use it, as long as Chronicler is open "
                "here."
            ),
            "warning": (
                "The connection is not encrypted, so only share on a network you trust, such as "
                "at home. Windows may ask whether Chronicler (or Python) may use the network: "
                "allow private networks."
            ),
            "enter_there": (
                "On the other computer, open Settings > Connection > Change, choose Thin Client "
                "and enter:"
            ),
            "several": (
                "This computer has several addresses. If the other one cannot connect, pick "
                "another."
            ),
            "no_network": "This computer is not connected to a network.",
            "new_key": "New key",
            "new_key_confirm": (
                "Every connected computer loses its connection until you enter the new key there."
            ),
            "key_is_fixed": (
                "This key comes from CHRONICLER_API_KEY. Change it there, then start Chronicler "
                "again."
            ),
            "copy": "Copy",
            "copied": "Copied",
            "copy_failed": "Could not copy: {error}",
            "failed": "Could not share the workspace: {error}",
            "on": "Shared on your network",
            "not_now": "Not shared at the moment",
            "not_now_description": (
                "This workspace was shared before, and Chronicler shares it again at the next "
                "start. To try now, turn on the switch above."
            ),
            "forget": "Do not share again",
        },
        "transcription": {
            "title": "Transcription defaults",
            "subtitle": (
                "The starting values for a transcribe task. Every one can be overridden per task."
            ),
            "language": "Transcription language",
            "language_description": "Leave blank to detect the language of each track.",
            "model_size": "Whisper model",
            "model_size_description": "Larger models are more accurate and slower to run.",
            "no_speech_threshold": "Silence threshold",
            "no_speech_threshold_description": (
                "How confident the model must be that a segment is silence before it is "
                "discarded. Lower it if you see invented phrases in quiet passages."
            ),
            "skip_silence": "Skip silence",
            "skip_silence_description": (
                "Find the speech first and transcribe only that. Prevents invented text "
                "and times the lines better. Turn it off if very quiet speech is missing."
            ),
            "normalize_first": "Normalize audio before transcribing",
            "normalize_first_description": (
                "Level each track first. Already-normalized tracks are skipped."
            ),
        },
        "extras": {
            "title": "Optional components",
            "checking": "Checking...",
            "waiting": "Waiting...",
            "installing": "Installing...",
            "installed": "Installed",
            "outdated": "Update available",
            "updated": "Updated after a restart",
            "update": "Update",
            "update_title": "Update the components?",
            "update_confirm": (
                "All installed components are updated together. This downloads up to {size}. "
                "The new versions are used after a restart."
            ),
            "removing": "Removing...",
            "removed": "Removed after a restart",
            "remove": "Remove",
            "undo": "Undo",
            "remove_title": "Remove {name}?",
            "remove_confirm": (
                "It keeps working until Chronicler starts again. "
                "You can install it again at any time."
            ),
            "by_hand": (
                "Chronicler cannot install packages in this Python environment. In a terminal:"
            ),
            "confirm_title": "Install {name}?",
            "confirm": "This downloads {size}. You can keep working in the meantime.",
            "auto_install": "Install without asking",
            "auto_install_description": (
                "Download and install an optional component the moment a feature "
                "needs it, instead of confirming first."
            ),
        },
        "cleaning": {
            "title": "Cleaning",
            "hallucination_phrases": "Hallucinated phrases",
            "hallucination_phrases_description": (
                "Whisper makes these up during silence, such as credits from the subtitled "
                "videos it learned from. One per line. Cleaning drops a line that says "
                "nothing else."
            ),
            "hallucination_match": "Phrase matching",
            "hallucination_match_description": (
                "How phrases are compared: normalized ignores case and punctuation, and "
                "regex reads the phrases you added as patterns."
            ),
            "repetition_window": "Repeat window (seconds)",
            "repetition_window_description": (
                "A speaker's line is dropped when it repeats their previous one inside this window."
            ),
            "strip_patterns": "Strip patterns",
            "strip_patterns_description": (
                "Regular expressions removed from every line. One per line."
            ),
        },
        "restore_defaults": "Restore defaults",
        "llm": {
            "title": "Language model",
            "provider": "Provider",
            "provider_description": "Where summaries are generated.",
            "provider_none": "Disabled",
            "provider_openai_compatible": "OpenAI-compatible server",
            "provider_llama_cpp": "Local model file",
            "base_url": "Server URL",
            "base_url_description": "For example http://localhost:8080/v1",
            "api_key": "API key",
            "model": "Default model",
            "model_description": "Preselected in the summary dialog. Optional.",
            "api_key_description": "Leave empty for a gateway that needs none.",
            "model_path_description": "The .gguf file to load.",
            "model_path": "Model file (.gguf)",
            "test": "Test connection",
            "test_ok": "Connected to {model}.",
            "test_failed": "Could not reach the model: {error}",
            "testing": "Checking...",
            "test_empty": "Connected, but no models were listed.",
            "not_configured": "Not configured",
        },
        "saved": "Settings saved.",
        "save_failed": "Could not save settings: {error}",
    },
    "forms": {
        "regex_hint": "e.g. ^([A-Z]+):\\s+(.*)$",
        "chronicle_title": "Chronicle title",
        "create_title": "Create a new chronicle",
        "create": "Create",
        "title": "Title",
        "description": "Description",
        "kind": "Kind",
        "kind_hint": "e.g. Podcast, D&D session, Meeting",
        "duration": "Duration",
        "duration_hint": "e.g. 1h 24m",
        "edit_title": "Edit chronicle",
        "regex": "Line pattern",
        "speaker_group": "Speaker group index",
        "text_group": "Text group index",
        "timestamp_group": "Timestamp group index (optional)",
        "timestamp_group_hint": "Leave blank when the file has no timestamps",
        "select_and_import": "Select file and import",
    },
    "archive": {
        "subtitle": "Your self-contained conversation projects.",
        "import_into": "Import to this chronicle",
        "no_description": "No description",
        "link": "Link External Chronicle",
        "load_failed": "Error loading chronicles: {error}",
        "title": "Archive",
        "empty": "No chronicles yet.",
        "search": "Search chronicles and what was said in them",
        "new": "New Chronicle",
        "import": "Import",
        "speakers": "{count} speakers",
        "no_tags": "No tags",
        "unknown_duration": "Unknown duration",
        "in_transcripts": "Said in",
        "more_matches": "More lines match - search inside the chronicle to see them all.",
        "transcript_search_failed": "Could not search the transcripts: {error}",
    },
    "tasks": {
        "heading": "Processing tasks",
        "subtitle": "Scribes keep work moving, even when you close Chronicler.",
        "search": "Search tasks",
        "hide_completed": "Hide completed tasks",
        "clear_finished": "Clear finished tasks",
        "clear_title": "Clear finished tasks?",
        "clear_message": (
            "Completed tasks are removed from the list. "
            "Failed tasks keep their error unless you clear them too."
        ),
        "clear_cancel": "Cancel",
        "clear_done_only": "Completed only",
        "clear_with_failed": "Completed and failed",
        "cleared": "Cleared {count} tasks",
        "retry_tooltip": "Run this task again",
        "cancel_tooltip": "Cancel this task",
        "cancelled": "Task cancelled",
        "not_cancelled": "The task had already finished or cannot be stopped",
        "requeued": "Task re-queued",
        "load_failed": "Error loading tasks: {error}",
        "status": "Status: {status}",
        "created": "Created {time}",
        "next_attempt": "Next attempt {time}",
        "started": "Started {time}",
        "completed": "Completed {time}",
        "empty": "No tasks yet.",
        "queued_normalize": "Queued normalization of '{name}'",
        "queued_transcribe": "Queued transcription of '{name}' as {speaker}",
    },
    "transcript": {
        "edit": "Edit the transcript",
        "done": "Finish editing",
        "add_speaker": "Add speaker '{name}'",
        "empty_line": "(empty line)",
        "delete_line": "Delete this line",
        "line_window": "Lines {first}-{last} of {total}",
        "line_window_timed": "Lines {first}-{last} of {total} · {start}-{end}",
        "first_lines": "First lines",
        "previous_lines": "Previous lines",
        "next_lines": "Next lines",
        "last_lines": "Last lines",
        "fullscreen": "Full screen",
        "fullscreen_exit": "Leave full screen",
        "delete_line_title": "Delete this line?",
        "delete_line_message": (
            'This removes "{excerpt}" from the transcript. This cannot be undone.'
        ),
        "save_failed": "Could not save the change: {error}",
        "line_save_failed": "Could not save the line at {time}: {error}",
        "title": "Transcript",
        "loading": "Loading transcript...",
        "empty": "Transcript is empty or still processing.",
        "error": "Error loading transcript: {error}",
        "find": "Find in transcript",
        "no_matches": "No line contains '{query}'.",
        "match_count": "{count} matching lines",
        "match_count_capped": (
            "Showing the first {count} matching lines. Type more to narrow it down."
        ),
        "newer_version": (
            "This chronicle was made by a newer version of Chronicler. Update Chronicler to "
            "open it. The file was not changed."
        ),
        "show_timestamps": "Show timestamps",
        "chronicle": "Chronicle",
        "speakers": "Speakers",
        "speakers_identified": "{count} identified",
        "tags": "Tags",
    },
    "actions": {
        "import_audio": "Import audio",
        "import_transcript": "Import transcript",
        "clean": "Clean transcript",
        "clean_queued": "Clean task queued",
        "restore": "Restore previous version",
        "restore_title": "Restore a previous version?",
        "restore_message": (
            "Replaces the current transcript of '{title}' with a copy saved before a clean, "
            "an import or a re-transcription. The current version is saved first, so this "
            "can be undone."
        ),
        "restore_option": "{kind} - {time}",
        "snapshot_kind": {
            "clean": "Before cleaning",
            "import": "Before an import",
            "transcribe": "Before re-transcribing",
            "restore": "Before a restore",
        },
        "no_snapshots": "There is no earlier version to restore yet.",
        "restored": "Previous version restored",
        "audio_added": "Added audio source '{name}'",
        "audio_created": "Created '{title}' and added audio source",
        "import_created": "Created '{title}' and queued transcript import",
        "append_queued": "Transcript append task queued",
        "import_queued": "Transcript import task queued",
        "linked": "Linked '{title}' - {count} speaker(s)",
        "clean_title": "Clean transcript?",
        "clean_message": (
            "Cleaning '{title}' drops filler and repeated lines and merges consecutive turns. "
            "A copy of the transcript is saved first, in the chronicle's snapshots folder."
        ),
        "identify_speakers": "Identify speakers",
        "speakers_found": "Found {count} speaker(s)",
        "summarize": "Generate summary",
        "summarize_unavailable": "Configure an AI model to enable summaries",
        "edit": "Edit chronicle",
        "updated": "Chronicle updated",
        "gone": "This chronicle no longer exists.",
        "delete": "Delete chronicle",
        "delete_title": "Delete chronicle?",
        "delete_message": (
            "This permanently deletes '{title}', its transcript, and any queued tasks "
            "for it. This cannot be undone."
        ),
        "deleted": "Deleted '{title}'",
        "delete_failed": "Could not delete the chronicle: {error}",
        "failed": "Error: {error}",
        "link_not_found": "Cannot link {path}: the file was not found",
        "link_not_chronicler": "Cannot link {path}: it is not a Chronicler database",
        "link_newer_version": "Cannot link {path}: it was made by a newer version of Chronicler",
        "link_unreadable": "Cannot link {path}: it could not be read ({detail})",
        "link_not_allowed": (
            "Cannot link {path}: it is outside the folders the server allows chronicles in"
        ),
        "transcript_exists_title": "Transcript already exists",
        "transcript_exists_message": (
            "This chronicle already has an imported transcript. Overwrite it with the "
            "new file, or append the new file's lines to the end?"
        ),
        "append": "Append",
        "overwrite": "Overwrite",
    },
    "sources": {
        "title": "Sources",
        "empty": "No audio sources yet.",
        "load_failed": "Error loading audio sources: {error}",
        "not_registered": "Not registered yet",
        "unread": "Database busy, refresh for details",
        "no_speaker": "No speaker",
        "missing": "Missing",
        "missing_cannot_transcribe": "'{name}' is no longer on disk.",
        "transcribed": "Transcribed",
        "transcribing": "Transcribing",
        "normalize": "Normalize this track",
        "normalize_unavailable": "Loudness normalisation is not available here",
        "transcribe_unavailable": "Transcription is not available here",
        "normalized": "Normalized",
        "failed": "Failed",
        "record": "Record a new source",
        "speaker_saved": "Speaker set to {speaker}",
    },
    "transcribe": {
        "title": "Transcribe {name}",
        "message": "These values apply to this run only; the defaults live in Settings.",
        "speaker": "Speaker",
        "speaker_required": "Pick or type a speaker name",
        "language": "Language",
        "model": "Whisper model",
        "threshold": "Silence threshold",
        "threshold_invalid": "Enter a number between 0 and 1",
        "skip_silence": "Skip silence",
        "skip_silence_hint": "Turn this off and transcribe again if very quiet speech is missing.",
        "normalize_first": "Normalize audio first",
        "already_normalized": "A normalized copy already exists and will be used.",
        "save_speaker": "Save speaker only",
        "start": "Start transcription",
        "start_again": "Transcribe again",
        "start_offset": "Start offset (seconds)",
        "start_offset_invalid": "Enter a number of seconds, 0 or more",
        "replaces_edits": (
            "This track is already transcribed. "
            "Transcribing it again replaces its lines, including any edits made to them."
        ),
    },
    "recording": {
        "no_devices": "No audio input devices were found. On WSL, audio input needs WSLg.",
        "title": "Record a source",
        "device": "Input device",
        "name": "File name",
        "default_name": "recording.wav",
        "ready": "Ready to record.",
        "recording": "Recording...",
        "recorded": "Recorded {seconds}s.",
        "start": "Start",
        "stop": "Stop",
        "save": "Save to chronicle",
        "saved": "Added '{name}' to this chronicle",
        "failed": "Could not save the recording: {error}",
        "unavailable": "Recording is not available in this session.",
    },
    "summaries": {
        "title": "Summaries",
        "empty": "No summaries yet.",
        "generate": "Generate a summary",
        "generate_action": "Generate",
        "generate_message": "Leave the prompt blank to use the configured default.",
        "queued": "Summary task queued",
        "read": "Read this summary",
        "untitled": "Untitled",
        "model": "Model",
        "name": "Name",
        "prompt": "Instruction",
        "prompt_hint": "How should this summary be written?",
        "delete_title": "Delete summary",
        "delete_message": "Delete summary {number}? This cannot be undone.",
        "read_transcript": "Read the full transcript",
        "open_folder": "Open the chronicle folder",
        "folder_failed": "Could not open the folder: {error}",
    },
    "export": {
        "menu": "Export",
        "tooltip": "Export transcript",
        "plaintext": "Plain text (.txt)",
        "plaintext_timestamps": "Plain text with timestamps (.txt)",
        "srt": "Subtitles (.srt)",
        "html": "HTML (.html)",
        "pdf": "PDF (.pdf)",
        "zip": "Chronicle archive (.zip)",
        "zip_title": "Export Chronicle archive",
        "zip_message": (
            "The archive holds this chronicle's own database - its transcript, speakers and "
            "summaries - so it can be opened as a linked chronicle elsewhere. Audio is much "
            "larger than the rest and is left out unless you ask for it."
        ),
        "zip_include_sources": "Include the audio sources",
        "zip_confirm": "Export",
        "saved": "Exported to {path}",
        "failed": "Error exporting transcript: {error}",
        "write_failed": "Error writing export file: {error}",
        "no_picker": "File picker not available.",
        "plaintext_title": "Export transcript as plain text",
    },
    "extras": {
        "not_installed": (
            "{name} is not installed. You can install it in Settings, under Optional components."
        ),
        "not_now": "Not now",
        "install": "Install",
        "installing": "Installing {name} ({size})...",
        "installed": "{name} is ready to use",
        "install_failed": (
            "Could not install {name}: {error}\n"
            "The full reason is in Settings, under Optional components."
        ),
        "updated": "The components are updated. Start Chronicler again to use the new versions.",
        "removed": "{name} is gone when Chronicler starts again",
        "remove_failed": (
            "Could not remove {name}: {error}\n"
            "The full reason is in Settings, under Optional components."
        ),
        "system_library": (
            "Recording also needs PortAudio, which Chronicler cannot install. In a terminal:"
        ),
        "names": {
            "transcription": "Transcription",
            "normalization": "Normalization",
            "recording": "Recording",
            "server": "Server",
        },
        "purposes": {
            "transcription": "Transcribing audio with Whisper",
            "normalization": "Normalizing the loudness of an audio source",
            "llm": "Running a local GGUF language model for summaries",
            "recording": "Recording audio from a microphone",
            "server": "Running Chronicler as a server",
        },
        "notes": {
            "transcription": "The Whisper model is downloaded separately the first time it runs.",
        },
    },
    "wizard": {
        "title": "Welcome to Chronicler",
        "subtitle": "A few questions and your archive is ready.",
        "back": "Back",
        "next": "Continue",
        "finish": "Finish",
        "step": "Step {number} of {total}",
        "changing": {
            "title": "Change the connection",
            "subtitle": "Your current setup stays as it is until the new one works.",
            "not_moved": (
                "Changing this does not move any chronicles. They stay on the computer where "
                "they were made."
            ),
            "task_title": "A task is running",
            "task_running": (
                "Changing the connection stops it. It starts again when this workspace is "
                "opened again."
            ),
            "switch": "Change",
        },
        "language": {
            "title": "Choose your language",
            "description": (
                "Used for Chronicler's own labels and as the default for new transcriptions."
            ),
            "label": "Language",
        },
        "mode": {
            "title": "How should Chronicler run?",
            "description": "You can change this later under Settings.",
            "full_stack": "Full Stack",
            "full_stack_description": "Store and process everything on this machine.",
            "thin_client": "Thin Client",
            "thin_client_description": "Connect to a Chronicler Server that does the work.",
            "server_note": (
                "To let other computers use this one, choose Full Stack and turn on Share this "
                "workspace in Settings."
            ),
        },
        "workspace": {
            "title": "Pick a workspace folder",
            "description": "Your chronicles, recordings and databases are kept here.",
            "label": "Workspace folder",
            "browse": "Browse",
            "picker_title": "Choose a workspace folder",
            "required": "Choose a folder to continue.",
            "not_writable": "Chronicler cannot write to this folder. Choose a different one.",
        },
        "api_key": {
            "title": "API key",
            "description": (
                "Needed only to reach this machine from another Chronicler client. "
                "Skip it if you are the only one using this archive."
            ),
            "label": "API key",
            "generate": "Generate a new key",
            "skip": "Skip",
        },
        "server": {
            "title": "Connect to your server",
            "description": "Chronicler will use this server for storage and processing.",
            "url_label": "Server address",
            "url_hint": "http://localhost:8000",
            "url_required": "A server address is required.",
            "key_label": "API key",
            "key_description": (
                "The other computer shows it in Settings, under Share this workspace. For a "
                "server without a screen, ask whoever set it up."
            ),
            "key_required": "An API key is required.",
        },
        "checking": {
            "title": "Trying the connection",
        },
        "saving": {
            "failed": "The configuration could not be saved: {error}",
            "title": "Setting up your workspace",
            "saved": "Configuration saved to {path}",
        },
    },
    "closing": {
        "title": "This workspace is shared",
        "message": (
            "If you close Chronicler, other computers lose their connection. Sharing goes on "
            "the next time you open it."
        ),
        "close": "Close",
        "minimize": "Minimize",
    },
    "startup": {
        "failed": "Chronicler could not start",
        "hint": (
            "Check that Chronicler runs on the other computer and that both are on the same "
            "network. Then try again."
        ),
        "connecting": "Connecting to {url}...",
        "retry": "Try again",
        "change": "Change connection",
        "server_unreachable": "No Chronicler server answers at {url}.",
        "server_key": "The server at {url} does not accept this API key.",
        "server_version": (
            "This computer runs Chronicler {client} and the server runs {server}. Both need the "
            "same version: update the older one."
        ),
        "workspace_locked": (
            "The workspace at {path} is already open in another Chronicler window or server."
        ),
        "workspace_locked_hint": "Close the other one, then try again.",
        "workspace_lock_unavailable": (
            "Chronicler could not lock the workspace at {path}: {reason}."
        ),
        "workspace_lock_unavailable_hint": (
            "The filesystem it is on may not support file locks, as some network and FUSE "
            "mounts do not. Choose a workspace on a local disk, then start Chronicler again."
        ),
        "workspace_not_writable": ("Chronicler cannot write to the workspace at {path}: {reason}."),
        "workspace_not_writable_hint": (
            "Check the folder's permissions, or choose a different workspace, then start "
            "Chronicler again."
        ),
        "workspace_newer_version": (
            "The workspace at {path} was made by a newer version of Chronicler."
        ),
        "workspace_newer_version_hint": (
            "Update Chronicler to open it. Nothing in the workspace was changed."
        ),
    },
}
