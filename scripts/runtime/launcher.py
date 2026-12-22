"""
Entry point of the embedded runtime, installed into it as `chronicler_launcher`.

Before Chronicler starts it puts the installed components on the import path. The
`components` command line installs them from the locks the build embedded; it stands in
for the component manager until that is part of the app itself. See docs/runtime-build.md.
"""

import hashlib
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

LOCKS = Path(sys.prefix) / "share" / "chronicler" / "locks"


def components_root() -> Path:
    import platformdirs

    return platformdirs.user_data_path("Chronicler", appauthor=False) / "components"


def lock_files(names: list[str]) -> list[Path]:
    paths = [LOCKS / f"component-{name}.lock" for name in sorted(set(names))]
    missing = [path.name for path in paths if not path.is_file()]
    if missing:
        raise SystemExit(f"unknown component(s): {', '.join(missing)}")
    return paths


def set_key(names: list[str]) -> str:
    digest = hashlib.sha256()
    for path in lock_files(names):
        digest.update(path.name.encode() + path.read_bytes())
    return f"cp{sys.version_info.major}{sys.version_info.minor}-{digest.hexdigest()[:16]}"


def active_dir() -> Path | None:
    pointer = components_root() / "active"
    if not pointer.is_file():
        return None
    target = components_root() / pointer.read_text().strip()
    return target if target.is_dir() else None


def activate() -> None:
    target = active_dir()
    if target is not None and str(target) not in sys.path:
        sys.path.append(str(target))


def installed() -> list[str]:
    """
    The components in the active set, found by the modules each one is for. The set's name
    does not tell: it is a hash of its locks, and an update can bring newer ones. A component
    this version has no lock for is left out, since it cannot be installed again.
    """
    from chronicler.core.extras import EXTRAS

    target = active_dir()
    if target is None:
        return []
    return [
        name
        for name, extra in EXTRAS.items()
        if (LOCKS / f"component-{name}.lock").is_file()
        and all(
            (target / module).is_dir() or (target / f"{module}.py").is_file()
            for module in extra.modules
        )
    ]


def locked_packages(name: str) -> set[str]:
    """The `package==version` pins in a component's lock."""
    (lock,) = lock_files([name])
    return set(re.findall(r"^[^\s#=]+==[^\s;\\]+", lock.read_text(), re.MULTILINE))


def without_covered(names: list[str]) -> list[str]:
    """
    `names` without the components that another one brings in full, as transcription does
    normalization. They would add nothing but a different set name, and so a second copy.
    """
    kept: list[str] = []
    covered: set[str] = set()
    for name in sorted(names, key=lambda name: (-len(locked_packages(name)), name)):
        packages = locked_packages(name)
        if not packages <= covered:
            kept.append(name)
            covered |= packages
    return kept


def install(names: list[str]) -> int:
    """Adds `names` to the components that are installed. See docs/runtime-build.md."""
    names = sorted({*names, *installed()})
    root = components_root()
    root.mkdir(parents=True, exist_ok=True)
    # Earlier versions named the set after every component; one that is there is still good.
    needed = names if (root / set_key(names)).is_dir() else without_covered(names)
    key = set_key(needed)
    final = root / key
    if final.is_dir():
        print(f"already installed: {key}")
    else:
        staging = root / f".staging-{key}"
        shutil.rmtree(staging, ignore_errors=True)
        command = [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--isolated",
            "--disable-pip-version-check",
            "--no-warn-script-location",
            "--require-hashes",
            "--no-deps",
            "--only-binary",
            ":all:",
            "--target",
            str(staging),
        ]
        for path in lock_files(needed):
            command += ["-r", str(path)]
        started = time.monotonic()
        result = subprocess.run(command)
        if result.returncode != 0:
            shutil.rmtree(staging, ignore_errors=True)
            return result.returncode
        staging.rename(final)
        print(f"installed {key} in {time.monotonic() - started:.1f}s")
    (root / "active").write_text(key)
    print(f"active components: {', '.join(names)}")
    return 0


def smoke(audio: str) -> int:
    activate()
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
    print(f"flet_client={packaged_flet_client()}")
    print(f"components={active_dir()}")
    return 0


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ["components"]:
        action, rest = (args[1], args[2:]) if len(args) > 1 else ("where", [])
        if action == "install":
            raise SystemExit(install(rest))
        if action == "smoke" and rest:
            raise SystemExit(smoke(rest[0]))
        if action == "where":
            raise SystemExit(where())
        raise SystemExit("usage: components install <name>... | smoke <audio> | where")

    activate()
    from chronicler.__main__ import main as chronicler_main

    chronicler_main()
