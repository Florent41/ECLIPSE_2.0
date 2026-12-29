"""Tradespace studies (plan step g): combinations of library models run with the DES and compared.

    python -X utf8 -m S24.tradespace outputs/scenarios/ISRU_Mission/des_results.json

See docs/TRADESPACE_PLAN.md.
"""

from S24.tradespace.enumerate import Enumerator, FullFactorial, RandomSample
from S24.tradespace.factors import Factor, build_factors
from S24.tradespace.runner import ScenarioRunner, run_des
from S24.tradespace.study import DEFAULT_CRITERIA, Criterion, load_cache, pareto, run_study, write_study

__all__ = [
    "Criterion", "DEFAULT_CRITERIA", "Enumerator", "Factor", "FullFactorial", "RandomSample",
    "ScenarioRunner", "build_factors", "load_cache", "pareto", "run_des", "run_study", "write_study",
]
