"""Phase 2a 身份核验测试：ORCID 姓名 + 机构才 verified。"""

import unittest
from unittest import mock

import identity
from identity import institution_overlap, name_matches


def oa_work(*, name="Lu Chen", orcid="", institutions=None, author_id="A1"):
    return {
        "authorships": [
            {
                "author": {
                    "id": f"https://openalex.org/{author_id}",
                    "display_name": name,
                    "orcid": orcid,
                },
                "author_position": "last",
                "is_corresponding": True,
                "institutions": [
                    {"display_name": inst} for inst in (institutions or [])
                ],
            }
        ]
    }


def citing(*, name="Lu Chen"):
    return {"citingPaper": {"paperId": "S2X", "authors": [{"name": name}]}}


def person(given="Lu", family="Chen"):
    return {
        "name": {
            "given-names": {"value": given},
            "family-name": {"value": family},
        }
    }


def employments(*orgs):
    return {
        "affiliation-group": [
            {
                "summaries": [
                    {
                        "employment-summary": {
                            "organization": {"name": org},
                            "department-name": "",
                        }
                    }
                ]
            }
            for org in orgs
        ]
    }


class TestNameAndInstitution(unittest.TestCase):
    def test_family_plus_initial_matches(self):
        ok, detail = name_matches(
            {"given": "L", "family": "Chen", "full": "L Chen"}, "Lu Chen"
        )
        self.assertTrue(ok, detail)

    def test_name_mismatch(self):
        ok, _ = name_matches(
            {"given": "Wei", "family": "Zhang", "full": "Wei Zhang"}, "Lu Chen"
        )
        self.assertFalse(ok)

    def test_institution_token_overlap(self):
        ok, tokens, _ = institution_overlap(
            ["Shanghai Jiao Tong University"],
            ["Shanghai Jiao Tong Univ."],
        )
        self.assertTrue(ok)
        self.assertIn("shanghai", tokens)

    def test_generic_institution_tokens_do_not_match(self):
        ok, _, _ = institution_overlap(
            ["Test University"], ["Another University"]
        )
        self.assertFalse(ok)


class TestResolveIdentity(unittest.TestCase):
    def test_orcid_name_and_institution_verified(self):
        with mock.patch.object(
            identity.orcid_mod, "person", return_value=(person(), "c1")
        ), mock.patch.object(
            identity.orcid_mod,
            "employments",
            return_value=(
                employments("Shanghai Jiao Tong University"),
                "c2",
            ),
        ):
            ident, conf = identity.resolve_identity(
                object(),
                oa_work(
                    orcid="https://orcid.org/0000-0001-0000-0001",
                    institutions=["Shanghai Jiao Tong University"],
                ),
                citing(),
            )
        self.assertEqual(ident.status.value, "verified")
        self.assertEqual(conf.value, "high")
        ev = ident.identity_evidence
        self.assertTrue(ev["name_match"])
        self.assertTrue(ev["institution_match"])
        self.assertEqual(ev["reason"], "orcid_name_and_institution")
        self.assertIn("name_match: pass", ev["steps"])
        self.assertIn("institution_match: pass", ev["steps"])

    def test_orcid_name_mismatch_partial(self):
        with mock.patch.object(
            identity.orcid_mod, "person", return_value=(person("Wei", "Zhang"), "c1")
        ), mock.patch.object(
            identity.orcid_mod,
            "employments",
            return_value=(employments("Shanghai Jiao Tong University"), "c2"),
        ):
            ident, conf = identity.resolve_identity(
                object(),
                oa_work(
                    orcid="0000-0001-0000-0001",
                    institutions=["Shanghai Jiao Tong University"],
                ),
                citing(),
            )
        self.assertEqual(ident.status.value, "partial")
        self.assertEqual(conf.value, "medium")
        self.assertFalse(ident.identity_evidence["name_match"])
        self.assertTrue(ident.identity_evidence["institution_match"])
        self.assertEqual(ident.identity_evidence["reason"], "orcid_name_mismatch")

    def test_orcid_institution_mismatch_partial(self):
        with mock.patch.object(
            identity.orcid_mod, "person", return_value=(person(), "c1")
        ), mock.patch.object(
            identity.orcid_mod,
            "employments",
            return_value=(employments("Peking University"), "c2"),
        ):
            ident, _ = identity.resolve_identity(
                object(),
                oa_work(
                    orcid="0000-0001-0000-0001",
                    institutions=["Shanghai Jiao Tong University"],
                ),
                citing(),
            )
        self.assertEqual(ident.status.value, "partial")
        self.assertTrue(ident.identity_evidence["name_match"])
        self.assertFalse(ident.identity_evidence["institution_match"])
        self.assertEqual(
            ident.identity_evidence["reason"], "orcid_institution_mismatch"
        )

    def test_openalex_orcid_plus_institution_without_api_not_verified(self):
        # ORCID API 不可用（返回 None）时不能 verified，只能 partial。
        with mock.patch.object(
            identity.orcid_mod, "person", return_value=(None, "")
        ), mock.patch.object(
            identity.orcid_mod, "employments", return_value=(None, "")
        ):
            ident, conf = identity.resolve_identity(
                object(),
                oa_work(
                    orcid="0000-0001-0000-0001",
                    institutions=["Shanghai Jiao Tong University"],
                ),
                citing(),
            )
        self.assertEqual(ident.status.value, "partial")
        self.assertEqual(conf.value, "medium")
        self.assertFalse(ident.identity_evidence["name_match"])
        self.assertFalse(ident.identity_evidence["institution_match"])

    def test_openalex_institution_without_orcid_partial(self):
        ident, conf = identity.resolve_identity(
            object(),
            oa_work(institutions=["Shanghai Jiao Tong University"]),
            citing(),
        )
        self.assertEqual(ident.status.value, "partial")
        self.assertEqual(conf.value, "medium")
        self.assertEqual(
            ident.identity_evidence["reason"], "openalex_orcid_absent"
        )

    def test_openalex_only_partial(self):
        ident, conf = identity.resolve_identity(
            object(), oa_work(institutions=[]), citing()
        )
        self.assertEqual(ident.status.value, "partial")
        self.assertEqual(ident.identity_evidence["reason"], "openalex_only")
        self.assertEqual(conf.value, "medium")

    def test_s2_only_partial(self):
        ident, conf = identity.resolve_identity(
            object(), None, citing(name="Someone")
        )
        self.assertEqual(ident.status.value, "partial")
        self.assertEqual(ident.identity_evidence["reason"], "s2_only_name")
        self.assertEqual(conf.value, "medium")

    def test_no_author_information_unverified(self):
        ident, conf = identity.resolve_identity(
            object(), None, {"citingPaper": {"paperId": "S2X"}}
        )
        self.assertEqual(ident.status.value, "unverified")
        self.assertEqual(ident.identity_evidence["reason"], "no_author_information")
        self.assertEqual(conf.value, "low")


if __name__ == "__main__":
    unittest.main()
