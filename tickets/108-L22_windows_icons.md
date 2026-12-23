# 108-L22_windows_icons

## The Windows executables have no icon, and the window shows Flet's

### info

| | |
| --- | --- |
| importance | low |
| danger level | Low: the download looks unfinished, or suspicious next to the SmartScreen warning. Change risk: low. |
| reach | Everyone who runs a Windows release |
| effort | S |
| evidence | missing resources reproduced on the 1.2.5 `Chronicler.exe`; the fix tried on a Linux cross-build, not on the Windows runner. The window icon is read in code |
| touches | `scripts/runtime/build.py`, `scripts/runtime/smoke.py`, `chronicler/desktop/main.py`, `chronicler/desktop/assets/`, `tests/scripts/runtime/`, `tests/chronicler/desktop/`, `docs/runtime-build.md` |

### description

There are two icons, and both are missing:

- **The file.** `Chronicler.exe` holds no Windows resources at all: no icon, and no product
  name or version under Properties > Details. PyApp 0.29.0 has no option for either.
- **The window and the taskbar.** The window belongs to the bundled `flet.exe`, which has its
  own icon. Nothing sets `page.window.icon`.

`assets/icon.png` (512 x 512) and `assets/icon.svg` exist, but nothing uses them and the
wheel does not contain them.

### proposed fix

1. Make `icon.ico` from `assets/icon.png`, with 16, 24, 32, 48, 64, 128 and 256 pixels, and
   commit it as `chronicler/desktop/assets/icon.ico`. The wheel then ships it, and the window
   and the build use the same file.
2. In `build_launcher()`, on Windows, compile a resource script with that icon and a
   `VERSIONINFO` block, and link the result into PyApp:
   `cargo rustc --release -- -C link-arg=<resource file>`. Take the version from
   `__version__`. This leaves PyApp's source and `Cargo.lock` alone.
3. Do it for both variants, `gui` and `console`.
4. Set `page.window.icon` in `desktop/main.py`, to an absolute path. Flet only uses it on
   Windows.
5. Let `smoke.py --subsystems`, which already reads the PE header, fail when an executable has
   no resources. Without that check a build can lose the icon again unnoticed.

A cross-build of PyApp 0.29.0 with step 2 had all seven sizes and the version block; the same
build without it had no resources. That used `windres` and the GNU linker. The Windows runner
has Microsoft's: `rc.exe` from the Windows SDK, which is probably not on `PATH`, and
`link.exe`, which takes a `.res` file.

Two things to know when checking it:

- Explorer caches icons. Rename the file, or look at it in a new folder.
- The taskbar may show Flet's icon for a moment, until the page is there. If that is
  disturbing, the icon inside the bundled `flet.exe` has to be replaced as well. Do that
  before anything is signed.

Done when, on Windows, Explorer shows the icon for both executables, their properties show
"Chronicler" and the version, and the window and the taskbar show the icon too.

### related tickets

- (RELATED) [111-A3_spike_code_signing](111-A3_spike_code_signing.md): SignPath requires the product name and version, and resources have to be in before signing
- (RELATED) [106-M18_stale_runtime_in_rebuild](106-M18_stale_runtime_in_rebuild.md): why `build_launcher()` cleans PyApp before each build
