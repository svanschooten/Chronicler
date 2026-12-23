# 113-S22_faster_releases

## A release takes 13 minutes, half of it waiting

### info

| | |
| --- | --- |
| importance | low |
| danger level | Low: a published release has no files until the workflow ends. Change risk: low, as long as files are only attached after the checks. |
| reach | Every release, and every pull request |
| effort | XS |
| evidence | measured on the release runs from 1.1.0 to 1.2.6 |
| touches | `.github/workflows/`, `pyproject.toml`, `tests/chronicler/test_release_workflow.py`, `docs/runtime-build.md`, `docs/testing.md` |

### description

| Releases | Total | Why |
| -------- | ----- | --- |
| 1.1.0, 1.1.1 | about 3.5 min | Only the PyInstaller build |
| 1.1.2 to 1.2.1 | 5 to 7 min | The embedded-runtime build, slow on Windows |
| 1.2.2 to 1.2.6 | 12 to 15 min | Every CI check runs first, and the build waits for it |

The checks take 5 to 8 minutes, set by the tests on Windows. The Windows build has stayed at
about 5 minutes since 1.1.7. More than half of that is compiling the launcher.

### proposed fix

1. Build while the checks run. The `release` job, which attaches the files, waits for both.
2. Run the tests on all cores with `pytest-xdist`, with their files on the fast drive of the
   Windows runners. Without that second part they mostly wait for the disk:

| Test step | 1.2.6 | On all cores | And on the fast drive |
| --------- | ----- | ------------ | --------------------- |
| Windows | 272 s | 208 s | 151 s |
| Windows, every extra | 222 s | 249 s | 158 s |

One run each, and runners differ from run to run.

Not done: caching the compiled launcher between releases. The checks would still take almost
as long as the build, and a cache is one more thing that can be stale (106).

### related tickets

- (RELATED) [106-M18_stale_runtime_in_rebuild](106-M18_stale_runtime_in_rebuild.md): a stale build result
