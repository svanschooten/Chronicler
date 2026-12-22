"""Chronicler: a local-first archive for conversation transcripts."""

# The one place the release number is written. Hatchling reads it from here
# (see [tool.hatch.version] in pyproject.toml), so a release is this one edit.
# Bump it as the first step of every release (docs/runtime-build.md#releasing): the
# release workflow refuses a tag that does not match this line.
__version__ = "1.2.3"
