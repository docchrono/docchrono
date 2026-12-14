from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from docchrono.domain import Modality, Polarity, TemporalPrecision

Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,63}$")]
Text = Annotated[str, Field(min_length=1, max_length=16_000)]
Predicate = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")]


class FixtureModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Time(FixtureModel):
    precision: TemporalPrecision
    start: str | None = None
    end: str | None = None
    timezone: str | None = None

    @model_validator(mode="after")
    def check_bounds(self) -> Self:
        if self.precision == TemporalPrecision.UNRESOLVED:
            if self.start is not None or self.end is not None or self.timezone is not None:
                raise ValueError("unresolved time cannot have bounds or a timezone")
            return self
        if self.start is None or self.end is None:
            raise ValueError("resolved times require both bounds")
        parse = (
            datetime.fromisoformat
            if self.precision == TemporalPrecision.INSTANT
            else date.fromisoformat
        )
        if parse(self.end) < parse(self.start):
            raise ValueError("time ends before it starts")
        return self


class Role(FixtureModel):
    role: Identifier
    text: Text


class GoldEvent(FixtureModel):
    id: Identifier
    predicate: Predicate
    quote: Text
    roles: tuple[Role, ...]
    time: tuple[Time, ...]
    polarity: Polarity
    modality: Modality
    status: Literal["scored", "unresolved"] = "scored"


class IdentityMention(FixtureModel):
    referent: Identifier
    quote: Text


class Provenance(FixtureModel):
    publisher: Text
    source_url: Annotated[str, Field(pattern=r"^https://[^\s]+$")]
    rights_basis: Text
    rights_url: Annotated[str, Field(pattern=r"^https://[^\s]+$")]
    accessed: date


class Source(FixtureModel):
    id: Identifier
    format: Literal["txt", "md", "eml", "pdf", "docx", "dat"]
    text: Text
    provenance: Provenance | None = None
    events: Annotated[tuple[GoldEvent, ...], Field(max_length=80)]
    identities: tuple[IdentityMention, ...] = ()
    control: Literal["no_events", "header_only", "unprocessed"] | None = None
    forbidden_predicates: tuple[Predicate, ...] = ()

    @property
    def filename(self) -> str:
        return f"source-{self.id}.{self.format}"

    @model_validator(mode="after")
    def check_annotations(self) -> Self:
        ids = {event.id for event in self.events}
        if len(ids) != len(self.events):
            raise ValueError(f"{self.id} has duplicate event IDs")
        if self.control in ("no_events", "header_only") and self.events:
            raise ValueError(f"{self.id} has event labels on a negative control")
        for quote in {event.quote for event in self.events} | {m.quote for m in self.identities}:
            if self.text.count(quote) != 1:
                raise ValueError(f"{self.id} needs a unique verbatim quote: {quote!r}")
        return self


class FixtureCase(FixtureModel):
    id: Identifier
    family: Identifier
    split: Literal["development", "held_out"]
    origin: Literal["synthetic", "natural"]
    sources: Annotated[tuple[Source, ...], Field(min_length=1, max_length=30)]

    @model_validator(mode="after")
    def check_sources(self) -> Self:
        if len({source.id for source in self.sources}) != len(self.sources):
            raise ValueError(f"{self.id} has duplicate source IDs")
        for source in self.sources:
            if self.origin == "natural" and source.provenance is None:
                raise ValueError(f"{self.id}/{source.id} needs natural-source provenance")
        return self


class Dataset(FixtureModel):
    schema_version: Literal["1"]
    dataset_version: Text
    annotation_status: Literal["proposed", "reviewed"]
    omissions: tuple[Text, ...]
    cases: Annotated[tuple[FixtureCase, ...], Field(min_length=1, max_length=100)]

    @model_validator(mode="after")
    def check_split(self) -> Self:
        if len({case.id for case in self.cases}) != len(self.cases):
            raise ValueError("case IDs must be unique")
        families: dict[str, str] = {}
        urls: dict[str, str] = {}
        signatures: dict[str, str] = {}
        profiles: dict[str, list[tuple[str, set[tuple[str, str, str]]]]] = {
            "development": [],
            "held_out": [],
        }
        for case in self.cases:
            if families.setdefault(case.family, case.split) != case.split:
                raise ValueError(f"source family crosses splits: {case.family}")
            for source in case.sources:
                key = f"{case.id}/{source.id}"
                if source.provenance is not None:
                    url = source.provenance.source_url.rstrip("/")
                    if urls.setdefault(url, case.split) != case.split:
                        raise ValueError(f"source URL crosses splits: {url}")
                words = re.findall(r"\w+", unicodedata.normalize("NFKC", source.text).casefold())
                signature = " ".join(words)
                if signature and signature in signatures:
                    raise ValueError(f"duplicate inputs: {signatures[signature]} and {key}")
                if signature:
                    signatures[signature] = key
                if len(words) >= 8:
                    trigrams = set(zip(words, words[1:], words[2:], strict=False))
                    profiles[case.split].append((key, trigrams))
        for (left_key, left), (right_key, right) in (
            (dev, held) for dev in profiles["development"] for held in profiles["held_out"]
        ):
            if 5 * len(left & right) >= 4 * len(left | right):
                raise ValueError(f"near-duplicate crosses splits: {left_key} and {right_key}")
        return self


def load_dataset(path: Path) -> Dataset:
    return Dataset.model_validate_json(path.read_bytes())
