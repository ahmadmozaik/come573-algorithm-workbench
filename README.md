# COME573 Algorithm Workbench

Course project for **COME573 Advanced Algorithms** by Group 1.

The project will deliver a Python-based graphical application and technical report for analyzing, implementing, benchmarking, and comparing search and sorting algorithms. A data-aware recommendation layer will use dataset characteristics, algorithm constraints, theoretical complexity, and measured results to suggest suitable algorithms for a selected scenario.

## Scope

### Search algorithms

- Linear Search
- Binary Search
- Three-sets/arrays Search (Aburas's Search)

### Sorting algorithms

- Comparison-based: Selection, Bubble, Insertion, Merge, Quick, Heap, Cycle, and 3-way Merge Sort
- Non-comparison: Counting, Radix, Bucket, and Pigeonhole Sort
- Hybrid: IntroSort and TimSort

## Planned measurements

- Correctness
- Best-, average-, and worst-case complexity
- Execution time
- Comparison count
- Swap or data-movement count
- Memory use where measurable
- Stability and in-place behavior
- Input restrictions and applicable data structures
- Simplicity and maintainability

## Repository structure

```text
src/algorithm_workbench/
  algorithms/       Algorithm implementations and shared interfaces
  benchmarking/     Dataset generation, measurements, and experiment runner
  gui/              PySide6 user interface
  recommendation/   Data-aware algorithm recommendation layer
tests/
  unit/             Fast tests for individual modules
  integration/      End-to-end and cross-module tests
docs/
  architecture/     System design decisions and diagrams
  research/         Paper metadata, review templates, and ranking records
  report/           Report outline and figure/table assets
scripts/            Reproducible developer and experiment utilities
```

Research-paper PDFs and full-text copies must remain in the group's Google Drive. Do not commit copyrighted papers or large raw datasets to Git.

## Local setup

Python 3.11 or newer is recommended.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev,gui,analysis]"
```

Run the current project entry point:

```powershell
python -m algorithm_workbench
```

Run the baseline test suite:

```powershell
python -m unittest discover -s tests -v
```

## Team workflow

1. Create a branch for one assigned task.
2. Implement only the assigned algorithm, tests, or documentation.
3. Run the tests before pushing.
4. Open a pull request and complete the checklist.
5. Ahmad reviews and merges approved work into `main`.

Do not commit directly to `main`. See [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/team-tasks.md](docs/team-tasks.md).

## Milestones

- Week 4: proposal, repository, research assignments, and experiment plan
- Week 5: literature matrix, algorithm modules, and report Chapter 1
- Week 6: Phase I report, architecture, methodology, GUI skeleton, and presentation
- Week 7: online Phase I presentation

## Current status

Repository foundation created. Algorithm implementations have not yet been assigned as pull requests.

