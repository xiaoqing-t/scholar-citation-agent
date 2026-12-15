"""schema 层测试：正例、正向硬不变量、citation_only 空 quote。"""

import unittest

from core.schema import (
    ConfidenceLevel,
    EvidenceRow,
    IdentityStatus,
    ImpactType,
    LocationStatus,
    LocationType,
    NatureJudgment,
    Polarity,
    PrimaryIdentity,
    Quote,
    RecordKind,
    ScreenRow,
    Stratum,
    TextStatus,
    ValidationError,
    VersionRead,
    validate,
)


def make_quote(**overrides):
    base = dict(
        quote_id="E001-Q1",
        text="In the downstream phase, we choose the LGESQL (Cao et al., 2021) as the downstream",
        span=(0, 78),
        location_status=LocationStatus.fulltext_exact,
        location_type=LocationType.body,
        section="Implementation Details",
        page=5,
    )
    base.update(overrides)
    return Quote(**base)


def make_evidence(**overrides):
    values = dict(
        evidence_id="E001",
        work_id="W_TEST",
        citing_ref={
            "paper_group_id": "PG_TEST",
            "title": "A citing paper",
            "year": 2024,
        },
        record_kind=RecordKind.evidence,
        quotes=[make_quote()],
        version_reads=[
            VersionRead(
                url="https://example.org/paper.pdf",
                format="pdf",
                fetched_at="2026-12-06T15:56:21+08:00",
                content_sha256="a" * 64,
            )
        ],
        nature_judgments=[
            NatureJudgment(
                impact_type=ImpactType.method_adoption,
                polarity=Polarity.positive,
                quote_id="E001-Q1",
                span=(0, 78),
                signal_refs=["we choose"],
                rule_id="phase0.rule.v1:method_adoption",
                evidence_confidence=ConfidenceLevel.high,
            )
        ],
        primary_impact_type=ImpactType.method_adoption,
        polarity=Polarity.positive,
        text_status=TextStatus.fulltext_located,
        primary_identity=PrimaryIdentity(
            author="Ziqiang Liu",
            role="first",
            status=IdentityStatus.partial,
        ),
        evidence_confidence=ConfidenceLevel.high,
        identity_confidence=ConfidenceLevel.medium,
    )
    values.update(overrides)
    return EvidenceRow(**values)


class TestEvidenceRow(unittest.TestCase):
    def test_valid_evidence_row_passes(self):
        validate(make_evidence())

    def test_positive_without_fulltext_quote_fails(self):
        row = make_evidence(
            quotes=[make_quote(location_status=LocationStatus.context_only, section="")]
        )
        with self.assertRaises(ValidationError) as ctx:
            validate(row)
        self.assertIn("fulltext_exact", str(ctx.exception))

    def test_positive_requires_fulltext_located_text_status(self):
        row = make_evidence(text_status=TextStatus.context_only)
        with self.assertRaises(ValidationError):
            validate(row)

    def test_citation_only_allows_empty_quote_nature_version(self):
        row = EvidenceRow(
            evidence_id="E002",
            work_id="W_TEST",
            citing_ref={
                "paper_group_id": "PG_CITED_ONLY",
                "title": "Only in reference list",
                "year": 2023,
            },
            record_kind=RecordKind.citation_only,
            quotes=[],
            version_reads=[],
            nature_judgments=[],
            primary_impact_type=ImpactType.background_mention,
            polarity=Polarity.neutral,
            text_status=TextStatus.reference_only,
            primary_identity=None,
            evidence_confidence=ConfidenceLevel.low,
            identity_confidence=ConfidenceLevel.low,
        )
        validate(row)

    def test_citation_only_positive_still_needs_fulltext_quote(self):
        row = EvidenceRow(
            evidence_id="E003",
            work_id="W_TEST",
            citing_ref={"paper_group_id": "PG3", "title": "t", "year": 2024},
            record_kind=RecordKind.citation_only,
            quotes=[],
            version_reads=[],
            nature_judgments=[],
            primary_impact_type=ImpactType.method_adoption,
            polarity=Polarity.positive,
            text_status=TextStatus.fulltext_located,
            evidence_confidence=ConfidenceLevel.low,
            identity_confidence=ConfidenceLevel.low,
        )
        with self.assertRaises(ValidationError):
            validate(row)


class TestScreenRow(unittest.TestCase):
    def test_screen_row_minimal_fields_pass(self):
        row = ScreenRow(
            frame_id="F1",
            paper_group_id="PG_TEST",
            title="A citing paper",
            year=2024,
            first_author="Ziqiang Liu",
            corresponding_authors=[],
            roster_matches=[],
            location_type=LocationType.body,
            stratum=Stratum.context,
            status="in_frame",
            oa_status="oa",
        )
        validate(row)


if __name__ == "__main__":
    unittest.main()
