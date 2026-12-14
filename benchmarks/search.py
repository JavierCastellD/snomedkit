"""Compare the speed of the search indexes on random embeddings.

Usage: python benchmarks/search.py [--concepts 380000] [--size 384]
"""

import argparse
import time

import numpy as np

from snomedkit.embeddings import build_index


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--concepts", type=int, default=380_000)
    parser.add_argument("--size", type=int, default=384, help="dimensions of each embedding")
    parser.add_argument("--indexes", nargs="+", default=["numpy", "faiss", "faiss:HNSW32"])
    args = parser.parse_args()

    rng = np.random.default_rng(0)
    embeddings = dict(enumerate(rng.standard_normal((args.concepts, args.size), np.float32)))
    queries = rng.standard_normal((256, args.size), np.float32)

    print(f"{args.concepts} embeddings of size {args.size}")
    print(f"{'index':15}{'build (s)':>12}{'1 query (ms)':>15}{'256 at once (ms each)':>24}")
    for name in args.indexes:
        start = time.perf_counter()
        index = build_index(embeddings, name)
        build = time.perf_counter() - start
        index.search_similar(queries[:1])

        start = time.perf_counter()
        for query in queries[:30]:
            index.search_similar([query], n=10)
        single = (time.perf_counter() - start) / 30 * 1000

        start = time.perf_counter()
        index.search_similar(queries, n=10)
        batch = (time.perf_counter() - start) / len(queries) * 1000
        print(f"{name:15}{build:12.1f}{single:15.1f}{batch:24.2f}", flush=True)
        del index


if __name__ == "__main__":
    main()
