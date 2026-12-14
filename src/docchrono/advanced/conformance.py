"""Opt-in checks for trusted, offline adapters on synthetic fixtures."""

from dataclasses import dataclass
from pathlib import Path

from docchrono import __version__
from docchrono.domain import CaseConfig, Document
from docchrono.errors import AdapterContractError
from docchrono.extraction import ExtractionEngine, ExtractionResult, Extractor, ExtractorRegistry
from docchrono.ingestion import DocumentLoader, Ingestor, LoaderRegistry, PathInput

__all__ = ["AdapterCapabilities", "check_extractor", "check_loader"]


@dataclass(frozen=True, slots=True)
class AdapterCapabilities:
    """The author's declaration for the adapter configuration under test.

    Core versions are exact version strings. Resource requirements describe
    local hardware and runtime needs. Model and data licenses can be empty
    when the adapter has no external models or datasets.
    """

    compatible_core_versions: tuple[str, ...]
    requires_network: bool
    deterministic: bool
    resource_requirements: tuple[str, ...]
    model_data_licenses: tuple[str, ...]


def _check_capabilities(capabilities: AdapterCapabilities) -> None:
    if capabilities.requires_network is not False or capabilities.deterministic is not True:
        raise AdapterContractError("conformance requires an offline and deterministic adapter")
    if __version__ not in capabilities.compatible_core_versions:
        raise AdapterContractError(
            f"adapter does not declare compatibility with DocChrono {__version__}"
        )


def check_loader(
    loader: DocumentLoader,
    fixture: PathInput,
    *,
    capabilities: AdapterCapabilities,
    config: CaseConfig | None = None,
) -> Document:
    """Parse one synthetic file twice with the same loader and return the checked document."""
    _check_capabilities(capabilities)
    path = Path(fixture)
    if not path.is_file():
        raise AdapterContractError("loader conformance requires a single fixture file")

    ingestor = Ingestor(LoaderRegistry((loader,)))
    first = ingestor.ingest(path, config)
    if first.failures:
        failure = first.failures[0]
        raise AdapterContractError(f"{failure.code}: {failure.message}")
    if len(first.documents) != 1:
        raise AdapterContractError("loader must produce one document for the fixture")
    if first != ingestor.ingest(path, config):
        raise AdapterContractError(f"{loader.name} returned different results for the same fixture")
    return first.documents[0]


def check_extractor(
    extractor: Extractor,
    document: Document,
    *,
    capabilities: AdapterCapabilities,
    config: CaseConfig | None = None,
) -> ExtractionResult:
    """Extract twice with the same adapter and return the checked result."""
    _check_capabilities(capabilities)
    engine = ExtractionEngine(ExtractorRegistry((extractor,)))
    first = engine.extract((document,), config)
    if first != engine.extract((document,), config):
        raise AdapterContractError(
            f"{extractor.name} returned different results for the same document"
        )
    return first
