from __future__ import annotations

import re
from bisect import bisect_left
from collections.abc import Iterable, Mapping
from dataclasses import replace
from email.utils import getaddresses

from docchrono.domain import ClaimKind, Document, EntityType, Modality, Polarity
from docchrono.extraction.contracts import (
    CandidateParticipant,
    ClaimCandidate,
    ExtractionBatch,
    ExtractionContext,
    MentionCandidate,
    TemporalCandidate,
)
from docchrono.extraction.nlp import EnglishNlpPipeline
from docchrono.extraction.temporal import (
    TemporalNormalizer,
    normalized_field_ranges,
    source_text_ranges,
)

_EMAIL = re.compile(r"(?<![\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,63}(?![\w.-])", re.I)
_IDENTIFIER = re.compile(
    r"\b(?P<kind>case|contract|invoice|payment|account|claim|order)"
    r"\s*(?:#|no\.?|number)?\s*"
    r"(?P<value>(?=[A-Z0-9._/-]*\d)[A-Z0-9][A-Z0-9._/-]{2,})\b",
    re.I,
)
_TITLE_PERSON = re.compile(
    r"\b(?:Mr\.|Mrs\.|Ms\.|Dr\.|Prof\.)\s+"
    r"[A-Z][A-Za-z'\u2019\u2013-]+(?:\s+[A-Z][A-Za-z'\u2019\u2013-]+){0,3}\b"
)
_TWO_PART_PERSON = re.compile(
    r"\b[A-Z][a-z'\u2019\u2013-]{1,30}\s+[A-Z][a-z'\u2019\u2013-]{1,30}\b"
)
_ORGANIZATION = re.compile(
    r"\b[A-Z][A-Za-z&'\u2019.-]*(?:\s+[A-Z][A-Za-z&'\u2019.-]*){0,5}\s+"
    r"(?:Inc\.?|LLC|Ltd\.?|Corp\.?|Corporation|Company|Bank|University)\b"
)
_LOCATION = re.compile(
    r"\b(?:in|at|from)\s+(?P<location>[A-Z][A-Za-z.'\u2019\u2013-]+"
    r"(?:\s+[A-Z][A-Za-z.'\u2019\u2013-]+){0,2}"
    r"(?:,\s*[A-Z][A-Za-z.'\u2019\u2013-]+)?)\b"
)

_RELATION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "WORKS_FOR",
        re.compile(
            r"\b(?P<source>[A-Z][A-Za-z'\u2019\u2013-]+"
            r"(?:\s+[A-Z][A-Za-z'\u2019\u2013-]+){1,3})\s+"
            r"(?P<qualifier>(?:(?:does|did)\s+not\s+|never\s+|may\s+|might\s+|"
            r"allegedly\s+)?)"
            r"(?:work|works|worked)\s+for\s+"
            r"(?P<target>[A-Z][A-Za-z&'\u2019.-]*"
            r"(?:\s+[A-Z][A-Za-z&'\u2019.-]*){0,5}\s+"
            r"(?:Inc\.?|LLC|Ltd\.?|Corp\.?|Corporation|Company|Bank|University))\b"
        ),
    ),
    (
        "OFFICER_OF",
        re.compile(
            r"\b(?P<source>[A-Z][A-Za-z'\u2019\u2013-]+"
            r"(?:\s+[A-Z][A-Za-z'\u2019\u2013-]+){1,3}?)\s+"
            r"(?P<qualifier>(?:is|was)(?:\s+(?:not|allegedly))?|(?:may|might|could)\s+be)\s+"
            r"(?:the\s+)?(?:CEO|CFO|COO|president|director)\s+of\s+"
            r"(?P<target>[A-Z][A-Za-z&'\u2019.-]*"
            r"(?:\s+[A-Z][A-Za-z&'\u2019.-]*){0,5}\s+"
            r"(?:Inc\.?|LLC|Ltd\.?|Corp\.?|Corporation|Company|Bank|University))\b",
            re.I,
        ),
    ),
)

