# 111-A3_spike_code_signing

## Spike: decide whether and how to sign the Windows release

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Medium: Windows warns about every release, and can block it entirely. Change risk: none, a spike changes nothing that ships. |
| reach | Everyone who downloads a Windows release |
| effort | S |
| evidence | `Chronicler.exe` 1.2.5 and the bundled `flet.exe` checked: neither has a signature. SmartScreen from Microsoft's documentation of May 2026. SignPath's and Certum's own pages read on 2026-12-23. Nothing was signed, and no warning was seen on a real machine |
| touches | this ticket, and new tickets for what it decides |

### description

SmartScreen shows "Windows protected your PC" for a download it does not know. It looks at the
reputation of the file and that of the publisher. Microsoft:
[SmartScreen reputation](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation),
[code signing options](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options).

- Unsigned, every release starts at zero. Microsoft speaks of several weeks and hundreds of
  installs, and the releases so far have at most 15 downloads each, over all their files.
- Signed with a trusted certificate, the warning still appears at first, but names the
  publisher, and later releases can benefit from the reputation of the certificate.
- No certificate removes the warning at once. EV certificates did until 2024.

#### Does self-signing at least keep the counter from restarting?

**Almost certainly not.** Microsoft's table gives a self-signed certificate the "same behavior
as no signature", and ties reputation that carries over to files "signed by the same trusted
certificate". Windows does not trust a certificate that anyone can make with any name on it.

One sentence on the same page leaves a little room: reputation cannot transfer "unless both
were signed using the same publisher identity", without saying that the identity has to be
trusted. Testing it is not practical: it takes hundreds of installs of two releases.

Self-signing does work on machines where the certificate is installed as trusted, such as
those of one company. Do not ask users to do that: it makes their machine trust everything
signed with that key.

#### Options

