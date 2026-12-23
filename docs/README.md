# Chronicler documentation

These pages hold the longer explanations: why a thing is built the way it is, what
breaks if you change it, and which bug a line exists to prevent. The code itself has
docstrings and short comments, for what matters right where it stands, and they often point
here.

If an explanation needs more than a few lines, add it to the relevant page below and keep
the comment short.

## Pages

| Page | Covers |
| ---- | ------ |
| [configuration.md](configuration.md) | Settings, config file resolution, `--config`, the setup wizard |
| [configuration-sections.md](configuration-sections.md) | The nested `transcription` / `cleaning` / `normalization` / `llm` / `summary` / `ui` / `extras` groups |
| [services.md](services.md) | `Services`, `local_services` and `remote_services`, why each unit of work gets its own session |
| [deployment-and-rpc.md](deployment-and-rpc.md) | The three modes, the explicitly-exposed HTTP API, remote proxies |
| [storage.md](storage.md) | Archive and project databases, `DatabaseManager`, Alembic without an `alembic.ini` |
| [tasks.md](tasks.md) | Task lifecycle, atomic claiming, retries, the worker loop, task events |
| [processing.md](processing.md) | Import, clean and transcribe handlers; importers, cleaners, the transcriber |
| [cleaning.md](cleaning.md) | The cleaning rule pipeline, hallucination handling, measured results |
| [transcription.md](transcription.md) | Language, threshold and model resolution; the transcribe dialog; SRT export |
| [transcript-editing.md](transcript-editing.md) | Correcting a transcript line by line, and why timings are never touched |
| [pdf-export.md](pdf-export.md) | The bundled font, the CJK fallback and how unrenderable characters are reported |
| [search.md](search.md) | Finding chronicles by what was said: the FTS5 index in each chronicle, the workspace fan-out |
| [speakers.md](speakers.md) | Per-chronicle speakers and the workspace-wide name registry |
| [audio-sources.md](audio-sources.md) | Per-track state: transcription, normalisation, speaker memory, fingerprints |
| [audio-normalization.md](audio-normalization.md) | The loudness pipeline, why the source is never touched, LUFS vs dBFS |
| [summarization.md](summarization.md) | LLM providers, model discovery, two-stage summarisation, numbered outputs |
| [recording.md](recording.md) | In-app capture, and why it needs no new RPC in thin-client mode |
| [optional-extras.md](optional-extras.md) | The five extras, install-on-demand, and what pip cannot fix |
| [i18n.md](i18n.md) | Message maps, `t()`, and the tests that keep translations honest |
| [security.md](security.md) | Path confinement, filename sanitisation, regex safety, API-key auth, upload limits |
| [desktop.md](desktop.md) | Flet views, theming, dialog patterns, chronicle actions, the transcribe dialog |
| [runtime-build.md](runtime-build.md) | The release build (PyApp), hash-pinned locks, downloadable components, and how to release |
| [testing.md](testing.md) | Test layout, shared fixtures, how views are tested, rendered UI tests |
| [troubleshooting.md](troubleshooting.md) | File dialogs, the session bus on WSL, and migration recovery |
| [superpowers/specs/](superpowers/specs/) | Agreed designs for work not yet built, each linked from its tickets |
| [thin-client-testing.md](thin-client-testing.md) | Handshake, the two-process check, and LAN exposure from WSL2 |
| [live-updates.md](live-updates.md) | Not built: pushing task events to thin clients over Server-Sent Events |

## Design notes

Proposals that are not yet built are tickets, in [tickets/](../tickets/README.md).

## Related documents in the repository root

* [README.md](../README.md) — what Chronicler is, and how to download and start it
* [CONTRIBUTING.md](../CONTRIBUTING.md) — running from source and working on the code
* [ARCHITECTURE.md](../ARCHITECTURE.md) — the service architecture at a high level
* [HOWTO.md](../HOWTO.md) — practical operator guides
* [CHANGELOG.md](../CHANGELOG.md) — what landed, sprint by sprint and wave by wave
* [ROADMAP.md](../ROADMAP.md) — open direction, pointing at the tickets
