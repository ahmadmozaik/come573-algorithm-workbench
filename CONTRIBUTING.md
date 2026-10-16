# Contributing Guide

## Working agreement

The `main` branch is the integration branch. Ahmad Mozaik is responsible for architecture, integration, final report writing, and release decisions. Every other contribution should arrive through a focused branch and pull request.

## Branch names

Use one of these patterns:

```text
research/<name>-<topic>
feature/<name>-<algorithm>
test/<name>-<area>
docs/<name>-<topic>
fix/<short-description>
```

Examples:

```text
research/mustafa-search
feature/mahmoud-insertion-sort
test/zoona-benchmark-validation
```

## Commit messages

Use short, descriptive messages:

```text
feat: implement insertion sort metrics
test: add binary search boundary cases
docs: summarize hybrid sorting papers
fix: handle empty input in merge sort
```

## Algorithm contribution requirements

Every algorithm contribution must include:

- A clear function or class interface
- A short docstring describing input requirements and output
- Correct handling of empty, single-element, duplicate, and invalid inputs where applicable
- Unit tests
- Theoretical best, average, and worst time complexity
- Auxiliary-space complexity
- Stability and in-place properties where applicable
- Instrumentation compatible with the shared benchmarking layer
- A citation when implementation details come from a paper or external source

## Pull requests

Keep each pull request limited to one algorithm family or one clearly defined task. Do not mix unrelated formatting, research, GUI, and algorithm changes.

Before requesting review:

```powershell
python -m unittest discover -s tests -v
python -m compileall -q src tests
```

## Research material

- Store paper PDFs in the shared Google Drive.
- Store only bibliographic information, structured summaries, and the final ranking record in this repository.
- Verify every DOI, publication year, venue, and author list against the original paper.
- Do not submit a link without a usable summary.

## Data and generated output

Do not commit virtual environments, caches, IDE settings, large datasets, temporary exports, benchmark dumps, or secrets. Small curated datasets and final reproducible result tables may be committed after review.