| Option | Cost | For | Against |
| ------ | ---- | --- | ------- |
| [SignPath Foundation](https://signpath.org/terms.html) | free | Made for open source, signs from GitHub Actions | They judge the project's reputation, and this one is young. The publisher shown is "SignPath Foundation". Each release needs approval by hand |
| [Certum Open Source](https://shop.certum.eu/open-source-code-signing-on-simplysign.html) | about €49 | For individuals | Shows the maintainer's own name. Needs codes from a phone app, so hard to automate |
| Azure Artifact Signing | about $10 a month | Works well in CI | Individuals only in the USA and Canada; organizations also in the EU and the UK |
| OV certificate | $150-300 a year | Available everywhere | Same effect as the cheaper ones |
| Microsoft Store, as MSIX | free | The only one without a warning | Another package format. PyApp unpacking itself, and installing components, may not fit in it |
| Stay unsigned | free | Nothing to do | The warning stays, on every release |

### questions to answer

1. Does SignPath accept the project? Read the terms first, then apply. Known so far: an open
   source license, builds from public CI, an earlier release, two-factor login, a code signing
   policy on the home page, uninstall instructions (109), and the product name and version in
   the executable (108).
2. If not: is Certum worth its price and the signing by hand? Can the maintainer live with
   their own name in every copy?
3. What has to be signed? Smart App Control, on some Windows 11 machines, checks every
   executable file and not just the download. `flet.exe` is unsigned, and `python.exe` and the
   libraries of the components have not been checked. SignPath does not sign the binaries of
   other projects. Try a release on a machine with Smart App Control on.
4. Where does signing go in `release-workflow.yml`? After the resources of 108 are in, since a
   change afterwards breaks the signature, and before the smoke test, so that what is tested is
   what ships. Always with a timestamp, so that it stays valid after the certificate expires.
5. What does the warning say now, and after signing? Take screenshots; 110 needs the first.

### proposed fix

Try SignPath first, then Certum. Stop there: with this number of downloads the paid options do
not earn themselves back.

Done when this ticket records the answers and the decision, and there is a ticket to build it,
or the reason to stay unsigned. No signing in the release workflow yet. Certificates, keys and
tokens never go into the repository.

### answers

Looked into on 2026-12-23.

**1. SignPath would probably say no today.** Its
[conditions](https://signpath.org/terms.html) are strict on one point: "we cannot sign binaries
based on source code that nobody knows", and a program that people download needs "a certain
verifiable reputation". This repository is five months old, with no stars or forks, and at
most 15 downloads for a release.

That is a reading of their terms. **Nobody has applied**, and they name no minimum. They listen
to arguments about a project's situation, do not discuss their policy, and may refuse without
appeal. Applying costs only time, so trying anyway is a fair choice.

| Condition | Chronicler |
| --------- | ---------- |
| Reputation that they can verify | **Not yet** |
| Open source license, maintained, already released | Yes |
| Functions described on the download page | In the README; the release pages only have release notes |
| No malware or hacking tools, warns before changing the system, sends no user data unasked | Yes, as far as checked. What goes over the network is started or set up by the user: components, Whisper models, a language model, a server |
| Built in public, on machines of GitHub | Yes, the release workflow |
| Product name and version in the executables | Yes, 108 |
| Uninstall instructions | Yes, 109 |
| Two-factor login on GitHub and SignPath, and a person approving each release | For the maintainer to arrange |
| "Code signing policy" on the home page and the release page, with who approves and what the app sends over the network | To write once accepted: it has to name SignPath as the signer |
| Only binaries from the project's own source | **Ask them.** `Chronicler.exe` is PyApp's launcher, with one line changed for the desktop variant. For a changed version of someone else's program they want a visible fork, of a project that signs its own builds. Whether PyApp does was not checked |
| Nothing proprietary inside | **Probably, ask them.** Other open source projects' unsigned files may be inside, and so may system libraries. That may cover Microsoft's `d3dcompiler_47.dll` and `vcruntime` files. NVIDIA's `cudnn64_9.dll` is not in the release: it comes with the transcription component, which is downloaded later |

**2. Certum would work, for little gain.** [€49](https://shop.certum.eu/open-source-code-signing-on-simplysign.html),
for individuals only. It
[needs](https://support.certum.eu/en/code-signing-required-documents/) an identity check, a
utility bill, and a public project that clearly shows who it belongs to. The certificate says
"Open Source Developer" and the maintainer's own name, for everyone who downloads a release.
Signing needs their desktop program and a code from a phone app, so in practice it is done by
hand, after the workflow is done. Automating it was not looked into. Certum withdraws the
certificate when the software is distributed commercially. The pages do not say how long the
certificate is valid. A new one is a different certificate, and Microsoft says that changing it
affects the trust that was built up.

What it buys is a name in the warning, and a reputation that can grow over releases. The
warning itself stays until enough people have installed it, and with 15 downloads that is far
off.

**3. Signing the executables does not satisfy Smart App Control.** Of the Windows files in a
release and its components, these have no signature:

- Python itself: `python.exe`, `pythonw.exe`, `python312.dll` and its extension modules
- all 27 compiled modules of the base packages
- `flet.exe`, `flutter_windows.dll` and most of Flet's plugins
- most libraries of the components

Signed are only Microsoft's runtime libraries and `onnxruntime`, and a few from Google, Intel
and NVIDIA. Smart App Control
[lets an unsigned file through](https://learn.microsoft.com/en-us/windows/apps/develop/smart-app-control/overview)
when Microsoft already knows it, which may be true for Python and Flet and is unlikely for all
of them. SignPath does not sign other projects' files. With Certum it is possible, but it is a
lot of files to vouch for. Not tried on a machine that has it on.

**4. In the release workflow, signing goes between building and the smoke test.** For SignPath:

1. The Windows job builds both executables, with the resources of 108, and uploads them
   unsigned. SignPath only takes files that a workflow uploaded. Give that upload a name that
   does not start with `runtime-`: the release job attaches everything that does.
2. A signing step sends them, waits for the maintainer's approval and gets them back. It waits
   10 minutes by default, so raise `wait-for-completion-timeout-in-seconds`.
3. The smoke test runs on the signed files, and also checks that there is a signature with a
   timestamp.
4. The release job attaches those. Never replace a signed file with an unsigned one when
   signing fails: stop instead.

Publishing a release starts the workflow now, so the release would be visible without Windows
files until someone approves. A draft release avoids that, but does not start the workflow:

- Push the tag, make a draft release for it, and start the workflow by hand with that tag.
- `action-gh-release` publishes the draft after attaching the files, unless it is told
  `draft: true`.
- Remove the `published` trigger. Otherwise publishing a draft by hand builds and signs
  everything a second time.

**5. The warning has not been seen.** That takes a Windows machine and a file that was really
downloaded. Text for users is in 110.

### decision

**Stay unsigned for now.** The option that fits best asks for a reputation the project does not
have yet, and the one that is available puts the maintainer's name in every copy and leaves the
warning. Signing only our own executables does not satisfy Smart App Control either: that needs
every unsigned file signed, which SignPath does not do and which is a lot to vouch for with
Certum. The README is to explain the warning (110).

The Microsoft Store was not looked into. It needs an MSIX package, which PyApp may not fit in.
It is the option to examine if the warning itself has to go.

Look at it again when one of these is true:

- People the maintainer does not know use Chronicler, and it shows: stars, issues, or someone
  writing about it. Then apply to SignPath, and ask about the two points above first.
- Users report that they cannot start it at all. Find out first what blocks it. A company's
  rules may accept a signed `Chronicler.exe`. Smart App Control needs the files inside signed
  too, so answer 4 is not enough for that.

If SignPath accepts, make a ticket from answer 4.

### related tickets

- (RELATED) [108-L22_windows_icons](108-L22_windows_icons.md): the product name and version SignPath requires
- (RELATED) [109-D5_uninstall_instructions](109-D5_uninstall_instructions.md): another requirement of SignPath
- (RELATED) [110-D6_shorter_readme](110-D6_shorter_readme.md): explains the warning to users meanwhile
