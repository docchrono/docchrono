from __future__ import annotations

from pathlib import Path

import pytest

from docchrono.domain import (
    CaseConfig,
    ClaimKind,
    Document,
    DocumentSegment,
    Modality,
    OffsetMap,
    Polarity,
    TemporalPrecision,
)
from docchrono.extraction import (
    EnglishNlpPipeline,
    ExtractionContext,
    ExtractionEngine,
    StandardEnglishExtractor,
    TemporalNormalizer,
)
from docchrono.ingestion import Ingestor


def document(
    text: str,
    *,
    metadata: dict[str, object] | None = None,
    segments: tuple[DocumentSegment, ...] = (),
) -> Document:
    return Document(
        id="document_standard",
        content_sha256="1" * 64,
        source_reference_ids=("source_standard",),
        media_type="text/plain",
        raw_text=text,
        normalized_text=text,
        normalized_to_raw=OffsetMap.identity(len(text)),
        segments=segments,
        metadata=metadata or {},
        parser_name="test",
        parser_version="1",
    )


def test_negation_modality_and_pronoun_abstention() -> None:
    source = document(
        "Alice Smith did not approve Contract #A-123. "
        "Robert Williams may approve the payment. He approved it."
    )

    result = ExtractionEngine.standard().extract([source])
    event_claims = [claim for claim in result.claims if claim.kind == ClaimKind.EVENT]

    assert len(event_claims) == 2
    by_actor = {
        next(
            participant.mention_id for participant in claim.participants if participant.mention_id
        ): claim
        for claim in event_claims
    }
    assert {claim.polarity for claim in by_actor.values()} == {
        Polarity.NEGATED,
        Polarity.AFFIRMED,
    }
    assert {claim.modality for claim in by_actor.values()} == {
        Modality.ASSERTED,
        Modality.POSSIBLE,
    }
    assert all(
        mention.text.casefold() != "he" for mention in result.mentions if mention.id in by_actor
    )


def test_cooccurrence_does_not_create_a_semantic_relationship() -> None:
    result = ExtractionEngine.standard().extract(
        [document("Alice Smith and Acme Corporation attended the conference.")]
    )

    assert not [claim for claim in result.claims if claim.kind == ClaimKind.RELATIONSHIP]


def test_recognized_unsupported_passage_has_reviewable_offsets() -> None:
    passage = "The minutes say that Jordan Ellis approved Contract #428"
    source = document(f"The meeting opened.\n{passage}.")
    extractor = StandardEnglishExtractor()

    batch = extractor.extract(source, ExtractionContext(CaseConfig(), EnglishNlpPipeline()))

    assert not batch.claims
    assert [source.normalized_text[start:end] for start, end in batch.abstentions] == [passage]


def test_relative_date_requires_explicit_document_reference() -> None:
    unresolved = TemporalNormalizer().find(document("The filing happened yesterday."))[0]
    resolved = TemporalNormalizer().find(
        document(
            "The filing happened yesterday.",
            metadata={"reference_datetime": "2026-08-14T12:00:00"},
        )
    )[0]

    assert unresolved.expression.precision == TemporalPrecision.UNRESOLVED
    assert not unresolved.expression.resolved
    assert unresolved.expression.original_text == "yesterday"
    assert resolved.expression.resolved
    assert resolved.expression.start == "2026-08-13"
    assert resolved.expression.is_relative


def test_incomplete_metadata_date_never_uses_the_wall_clock() -> None:
    candidate = TemporalNormalizer().find(
        document(
            "The filing happened yesterday.",
            metadata={"reference_datetime": "March 3"},
        )
    )[0]

    assert not candidate.expression.resolved
    assert candidate.expression.precision == TemporalPrecision.UNRESOLVED


def test_month_precision_is_preserved_as_an_interval() -> None:
    candidate = TemporalNormalizer().find(document("The term begins in August 2026."))[0]

    assert candidate.expression.precision == TemporalPrecision.MONTH
    assert candidate.expression.start == "2026-08-01"
    assert candidate.expression.end == "2026-08-31"


