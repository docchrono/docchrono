import re
from pathlib import Path
from tempfile import TemporaryDirectory

from docchrono.advanced import Pipeline
from docchrono.advanced.conformance import AdapterCapabilities, check_extractor, check_loader
from docchrono.domain import ClaimKind, Document, EntityType, Modality, Polarity
from docchrono.extraction import (
    CandidateParticipant,
    ClaimCandidate,
    ExtractionBatch,
    ExtractionContext,
    MentionCandidate,
)
from docchrono.ingestion import TextLoader

CAPABILITIES = AdapterCapabilities(
    compatible_core_versions=("0.1.0", "0.2.0a1"),
    requires_network=False,
    deterministic=True,
    resource_requirements=("CPU only",),
    model_data_licenses=(),
)
APPROVAL = re.compile(r"^APPROVED (DOC-[0-9]+)$", re.MULTILINE)


class ApprovalLineExtractor:
    name = "approval-line"
    version = "1.0"
    order = 100

    def extract(self, document: Document, context: ExtractionContext) -> ExtractionBatch:
        match = APPROVAL.search(document.normalized_text)
        if match is None:
            return ExtractionBatch()

        return ExtractionBatch(
            mentions=(
                MentionCandidate(
                    "document", match.start(1), match.end(1), EntityType.DOCUMENT, 1.0
                ),
            ),
            claims=(
                ClaimCandidate(
                    key="approval",
                    kind=ClaimKind.EVENT,
                    predicate="APPROVED",
                    normalized_start=match.start(),
                    normalized_end=match.end(),
                    participants=(CandidateParticipant(role="object", mention_key="document"),),
                    score=1.0,
                    polarity=Polarity.AFFIRMED,
                    modality=Modality.ASSERTED,
                ),
            ),
        )


def main() -> None:
    extractor = ApprovalLineExtractor()
    with TemporaryDirectory() as directory:
        fixture = Path(directory) / "log.txt"
        fixture.write_bytes("Café log\r\nAPPROVED DOC-7\r\n".encode())
        document = check_loader(TextLoader(), fixture, capabilities=CAPABILITIES)
        result = check_extractor(extractor, document, capabilities=CAPABILITIES)
        (claim,) = result.claims
        span = next(span for span in result.evidence_spans if span.id in claim.evidence_span_ids)
        assert span.quote == "APPROVED DOC-7"
        assert span.raw_start == 10
        assert span.normalized_start == 9
        case = Pipeline.standard().with_extractor(extractor).build(fixture, strict=True)
        assert any(finding.id == claim.id for finding in case.claims)

        fixture.write_bytes(b"UNAPPROVED DOC-7\n")
        unmatched = check_loader(TextLoader(), fixture, capabilities=CAPABILITIES)
        assert not check_extractor(extractor, unmatched, capabilities=CAPABILITIES).claims
        print(span.quote)


if __name__ == "__main__":
    main()
