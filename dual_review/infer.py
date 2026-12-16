"""Local SciBERT inference worker. Input/output are JSON files, no network."""

import sys
import json
import hashlib
from pathlib import Path


def predict(root, pairs):
    import numpy as np
    import torch
    from transformers import BertModel, BertConfig, BertTokenizerFast

    folder = root / "model"

    def verify(path, digest):
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError("unexpected weights")

    verify(
        folder / "pytorch_model.bin",
        "e492944d88ac97dee6baa547671d3c526a3d067676883efb058311f4e5882e1a",
    )
    verify(
        Path(__file__).with_name("classifier.npz"),
        "d3f838ea8e067d40e8da10938b591146c6ba7fa699e8fb33e9986ed7d361794e",
    )
    torch.set_num_threads(6)
    tokenizer = BertTokenizerFast.from_pretrained(str(folder), local_files_only=True)
    model = BertModel(
        BertConfig.from_json_file(str(folder / "config.json")), add_pooling_layer=False
    )
    weights = torch.load(
        folder / "pytorch_model.bin", map_location="cpu", weights_only=True
    )
    state = {
        k.removeprefix("bert.")
        .replace(".gamma", ".weight")
        .replace(".beta", ".bias"): v
        for k, v in weights.items()
    }
    if model.load_state_dict(state, strict=False).missing_keys:
        raise ValueError("missing encoder parameters")
    model.eval()
    h = np.load(Path(__file__).with_name("classifier.npz"), allow_pickle=False)
    assert list(h["labels"]) == list("ABR") and h["threshold"] == 0.5
    scores = []
    with torch.no_grad():
        for i in range(0, len(pairs), 8):
            works, quotes = zip(*pairs[i : i + 8])
            batch = tokenizer(
                list(works),
                list(quotes),
                truncation="only_second",
                max_length=512,
                padding=True,
                return_tensors="pt",
            )
            x = model(**batch).last_hidden_state[:, 0].numpy()
            logits = ((x - h["mean"]) / h["scale"]) @ h["coef"].T + h["bias"]
            scores.extend((1 / (1 + np.exp(-logits))).tolist())
    return scores


if __name__ == "__main__":
    root, src, dst = map(Path, sys.argv[1:])
    dst.write_text(
        json.dumps(
            predict(root, json.loads(src.read_text(encoding="utf8"))), allow_nan=False
        ),
        encoding="utf8",
    )