def test_email_headers_create_independent_mailbox_observations(tmp_path: Path) -> None:
    source = tmp_path / "draft.eml"
    source.write_text(
        "From: Alice Smith <alice@example.com>\n"
        "To: Bob Jones <bob@example.com>\n"
        "Cc: Carol Ross <carol@example.com>\n"
        "Bcc: hidden@example.com\n"
        "Date: Fri, 14 Aug 2026 10:00:00 -0500\n"
        "Subject: Draft\n\n"
        "----- Forwarded message -----\n"
        "From: Eve Ross <eve@example.com>\n"
        "To: Drew Kim <drew@example.com>\n"
        "Bcc: copied@example.com\n"
        "Eve Ross emailed the report.\n",
        encoding="utf-8",
    )
    ingested = Ingestor().ingest(source)
    assert not ingested.failures
    doc = ingested.documents[0]

    result = ExtractionEngine.standard().extract([doc], CaseConfig(default_timezone="UTC"))
    evidence = {span.id: span for span in result.evidence_spans}
    mentions = {mention.id: mention for mention in result.mentions}
    expected = {
        "HEADER_FROM": "alice@example.com",
        "ADDRESSED_TO": "bob@example.com",
        "COPIED_TO": "carol@example.com",
        "BLIND_COPIED_TO": "hidden@example.com",
    }

    assert len(result.claims) == len(expected)
    for claim in result.claims:
        address = expected[claim.predicate]
        assert claim.kind == ClaimKind.RELATIONSHIP
        assert claim.polarity == Polarity.AFFIRMED
        assert claim.modality == Modality.ASSERTED
        assert claim.extractor_version == "2"
        assert not claim.temporal
        message, mailbox = claim.participants
        assert (message.role, message.literal) == ("message", doc.id)
        assert mailbox.role == "address"
        assert mailbox.mention_id is not None
        assert mentions[mailbox.mention_id].text == address
        assert evidence[claim.evidence_span_ids[0]].quote == address

    header_date = next(t for t in result.temporal_expressions if t.time_role == "DOCUMENT")
    assert header_date.start == "2026-08-14T10:00:00-05:00"
    assert header_date.source_offset == "-0500"


@pytest.mark.parametrize(
    ("header", "predicate"),
    [("From", "HEADER_FROM"), ("To", "ADDRESSED_TO"), ("Cc", "COPIED_TO")],
)
def test_a_single_address_header_is_sufficient(tmp_path: Path, header: str, predicate: str) -> None:
    source = tmp_path / "message.eml"
    source.write_text(f"{header}: only@example.com\n\nNo event here.\n", encoding="utf-8")

    result = ExtractionEngine.standard().extract(Ingestor().ingest(source).documents)

    assert [claim.predicate for claim in result.claims] == [predicate]


def test_body_assertion_has_its_own_evidence(tmp_path: Path) -> None:
    source = tmp_path / "message.eml"
    source.write_text(
        "To: team@example.com\n\nJordan Ellis emailed Contract #428.\n",
        encoding="utf-8",
    )

    result = ExtractionEngine.standard().extract(Ingestor().ingest(source).documents)

    assert {claim.predicate for claim in result.claims} == {"ADDRESSED_TO", "EMAILED"}
    claim = next(claim for claim in result.claims if claim.kind == ClaimKind.EVENT)
    assert claim.participants[0].role == "actor"
    assert any(
        span.id in claim.evidence_span_ids and span.quote == "Jordan Ellis emailed Contract #428"
        for span in result.evidence_spans
    )


def test_forwarded_message_part_keeps_its_text_outside_the_outer_body(tmp_path: Path) -> None:
    source = tmp_path / "forwarded.eml"
    source.write_bytes(
        b"To: team@example.com\r\n"
        b"MIME-Version: 1.0\r\n"
        b"Content-Type: multipart/mixed; boundary=outer\r\n\r\n"
        b"--outer\r\nContent-Type: text/plain\r\n\r\n"
        b"Jordan Ellis approved Contract #428.\r\n"
        b"--outer\r\nContent-Type: message/rfc822\r\n\r\n"
        b"From: original@example.com\r\nTo: earlier@example.com\r\n\r\n"
        b"Casey Ross paid Invoice #952.\r\n--outer--\r\n"
    )
    ingested = Ingestor().ingest(source)
    assert not ingested.failures
    doc = ingested.documents[0]
    result = ExtractionEngine.standard().extract([doc])

    assert {claim.predicate for claim in result.claims} == {"ADDRESSED_TO", "APPROVED"}
    attachment = next(segment for segment in doc.segments if segment.kind == "attachment")
    attachment_text = doc.raw_text[attachment.raw_start : attachment.raw_end]
    assert "From: original@example.com" in attachment_text
    assert "Casey Ross paid Invoice #952." in attachment_text
