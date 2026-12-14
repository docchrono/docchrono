from pathlib import Path
from tempfile import TemporaryDirectory

from docchrono.advanced import Pipeline
from docchrono.advanced.conformance import AdapterCapabilities, check_loader
from docchrono.domain import DocumentFailureCode, DocumentSegment
from docchrono.ingestion import LoadedDocument, LoaderFailure, LoadRequest

CAPABILITIES = AdapterCapabilities(
    compatible_core_versions=("0.1.0", "0.2.0a1"),
    requires_network=False,
    deterministic=True,
    resource_requirements=("CPU only",),
    model_data_licenses=(),
)


class CaseNoteLoader:
    name = "case-note"
    version = "1.0"
    supported_suffixes = (".case-note",)
    media_type = "text/x-case-note"

    def load(self, request: LoadRequest) -> LoadedDocument:
        try:
            text = request.content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise LoaderFailure(DocumentFailureCode.MALFORMED, "Expected UTF-8 text") from exc

        return LoadedDocument(
            raw_text=text,
            media_type=self.media_type,
            segments=(DocumentSegment(kind="paragraph", raw_start=0, raw_end=len(text)),),
        )


def main() -> None:
    loader = CaseNoteLoader()
    with TemporaryDirectory() as directory:
        fixture = Path(directory) / "approval.case-note"
        fixture.write_bytes("Café records\r\nAlice Smith approved Contract #428.".encode())
        document = check_loader(loader, fixture, capabilities=CAPABILITIES)
        assert document.raw_text.startswith("Café records\r\n")
        assert document.normalized_text.startswith("Café records\n")

        case = Pipeline.standard().with_loader(loader).build(fixture, strict=True)
        assert case.documents[0].parser_name == loader.name
        print(case.documents[0].normalized_text)


if __name__ == "__main__":
    main()
