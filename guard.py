"""Compare UTF-8 source and delivery without newline normalization."""
from pathlib import Path
from hashlib import sha256
import argparse, json

def verify(source, delivery, span=None):
    if span is None:
        return source == delivery
    start, end = span
    if not 0 <= start < end <= len(source):
        raise ValueError("invalid original character interval")
    left, right = source[:start], source[end:]
    return (len(delivery) >= len(left) + len(right)
            and delivery.startswith(left) and delivery.endswith(right))

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("delivery", type=Path)
    p.add_argument("--span", nargs=2, type=int, metavar=("START", "END"))
    a = p.parse_args()
    x, y = [f.read_bytes() for f in (a.source, a.delivery)]
    ok = verify(x.decode("utf8"), y.decode("utf8"), a.span)
    print(json.dumps(dict(source_sha256=sha256(x).hexdigest(),
                          delivery_sha256=sha256(y).hexdigest(),
                          span=a.span, locked_text_matches=ok)))
    raise SystemExit(0 if ok else 1)