_HEADER_PREDICATES = {
    "from": "HEADER_FROM",
    "to": "ADDRESSED_TO",
    "cc": "COPIED_TO",
    "bcc": "BLIND_COPIED_TO",
}
_VERB_FORMS = {
    "APPROVED": "approve approves approved",
    "REJECTED": "reject rejects rejected",
    "AUTHORIZED": "authorize authorizes authorized",
    "SIGNED": "sign signs signed",
    "EXECUTED": "execute executes executed",
    "FILED": "file files filed",
    "SUBMITTED": "submit submits submitted",
    "PAID": "pay pays paid",
    "TRANSFERRED": "transfer transfers transferred",
    "PURCHASED": "purchase purchases purchased",
    "SOLD": "sell sells sold",
    "EMAILED": "email emails emailed",
    "NOTIFIED": "notify notifies notified",
}
_VERB_PREDICATES = {
    verb: predicate for predicate, forms in _VERB_FORMS.items() for verb in forms.split()
}
_VERBS = "|".join(_VERB_PREDICATES)
_PAST_PARTICIPLES = "|".join(predicate.lower() for predicate in _VERB_FORMS)
_SUBJECT = r"[A-Z][A-Za-z&'\u2019.-]*(?:[ \t]+[A-Z][A-Za-z&'\u2019.-]*){0,4}?"
_QUALIFIER = (
    r"(?:(?:allegedly|reportedly)[ \t]+)?"
    r"(?:(?:(?:did|does|has|had)[ \t]+not|never|(?:may|might|could)(?:[ \t]+not)?|"
    r"(?:did|does|has|had|could)n['\u2019]t)[ \t]+)?"
)
_EVENT_PATTERN = re.compile(
    rf"(?P<source>{_SUBJECT})[ \t]+(?P<qualifier>{_QUALIFIER})"
    rf"(?P<verb>{_VERBS})[ \t]+(?P<target>.{{1,120}})",
    re.I,
)
_PASSIVE_EVENT = re.compile(
    rf"(?P<target>.{{1,120}}?)[ \t]+(?:was|were|is|are)[ \t]+"
    rf"(?P<qualifier>(?:(?:not|never|allegedly|reportedly)[ \t]+)?)"
    rf"(?P<verb>{_PAST_PARTICIPLES})[ \t]+by[ \t]+(?P<source>{_SUBJECT})",
    re.I,
)
_MEETING_PATTERN = re.compile(
    rf"(?P<source>{_SUBJECT})[ \t]+(?P<qualifier>{_QUALIFIER})"
    rf"(?:met|meets|meet)[ \t]+with[ \t]+(?P<target>{_SUBJECT})",
    re.I,
)
_SEMANTIC_CUE = re.compile(
    rf"\b(?:{_VERBS}|met|meet|meets|works?|worked|CEO|CFO|COO|"
    r"president|director|approval|rejection|authorization)\b",
    re.I,
)
_UNSUPPORTED_SCOPE = re.compile(
    r"\b(?:if|unless|whether|would|should|assuming|provided that|as soon as|"
    r"according to|say|says|said|state[ds]|"
    r'claimed|denied|asked|wrote|reported|believed|planned|discussed)\b|["\u201c\u201d]',
    re.I,
)
_SENTENCE_END = re.compile(r"(?<!\bMr)(?<!\bMs)(?<!\bMrs)(?<!\bDr)(?<!\bInc)[.!?]+(?=\s|$)")
_CLAUSE_BREAK = re.compile(
    rf";[ \t]*|,?[ \t]+(?i:and|but)[ \t]+(?=(?:{_SUBJECT})[ \t]+"
    rf"(?i:{_QUALIFIER}(?:{_VERBS}|met|works?|worked)\b))"
)
_COMPOUND_TARGET = re.compile(rf"\b(?:and|or|but)[ \t]+(?:{_QUALIFIER})(?:{_VERBS})\b", re.I)
_DATE_PREFIX = re.compile(r"\b(?:on|in|at|during|before|after|from)[ \t]+$", re.I)
_DOCUMENT_TIME_CONTEXT = re.compile(
    r"\b(?:dated|issued|recorded|created|scheduled|effective|due|which|that|because)"
    r"(?:[ \t]+\w+){0,5}[ \t]*$",
    re.I,
)

