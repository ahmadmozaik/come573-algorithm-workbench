"""Baseline tests for the repository scaffold."""

import unittest

from algorithm_workbench import __version__
from algorithm_workbench.algorithms import AlgorithmMetadata, OperationMetrics, RunResult


class PackageTests(unittest.TestCase):
    def test_version_is_defined(self) -> None:
        self.assertEqual(__version__, "0.1.0")

    def test_shared_result_models_can_be_constructed(self) -> None:
        metadata = AlgorithmMetadata(
            name="Example",
            category="test",
            best_time="O(1)",
            average_time="O(n)",
            worst_time="O(n)",
            auxiliary_space="O(1)",
        )
        metrics = OperationMetrics(comparisons=3)
        result = RunResult(output=[1, 2, 3], metrics=metrics, metadata={"name": metadata.name})

        self.assertEqual(result.output, [1, 2, 3])
        self.assertEqual(result.metrics.comparisons, 3)
        self.assertEqual(result.metadata["name"], "Example")


if __name__ == "__main__":
    unittest.main()
