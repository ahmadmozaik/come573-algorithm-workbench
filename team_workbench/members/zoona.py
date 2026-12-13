from __future__ import annotations

import statistics
import time
import tracemalloc
from typing import Any, Callable, Mapping

from team_workbench.members.husna import Husna
from team_workbench.members.mahmoud import Mahmoud


class Zoona:
    """Zoona ZAHRA — Benchmarking, visualization, performance comparison, and recommendation.

    Note: Uses Mahmoud's insertion_sort and Husna's counting_sort (or any supplied
    team algorithms) rather than duplicating sorting algorithm implementations.
    """

    member_name = "Zoona ZAHRA"
    student_id = "254308905"

    REPEATS = 7

    def __init__(
        self,
        algorithms: Mapping[str, Callable[[Any], Any]] | None = None,
    ) -> None:
        if algorithms is None:
            mahmoud = Mahmoud()
            husna = Husna()
            self.algorithms: dict[str, Callable[[Any], Any]] = {
                "insertion": mahmoud.insertion_sort,
                "counting": husna.counting_sort,
            }
        else:
            self.algorithms = dict(algorithms)

    # --- Benchmarking helpers from Zoona's submitted benchmarking scripts ---

    def median_time(self, fn: Callable[[Any], Any], data, repeats: int | None = None) -> float:
        reps = self.REPEATS if repeats is None else repeats
        times = []
        for _ in range(reps):
            start = time.perf_counter()
            fn(data)
            times.append(time.perf_counter() - start)
        return statistics.median(times)

    def peak_memory_kib(self, fn: Callable[[Any], Any], data) -> float:
        already = tracemalloc.is_tracing()
        if not already:
            tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            fn(data)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if not already:
                tracemalloc.stop()
        return peak / 1024

    def benchmark(
        self,
        fn: Callable[[Any], Any],
        datasets: Mapping[str, Any],
        repeats: int | None = None,
    ) -> list[dict[str, Any]]:
        reps = self.REPEATS if repeats is None else repeats
        rows = []
        for name, data in datasets.items():
            rows.append(
                {
                    "dataset": name,
                    "n": len(data),
                    "time_s": self.median_time(fn, data, reps),
                    "peak_kib": self.peak_memory_kib(fn, data),
                }
            )
        return rows

    def doubling_check(
        self,
        fn: Callable[[Any], Any],
        small,
        large,
        expected: float = 4.0,
        repeats: int | None = None,
    ) -> dict[str, float]:
        reps = self.REPEATS if repeats is None else repeats
        t1 = self.median_time(fn, small, reps)
        t2 = self.median_time(fn, large, reps)
        ratio = (t2 / t1) if t1 > 0 else float("inf")
        return {"ratio": ratio, "expected": expected}

    def range_sensitivity(
        self,
        fn: Callable[[Any], Any],
        datasets_by_k: Mapping[int, Any],
        repeats: int | None = None,
    ) -> list[dict[str, Any]]:
        reps = self.REPEATS if repeats is None else repeats
        rows = []
        for k, data in datasets_by_k.items():
            rows.append(
                {
                    "k": k,
                    "time_s": self.median_time(fn, data, reps),
                    "peak_kib": self.peak_memory_kib(fn, data),
                }
            )
        return rows

    # --- Performance comparison & visualization from zoona_plot.py ---

    def compare_times(
        self,
        datasets: Mapping[str, Any],
        algorithms: Mapping[str, Callable[[Any], Any]] | None = None,
        repeats: int | None = None,
    ) -> dict[str, dict[str, float]]:
        algos = self.algorithms if algorithms is None else algorithms
        reps = self.REPEATS if repeats is None else repeats
        return {
            name: {a: self.median_time(fn, data, reps) for a, fn in algos.items()}
            for name, data in datasets.items()
        }

    def plot_comparison(
        self,
        times: Mapping[str, Mapping[str, float]],
        algorithms: Mapping[str, Callable[[Any], Any]] | None = None,
        *,
        save_path: str | None = None,
        show: bool = True,
    ):
        import matplotlib.pyplot as plt

        names = list(times)
        if algorithms is not None:
            algo_names = list(algorithms)
        elif names:
            algo_names = list(times[names[0]])
        else:
            algo_names = list(self.algorithms)

        width = 0.8 / max(1, len(algo_names))
        fig, ax = plt.subplots(figsize=(8, 4))
        for i, a in enumerate(algo_names):
            xs = [x + i * width for x in range(len(names))]
            ax.bar(xs, [times[n][a] for n in names], width, label=a)
        ax.set_xticks([x + width * (len(algo_names) - 1) / 2 for x in range(len(names))])
        ax.set_xticklabels(names, rotation=30, ha="right")
        ax.set_yscale("log")
        ax.set_ylabel("median time (s)")
        ax.legend()
        fig.tight_layout()
        if save_path is not None:
            fig.savefig(save_path, dpi=150)
        if show:
            plt.show()
        else:
            plt.close(fig)
        return fig

    def run_comparison(
        self,
        datasets: Mapping[str, Any],
        algorithms: Mapping[str, Callable[[Any], Any]] | None = None,
        plot: bool = True,
        save_path: str | None = None,
        repeats: int | None = None,
    ) -> dict[str, dict[str, float]]:
        times = self.compare_times(datasets, algorithms=algorithms, repeats=repeats)
        if plot:
            self.plot_comparison(
                times,
                algorithms=algorithms,
                save_path=save_path,
                show=(save_path is None),
            )
        return times

    # --- Rule-based algorithm recommendation & accuracy evaluation from zoona_recommender.py ---

    def features(self, data) -> tuple[int, int]:
        if not data:
            return 0, 0
        return len(data), max(data) - min(data) + 1

    def recommend(self, n: int, k: int) -> str:
        if n <= 20:
            return "insertion"
        if k <= 1000:
            return "counting"
        return "other"

    def recommender_eval(
        self,
        datasets: Mapping[str, Any],
        algorithms: Mapping[str, Callable[[Any], Any]] | None = None,
        repeats: int | None = None,
    ) -> dict[str, Any]:
        algos = self.algorithms if algorithms is None else algorithms
        reps = self.REPEATS if repeats is None else repeats
        rows = []
        for name, data in datasets.items():
            times = {a: self.median_time(fn, data, reps) for a, fn in algos.items()}
            fastest = min(times, key=times.get)  # type: ignore[arg-type]
            recommended = self.recommend(*self.features(data))
            rows.append(
                {
                    "dataset": name,
                    "recommended": recommended,
                    "fastest": fastest,
                    "times": times,
                    "agrees": recommended == fastest if recommended in algos else None,
                }
            )
        judged = [r["agrees"] for r in rows if r["agrees"] is not None]
        accuracy = sum(judged) / len(judged) if judged else None
        return {"rows": rows, "accuracy": accuracy}

    def run_recommender(
        self,
        datasets: Mapping[str, Any],
        algorithms: Mapping[str, Callable[[Any], Any]] | None = None,
        repeats: int | None = None,
    ) -> dict[str, Any]:
        return self.recommender_eval(datasets, algorithms=algorithms, repeats=repeats)
