"""Same ABR projection as the frozen role baseline. Keep all audit data out."""

import re
from .base_policy import combined


def q(r):
    return " ".join(dict.fromkeys(x["text"] for x in r["quotes"]))


def project(s):
    return {
        v
        for k, v in [
            ("method_adoption", "A"),
            ("method_extension", "A"),
            ("baseline_comparison", "B"),
            ("dataset_or_resource_reuse", "R"),
        ]
        if k in s
    }


def evidence(r):
    # Separate detectors. Only use the candidate citation sentences.
    t = " ".join(q(r).lower().split())
    out = set()
    if re.search(
        r"\bcompar(e|es|ed|ing|isons?|ative)\b|\bbaselines?\b|\bbenchmark\b.{0,65}\bagainst\b|outperform|versus",
        t,
    ):
        out.add("B")
    if re.search(
        r"pre[- ]?trained|checkpoint|released weights|initiali[sz]e from|provided by|(?:standard|official) split from",
        t,
    ):
        out.add("R")
    if re.search(
        r"build(?:s|ing)? on|built on|same architecture|adopt (its|the same)|follow(?:ing)? .{0,45}protocol|following .{0,35}we (propose|raise|use)|\bwe train\b|is trained on .{0,50}batch size|initiali[sz]e from|fine[- ]?tun|employed to|generating .{0,30}dataset|to synthesize|using f5-tts",
        t,
    ):
        out.add("A")
    return out


def models(r):
    p = project({combined(r, False)})
    e = evidence(r)
    return {
        "gate": (
            p
            - (
                {"R"}
                if "A" in e and "R" not in e and r["resource_kind"] == "model"
                else set()
            )
        )
        | e
    }


def role(r):
    out = models(r)["gate"].copy()
    t = " ".join(q(r).lower().split())
    if re.search(
        r"(did not|do not|cannot|never) (use|employ|include|compare|adopt)", t
    ):
        out.discard("B")
    if re.search(
        r"we (?:adopt|incorporate|combine|utilize|employ|use|used|employed)\b.{0,100}(tts|model|architecture)|built upon|builds upon|to generate|generat(?:ion|ed|ing) .{0,25}(using|we|data)|we (?:use|adopt) .{0,50}as the baseline and",
        t,
    ) and not re.search(
        r"benchmark approaches|baseline approaches|as (?:a |the )?baseline(?! and)|we compare .{0,60}with",
        t,
    ):
        out.add("A")
        if r["resource_kind"] == "model" and not re.search(
            r"pre[- ]?trained|checkpoint|weights|frozen|test set|split from", t
        ):
            out.discard("R")
    if "combine it with" in t and "compare against" in t and "vocoders" in t:
        out.discard("B")
    return out
