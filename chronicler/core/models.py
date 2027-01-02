import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class TaskStatus(StrEnum):
    PENDING = "PENDING"
    WORKING = "WORKING"
    DONE = "DONE"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class SourceState(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    DONE = "DONE"
    FAILED = "FAILED"


class TaskType(StrEnum):
    IMPORT = "IMPORT"
    TRANSCRIBE = "TRANSCRIBE"
    NORMALIZE = "NORMALIZE"
    SUMMARIZE = "SUMMARIZE"
    CLEAN = "CLEAN"


class Tag(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    name: str
    color: str | None = None

    model_config = ConfigDict(from_attributes=True)


class KnownSpeaker(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    name: str

    model_config = ConfigDict(from_attributes=True)


class Speaker(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    name: str

    model_config = ConfigDict(from_attributes=True)


class TranscriptLine(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    speaker_id: uuid.UUID | None = None
    speaker_name: str | None = None
    source_id: uuid.UUID | None = None
    # True when start/end are line indices, not seconds. None on rows older than the flag.
    synthetic_timing: bool | None = None
    # True when a pause cut this line from a longer segment. The cleaner then does not take it
    # for a repeat or an invention: as part of that segment it never did.
    part_of_segment: bool | None = None
    chronicle_id: uuid.UUID | None = None
    start_time: float
    end_time: float
    text: str

    model_config = ConfigDict(from_attributes=True)


TRANSCRIPT_TAG = "Transcript"
SUMMARIZED_TAG = "Summarized"
SYSTEM_TAGS = frozenset({TRANSCRIPT_TAG, SUMMARIZED_TAG})
"""Tags `reconcile` derives from a chronicle's transcript and summaries. A user can filter by
them, but not remove them: the next task would only put them back."""


class Chronicle(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    title: str
    description: str | None = None
    kind: str = "Unknown"
    status: str = "Imported"
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    project_path: str | None = None
    duration: str | None = None
    speakers_count: int = 0

    tags: list[Tag] = []

    model_config = ConfigDict(from_attributes=True)


class TranscriptMatch(BaseModel):
    """One chronicle's transcript lines that matched a workspace search."""

    chronicle: Chronicle
    lines: list[TranscriptLine]
    # More lines matched than `lines` holds; the chronicle's own find shows up to 200.
    has_more: bool = False


RUN_KEY = "run"
"""
Payload key counting how often a finished task was run again. Results saved by an earlier
run are not mistaken for this one's. See docs/tasks.md.
"""


class Task(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    type: TaskType
    status: TaskStatus = TaskStatus.PENDING
    priority: int = 0
    progress: int = 0
    data: str | None = None
    error: str | None = None
    chronicle_id: uuid.UUID | None = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    claimed_by: str | None = None
    claimed_at: datetime | None = None
    attempts: int = 0
    max_attempts: int = 3
    # A retrying task is not claimed before this moment. None means claimable now.
    not_before: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class AudioSource(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    filename: str
    path: str | None = None
    content_hash: str | None = None
    size_bytes: int | None = None
    added_at: datetime = Field(default_factory=datetime.now)
    start_offset: float = 0.0
    missing: bool = False
    # When the database was busy: False for a track on disk that could not be given a row yet,
    # None if its row, if any, could not be read. The rest of an unread track is unknown.
    registered: bool | None = True

    speaker_id: uuid.UUID | None = None
    speaker_name: str | None = None

    transcription_state: SourceState = SourceState.PENDING
    transcription_error: str | None = None
    transcribed_at: datetime | None = None
    transcribed_hash: str | None = None
    transcription_language: str | None = None
    transcription_model: str | None = None

    normalization_state: SourceState = SourceState.PENDING
    normalization_error: str | None = None
    normalized_at: datetime | None = None
    normalized_hash: str | None = None
    normalized_filename: str | None = None
    loudness_before: float | None = None
    loudness_after: float | None = None

    model_config = ConfigDict(from_attributes=True)

    @property
    def is_transcribed(self) -> bool:
        """True only when the transcribed content is still the content on disk."""
        return (
            self.transcription_state == SourceState.DONE
            and self.transcribed_hash is not None
            and self.transcribed_hash == self.content_hash
        )

    @property
    def is_normalized(self) -> bool:
        """True only when the normalized content is still the content on disk."""
        return (
            self.normalization_state == SourceState.DONE
            and self.normalized_hash is not None
            and self.normalized_hash == self.content_hash
            and self.normalized_filename is not None
        )


class ServerInfo(BaseModel):
    version: str
    chronicle_count: int | None = None
    capabilities: list[str] = []

    model_config = ConfigDict(from_attributes=True)


class Snapshot(BaseModel):
    """
    A copy of a chronicle's database made just before something destructive. `kind` is what
    was about to happen: clean, import, transcribe, or restore (the state a restore replaced).
    """

    name: str
    kind: str
    created_at: datetime
    size_bytes: int


class Summary(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    number: int
    title: str | None = None
    content: str
    model: str | None = None
    provider: str | None = None
    prompt_template: str | None = None
    language: str | None = None
    created_at: datetime = Field(default_factory=datetime.now)
    chunk_count: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None

    model_config = ConfigDict(from_attributes=True, protected_namespaces=())


class ModelCheck(BaseModel):
    """
    What the service layer answered when asked about language models: the ids on offer and,
    when the provider could not be listed, why. One value, so a thin client gets both from
    one request. An unreachable provider still offers the configured model.
    """

    models: list[str] = Field(default_factory=list)
    error: str | None = None
