"""
Entry point of the embedded runtime, installed into it as `chronicler_launcher`.

Before Chronicler starts it puts the installed components on the import path. The
`components` command line is a thin layer over `chronicler.core.components`. See
docs/runtime-build.md.
"""

import os
import sys
import threading
import time

from chronicler.core import components


def install(names: list[str]) -> int:
    result = components.install(names, show_output=True)
    print(result.output, file=sys.stdout if result.ok else sys.stderr)
    return 0 if result.ok else 1


def remove(names: list[str]) -> int:
    result = components.remove(names, show_output=True)
    print(result.output, file=sys.stdout if result.ok else sys.stderr)
    if not result.ok:
        return 1
    print("A Chronicler that is running keeps what was removed until it is started again.")
    return 0


def smoke(audio: str) -> int:
    components.activate()
    from chronicler.core import extras

    for name in ("transcription", "normalization", "recording", "server"):
        print(f"{name}: available={extras.is_available(name)}")
    if not extras.is_available("transcription"):
        return 1

    from chronicler.core.processing.transcriber import transcribe_audio

    started = time.monotonic()
    lines = transcribe_audio(audio, "Smoke", model_size="tiny", device="cpu", compute_type="int8")
    print(f"transcribed {len(lines)} lines in {time.monotonic() - started:.1f}s")
    for line in lines[:4]:
        print(f"  [{line.start_time:5.1f}-{line.end_time:5.1f}] {line.text}")
    return 0 if lines else 1


def where() -> int:
    from chronicler.desktop.main import packaged_flet_client

    print(f"prefix={sys.prefix}")
    print(f"executable={sys.executable}")
    print(f"launcher={os.environ.get('PYAPP')}")
    print(f"flet_client={packaged_flet_client()}")
    print(f"components={components.active_dir()}")
    if components.outdated():
        print("The components are out of date. To update them:")
        print(f"  components install {' '.join(components.installed())}")
    return 0


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ["components"]:
        action, rest = (args[1], args[2:]) if len(args) > 1 else ("where", [])
        if action == "install" and rest:
            raise SystemExit(install(rest))
        if action == "remove" and rest:
            raise SystemExit(remove(rest))
        if action == "smoke" and rest:
            raise SystemExit(smoke(rest[0]))
        if action == "where":
            raise SystemExit(where())
        raise SystemExit(
            "usage: components install <name>... | remove <name>... | smoke <audio> | where"
        )

    components.activate()
    threading.Thread(target=components.clean_up, daemon=True).start()
    from chronicler.__main__ import main as chronicler_main

    chronicler_main()
