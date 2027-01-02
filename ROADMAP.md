# Roadmap

Where Chronicler goes next. What has landed is in [CHANGELOG.md](CHANGELOG.md).

**Concrete work is in [tickets/](tickets/README.md)**, which also gives the order to take
it in. As of 2026-12-31 one wave is open:

- **Wave 19, better transcription:** a repair for installs from source (122), skipping silence
  (123), then the decision on a second engine next to Whisper (121).

Everything below is direction without a ticket yet. When one is picked up, it gets a
ticket first.

## Transcripts and speakers

- Speaker diarization: several speakers recognised within one track. Today every source
  is one speaker's track.
- Audio playback synchronised with the transcript.
- Editing a line's timestamps.
- Resuming a transcription. A retry starts the track over.
- Cleanup markers, so a reader can see what a clean changed.

## Chronicles

- Tags kept in `project.db` too, so a copied Chronicle keeps them.
- Title, description and kind travel with a zip export, but a `project.db` copied or
  linked on its own arrives without them.
- The create dialog does not yet assign speakers, metadata or tags.

## Processing

- Providers registered by annotation, with a `provider` field on `Task` recording which
  one ran.
- Concurrency configured per provider. The worker runs one task at a time.
- A general per-task CPU timeout. Only regex matching is bounded today.
- A second transcription engine next to Whisper. In a first test Cohere's Transcribe 2 Nano made
  fewer errors in English meetings and Dutch, was faster without a GPU, and timed lines far
  better, which decides the order of speakers. It knows 14 languages, so Whisper stays. What is
  left to test is in [ticket 121](tickets/121-A4_spike_second_transcription_provider.md), also
  whether Whisper now loses very short answers.
- Hosted transcription, for whoever has no fast computer. The audio would leave the machine and
  every hour would cost money, so this needs a decision first.
- More AI tasks: analysis, action items, topic extraction, graph analysis.
- Semantic search and embeddings.

## Import and export

- Additional import formats.
- Markdown and DOCX export.

## Server and thin clients

- Push task events to thin clients over Server-Sent Events. The design is in
  [docs/live-updates.md](docs/live-updates.md). Until then the Tasks view polls.
- Storage management on the server.
- A workspace folder chosen on its own row in Settings that applies at once. Through
  Connection > Change it already does.

## Desktop

- Retry every failed task at once. Today it is one button per row.
- A deliberately chosen display font, registered through `page.fonts`, if one is wanted.
- The light theme was changed one fix at a time and has never been reviewed as a palette.

## Distribution and CI

- A macOS package, and the macOS CI entry back once `.venv` cache reuse is fixed.
- Signing the Windows release, once the project is known well enough for SignPath. What it
  takes is in [ticket 111](tickets/111-A3_spike_code_signing.md).

## Later

- External integrations.
- Multiple users, permissions, shared Chronicles and conflict handling.
- Additional client applications. If browser access comes back, Flet's web mode over the
  thin client is the first thing to try (see
  [docs/deployment-and-rpc.md](docs/deployment-and-rpc.md)).
