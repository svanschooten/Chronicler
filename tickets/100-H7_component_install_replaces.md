# 100-H7_component_install_replaces

## Installing a component turns off the others

### info

| | |
| --- | --- |
| importance | high |
| danger level | High: a feature that worked is gone after following the app's own message. Change risk: low. |
| reach | Every release build, and with 059 the only one |
| effort | XS |
| evidence | reproduced with a Linux build of 1.2.3 |
| touches | `scripts/runtime/launcher.py`, `tests/scripts/runtime/test_launcher.py`, `docs/runtime-build.md` |

### description

Found while testing the build for 059. The app says how to install a missing component, one
at a time. Doing that for two of them:

| Command | Normalization | Server |
| ------- | ------------- | ------ |
| `components install normalization` | yes | no |
| `components install server` | no | yes |

`launcher.install` makes the set it is given the active one, without the components that
were active. `docs/runtime-build.md` says so, the app does not.

### proposed fix

Install the given components together with the ones in the active set.

Done when installing components one by one leaves all of them available.

### related tickets

- (RELATED) [059-S15_retire_pyinstaller](059-S15_retire_pyinstaller.md): removes the build that had everything inside
- (RELATED) [016-H1_server_component_for_binaries](016-H1_server_component_for_binaries.md): made the server a component
