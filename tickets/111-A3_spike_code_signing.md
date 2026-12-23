# 111-A3_spike_code_signing

## Spike: decide whether and how to sign the Windows release

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Medium: Windows warns about every release, and can block it entirely. Change risk: none, a spike changes nothing that ships. |
| reach | Everyone who downloads a Windows release |
| effort | S, plus waiting for an answer from SignPath |
| evidence | `Chronicler.exe` 1.2.5 and the bundled `flet.exe` checked: neither has a signature. SmartScreen from Microsoft's documentation of May 2026. SignPath and Certum from search results, their own pages not read |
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

### related tickets

- (RELATED) [108-L22_windows_icons](108-L22_windows_icons.md): the product name and version SignPath requires
- (RELATED) [109-D5_uninstall_instructions](109-D5_uninstall_instructions.md): another requirement of SignPath
- (RELATED) [110-D6_shorter_readme](110-D6_shorter_readme.md): explains the warning to users meanwhile