_GENERIC_PERSON_STOPWORDS = {
    "Annual Report",
    "Board Meeting",
    "Case Number",
    "Contract Number",
    "Dear Sir",
    "Email Subject",
    "Invoice Number",
    "New York",  # extracted by a statistical model or location context instead
    "Payment Number",
}
_NON_PERSON_FIRST_WORDS = {
    "A",
    "An",
    "At",
    "By",
    "For",
    "From",
    "In",
    "On",
    "The",
    "To",
}


class StandardEnglishExtractor:
    """Finite, high-precision English rules plus model-provided entity spans."""

    name = "docchrono.standard-english"
    version = "2"
    order = 100

    def __init__(self, temporal: TemporalNormalizer | None = None) -> None:
        self._temporal = temporal or TemporalNormalizer()

    def extract(self, document: Document, context: ExtractionContext) -> ExtractionBatch:
        if not isinstance(context.nlp, EnglishNlpPipeline):
            raise TypeError("standard extractor requires EnglishNlpPipeline")
        mentions = self._entity_mentions(document, context.nlp)
        temporals = list(
            self._temporal.find(document, default_timezone=context.config.default_timezone)
        )
        structural_mentions, structural_claims = self._email_claims(document)
        mentions.extend(structural_mentions)
        semantic_claims, abstentions = self._semantic_claims(document, mentions, temporals)
        return ExtractionBatch(
            mentions=tuple(self._dedupe_mentions(mentions)),
            temporals=tuple(temporals),
            claims=(*structural_claims, *semantic_claims),
            abstentions=tuple(abstentions),
        )

    def _entity_mentions(
        self,
        document: Document,
        nlp: EnglishNlpPipeline,
    ) -> list[MentionCandidate]:
        text = document.normalized_text
        mentions: list[MentionCandidate] = []
        doc = nlp.process(text)
        label_map = {
            "PERSON": EntityType.PERSON,
            "PER": EntityType.PERSON,
            "ORG": EntityType.ORGANIZATION,
            "GPE": EntityType.LOCATION,
            "LOC": EntityType.LOCATION,
            "FAC": EntityType.LOCATION,
        }
        for index, ent in enumerate(doc.ents):
            entity_type = label_map.get(ent.label_)
            if entity_type is None:
                continue
            score = 0.92 if not nlp.fallback else 0.78
            mentions.append(
                self._mention(
                    key=f"spacy:{index}:{ent.start_char}:{ent.end_char}",
                    start=ent.start_char,
                    end=ent.end_char,
                    entity_type=entity_type,
                    score=score,
                    text=text,
                )
            )

        for index, match in enumerate(_EMAIL.finditer(text)):
            mentions.append(
                self._mention(
                    key=f"email:{index}:{match.start()}",
                    start=match.start(),
                    end=match.end(),
                    entity_type=EntityType.OTHER,
                    score=0.995,
                    text=text,
                    normalized=f"email:{match.group(0).casefold()}",
                )
            )
        for index, match in enumerate(_IDENTIFIER.finditer(text)):
            kind = match.group("kind").casefold()
            value = match.group("value").casefold()
            mentions.append(
                self._mention(
                    key=f"identifier:{index}:{match.start()}",
                    start=match.start(),
                    end=match.end(),
                    entity_type=EntityType.OTHER,
                    score=0.98,
                    text=text,
                    normalized=f"{kind}:{value}",
                )
            )

        self._append_regex_mentions(
            mentions, text, _TITLE_PERSON, EntityType.PERSON, 0.90, "person-title"
        )
        self._append_regex_mentions(
            mentions, text, _ORGANIZATION, EntityType.ORGANIZATION, 0.91, "organization-suffix"
        )
        for index, match in enumerate(_LOCATION.finditer(text)):
            start, end = match.span("location")
            mentions.append(
                self._mention(
                    key=f"location-context:{index}:{start}",
                    start=start,
                    end=end,
                    entity_type=EntityType.LOCATION,
                    score=0.72,
                    text=text,
                )
            )
        for index, match in enumerate(_TWO_PART_PERSON.finditer(text)):
            surface = match.group(0)
            overlaps_non_person = any(
                candidate.entity_type != EntityType.PERSON
                and candidate.normalized_start < match.end()
                and candidate.normalized_end > match.start()
                for candidate in mentions
            )
            if (
                surface in _GENERIC_PERSON_STOPWORDS
                or surface.split(maxsplit=1)[0] in _NON_PERSON_FIRST_WORDS
                or overlaps_non_person
            ):
                continue
            mentions.append(
                self._mention(
                    key=f"person-titlecase:{index}:{match.start()}",
                    start=match.start(),
                    end=match.end(),
                    entity_type=EntityType.PERSON,
                    score=0.70,
                    text=text,
                )
            )
        return self._dedupe_mentions(mentions)

    @staticmethod
    def _append_regex_mentions(
        output: list[MentionCandidate],
        text: str,
        pattern: re.Pattern[str],
        entity_type: EntityType,
        score: float,
        prefix: str,
    ) -> None:
        for index, match in enumerate(pattern.finditer(text)):
            output.append(
                StandardEnglishExtractor._mention(
                    key=f"{prefix}:{index}:{match.start()}",
                    start=match.start(),
                    end=match.end(),
                    entity_type=entity_type,
                    score=score,
                    text=text,
                )
            )

    def _email_claims(
        self, document: Document
    ) -> tuple[list[MentionCandidate], list[ClaimCandidate]]:
        mentions: list[MentionCandidate] = []
        claims: list[ClaimCandidate] = []
        if not isinstance(document.metadata.get("headers"), Mapping):
            return mentions, claims
        text = document.normalized_text
        for field, predicate in _HEADER_PREDICATES.items():
            for start, end in normalized_field_ranges(document, field):
                value = text[start:end]
                addresses = {
                    address.casefold()
                    for _, address in getaddresses([value])
                    if _EMAIL.fullmatch(address)
                }
                for address in sorted(addresses):
                    hits = [
                        match for match in _EMAIL.finditer(value) if match[0].casefold() == address
                    ]
                    angled = [
                        match
                        for match in hits
                        if value[match.start() - 1 : match.start()] == "<"
                        and value[match.end() : match.end() + 1] == ">"
                    ]
                    matches = angled or hits
                    if len(matches) != 1:
                        continue
                    match = matches[0]
                    left, right = start + match.start(), start + match.end()
                    mention = self._mention(
                        key=f"header:{field}:email:{left}",
                        start=left,
                        end=right,
                        entity_type=EntityType.OTHER,
                        score=1.0,
                        text=text,
                        normalized=f"email:{address}",
                    )
                    mentions.append(mention)
                    claims.append(
                        ClaimCandidate(
                            key=f"email-header:{field}:{left}",
                            kind=ClaimKind.RELATIONSHIP,
                            predicate=predicate,
                            normalized_start=left,
                            normalized_end=right,
                            participants=(
                                CandidateParticipant(role="message", literal=document.id),
                                CandidateParticipant(role="address", mention_key=mention.key),
                            ),
                            polarity=Polarity.AFFIRMED,
                            modality=Modality.ASSERTED,
                            score=0.995,
                        )
                    )
        return mentions, claims

    def _semantic_claims(
        self,
        document: Document,
        mentions: list[MentionCandidate],
        temporals: list[TemporalCandidate],
    ) -> tuple[list[ClaimCandidate], list[tuple[int, int]]]:
        text = document.normalized_text
        claims: list[ClaimCandidate] = []
        abstentions: list[tuple[int, int]] = []
        for line_start, line_end in source_text_ranges(document):
            sentence_start = line_start
            line = text[line_start:line_end]
            boundaries = [
                (line_start + match.start(), line_start + match.end())
                for match in _SENTENCE_END.finditer(line)
            ]
            for sentence_end, next_start in [*boundaries, (line_end, line_end)]:
                sentence = text[sentence_start:sentence_end]
                start = sentence_start
                sentence_start = next_start
                if not _SEMANTIC_CUE.search(sentence):
                    continue
                # ponytail: Preserve the full scope when a clause needs contextual interpretation.
                if "?" in text[sentence_end:next_start] or _UNSUPPORTED_SCOPE.search(sentence):
                    abstentions.append((start, sentence_end))
                    continue
                clauses = [
                    (start + match.start(), start + match.end())
                    for match in _CLAUSE_BREAK.finditer(sentence)
                ]
                for end, clause_next in [*clauses, (sentence_end, sentence_end)]:
                    left = start + len(text[start:end]) - len(text[start:end].lstrip())
                    right = end - (len(text[left:end]) - len(text[left:end].rstrip()))
                    start = clause_next
                    if not _SEMANTIC_CUE.search(text[left:right]):
                        continue
                    attached, core_start, core_end, ambiguous = self._clause_time(
                        text, left, right, temporals
                    )
                    claim = self._clause_claim(
                        text, mentions, left, right, core_start, core_end, attached
                    )
                    if claim is None or ambiguous:
                        abstentions.append((left, right))
                    if claim is None:
                        continue
                    claims.append(claim)
                    for index in attached:
                        item = temporals[index]
                        temporals[index] = replace(
                            item,
                            expression=item.expression.model_copy(update={"time_role": "EVENT"}),
                        )
        return claims, abstentions

    def _clause_claim(
        self,
        text: str,
        mentions: list[MentionCandidate],
        start: int,
        end: int,
        core_start: int,
        core_end: int,
        temporal_keys: tuple[int, ...],
    ) -> ClaimCandidate | None:
        clause = text[core_start:core_end]
        match = _EVENT_PATTERN.fullmatch(clause) or _PASSIVE_EVENT.fullmatch(clause)
        kind = ClaimKind.EVENT
        if match is not None:
            predicate = _VERB_PREDICATES[match["verb"].casefold()]
            source_role, target_role = "actor", "object"
        elif match := _MEETING_PATTERN.fullmatch(clause):
            predicate = "MET"
            source_role = target_role = "participant"
        else:
            for relation, pattern in _RELATION_PATTERNS:
                if match := pattern.fullmatch(clause):
                    predicate = relation
                    break
            else:
                return None
            kind = ClaimKind.RELATIONSHIP
            source_role, target_role = "source", "target"

        target_text = match["target"]
        if (
            not self._explicit_subject(match["source"])
            or _COMPOUND_TARGET.search(target_text)
            or target_text.casefold() in {"him", "her", "them", "it", "this", "that", "us", "you"}
        ):
            return None
        if predicate == "MET" and not self._explicit_subject(target_text):
            return None
        actor = self._ensure_mention(
            mentions,
            text,
            core_start + match.start("source"),
            core_start + match.end("source"),
            self._type_for_surface(match["source"]),
            0.90,
            f"clause-source:{start}",
        )
        target_start, target_end = (core_start + position for position in match.span("target"))
        participants = [CandidateParticipant(role=source_role, mention_key=actor.key)]
        if target_role == "object":
            participants.extend(
                CandidateParticipant(role="object", mention_key=mention.key)
                for mention in sorted(
                    mentions,
                    key=lambda item: (item.normalized_start, item.normalized_end, item.key),
                )
                if target_start <= mention.normalized_start and mention.normalized_end <= target_end
            )
            participants.append(CandidateParticipant(role="description", literal=target_text))
        else:
            entity_type = EntityType.PERSON if predicate == "MET" else EntityType.ORGANIZATION
            target = self._ensure_mention(
                mentions,
                text,
                target_start,
                target_end,
                entity_type,
                0.92,
                f"clause-target:{start}",
            )
            participants.append(CandidateParticipant(role=target_role, mention_key=target.key))

        polarity, modality = self._qualifiers(match["qualifier"])
        return ClaimCandidate(
            key=f"clause:{predicate}:{start}",
            kind=kind,
            predicate=predicate,
            normalized_start=start,
            normalized_end=end,
            participants=tuple(participants),
            polarity=polarity,
            modality=modality,
            score=0.92 if target_role == "object" else 0.94,
            temporal_keys=temporal_keys,
        )

    @staticmethod
    def _clause_time(
        text: str, start: int, end: int, temporals: list[TemporalCandidate]
    ) -> tuple[tuple[int, ...], int, int, bool]:
        first = bisect_left(temporals, start, key=lambda item: item.normalized_start)
        last = bisect_left(temporals, end, lo=first, key=lambda item: item.normalized_start)
        indexes = [
            index
            for index in range(first, last)
            if temporals[index].normalized_end <= end
            and temporals[index].expression.time_role != "DOCUMENT"
        ]
        if len(indexes) != 1:
            return (), start, end, bool(indexes)
        index = indexes[0]
        temporal = temporals[index]
        before = text[start : temporal.normalized_start]
        after = text[temporal.normalized_end : end]
        prefix = _DATE_PREFIX.search(before)
        introducer = prefix[0].strip().casefold() if prefix else None
        if _DOCUMENT_TIME_CONTEXT.search(before):
            return (), start, end, True
        if introducer in {"before", "after", "from"}:
            return (), start, end, True
        leading = prefix is not None and not before[: prefix.start()].strip()
        if leading and after.strip():
            clause = after.removeprefix(",").lstrip()
            return (
                (index,),
                end - len(clause),
                end,
                not temporal.expression.resolved,
            )
        if (prefix or temporal.expression.is_relative) and not after.strip():
            core_end = temporal.normalized_start if prefix is None else start + prefix.start()
            return (
                (index,),
                start,
                start + len(text[start:core_end].rstrip()),
                not temporal.expression.resolved,
            )
        return (), start, end, True

    @staticmethod
    def _mention(
        *,
        key: str,
        start: int,
        end: int,
        entity_type: EntityType,
        score: float,
        text: str,
        normalized: str | None = None,
    ) -> MentionCandidate:
        surface = text[start:end]
        return MentionCandidate(
            key=key,
            normalized_start=start,
            normalized_end=end,
            entity_type=entity_type,
            score=score,
            normalized_text=normalized or " ".join(surface.casefold().split()),
        )

    @staticmethod
    def _dedupe_mentions(mentions: Iterable[MentionCandidate]) -> list[MentionCandidate]:
        selected: dict[tuple[int, int, EntityType], MentionCandidate] = {}
        for mention in mentions:
            signature = (mention.normalized_start, mention.normalized_end, mention.entity_type)
            previous = selected.get(signature)
            if previous is None or (-mention.score, mention.key) < (-previous.score, previous.key):
                selected[signature] = mention
        return sorted(
            selected.values(),
            key=lambda item: (
                item.normalized_start,
                item.normalized_end,
                item.entity_type.value,
                item.key,
            ),
        )

    @staticmethod
    def _ensure_mention(
        mentions: list[MentionCandidate],
        text: str,
        start: int,
        end: int,
        entity_type: EntityType,
        score: float,
        key: str,
    ) -> MentionCandidate:
        for mention in mentions:
            if (
                mention.normalized_start == start
                and mention.normalized_end == end
                and mention.entity_type == entity_type
            ):
                if mention.score < score:
                    upgraded = StandardEnglishExtractor._mention(
                        key=mention.key,
                        start=start,
                        end=end,
                        entity_type=entity_type,
                        score=score,
                        text=text,
                    )
                    mentions[mentions.index(mention)] = upgraded
                    return upgraded
                return mention
        mention = StandardEnglishExtractor._mention(
            key=key,
            start=start,
            end=end,
            entity_type=entity_type,
            score=score,
            text=text,
        )
        mentions.append(mention)
        return mention

    @staticmethod
    def _qualifiers(text: str) -> tuple[Polarity, Modality]:
        lowered = text.casefold()
        polarity = (
            Polarity.NEGATED
            if re.search(r"\b(?:not|never|(?:does|did|has|had|could)n['\u2019]t)\b", lowered)
            else Polarity.AFFIRMED
        )
        if re.search(r"\b(?:allegedly|reportedly)\b", lowered):
            modality = Modality.ALLEGED
        elif re.search(r"\b(?:may|might|could|couldn['\u2019]t)\b", lowered):
            modality = Modality.POSSIBLE
        else:
            modality = Modality.ASSERTED
        return polarity, modality

    @staticmethod
    def _type_for_surface(surface: str) -> EntityType:
        if re.search(
            r"\b(?:Inc\.?|LLC|Ltd\.?|Corp\.?|Corporation|Company|Bank|University)\b",
            surface,
            re.I,
        ):
            return EntityType.ORGANIZATION
        return EntityType.PERSON

    @staticmethod
    def _explicit_subject(surface: str) -> bool:
        words = surface.split()
        if (
            not words
            or words[0].title() in _NON_PERSON_FIRST_WORDS
            or surface.casefold()
            in {
                "he",
                "she",
                "they",
                "it",
                "we",
                "i",
                "you",
                "this",
                "that",
            }
        ):
            return False
        if len(words) >= 2 and all(word[:1].isupper() for word in words):
            return True
        return len(words) == 1 and len(surface) >= 2 and surface.isupper()
