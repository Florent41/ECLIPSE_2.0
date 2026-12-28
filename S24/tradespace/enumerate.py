"""Combinations of a study: one model per factor (module type).

``FullFactorial`` gives every combination; ``RandomSample`` a reproducible sample when there
are more than the study allows. Both go through the ``Enumerator`` interface, so another plan
(Latin hypercube, unordered identical slots once a model can be chosen per instance) can be
added without changing the study.
"""

from __future__ import annotations

import itertools
import math
import random
from typing import Dict, Iterator, List, Mapping, Optional, Protocol, Sequence

Combination = Dict[str, str]  # module type -> model_id@vN


class Enumerator(Protocol):
    kind: str

    def combinations(self, levels: Mapping[str, Sequence[str]]) -> Iterator[Combination]:
        ...


class FullFactorial:
    kind = "full_factorial"

    def combinations(self, levels):
        types = list(levels)
        for values in itertools.product(*(levels[t] for t in types)):
            yield dict(zip(types, values))


class RandomSample:
    kind = "random_sample"

    def __init__(self, n: int, seed: int = 0):
        self.n, self.seed = n, seed

    def combinations(self, levels):
        types = list(levels)
        sizes = [len(levels[t]) for t in types]
        total = math.prod(sizes)
        for index in sorted(random.Random(self.seed).sample(range(total), min(self.n, total))):
            combo = {}
            for t, size in zip(reversed(types), reversed(sizes)):  # mixed-radix digits, last type fastest
                index, digit = divmod(index, size)
                combo[t] = levels[t][digit]
            yield {t: combo[t] for t in types}


def choose(levels: Mapping[str, Sequence[str]], max_runs: int, seed: Optional[int] = 0):
    """The enumerator for ``levels``: full factorial up to ``max_runs`` combinations, else a sample."""
    total = math.prod(len(v) for v in levels.values()) if levels else 0
    if total <= max_runs:
        return FullFactorial(), {"kind": FullFactorial.kind, "max_runs": max_runs, "seed": None}
    seed = 0 if seed is None else seed
    return RandomSample(max_runs, seed), {"kind": RandomSample.kind, "max_runs": max_runs, "seed": seed}
