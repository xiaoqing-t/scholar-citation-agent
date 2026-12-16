import re


def conservative(t, b):
    t = " ".join(t.lower().split())
    if re.search(
        r"(adopt|extend|fine[- ]?tun|same architecture|based on the architecture|build on|train on|trained on|training data)",
        t,
    ):
        return b
    compare = re.search(
        r"we compar(?:e|ed) our .{0,45}(against|with)|by comparing .{0,55} with ", t
    )
    panel = re.search(
        r"(tests on|experiments using|we use|we select) (the following|two|three|four|five) .{0,45}(models|systems)",
        t,
    )
    if compare or panel:
        return "baseline_comparison"
    return b


A = "method_adoption"
R = "dataset_or_resource_reuse"


def fusion(r, strict=True):
    b = r["primary_impact_type"]
    j = (r["nature_judgments"] or [{}])[0]
    if (
        b != R
        or j.get("relation") != "resource_model"
        or (r.get("rule_judgment") or {}).get("impact_type") != A
    ):
        return b
    t = " ".join(str(j.get("span") or "").lower().split())
    if strict and (
        not re.search(
            r"\b(our|we|adopt|employ|utilize|integrate|use|using|generate|synthesize)\b",
            t,
        )
        or re.search(
            r"\b(benchmark|baseline|compare|evaluate|evaluation|testbed|frozen)\b", t
        )
    ):
        return b
    return A


def combined(r, protect=True):
    b = r["primary_impact_type"]
    t = " ".join(dict.fromkeys(x["text"] for x in r["quotes"]))
    if conservative(t, b) != b:
        return "baseline_comparison"
    if protect and re.search(
        r"pre[- ]?trained|checkpoint|released weights",
        ((r["nature_judgments"] or [{}])[0].get("span") or ""),
        re.I,
    ):
        return b
    return fusion(r)
