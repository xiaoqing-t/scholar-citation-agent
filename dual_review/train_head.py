"""Train the three one-vs-rest logistic heads on frozen SciBERT CLS features.

The deployed ``classifier.npz`` is used by ``dual_review/infer.py``:
    mean (768,), scale (768,), coef (3, 768), bias (3,), threshold 0.5, labels A B R.

Two input modes
---------------
1. Precomputed frozen CLS features (recommended, same format as
   ``joint_data/features.npz``):
       python -m dual_review.train_head \
         --features joint_data/features.npz --inputs joint_data/inputs.json \
         --out dual_review/classifier.npz
   ``inputs.json`` records use their ``reference`` field as the A/B/R label
   (AI proxy labels; not human gold).  Or pass ``--labels labels.json`` with
   ``{key: "ABR" | ["A", "B", "R"] | "-"}``.

2. Raw pairs, extracting CLS with the frozen SciBERT model (needs torch +
   transformers in the current interpreter and a local SciBERT directory):
       SCIBERT_HOME=/path/to/scibert python -m dual_review.train_head \
         --pairs pairs.json --out dual_review/classifier.npz
   ``pairs.json`` is a list of ``{"work_key": ..., "text": ..., "labels": ...}``.
   Feature extraction is identical to ``infer.py``: input pair
   ``(work_key, quote_text)``, truncation only_second, max_length 512, CLS.

Head fitting follows ``repeat_joint.py``: StandardScaler, then one
``LogisticRegression(C=0.01, class_weight="balanced", max_iter=500)`` per label.
The SciBERT encoder is never fine-tuned.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np


def _parse_labels(value: Any) -> Tuple[int, int, int]:
    if isinstance(value, str):
        text = value.strip()
        if text in ("", "-"):
            return (0, 0, 0)
        text = text.upper()
        if not set(text) <= set("ABR"):
            raise ValueError(f"invalid label: {value!r}")
        return tuple(1 if k in text else 0 for k in "ABR")  # type: ignore[return-value]
    if isinstance(value, (list, tuple, set)):
        text = "".join(str(v).strip().upper() for v in value)
        if not set(text) <= set("ABR"):
            raise ValueError(f"invalid label: {value!r}")
        return tuple(1 if k in text else 0 for k in "ABR")  # type: ignore[return-value]
    raise ValueError(f"invalid label: {value!r}")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_cls(pairs: Sequence[Tuple[str, str]], home: Path, batch_size: int = 16) -> np.ndarray:
    """Frozen SciBERT CLS features, same preprocessing as infer.py."""
    import torch
    from transformers import BertConfig, BertModel, BertTokenizerFast

    folder = home / "model"
    if not folder.is_dir():
        raise FileNotFoundError(f"SciBERT model directory not found: {folder}")
    weights_path = folder / "pytorch_model.bin"
    if not weights_path.is_file():
        raise FileNotFoundError(weights_path)
    digest = "e492944d88ac97dee6baa547671d3c526a3d067676883efb058311f4e5882e1a"
    if _sha256_file(weights_path) != digest:
        raise ValueError("unexpected SciBERT weights sha256")

    torch.set_num_threads(6)
    tokenizer = BertTokenizerFast.from_pretrained(str(folder), local_files_only=True)
    model = BertModel(
        BertConfig.from_json_file(str(folder / "config.json")), add_pooling_layer=False
    )
    weights = torch.load(weights_path, map_location="cpu", weights_only=True)
    state = {
        k.removeprefix("bert.")
        .replace(".gamma", ".weight")
        .replace(".beta", ".bias"): v
        for k, v in weights.items()
    }
    missing = model.load_state_dict(state, strict=False).missing_keys
    if missing:
        raise ValueError(f"missing encoder parameters: {missing[:3]}")
    model.eval()
    feats: List[np.ndarray] = []
    with torch.no_grad():
        for i in range(0, len(pairs), batch_size):
            works, quotes = zip(*pairs[i : i + batch_size])
            batch = tokenizer(
                list(works),
                list(quotes),
                truncation="only_second",
                max_length=512,
                padding=True,
                return_tensors="pt",
            )
            cls = model(**batch).last_hidden_state[:, 0].numpy()
            feats.append(cls.astype(np.float32))
    return np.concatenate(feats, axis=0) if feats else np.zeros((0, 768), dtype=np.float32)


def _load_from_features(
    features_path: Path, labels_path: Path | None, inputs_path: Path | None
) -> Tuple[np.ndarray, List[str], np.ndarray]:
    data = np.load(features_path, allow_pickle=False)
    x = np.asarray(data["x"], dtype=np.float64)
    keys = [str(k) for k in data["keys"].tolist()]
    if labels_path is not None:
        raw = json.loads(labels_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            labels = raw
        else:
            labels = {str(r["key"]): r.get("labels", r.get("abr", r.get("reference"))) for r in raw}
    elif inputs_path is not None:
        rows = json.loads(inputs_path.read_text(encoding="utf-8"))
        labels = {str(r["key"]): r["reference"] for r in rows}
    else:
        raise SystemExit("with --features, pass --labels or --inputs")
    missing = [k for k in keys if k not in labels]
    if missing:
        raise ValueError(f"labels missing for {len(missing)} keys, e.g. {missing[:3]}")
    y = np.array([_parse_labels(labels[k]) for k in keys], dtype=np.int64)
    return x, keys, y


def _load_from_pairs(pairs_path: Path, scibert_home: Path) -> Tuple[np.ndarray, List[str], np.ndarray]:
    rows = json.loads(pairs_path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("pairs JSON must be a non-empty list")
    keys: List[str] = []
    texts: List[str] = []
    labels: List[int] = []
    for i, row in enumerate(rows):
        keys.append(str(row.get("key") or row.get("work_key") or f"row-{i}"))
        texts.append(str(row.get("work_key") or row.get("work") or ""))
        texts.append(str(row.get("text") or ""))
        value = row.get("labels", row.get("abr", row.get("reference")))
        labels.append(_parse_labels(value))  # type: ignore[arg-type]
    pairs = [(texts[2 * i], texts[2 * i + 1]) for i in range(len(rows))]
    x = extract_cls(pairs, scibert_home)
    return x.astype(np.float64), keys, np.array(labels, dtype=np.int64)


def fit_heads(
    x: np.ndarray,
    y: np.ndarray,
    *,
    C: float = 0.01,
    class_weight: str = "balanced",
    max_iter: int = 500,
) -> Dict[str, np.ndarray]:
    from sklearn.linear_model import LogisticRegression

    if x.ndim != 2 or x.shape[1] != 768:
        raise ValueError(f"expected features shape (n, 768), got {x.shape}")
    if len(x) != len(y):
        raise ValueError("features and labels length mismatch")
    mean = x.mean(axis=0)
    scale = x.std(axis=0)
    scale = np.where(scale > 1e-12, scale, 1.0)
    z = (x - mean) / scale
    coefs: List[np.ndarray] = []
    biases: List[float] = []
    for j, label in enumerate("ABR"):
        target = y[:, j]
        if len(np.unique(target)) < 2:
            raise ValueError(f"label {label} has only one class in training data")
        clf = LogisticRegression(
            C=C,
            class_weight=class_weight,
            max_iter=max_iter,
            solver="lbfgs",
        )
        clf.fit(z, target)
        coefs.append(clf.coef_[0])
        biases.append(float(clf.intercept_[0]))
    return {
        "mean": mean,
        "scale": scale,
        "coef": np.stack(coefs).astype(np.float64),
        "bias": np.array(biases, dtype=np.float64),
        "threshold": np.array(0.5, dtype=np.float64),
        "labels": np.array(list("ABR")),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train SciBERT CLS + logistic heads for A/B/R")
    parser.add_argument("--features", type=Path, help="frozen CLS features .npz with x and keys")
    parser.add_argument("--labels", type=Path, help="JSON {key: 'ABR'} for --features")
    parser.add_argument("--inputs", type=Path, help="joint_data/inputs.json (uses reference field)")
    parser.add_argument("--pairs", type=Path, help="JSON list with work_key/text/labels")
    parser.add_argument("--scibert-home", type=Path, default=None,
                        help="directory containing model/ (default: $SCIBERT_HOME)")
    parser.add_argument("--out", type=Path, required=True, help="output .npz path")
    parser.add_argument("--C", type=float, default=0.01)
    parser.add_argument("--max-iter", type=int, default=500)
    args = parser.parse_args(argv)

    if args.features:
        x, keys, y = _load_from_features(args.features, args.labels, args.inputs)
    elif args.pairs:
        home = args.scibert_home or (Path(__import__("os").environ["SCIBERT_HOME"]) if __import__("os").environ.get("SCIBERT_HOME") else None)
        if home is None:
            raise SystemExit("set --scibert-home or SCIBERT_HOME")
        x, keys, y = _load_from_pairs(args.pairs, Path(home))
    else:
        raise SystemExit("pass --features or --pairs")

    head = fit_heads(x, y, C=args.C, max_iter=args.max_iter)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez(args.out, **head)
    # report train accuracy for a quick sanity check
    z = (x - head["mean"]) / head["scale"]
    prob = 1.0 / (1.0 + np.exp(-(z @ head["coef"].T + head["bias"])))
    pred = prob >= head["threshold"]
    exact = np.mean(np.all(pred == y.astype(bool), axis=1))
    print(json.dumps({"out": str(args.out), "n": len(x), "train_exact": round(float(exact), 4),
                      "max_iter": args.max_iter, "C": args.C}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
