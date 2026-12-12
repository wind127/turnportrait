"""Optional local vector classifiers. Neither model download nor model service is used."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import unicodedata

from .analysis import SIGNALS

AXES = tuple((s, r.key) for s in ("labels", "limits") for r in SIGNALS)
WEIGHTS = {
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    "model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
}


def training(path):
    raw = Path(path).read_bytes().replace(b"\r\n", b"\n")
    records = list(map(json.loads, raw.splitlines()))
    if not records or any(not isinstance(r, dict) or not isinstance(r.get("text"), str) or not r["text"].strip() or
                          any(not isinstance(r.get(s), list) or any((s, k) not in AXES for k in r[s])
                              or len(r[s]) != len(set(r[s]))
                              for s in ("labels", "limits")) for r in records):
        raise ValueError("Invalid training data")
    return records, sha256(raw).hexdigest()


def features(text):
    t = unicodedata.normalize("NFKC", text).lower()
    words = re.findall(r"[a-z]+|\d+|[\u3400-\u9fff]", t)
    words = ["#" if w.isdigit() else w for w in words]
    pairs = {" ".join(x) for x in zip(words, words[1:])}
    fragments = {"~" + w[i:i+3] for w in words if len(w) >= 4 for i in range(len(w)-2)}
    return set(words) | pairs | fragments


def lexical(train, test):
    """Binary TF × smoothed IDF. Vocabulary and weights are fit on training only."""
    import numpy as np
    docs = [features(t) for t in train]
    freq = Counter(w for d in docs for w in d)
    weights = {k: math.log((len(train)+1)/(n+1)) + 1 for k, n in freq.items()}

    def vector(d):
        items = [(k, weights[k]) for k in sorted(d) if k in weights]
        norm = math.sqrt(sum(v*v for _, v in items)) or 1
        return [(k, v/norm) for k, v in items]

    basis = list(map(vector, docs))
    postings = defaultdict(list)
    for i, vec in enumerate(basis):
        for k, v in vec:
            postings[k].append((i, v))

    def gram(items):
        result = np.zeros((len(items), len(train)), np.float64)
        for i, vec in enumerate(items):
            for k, v in vec:
                for j, scale in postings[k]:
                    result[i, j] += scale*v
        return result

    return gram(basis), gram([vector(features(t)) for t in test])


def encoder(folder):
    """Pin both inputs before deserializing a local ONNX model."""
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    for name, expected in WEIGHTS.items():
        with (Path(folder) / name).open("rb") as f:
            h = sha256()
            for chunk in iter(lambda: f.read(1024*1024), b""):
                h.update(chunk)
        if h.hexdigest() != expected:
            raise ValueError("Unexpected encoder file " + name)
    tokenizer = Tokenizer.from_file(str(Path(folder) / "tokenizer.json"))
    tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
    tokenizer.enable_truncation(max_length=256)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    model = ort.InferenceSession(str(Path(folder) / "model_quantized.onnx"),
                                 sess_options=options, providers=["CPUExecutionProvider"])

    def embed(texts, batch=1):
        results = []
        for i in range(0, len(texts), batch):
            encoded = tokenizer.encode_batch(["query: " + x for x in texts[i:i+batch]])
            mask = np.array([s.attention_mask for s in encoded], np.int64)
            vals = dict(input_ids=np.array([s.ids for s in encoded], np.int64),
                        attention_mask=mask, token_type_ids=np.zeros_like(mask))
            z = model.run(None, {x.name: vals[x.name] for x in model.get_inputs()})[0]
            if z.ndim == 3:
                z = (z*mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
            results.append(z / np.maximum(np.linalg.norm(z, axis=1, keepdims=True), 1e-12))
        return np.vstack(results)
    return embed


def semantic(train, test, embed, split=None):
    # Per-request encoding prevents dynamic quantization from mixing users' inputs.
    if split is None:
        basis = embed(train, batch=12)
    else:
        import numpy as np
        basis = np.vstack([embed(train[:split], batch=12), embed(train[split:], batch=12)])
    queries = embed(test)
    return (basis @ basis.T)**2, (queries @ basis.T)**2


def fit(train, gram, ridge):
    """Kernel ridge regression. Columns are independent positive and contrary requests."""
    import numpy as np
    target = np.asarray([[int(k in r[s]) for s, k in AXES] for r in train], np.float64)
    basis, queries = gram
    weights = np.linalg.solve(basis + ridge*np.eye(len(train)), target)
    return queries @ weights


def joint(left, right, weight=0.55):
    return tuple((1-weight)*a + weight*b for a, b in zip(left, right, strict=True))


def scores(train, test, folder):
    try:
        embed = encoder(folder)
        from .anchors import examples
        split = len(train)
        train = train + examples()
        basis = [r["text"] for r in train]
        return fit(train, joint(lexical(basis, test), semantic(basis, test, embed, split)), 0.15)
    except ImportError as exc:
        raise ValueError("Install TurnPortrait's semantic extra to use local vectors") from exc
