# 110-D6_shorter_readme

## The README is too long, and buries how to get the app

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Low: new users give up before the download, and facts kept in two places drift apart. Change risk: low, as long as nothing is dropped unnoticed. |
| reach | Everyone who opens the repository |
| effort | M |
| evidence | read in the docs at `9248924` |
| touches | `README.md`, `HOWTO.md`, `CONTRIBUTING.md` (new), `docs/README.md`, `docs/testing.md`, `ROADMAP.md` |

### description

`README.md` is 506 lines and serves three readers at once: someone who wants to try the app,
someone who runs a server, and someone who changes the code. The first of these has to read
past storage layouts and task types to find, under "Technology stack", that there is a
download at all. There is no screenshot.

Most of it is also written down elsewhere, where it is kept up to date:

| README section | Also in |
| -------------- | ------- |
| Deployment modes | `ARCHITECTURE.md`, `docs/deployment-and-rpc.md`, `HOWTO.md` |
| Storage, Configuration, Workspace | `ARCHITECTURE.md`, `docs/storage.md`, `docs/configuration.md`, `HOWTO.md` |
| Background processing, Processing pipeline | `ARCHITECTURE.md`, `docs/tasks.md`, `docs/processing.md` |
| Search | `docs/search.md` |
| Optional extras | `HOWTO.md`, `docs/optional-extras.md` |
| Quality checks, Test layout | `docs/testing.md` |
| Future goals | `ROADMAP.md` |

Found wrong while checking this. There may be more:

| Where | Says | Reality |
| ----- | ---- | ------- |
| `HOWTO.md`, "Importing a Transcript With a Custom Format" | Patterns are rejected up front by a static check, "not a CPU-time limit" | Replaced by a real timeout in 035; see `docs/security.md` |
| `README.md`, "Configuration" | Settings are in the system's configuration directory, with `~/.chronicler_config.yaml` as the example | That file is in the home directory. It is used when it exists, and otherwise `settings.yaml` in the configuration directory |
| `ROADMAP.md`, "Chronicles" | Add, remove and filter tags is still to do | Shipped in 066. Keeping tags in `project.db` is still open |
| `docs/README.md` | The code has no explanatory comments | It has, for example in `scripts/runtime/build.py` |

### proposed fix

1. The README is for someone who does not know Chronicler yet. In this order:
   - what it is and who it is for, in a few lines, with one screenshot
   - download and first start on Windows and Linux, including the SmartScreen warning and what
     to click
   - optional components, in one paragraph
   - the three modes, one line each
   - the two warnings that protect data: one machine at a time for a synced workspace, and
     opening a Chronicle upgrades it
   - links: `HOWTO.md`, uninstalling, `docs/`, `CONTRIBUTING.md`, `ROADMAP.md`, license
2. Move everything about working on the code to a new `CONTRIBUTING.md`: installing from
   source, the checks, the test layout and where the release number lives. GitHub links to that
   file by itself.
3. `HOWTO.md` stays the guide for users and people who run a server. The command line options
   go there.
4. For every other section: compare it with the page that also has it, move over what is
   missing there, then delete it. One fact, one place.
5. Fix the table above, and read `HOWTO.md` against the code once.
6. Update the lists of pages in `docs/README.md`.

`ARCHITECTURE.md` (602 lines) overlaps with `docs/` in the same way. Leave it, apart from
links that break; it has another reader and would make this too large to review.

Aim for about 120 lines. That is a guide, not a limit: the order matters more.

Done when someone new finds the download and the first start without scrolling past anything
technical, no section of the old README is lost without being somewhere else, and every link
between the documents works.

### related tickets

- (BLOCKER) [109-D5_uninstall_instructions](109-D5_uninstall_instructions.md): adds a section and a link in the same files
- (RELATED) [111-A3_spike_code_signing](111-A3_spike_code_signing.md): what it decides changes the text about SmartScreen, and SignPath wants a code signing policy on the project's home page
- (RELATED) [060-D2_fix_doc_drift](060-D2_fix_doc_drift.md): the previous round of the same drift
