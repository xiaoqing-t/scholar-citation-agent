"""Phase C 全文适配器：BCMI %PDF、arXiv/IOP、付费墙拒绝、不伪造邮箱。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sources import crossref, fulltext, homepage, iop, unpaywall  # noqa: E402
from sources.cache import is_paywalled_url  # noqa: E402


class FakeStore:
    def __init__(self):
        self.calls = []

    def get_json(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        raise AssertionError("网络请求不应发生")


class PdfAndSourceTest(unittest.TestCase):
    def test_pdf_header_validation(self):
        self.assertTrue(homepage.looks_like_pdf(b"%PDF-1.7\n..."))
        self.assertFalse(homepage.looks_like_pdf(b"<html><body>login</body></html>"))
        self.assertFalse(homepage.looks_like_pdf(b""))

    def test_source_classification(self):
        self.assertEqual(
            fulltext.classify_fulltext_source(
                "https://bcmi.sjtu.edu.cn/home/zhengweilong/pdf/TCYB2018.pdf"
            ),
            "BCMI",
        )
        self.assertEqual(
            fulltext.classify_fulltext_source("https://arxiv.org/pdf/1601.02197"),
            "arXiv",
        )
        self.assertEqual(
            fulltext.classify_fulltext_source(
                "https://iopscience.iop.org/article/10.1088/1741-2552/aa5a98/pdf"
            ),
            "IOP",
        )
        self.assertEqual(
            fulltext.classify_fulltext_source(
                "https://www.semanticscholar.org/paper/abc"
            ),
            "S2",
        )
        self.assertEqual(
            fulltext.classify_fulltext_source(
                "https://ieeexplore.ieee.org/document/8283814/"
            ),
            "paywalled",
        )

    def test_paywalled_hosts_are_rejected(self):
        for url in (
            "https://ieeexplore.ieee.org/document/1/",
            "https://xplorestaging.ieee.org/ielx7/1/2/3.pdf",
            "https://dl.acm.org/doi/pdf/10.1145/3581783.3613797",
            "https://kns.cnki.net/kcms/detail/1.1.html",
            "https://s.wanfangdata.com.cn/paper?q=EEG",
            "https://www.cqvip.com/QK/1.aspx",
        ):
            self.assertTrue(is_paywalled_url(url), url)

    def test_candidates_never_include_acm_pdf(self):
        citing = {
            "citingPaper": {
                "externalIds": {},
                "openAccessPdf": {"url": "https://dl.acm.org/doi/pdf/10.1145/1"},
            }
        }
        items = fulltext.candidates({}, None, citing)
        self.assertFalse(any("dl.acm.org" in item["url"] for item in items))

    def test_iop_pdf_url(self):
        self.assertEqual(
            iop.pdf_url("10.1088/1741-2552/aa5a98"),
            "https://iopscience.iop.org/article/10.1088/1741-2552/aa5a98/pdf",
        )

    def test_crossref_drops_xplorestaging_link(self):
        normalized = crossref.normalize_work(
            {
                "DOI": "10.1109/TCYB.2018.2797176",
                "title": ["EmotionMeter"],
                "container-title": ["IEEE Transactions on Cybernetics"],
                "issued": {"date-parts": [[2019]]},
                "link": [
                    {
                        "URL": "https://xplorestaging.ieee.org/ielx7/1/2/3.pdf",
                        "content-type": "application/pdf",
                    }
                ],
            }
        )
        self.assertEqual(normalized["pdf_links"], [])
        self.assertEqual(normalized["venue"], "IEEE Transactions on Cybernetics")
        self.assertEqual(normalized["year"], 2019)


class UnpaywallEmailTest(unittest.TestCase):
    def test_example_email_is_not_real(self):
        self.assertFalse(unpaywall.is_real_email("source-probe@example.com"))
        self.assertFalse(unpaywall.is_real_email(""))
        self.assertTrue(unpaywall.is_real_email("someone@qq.com"))

    def test_example_email_makes_no_request(self):
        store = FakeStore()
        doc, status = unpaywall.get(
            store, "10.1109/TCYB.2018.2797176", email="source-probe@example.com"
        )
        self.assertIsNone(doc)
        self.assertEqual(status["status"], "disabled_invalid_email")
        self.assertEqual(store.calls, [])

    def test_missing_email_makes_no_request(self):
        store = FakeStore()
        doc, status = unpaywall.get(store, "10.1109/TCYB.2018.2797176", email="")
        self.assertIsNone(doc)
        self.assertEqual(status["status"], "disabled_no_email")
        self.assertEqual(store.calls, [])


if __name__ == "__main__":
    unittest.main()
