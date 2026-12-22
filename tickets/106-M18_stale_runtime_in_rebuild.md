# 106-M18_stale_runtime_in_rebuild

## Building the release twice keeps the first runtime

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Medium: a local test of a build passes or fails on the previous packages, without a sign. Change risk: low. |
| reach | Whoever builds a release locally. Published releases build from a clean checkout |
| effort | XS |
| evidence | reproduced on Linux, 2026-12-22 |
| touches | `scripts/runtime/build.py`, `tests/scripts/runtime/test_build.py` |

### description

Found while testing 101. After the lock moved Pillow from 12.3.0 to 13.0.0, a second build in
the same folder made the right runtime archive, but the executable still unpacked Pillow
12.3.0. Cargo had reported `Finished in 0.15s`.

`archive_runtime()` counted on the archive's name, which is a hash, to make cargo embed it
again. The name reaches PyApp's `build.rs` through an environment variable, and that script
does not tell cargo which variables it reads. Cargo then goes by file dates. The PyApp source
is unpacked anew for every build with the dates from its archive, including an empty
placeholder where the runtime goes, so nothing looks changed.

### proposed fix

Remove PyApp's own build result before every build, with `cargo clean --package pyapp`. What
it depends on stays compiled.

Done when a second build holds the runtime that was just made, and is the variant that was
asked for.

### related tickets

- (RELATED) [101-H8_withdrawn_av_in_locks](101-H8_withdrawn_av_in_locks.md): where it was found
