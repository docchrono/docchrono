from docchrono.domain import CaseConfig, EntityType, Mention
from docchrono.extraction import ExtractionResult
from docchrono.resolution import EntityResolver


def observation(
    index: int,
    value: str,
    kind: EntityType = EntityType.OTHER,
    issuer: str | None = None,
    qualifier: str = "",
) -> Mention:
    return Mention(
        id=f"m{index}",
        evidence_span_id=f"e{index}",
        entity_type=kind,
        text=value,
        normalized_text=value.casefold(),
        extractor_name="fixture",
        extractor_version="1",
        score=1.0,
        issuer=issuer,
        identity_attributes=(("year", qualifier),) if qualifier else (),
    )


def test_numeric_threshold_cannot_turn_a_name_or_unscoped_id_into_identity() -> None:
    for text, kind in (
        ("Alex Lee", EntityType.PERSON),
        ("invoice:123", EntityType.OTHER),
        ("email:shared@example.test", EntityType.PERSON),
    ):
        result = EntityResolver().resolve(
            ExtractionResult(mentions=(observation(1, text, kind), observation(2, text, kind))),
            CaseConfig(auto_merge_threshold=0),
        )
        assert len(result.entities) == 2
        assert not result.candidates[0].auto_merged
        assert result.review_items[0].target_ids == ("m1", "m2")


def test_issuer_and_conflicts_apply_to_the_whole_cluster() -> None:
    observations = tuple(
        observation(i, "invoice:123", issuer=issuer, qualifier=qualifier)
        for i, (issuer, qualifier) in enumerate(
            [("Elm", "2024"), ("Elm", "2024"), ("Pine", "2024"), ("Elm", "2025"), ("Elm", "")]
        )
    )
    for order in (observations, observations[::-1]):
        result = EntityResolver().resolve(ExtractionResult(mentions=order))
        assert {entity.mention_ids for entity in result.entities} == {
            ("m0", "m1"),
            ("m2",),
            ("m3",),
            ("m4",),
        }
        assert sum(c.auto_merged for c in result.candidates) == 1
        assert any("conflict" in item.reason for item in result.review_items)
