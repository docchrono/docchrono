from dataclasses import replace
from pathlib import Path

import pytest

from docchrono import __version__
from docchrono.advanced.conformance import AdapterCapabilities, check_extractor, check_loader
from docchrono.domain import ClaimKind, Document, DocumentSegment, EntityType
from docchrono.errors import AdapterContractError
from docchrono.extraction import (
    CandidateParticipant,
    ClaimCandidate,
    ExtractionBatch,
    ExtractionContext,
    MentionCandidate,
)
from docchrono.ingestion import LoadedDocument, LoadRequest

OFFLINE = AdapterCapabilities(
    compatible_core_versions=(__version__,),
    requires_network=False,
    deterministic=True,
    resource_requirements=("CPU only",),
    model_data_licenses=(),
)
RAW_TEXT = "Café\r\nInvoice approved"


class LedgerLoader:
    name = "ledger"
    version = "1.0"
    supported_suffixes = (".ledger",)
    media_type = "text/ledger"

    def load(self, request: LoadRequest) -> LoadedDocument:
        text = request.content.decode("utf-8")
        first_line_end = text.index("\r\n")
        return LoadedDocument(
            raw_text=text,
            media_type=self.media_type,
            segments=(DocumentSegment(kind="paragraph", raw_start=0, raw_end=first_line_end),),
        )


class LedgerExtractor:
    name = "ledger"
    version = "1.0"
    order = 0

    def __init__(self, error: str = "") -> None:
        self.error = error

    def extract(self, document: Document, context: ExtractionContext) -> ExtractionBatch:
        start = document.normalized_text.index("Invoice")
        end = len(document.normalized_text)
        return ExtractionBatch(
            mentions=(MentionCandidate("vendor", 0, 4, EntityType.ORGANIZATION, 1.0),),
            claims=(
                ClaimCandidate(
                    key="approval",
                    kind=ClaimKind.EVENT,
                    predicate="approve",
                    normalized_start=start,
                    normalized_end=end + (self.error == "span"),
                    participants=(
                        CandidateParticipant(
                            role="actor",
                            mention_key="missing" if self.error == "mention" else "vendor",
                        ),
                    ),
                    score=1.0,
                    temporal_keys=(0,) if self.error == "temporal" else (),
                ),
            ),
        )


@pytest.fixture
def ledger_path(tmp_path: Path) -> Path:
    path = tmp_path / "example.ledger"
    path.write_bytes(RAW_TEXT.encode("utf-8"))
    return path


def test_conformance_returns_checked_offsets_and_references(ledger_path: Path) -> None:
    document = check_loader(LedgerLoader(), ledger_path, capabilities=OFFLINE)
    assert document.raw_text == RAW_TEXT
    assert document.normalized_text == "Café\nInvoice approved"
    assert document.segments[0].raw_end == 4

    result = check_extractor(LedgerExtractor(), document, capabilities=OFFLINE)
    (claim,) = result.claims
    (mention,) = result.mentions
    assert claim.participants[0].mention_id == mention.id
    evidence = next(span for span in result.evidence_spans if span.id in claim.evidence_span_ids)
    assert (evidence.raw_start, evidence.normalized_start) == (6, 5)
    assert evidence.quote == "Invoice approved"


def test_loader_rejects_raw_segment_outside_fixture(ledger_path: Path) -> None:
    class InvalidLoader(LedgerLoader):
        def load(self, request: LoadRequest) -> LoadedDocument:
            return LoadedDocument(
                raw_text="short",
                media_type=self.media_type,
                segments=(DocumentSegment(kind="paragraph", raw_start=0, raw_end=6),),
            )

    with pytest.raises(AdapterContractError, match="segment beyond raw_text"):
        check_loader(InvalidLoader(), ledger_path, capabilities=OFFLINE)


@pytest.mark.parametrize(
    ("error", "message"),
    [
        ("mention", "unknown mention key"),
        ("temporal", "unknown temporal candidate"),
        ("span", "span outside document"),
    ],
)
def test_extractor_rejects_invalid_candidates(ledger_path: Path, error: str, message: str) -> None:
    document = check_loader(LedgerLoader(), ledger_path, capabilities=OFFLINE)
    with pytest.raises(AdapterContractError, match=message):
        check_extractor(LedgerExtractor(error), document, capabilities=OFFLINE)


@pytest.mark.parametrize(
    ("capabilities", "message"),
    [
        (replace(OFFLINE, requires_network=True), "offline and deterministic"),
        (replace(OFFLINE, deterministic=False), "offline and deterministic"),
        (replace(OFFLINE, compatible_core_versions=("0.0.0",)), "does not declare compatibility"),
    ],
)
def test_ineligible_capabilities_stop_before_invocation(
    ledger_path: Path, capabilities: AdapterCapabilities, message: str
) -> None:
    class UnexpectedLoader(LedgerLoader):
        def load(self, request: LoadRequest) -> LoadedDocument:
            pytest.fail("ineligible loader called")

    class UnexpectedExtractor(LedgerExtractor):
        def extract(self, document: Document, context: ExtractionContext) -> ExtractionBatch:
            pytest.fail("ineligible extractor called")

    document = check_loader(LedgerLoader(), ledger_path, capabilities=OFFLINE)
    with pytest.raises(AdapterContractError, match=message):
        check_loader(UnexpectedLoader(), ledger_path, capabilities=capabilities)
    with pytest.raises(AdapterContractError, match=message):
        check_extractor(UnexpectedExtractor(), document, capabilities=capabilities)


def test_loader_detects_different_outputs(ledger_path: Path) -> None:
    class ChangingLoader(LedgerLoader):
        calls = 0

        def load(self, request: LoadRequest) -> LoadedDocument:
            self.calls += 1
            return LoadedDocument(raw_text=str(self.calls), media_type=self.media_type)

    with pytest.raises(AdapterContractError, match="different results"):
        check_loader(ChangingLoader(), ledger_path, capabilities=OFFLINE)


def test_extractor_detects_different_outputs(ledger_path: Path) -> None:
    class ChangingExtractor(LedgerExtractor):
        calls = 0

        def extract(self, document: Document, context: ExtractionContext) -> ExtractionBatch:
            self.calls += 1
            return super().extract(document, context) if self.calls == 1 else ExtractionBatch()

    document = check_loader(LedgerLoader(), ledger_path, capabilities=OFFLINE)
    with pytest.raises(AdapterContractError, match="different results"):
        check_extractor(ChangingExtractor(), document, capabilities=OFFLINE)
