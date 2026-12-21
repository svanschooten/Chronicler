# 088-D4_version_drift_check

## The version in the source is behind the release again

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Medium: a thin client run from source refuses a server built from the latest tag. Change risk: low. |
| reach | Contributors running from source, and maintainers |
| effort | XS |
| evidence | read in code, and checked at the v1.2.2 tag |
| touches | `chronicler/__init__.py`, `.github/workflows/release-workflow.yml`, `docs/packaging.md` |

### description

Found in the review of `fb6d974` (after v1.2.2).

`chronicler/__init__.py` says 1.1.5, also at the v1.2.2 tag. Releases 1.1.6, 1.1.7, 1.2.1
and 1.2.2 went out without the bump.

061 fixed this once by making the bump a required release step in `docs/packaging.md`.
Nothing checks that step. The release workflow stamps the tag over the file before it
builds, so the binaries are right and the mistake stays invisible. The handshake needs an
exact match, so a source checkout refuses the released server. Two checkouts of different
releases also both claim 1.1.5 and pass the handshake, though their RPC methods can differ.

### proposed fix

1. Set `__version__` to the latest release.
2. In the workflow's `version` job, check out the tag and fail when `__version__` differs
   from it. `pack` and `runtime` already wait for that job, so nothing is built. The message
   should say to bump the file and tag again.
3. Remove the two *Stamp release version* steps, which then have nothing to do.
4. Update "The tag decides what gets built" in `docs/packaging.md`.

Done when a release from a tag that disagrees with `__version__` fails before building, and the source reports the latest release.

### related tickets

- (RELATED) [061-D3_version_and_status](061-D3_version_and_status.md): fixed the same drift without a check
- (RELATED) [059-S15_retire_pyinstaller](059-S15_retire_pyinstaller.md): edits the same workflow
