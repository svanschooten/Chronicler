<p align="center">
  <img src="assets/icon.png" alt="Chronicler icon" width="128">
</p>

# Chronicler

![CI](https://github.com/svanschooten/Chronicler/actions/workflows/continuous-integration-workflow.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![License](https://img.shields.io/github/license/svanschooten/Chronicler)
![Version](https://img.shields.io/github/v/tag/svanschooten/Chronicler?label=version)
![Status](https://img.shields.io/badge/status-alpha-blue)

> Preserve conversations. Discover knowledge.

Chronicler keeps the transcripts of your conversations in one place, on your own computer.
Import a transcript, or record and transcribe audio. Then search it, correct it, summarize it
and export it as text, subtitles, HTML or PDF. It is for meetings, interviews, lectures, D&D campaigns and anything else that
was said and that you want to find again.

Each recorded conversation is a **Chronicle**: a folder of its own with the transcript and
the audio, which you can copy, back up or share. Chronicler is still in alpha.

![A Chronicle open in Chronicler: the transcript of a D&D session with four speakers, and beside it the speakers, tags and summaries](assets/screenshot.png)

## Download

Get the latest version from the
[releases page](https://github.com/svanschooten/Chronicler/releases/latest). There is nothing
to install: it is one file.

### Windows

1. Download `Chronicler.exe` and double-click it. If your browser warns that the file is not
   often downloaded, choose to keep it.
2. Windows shows **"Windows protected your PC"**. Click **More info**, then **Run anyway**.
   It does this because the app is not signed. Do this only for a file that you downloaded
   from this project's [releases page](https://github.com/svanschooten/Chronicler/releases/latest).
3. Wait. The first start unpacks the app and shows nothing while it does, which can take
   20 seconds or so. Do not start it a second time. Later starts are quick.

`Chronicler-cli.exe` is only for use in a terminal, for example to run a server.

### Linux

Download `Chronicler`, then, in the folder you saved it to:

```bash
chmod +x Chronicler
./Chronicler
```

### First start

Chronicler asks for your language, how it should run (pick **Full Stack** if you are not
sure) and which folder to keep your Chronicles in. That folder is your **workspace**.
For a folder that is synced, such as one in Dropbox, read
[this](#before-you-share-a-workspace) first.

Last, it offers an API key. Click **Skip**: you only need one when another Chronicler connects
to this computer.

## Optional components

The download is kept small. Transcribing, normalizing loudness, recording and running a
server are components: install the ones you want in the app, under **Settings > Optional
components**. The first transcription also downloads a speech model. Each audio track is
treated as one speaker: Chronicler cannot yet tell voices apart. Summaries need a language
model, such as a model server you already run, set up under **Settings**. On Linux, recording
also needs PortAudio: `sudo apt install libportaudio2`.

## Three ways to run it

- **Full Stack**: the app and your Chronicles on one computer.
- **Server**: no window; it stores and processes Chronicles for other computers.
- **Thin Client**: the app, connected to your server, which does the work.
  Any computer that runs the app can be that server: turn on **Share this workspace** in Settings.

[HOWTO.md](HOWTO.md#setting-up-chronicler) shows how to set each one up.

## Before you share a workspace

> **Open a synced workspace on one machine at a time.** Chronicler locks a workspace so a
> second app or server on the same machine cannot open it, but that lock does not travel
> through Dropbox or other sync tools. Two machines working in one synced workspace at once
> can corrupt its databases. Close Chronicler on one machine and let the sync finish before
> opening it on another.

> **Opening a Chronicle upgrades it.** A Chronicle that a newer version of Chronicler has
> opened cannot be opened by an older one, which says so and asks you to update. Keep
> everyone sharing Chronicles on the same release.

## More

- [HOWTO.md](HOWTO.md): setting up, importing, transcribing, sharing, backups and the
  command line
- [Uninstalling](HOWTO.md#uninstalling): deleting the downloaded file leaves other files behind
- [docs/](docs/README.md): how each part works, and [troubleshooting](docs/troubleshooting.md)
- [CONTRIBUTING.md](CONTRIBUTING.md): running from source and working on the code
- [ROADMAP.md](ROADMAP.md): where Chronicler goes next; [CHANGELOG.md](CHANGELOG.md): what changed
- [LICENSE](LICENSE): the license
