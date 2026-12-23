# 109-D5_uninstall_instructions

## Nothing says how to uninstall Chronicler

### info

| | |
| --- | --- |
| importance | medium |
| danger level | Low: hundreds of MB stay behind after deleting the executable, and someone cleaning up by guessing can delete their Chronicles. Change risk: none, it is documentation. |
| reach | Everyone who uses a release |
| effort | S |
| evidence | reproduced on Linux with the 1.2.5 release; the Windows paths are read in code |
| touches | `HOWTO.md`, `README.md`, `docs/runtime-build.md` |

### description

A release is one file, so deleting it looks like an uninstall. It is not. Chronicler also
leaves:

| What | Linux | Windows |
| ---- | ----- | ------- |
| The unpacked app, one folder for every version ever run | `~/.local/share/pyapp/chronicler/` | `%LOCALAPPDATA%\pyapp\data\chronicler\` |
| A copy of the runtime archive, 57 MB for 1.2.5 | `~/.cache/pyapp/distributions/<id>` | `%LOCALAPPDATA%\pyapp\cache\distributions\<id>` |
| Components, up to about 400 MB | `~/.local/share/Chronicler/components/` | `%LOCALAPPDATA%\Chronicler\components\` |
| Settings, with the API key | `~/.config/Chronicler/` or `~/.chronicler_config.yaml` | `%LOCALAPPDATA%\Chronicler\Chronicler\` or `%USERPROFILE%\.chronicler_config.yaml` |
| Whisper models | `~/.cache/huggingface/hub/` | `%USERPROFILE%\.cache\huggingface\hub\` |
| **The workspace: every Chronicle** | wherever the user chose | wherever the user chose |

PyApp has a command for this, `./Chronicler self remove` (`Chronicler-cli.exe self remove`),
which is not documented anywhere. It is not enough on its own: it removes the unpacked files
of the version it is run with, and leaves older versions, the archive copy and everything in
the other rows.

### proposed fix

1. A section "Uninstalling" in `HOWTO.md`, in this order: close Chronicler and any server,
   delete the unpacked app, the archive copy and the components, then the executable.
2. Settings and Whisper models as separate, optional steps.
3. The workspace last, with a clear warning. Say that uninstalling does not need it, that it
   holds the user's own work, and how to find it: under Settings, before uninstalling. Linked
   Chronicles are outside it and stay.
4. Say what is shared with other programs. `pyapp` can hold other PyApp applications, and the
   Hugging Face folder other programs' models. So name the subfolders to delete, never the
   whole folder. The `<id>` is the name of the folder inside `pyapp/chronicler`, so note it
   before deleting that.
5. For a source install: delete the clone and its virtual environment, then the same settings,
   models and workspace.
6. A short link to it from `README.md`, and one from "Where it lives on disk" in
   `docs/runtime-build.md`. That section now only says "the equivalent under `%LOCALAPPDATA%`".

Run the steps on a real Windows machine before merging. The Windows column comes from how
PyApp and platformdirs build their paths, and nobody has looked.

An uninstall command or button is not part of this ticket.

Done when following the steps on Linux and on Windows leaves only the workspace and what the
user chose to keep.

### related tickets

- (BLOCKS) [110-D6_shorter_readme](110-D6_shorter_readme.md): it moves the same parts of `README.md` and `HOWTO.md`
- (RELATED) [111-A3_spike_code_signing](111-A3_spike_code_signing.md): SignPath requires uninstall instructions
- (RELATED) [105-F10_remove_components](105-F10_remove_components.md): removes components, not the app
