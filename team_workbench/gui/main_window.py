from __future__ import annotations

import html
import threading
from typing import Any, Callable, Sequence

from PySide6 import QtCore, QtWidgets

from team_workbench.controller import WorkbenchController
from team_workbench.datasets import (
    DIST_ALREADY_SORTED,
    DIST_BOUNDED_RANGE,
    DIST_DUPLICATE_HEAVY,
    DIST_NEARLY_SORTED,
    DIST_REVERSE_SORTED,
    DIST_UNIFORM_RANDOM,
    SEARCH_TARGET_MODES,
    generate_dataset,
)
from team_workbench.gui.analysis import (
    SEED_INDEPENDENT,
    THEORY_CLASSES,
    TIME_LIMIT_DEFAULT,
    ZOONA_OWN_LIST,
    ZOONA_RULE_KEYS,
    AnalysisRequest,
    GrowthClass,
    GrowthPoint,
    GrowthStudy,
    ZoonaStudy,
    class_cost,
    duration_text,
    expected_ratio,
    fitted_exponent,
    growth_class,
    growth_sizes,
    run_analysis,
    zoona_study_from_suite,
)
from team_workbench.gui.charts import (
    UNIT_BYTES,
    UNIT_COUNT,
    UNIT_TIME,
    BarItem,
    BoxItem,
    BoxPlotChart,
    LegendEntry,
    LineChart,
    LinePoint,
    LineSeries,
    QualityItem,
    QualityMatrix,
    RankedBarChart,
    ShapePreview,
    box_stats,
    format_value,
    pick_unit,
)
from team_workbench.gui.theme import MARKER_CIRCLE, MARKERS, ensure_applied
from team_workbench.gui.widgets import (
    PAGE_MARGIN,
    PAGE_SPACING,
    Cell,
    Disclosure,
    Section,
    ShapeOption,
    ShapePicker,
    StatTile,
    chart_card,
    field_label,
    fill_table,
    hint,
    make_table,
    page_header,
    pill,
    pretty_complexity,
    segmented,
    set_pill,
    styled_browser,
)
from team_workbench.models import (
    MEMORY_BALANCED,
    MEMORY_LOW,
    RUN_FAILED_VERIFICATION,
    RUN_INELIGIBLE,
    RUN_OK,
    RUN_SKIPPED,
    TASK_SEARCHING,
    TASK_SORTING,
    VARIANT_WITH_SORTING_COST,
    AggregateRecord,
    Constraints,
    Dataset,
    ExperimentConfig,
    ExperimentResult,
)
from team_workbench.recommendation import RecommendationResult

WINDOW_TITLE = "COME573 Group 1 · Algorithm Workbench"
PAGE_SETUP = 0
PAGE_RESULTS = 1
SIZE_PRESETS = (100, 1_000, 10_000, 100_000, 1_000_000)
DEFAULT_SIZE = 1_000
LONG_RUN_SIZE = 100_000
SAMPLE_PREVIEW_COUNT = 14
THEORY_MINIMUM_N = 8
THEORY_SAMPLES = 140
GROWTH_BIG_O_WIDTH = 190
KEY_RANGE_DEFAULT = 50_000_000
TIME_LIMIT_OPTIONS = (
    ("3 seconds", 3.0),
    ("10 seconds", 10.0),
    ("1 minute", 60.0),
    ("10 minutes", 600.0),
    ("No limit (can take days)", None),
)
RIGHT_COLUMN_MINIMUM = 430
ALGORITHM_COLUMN_LIMIT = 180
ENGLISH = QtCore.QLocale(QtCore.QLocale.Language.English, QtCore.QLocale.Country.UnitedStates)

SHAPE_OPTIONS = (
    ShapeOption(
        DIST_UNIFORM_RANDOM,
        "Random",
        "Uniform values",
        "Rastgele: values drawn uniformly at random.",
        (0.55, 0.2, 0.9, 0.4, 0.7, 0.12, 1.0, 0.35, 0.62, 0.25, 0.8, 0.45),
    ),
    ShapeOption(
        DIST_ALREADY_SORTED,
        "Sorted",
        "Ascending order",
        "Sıralı: 0, 1, 2, … in ascending order.",
        tuple((index + 1) / 12 for index in range(12)),
    ),
    ShapeOption(
        DIST_REVERSE_SORTED,
        "Reversed",
        "Descending order",
        "Ters sıralı: the sorted list back to front.",
        tuple((12 - index) / 12 for index in range(12)),
    ),
    ShapeOption(
        DIST_NEARLY_SORTED,
        "Nearly sorted",
        "1% of values swapped",
        "Neredeyse sıralı: a sorted list with 1% of its positions swapped at random.",
        (0.08, 0.17, 0.75, 0.33, 0.42, 0.5, 0.58, 0.67, 0.25, 0.83, 0.92, 1.0),
    ),
    ShapeOption(
        DIST_DUPLICATE_HEAVY,
        "Many duplicates",
        "Few distinct values",
        "Çok tekrarlı: at most 20 distinct values, repeated many times.",
        (0.3, 0.9, 0.3, 0.6, 0.9, 0.3, 0.6, 0.6, 0.9, 0.3, 0.9, 0.6),
    ),
    ShapeOption(
        DIST_BOUNDED_RANGE,
        "Bounded range",
        "Integers 0 to 999",
        "Sınırlı aralık: random integers between 0 and 999, whatever the list size.",
        (0.5, 0.68, 0.42, 0.74, 0.55, 0.4, 0.62, 0.72, 0.45, 0.5, 0.66, 0.56),
    ),
)

TASK_CAPTIONS = {
    TASK_SORTING: "Every selected sorting algorithm sorts a fresh copy of the same list.",
    TASK_SEARCHING: "Every selected search looks for the same target in the same list.",
}

METRIC_TIME = "time"
METRIC_COMPARISONS = "comparisons"
METRIC_MOVEMENTS = "movements"
METRIC_MEMORY = "memory"
GROWTH_METRICS = (
    (METRIC_TIME, "Time"),
    (METRIC_COMPARISONS, "Comparisons"),
    (METRIC_MOVEMENTS, "Data movement"),
)
METRIC_UNITS = {
    METRIC_TIME: UNIT_TIME,
    METRIC_COMPARISONS: UNIT_COUNT,
    METRIC_MOVEMENTS: UNIT_COUNT,
    METRIC_MEMORY: UNIT_BYTES,
}
METRIC_AXIS = {
    METRIC_TIME: "Elapsed time",
    METRIC_COMPARISONS: "Key comparisons",
    METRIC_MOVEMENTS: "Data movements",
    METRIC_MEMORY: "Peak traced memory",
}

GROWTH_HEADERS = (
    "Algorithm",
    "Class",
    "Big-O (average)",
    "At n / 2",
    "At n",
    "Measured ×",
    "Expected ×",
    "Fitted exponent",
)
GROWTH_TOOLTIPS = {
    "Measured ×": "Value at your list size divided by the value at half of it: what doubling the list costs.",
    "Expected ×": "What the average-case Big-O class predicts for doubling the list.",
    "Fitted exponent": "Slope of log(value) against log(n) over the measured sizes: "
    "1 is linear, 2 is quadratic.",
}
METRIC_HEADERS = (
    "Algorithm",
    "Class",
    "Best",
    "Average",
    "Worst",
    "Extra space",
    "Median time",
    "IQR",
    "Comparisons",
    "Data moves",
    "Peak memory",
    "Correctness",
    "Stability",
    "Condition / note",
)
METRIC_TOOLTIPS = {
    "Class": "The team member class that implements the algorithm.",
    "IQR": "Interquartile range of the elapsed time: Q3 minus Q1 over the measured repetitions.",
    "Comparisons": "Key comparisons counted in a separate instrumented run.",
    "Data moves": "Swaps or array writes counted in a separate instrumented run.",
    "Peak memory": "Peak Python allocation traced with tracemalloc in a separate run.",
}
RANKING_HEADERS = ("#", "Algorithm", "Score", "Time", "Memory", "Risk", "Penalty", "Median time")
ZOONA_EVAL_HEADERS = (
    "List",
    "n",
    "k",
    "Zoona recommends",
    "Measured fastest",
    "Agrees",
    "Three fastest (median time)",
)
ZOONA_ALGORITHM_HEADERS = (
    "Algorithm",
    "Big-O (average)",
    "Median time",
    "Peak memory",
    "List sizes",
    "Measured ×",
    "Expected ×",
)
ZOONA_ALGORITHM_TOOLTIPS = {
    "Median time": "Zoona.benchmark(): median_time() of the algorithm on your list.",
    "Peak memory": "Zoona.benchmark(): peak_memory_kib() of the algorithm on your list.",
    "List sizes": "Zoona.doubling_check(): the two list sizes the algorithm was timed on.",
    "Measured ×": "Zoona.doubling_check(): how many times slower the larger list was.",
    "Expected ×": "What the Big-O class predicts when the list grows by this factor.",
}
ZOONA_NAMED_LIMIT = 3
ZOONA_PREFERRED_LISTS = (ZOONA_OWN_LIST, "bounded_k500")
TABLE_ROW_HEIGHT = 30


class BackgroundTaskWorker(QtCore.QThread):
    """Non-blocking background worker supporting responsive cancellation (AT-09)."""

    progress = QtCore.Signal(int, int, str)
    finished_ok = QtCore.Signal(object)
    failed = QtCore.Signal(str)

    def __init__(self, fn: Callable[..., Any], parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self._fn = fn
        self._cancel_event = threading.Event()

    def request_cancel(self) -> None:
        self._cancel_event.set()

    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def run(self) -> None:
        try:
            result = self._fn(
                on_progress=lambda done, total, msg: self.progress.emit(done, total, msg),
                should_cancel=self.is_cancelled,
            )
            self.finished_ok.emit(result)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


def _time_text(nanoseconds: float | None) -> str:
    if nanoseconds is None:
        return "–"
    return format_value(nanoseconds, pick_unit(UNIT_TIME, nanoseconds))


def _bytes_text(size: float | None) -> str:
    if size is None:
        return "–"
    return format_value(size, pick_unit(UNIT_BYTES, size))


def _count_text(value: float | None) -> str:
    if value is None:
        return "–"
    return f"{value:,.0f}"


def _fit_rows(table: QtWidgets.QTableWidget, minimum_rows: int = 4) -> None:
    """Make a table inside a scrolling page tall enough to show all of its rows."""
    rows = max(minimum_rows, table.rowCount())
    table.setMinimumHeight(rows * TABLE_ROW_HEIGHT + 46)


def _scroll(content: QtWidgets.QWidget) -> QtWidgets.QScrollArea:
    area = QtWidgets.QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.viewport().setAutoFillBackground(False)
    content.setAutoFillBackground(False)
    area.setWidget(content)
    return area


class MainWindow(QtWidgets.QMainWindow):
    """Two-page workbench: page 1 sets up the list, page 2 shows every result."""

    def __init__(self, controller: WorkbenchController | None = None) -> None:
        super().__init__()
        ensure_applied()
        self.controller = controller or WorkbenchController()
        self._worker: BackgroundTaskWorker | None = None
        self._last_dataset: Dataset | None = None
        self._last_result: ExperimentResult | None = None
        self._last_recommendation: RecommendationResult | None = None
        self._last_zoona: ZoonaStudy | None = None
        self._last_growth: GrowthStudy | None = None
        self._dataset_cache: tuple[tuple[Any, int, int], Dataset] | None = None
        self._operation_samples: dict[str, dict[str, list[int]]] = {}
        self._current_task: str = TASK_SORTING
        self._growth_metric = METRIC_TIME

        self.setWindowTitle(WINDOW_TITLE)
        self.resize(1360, 880)
        self.setMinimumSize(1120, 720)

        root = QtWidgets.QWidget()
        root_layout = QtWidgets.QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        self.setCentralWidget(root)

        self._build_header(root_layout)
        self.pages = QtWidgets.QStackedWidget()
        root_layout.addWidget(self.pages, 1)
        self._build_setup_page()
        self._build_results_page()

        self._set_page(PAGE_SETUP)
        self._refresh_algorithm_checklist()
        self._update_dataset_preview()

    # ------------------------------------------------------------------
    # Top bar with the two steps
    # ------------------------------------------------------------------
    def _build_header(self, parent_layout: QtWidgets.QVBoxLayout) -> None:
        bar = QtWidgets.QFrame()
        bar.setObjectName("TopBar")
        layout = QtWidgets.QHBoxLayout(bar)
        layout.setContentsMargins(PAGE_MARGIN, 10, PAGE_MARGIN, 10)
        layout.setSpacing(10)

        mark = QtWidgets.QLabel("AW")
        mark.setObjectName("BrandMark")
        mark.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(30, 30)
        titles = QtWidgets.QVBoxLayout()
        titles.setSpacing(0)
        brand = QtWidgets.QLabel("Algorithm Workbench")
        brand.setObjectName("Brand")
        caption = QtWidgets.QLabel("COME573  •  Group 1  •  sorting and searching")
        caption.setObjectName("BrandCaption")
        titles.addWidget(brand)
        titles.addWidget(caption)
        layout.addWidget(mark)
        layout.addLayout(titles)
        layout.addStretch(1)

        self.step_setup_btn = QtWidgets.QPushButton("1  ·  Set up")
        self.step_results_btn = QtWidgets.QPushButton("2  ·  Results")
        self.step_results_btn.setEnabled(False)
        self.step_results_btn.setToolTip("Run an analysis to open the results.")
        group = QtWidgets.QButtonGroup(self)
        group.setExclusive(True)
        for index, button in enumerate((self.step_setup_btn, self.step_results_btn)):
            button.setObjectName("Step")
            button.setCheckable(True)
            button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, page=index: self._set_page(page))
            group.addButton(button, index)
        arrow = QtWidgets.QLabel("→")
        arrow.setObjectName("StepArrow")
        layout.addWidget(self.step_setup_btn)
        layout.addWidget(arrow)
        layout.addWidget(self.step_results_btn)
        parent_layout.addWidget(bar)

    def _set_page(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        self.step_setup_btn.setChecked(index == PAGE_SETUP)
        self.step_results_btn.setChecked(index == PAGE_RESULTS)

    # ------------------------------------------------------------------
    # Page 1: set up
    # ------------------------------------------------------------------
    def _build_setup_page(self) -> None:
        page = QtWidgets.QWidget()
        outer = QtWidgets.QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        body = QtWidgets.QWidget()
        body_layout = QtWidgets.QVBoxLayout(body)
        body_layout.setContentsMargins(PAGE_MARGIN, PAGE_MARGIN, PAGE_MARGIN, PAGE_SPACING)
        body_layout.setSpacing(PAGE_SPACING)
        body_layout.addWidget(
            page_header(
                "Set up the analysis",
                "Choose the list to sort or search. Every chart and table opens on the next page.",
            )
        )

        columns = QtWidgets.QHBoxLayout()
        columns.setSpacing(PAGE_SPACING)
        columns.addWidget(self._build_setup_form(), 5)
        columns.addWidget(self._build_setup_side(), 4)
        body_layout.addLayout(columns, 1)
        outer.addWidget(body, 1)
        outer.addWidget(self._build_footer())
        self.pages.addWidget(page)

    def _build_setup_form(self) -> QtWidgets.QWidget:
        holder = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(PAGE_SPACING)

        # 1. Task
        task = Section("Task", "What the algorithms have to do.", step=1)
        self.btn_task_sort = QtWidgets.QPushButton("Sorting")
        self.btn_task_search = QtWidgets.QPushButton("Searching")
        task_row = QtWidgets.QHBoxLayout()
        task_row.setSpacing(14)
        task_row.addWidget(segmented(self.btn_task_sort, self.btn_task_search))
        self.task_caption = hint(TASK_CAPTIONS[TASK_SORTING])
        task_row.addWidget(self.task_caption, 1)
        self.btn_task_sort.setChecked(True)
        self.btn_task_sort.clicked.connect(lambda: self._on_task_changed(TASK_SORTING))
        self.btn_task_search.clicked.connect(lambda: self._on_task_changed(TASK_SEARCHING))
        task.add(task_row)

        self.target_row = QtWidgets.QWidget()
        target_layout = QtWidgets.QHBoxLayout(self.target_row)
        target_layout.setContentsMargins(0, 0, 0, 0)
        target_layout.setSpacing(10)
        self.target_label = field_label("Search for")
        self.target_combo = QtWidgets.QComboBox()
        for mode in SEARCH_TARGET_MODES:
            self.target_combo.addItem(f"{mode.title()} element", mode)
        self.target_combo.setCurrentIndex(self.target_combo.findData("middle"))
        self.target_combo.setToolTip("Which element of the list is the search target.")
        target_layout.addWidget(self.target_label)
        target_layout.addWidget(self.target_combo)
        target_layout.addStretch(1)
        self.target_row.setVisible(False)
        task.add(self.target_row)
        layout.addWidget(task)

        # 2. List size
        size = Section("List size", "How many elements the list has (n).", step=2)
        size_row = QtWidgets.QHBoxLayout()
        size_row.setSpacing(10)
        self.size_spin = QtWidgets.QSpinBox()
        self.size_spin.setObjectName("SizeInput")
        self.size_spin.setRange(2, 1_000_000)
        self.size_spin.setSingleStep(100)
        self.size_spin.setLocale(ENGLISH)
        self.size_spin.setGroupSeparatorShown(True)
        self.size_spin.setValue(DEFAULT_SIZE)
        self.size_spin.setFixedWidth(170)
        self.size_spin.setAccelerated(True)
        self.size_spin.valueChanged.connect(self._update_dataset_preview)
        unit = QtWidgets.QLabel("elements")
        unit.setObjectName("SizeUnit")
        size_row.addWidget(self.size_spin)
        size_row.addWidget(unit)
        size_row.addSpacing(8)
        self._preset_chips: list[QtWidgets.QPushButton] = []
        for preset in SIZE_PRESETS:
            chip = QtWidgets.QPushButton(f"{preset:,}")
            chip.setObjectName("Chip")
            chip.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda _=False, value=preset: self.size_spin.setValue(value))
            self._preset_chips.append(chip)
            size_row.addWidget(chip)
        size_row.addStretch(1)
        size.add(size_row)
        self.growth_hint = hint("")
        size.add(self.growth_hint)
        layout.addWidget(size)

        # 3. List order
        order = Section("List order", "How the values are arranged before the algorithms start.", step=3)
        self.dist_combo = ShapePicker(SHAPE_OPTIONS, columns=3)
        self.dist_combo.currentIndexChanged.connect(self._update_dataset_preview)
        order.add(self.dist_combo)
        layout.addWidget(order)

        # Measurement settings
        settings = Section(
            "Measurement",
            "1 warm-up, then 10 measured repetitions. A single run that would take longer than "
            "the time limit (10 seconds unless you change it) is estimated instead of run.",
        )
        settings.add(Disclosure("measurement settings", self._build_settings_panel()))
        layout.addWidget(settings)
        layout.addStretch(1)
        return _scroll(holder)

    def _build_settings_panel(self) -> QtWidgets.QWidget:
        panel = QtWidgets.QWidget()
        grid = QtWidgets.QGridLayout(panel)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)

        self.seed_spin = QtWidgets.QSpinBox()
        self.seed_spin.setRange(0, 999_999)
        self.seed_spin.setValue(573)
        self.seed_spin.setToolTip("The same seed always generates the same list.")
        self.seed_spin.valueChanged.connect(self._update_dataset_preview)
        self.warmup_spin = QtWidgets.QSpinBox()
        self.warmup_spin.setRange(0, 5)
        self.warmup_spin.setValue(1)
        self.warmup_spin.setToolTip("Unmeasured runs before timing starts.")
        self.reps_spin = QtWidgets.QSpinBox()
        self.reps_spin.setRange(1, 30)
        self.reps_spin.setValue(10)
        self.reps_spin.setToolTip("Measured runs per algorithm; each box plot shows these runs.")
        self.mem_combo = QtWidgets.QComboBox()
        self.mem_combo.addItem("Balanced", MEMORY_BALANCED)
        self.mem_combo.addItem("Prefer low memory", MEMORY_LOW)
        self.mem_combo.setToolTip("How strongly memory counts in the recommendation score.")
        self.max_range_spin = QtWidgets.QSpinBox()
        self.max_range_spin.setRange(10, 100_000_000)
        self.max_range_spin.setLocale(ENGLISH)
        self.max_range_spin.setGroupSeparatorShown(True)
        self.max_range_spin.setValue(KEY_RANGE_DEFAULT)
        self.max_range_spin.setToolTip(
            "Counting Sort is not run when the key range (max − min + 1) is larger than this."
        )
        self.limit_combo = QtWidgets.QComboBox()
        for label, seconds in TIME_LIMIT_OPTIONS:
            self.limit_combo.addItem(label, seconds)
        self.limit_combo.setCurrentIndex(self.limit_combo.findData(TIME_LIMIT_DEFAULT))
        self.limit_combo.setToolTip(
            "A run cannot be stopped once it has started. A run predicted to take longer than "
            "this is not started; the Big-O chart shows an estimate for it instead."
        )
        fields = (
            ("Seed", self.seed_spin),
            ("Warm-up runs", self.warmup_spin),
            ("Measured repetitions", self.reps_spin),
            ("Longest single run", self.limit_combo),
            ("Memory preference", self.mem_combo),
            ("Counting Sort key limit", self.max_range_spin),
        )
        for index, (label, widget) in enumerate(fields):
            row, column = divmod(index, 2)
            grid.addWidget(field_label(label), row, column * 2)
            grid.addWidget(widget, row, column * 2 + 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)

        self.stable_cb = QtWidgets.QCheckBox("Only stable sorting algorithms")
        self.stable_cb.setToolTip("A stable sort keeps equal keys in their original order.")
        self.include_sort_cb = QtWidgets.QCheckBox("Let Binary Search sort an unsorted list first")
        self.include_sort_cb.setChecked(True)
        self.include_sort_cb.setToolTip(
            "Binary Search needs sorted input. When checked, the sorting cost is measured with it."
        )
        grid.addWidget(self.stable_cb, 3, 0, 1, 2)
        grid.addWidget(self.include_sort_cb, 3, 2, 1, 2)
        return panel

    def _build_setup_side(self) -> QtWidgets.QWidget:
        holder = QtWidgets.QWidget()
        holder.setMinimumWidth(RIGHT_COLUMN_MINIMUM)
        layout = QtWidgets.QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(PAGE_SPACING)

        preview = Section("Preview of the list", "Each dot is one element: position across, value up.")
        self.preview_chart = ShapePreview()
        self.preview_chart.setMinimumHeight(150)
        preview.add(self.preview_chart, 1)
        pills = QtWidgets.QHBoxLayout()
        pills.setSpacing(6)
        self.pill_n = pill("n = –", "accent")
        self.pill_k = pill("key range –")
        self.pill_sort = pill("sorted –")
        self.pill_runs = pill("runs –")
        self.pill_k.setToolTip("Key range k = max − min + 1; it decides whether Counting Sort fits.")
        self.pill_sort.setToolTip("Share of neighbouring pairs that are already in order.")
        self.pill_runs.setToolTip("Number of ascending runs; TimSort merges these runs.")
        for label in (self.pill_n, self.pill_k, self.pill_sort, self.pill_runs):
            pills.addWidget(label)
        pills.addStretch(1)
        preview.add(pills)
        self.preview_sample_label = QtWidgets.QLabel("")
        self.preview_sample_label.setObjectName("Mono")
        self.preview_sample_label.setTextInteractionFlags(
            QtCore.Qt.TextInteractionFlag.TextSelectableByMouse
        )
        preview.add(self.preview_sample_label)
        self.zoona_preview_label = hint("")
        preview.add(self.zoona_preview_label)
        layout.addWidget(preview, 2)

        algorithms = Section("Algorithms", "The team's implementations that will be measured.", step=4)
        self.algo_count_label = QtWidgets.QLabel("")
        self.algo_count_label.setObjectName("Secondary")
        btn_all = QtWidgets.QPushButton("All")
        btn_all.setObjectName("Chip")
        btn_all.clicked.connect(self._select_all_algorithms)
        btn_fast = QtWidgets.QPushButton("Scalable only")
        btn_fast.setObjectName("Chip")
        btn_fast.setToolTip("Leaves out the O(n²) sorts, which become slow on long lists.")
        btn_fast.clicked.connect(self._select_scalable_algorithms)
        algorithms.add_header_widget(self.algo_count_label)
        algorithms.add_header_widget(btn_all)
        algorithms.add_header_widget(btn_fast)

        self.algo_list = QtWidgets.QTreeWidget()
        self.algo_list.setColumnCount(4)
        self.algo_list.setHeaderLabels(["Algorithm", "Class", "Average", "Extra space"])
        self.algo_list.setRootIsDecorated(False)
        self.algo_list.setUniformRowHeights(True)
        self.algo_list.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.algo_list.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        self.algo_list.setMinimumHeight(120)
        self.algo_list.header().setStretchLastSection(True)
        self.algo_list.itemChanged.connect(self._update_algorithm_count)
        algorithms.add(self.algo_list, 1)
        layout.addWidget(algorithms, 3)
        return holder

    def _build_footer(self) -> QtWidgets.QWidget:
        footer = QtWidgets.QFrame()
        footer.setObjectName("FooterBar")
        layout = QtWidgets.QHBoxLayout(footer)
        layout.setContentsMargins(PAGE_MARGIN, 10, PAGE_MARGIN, 12)
        layout.setSpacing(12)

        status = QtWidgets.QVBoxLayout()
        status.setSpacing(6)
        self.status_label = QtWidgets.QLabel("Ready. Choose a list and run the analysis.")
        self.status_label.setObjectName("Secondary")
        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        status.addWidget(self.status_label)
        status.addWidget(self.progress_bar)
        layout.addLayout(status, 1)

        self.view_last_btn = QtWidgets.QPushButton("Show last results")
        self.view_last_btn.setEnabled(False)
        self.view_last_btn.clicked.connect(lambda: self._set_page(PAGE_RESULTS))
        self.cancel_btn = QtWidgets.QPushButton("Cancel")
        self.cancel_btn.setObjectName("Danger")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel_run)
        self.run_btn = QtWidgets.QPushButton("Run analysis  →")
        self.run_btn.setObjectName("Hero")
        self.run_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.run_btn.clicked.connect(self._start_analysis)
        layout.addWidget(self.view_last_btn)
        layout.addWidget(self.cancel_btn)
        layout.addWidget(self.run_btn)
        return footer

    # ------------------------------------------------------------------
    # Page 2: results
    # ------------------------------------------------------------------
    def _build_results_page(self) -> None:
        page = QtWidgets.QWidget()
        outer = QtWidgets.QVBoxLayout(page)
        outer.setContentsMargins(PAGE_MARGIN, PAGE_MARGIN, PAGE_MARGIN, PAGE_MARGIN)
        outer.setSpacing(PAGE_SPACING)

        top = QtWidgets.QHBoxLayout()
        top.setSpacing(10)
        self.back_btn = QtWidgets.QPushButton("←  Set up")
        self.back_btn.clicked.connect(lambda: self._set_page(PAGE_SETUP))
        top.addWidget(self.back_btn, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.results_title = QtWidgets.QLabel("Results")
        self.results_title.setObjectName("PageTitle")
        top.addWidget(self.results_title)
        self.res_dataset_pill = pill("no run yet", "accent")
        self.res_status_pill = pill("")
        top.addWidget(self.res_dataset_pill, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.res_status_pill, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        top.addStretch(1)
        self.log_scale_cb = QtWidgets.QCheckBox("Logarithmic axes")
        self.log_scale_cb.setChecked(False)
        self.log_scale_cb.setToolTip(
            "Log axes keep fast and slow algorithms readable on one chart. "
            "On log-log axes a power law is a straight line."
        )
        self.log_scale_cb.toggled.connect(self._refresh_all_charts)
        top.addWidget(self.log_scale_cb)
        outer.addLayout(top)

        tiles = QtWidgets.QHBoxLayout()
        tiles.setSpacing(PAGE_SPACING - 2)
        self.kpi_recommended = StatTile("Recommended")
        self.kpi_recommended.setProperty("accent", "true")
        self.kpi_fastest = StatTile("Fastest measured")
        self.kpi_memory = StatTile("Lowest peak memory")
        self.kpi_quality = StatTile("Correctness and stability")
        for tile in (self.kpi_recommended, self.kpi_fastest, self.kpi_memory, self.kpi_quality):
            tiles.addWidget(tile, 1)
        outer.addLayout(tiles)

        self.result_tabs = QtWidgets.QTabWidget()
        self.result_tabs.setDocumentMode(False)
        outer.addWidget(self.result_tabs, 1)
        self._build_growth_tab()
        self._build_performance_tab()
        self._build_zoona_tab()
        self._build_table_tab()
        self.pages.addWidget(page)

    def _tab_container(self) -> tuple[QtWidgets.QWidget, QtWidgets.QVBoxLayout]:
        container = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(container)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(PAGE_SPACING - 2)
        return container, layout

    def _build_growth_tab(self) -> None:
        container, layout = self._tab_container()

        controls = QtWidgets.QHBoxLayout()
        controls.setSpacing(10)
        controls.addWidget(field_label("Measure"))
        self._growth_buttons: dict[str, QtWidgets.QPushButton] = {}
        buttons = []
        for key, label in GROWTH_METRICS:
            button = QtWidgets.QPushButton(label)
            button.clicked.connect(lambda _=False, metric=key: self._set_growth_metric(metric))
            self._growth_buttons[key] = button
            buttons.append(button)
        controls.addWidget(segmented(*buttons))
        self._growth_buttons[METRIC_TIME].setChecked(True)
        self.growth_caption = hint("")
        controls.addWidget(self.growth_caption, 1)
        layout.addLayout(controls)

        charts = QtWidgets.QHBoxLayout()
        charts.setSpacing(PAGE_SPACING - 2)
        self.chart_growth = LineChart()
        self.chart_theory = LineChart()
        self.chart_growth.setMinimumHeight(400)
        self.chart_theory.setMinimumHeight(400)
        charts.addWidget(chart_card(self.chart_growth), 3)
        charts.addWidget(chart_card(self.chart_theory), 2)
        layout.addLayout(charts)
        self.growth_notes = hint("")
        self.growth_notes.setVisible(False)
        layout.addWidget(self.growth_notes)

        check = Section(
            "Growth check",
            "What doubling the list to your size really cost, next to what the Big-O class predicts "
            "(≈ marks an estimate).",
        )
        self.growth_table = make_table(GROWTH_HEADERS, tooltips=GROWTH_TOOLTIPS)
        self.growth_table.setMinimumHeight(220)
        check.add(self.growth_table)
        layout.addWidget(check)
        layout.addStretch(1)
        self.result_tabs.addTab(_scroll(container), "Big-O complexity")
        self.result_tabs.setTabToolTip(0, "How each algorithm grows with the list size (line plots).")

    def _build_performance_tab(self) -> None:
        container, layout = self._tab_container()
        controls = QtWidgets.QHBoxLayout()
        controls.setSpacing(10)
        controls.addWidget(field_label("Scale"))
        self.box_spread_btn = QtWidgets.QPushButton("Spread of each algorithm")
        self.box_shared_btn = QtWidgets.QPushButton("Shared axis")
        self.box_spread_btn.setToolTip(
            "Every row is drawn relative to its own median, so each box is large enough to read."
        )
        self.box_shared_btn.setToolTip(
            "All rows share one axis in real units, which compares the algorithms with each other."
        )
        controls.addWidget(segmented(self.box_spread_btn, self.box_shared_btn))
        self.box_spread_btn.setChecked(True)
        self.box_spread_btn.clicked.connect(self._refresh_box_plots)
        self.box_shared_btn.clicked.connect(self._refresh_box_plots)
        self.performance_caption = hint(
            "Box = middle half of the samples (Q1 to Q3), dark line = median, whiskers = furthest "
            "sample within 1.5 × IQR, circles = samples beyond. Rows run from the lowest median; "
            "the median is printed on the right."
        )
        controls.addWidget(self.performance_caption, 1)
        layout.addLayout(controls)

        grid = QtWidgets.QGridLayout()
        grid.setSpacing(PAGE_SPACING - 2)
        self.chart_elapsed = BoxPlotChart()
        self.chart_comparisons = BoxPlotChart()
        self.chart_movements = BoxPlotChart()
        self.chart_memory = BoxPlotChart()
        grid.addWidget(chart_card(self.chart_elapsed), 0, 0)
        grid.addWidget(chart_card(self.chart_comparisons), 0, 1)
        grid.addWidget(chart_card(self.chart_movements), 1, 0)
        grid.addWidget(chart_card(self.chart_memory), 1, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)

        self.chart_quality = QualityMatrix()
        layout.addWidget(chart_card(self.chart_quality))
        layout.addStretch(1)
        self.result_tabs.addTab(_scroll(container), "Performance")
        self.result_tabs.setTabToolTip(
            1, "Elapsed time, comparisons, data movement and memory as box plots, plus verification."
        )

    def _build_zoona_tab(self) -> None:
        container, layout = self._tab_container()

        top = QtWidgets.QHBoxLayout()
        top.setSpacing(PAGE_SPACING - 2)
        methods = Section(
            "Zoona's methods",
            "Zoona's benchmarking methods, called for every selected algorithm on your list, "
            "and her rule-based recommendation.",
        )
        self.zoona_summary_box = styled_browser("Run an analysis to call Zoona's methods.")
        self.zoona_summary_box.setMinimumHeight(235)
        methods.add(self.zoona_summary_box, 1)
        top.addWidget(methods, 1)

        weighted = Section(
            "Weighted recommendation",
            "The transparent score of Section 3.6, shown next to Zoona's rule for comparison.",
        )
        self.rec_explanation_box = styled_browser("Run an analysis to see the recommendation.")
        self.rec_explanation_box.setMinimumHeight(120)
        weighted.add(self.rec_explanation_box, 1)
        self.ranking_table = make_table(RANKING_HEADERS, sortable=False)
        self.ranking_table.setMinimumHeight(150)
        ranking_header = self.ranking_table.horizontalHeader()
        ranking_header.setStretchLastSection(False)
        ranking_header.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        ranking_header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        weighted.add(self.ranking_table, 1)
        top.addWidget(weighted, 1)
        layout.addLayout(top)

        charts = QtWidgets.QHBoxLayout()
        charts.setSpacing(PAGE_SPACING - 2)
        compare = QtWidgets.QFrame()
        compare.setObjectName("ChartCard")
        compare_layout = QtWidgets.QVBoxLayout(compare)
        compare_layout.setContentsMargins(3, 10, 3, 3)
        compare_layout.setSpacing(0)
        picker = QtWidgets.QHBoxLayout()
        picker.setContentsMargins(11, 0, 11, 0)
        picker.setSpacing(8)
        picker.addWidget(field_label("List"))
        self.zoona_dataset_combo = QtWidgets.QComboBox()
        self.zoona_dataset_combo.setToolTip(
            "Your list, or one of the four fixed test lists of Zoona's suite."
        )
        self.zoona_dataset_combo.currentIndexChanged.connect(self._refresh_zoona_compare)
        picker.addWidget(self.zoona_dataset_combo)
        picker.addStretch(1)
        compare_layout.addLayout(picker)
        self.chart_zoona_compare = RankedBarChart()
        compare_layout.addWidget(self.chart_zoona_compare, 1)
        self.chart_zoona_range = LineChart()
        self.chart_zoona_range.setMinimumHeight(320)
        charts.addWidget(compare, 1)
        charts.addWidget(chart_card(self.chart_zoona_range), 1)
        layout.addLayout(charts)

        doubling = Section(
            "Zoona.benchmark() and Zoona.doubling_check()",
            "Every algorithm on your list: its median time and peak memory, then how many times "
            "slower the full list is than half of it, next to what its Big-O class predicts.",
        )
        self.zoona_doubling_table = make_table(ZOONA_ALGORITHM_HEADERS, tooltips=ZOONA_ALGORITHM_TOOLTIPS)
        doubling_header = self.zoona_doubling_table.horizontalHeader()
        doubling_header.setStretchLastSection(False)
        doubling_header.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        doubling_header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        doubling.add(self.zoona_doubling_table)
        layout.addWidget(doubling)

        evaluation = Section(
            "Zoona.recommender_eval()",
            "For your list and each of Zoona's test lists: what her rule recommends and which "
            "selected algorithm was really fastest.",
        )
        self.held_out_btn = QtWidgets.QPushButton("Run held-out evaluation")
        self.held_out_btn.setToolTip(
            "Acceptance test AT-10: scores the weighted recommendation on lists it has not seen. "
            "Takes a few seconds."
        )
        self.held_out_btn.clicked.connect(self._run_held_out_eval)
        evaluation.add_header_widget(self.held_out_btn)
        self.zoona_eval_table = make_table(ZOONA_EVAL_HEADERS, sortable=False)
        evaluation.add(self.zoona_eval_table)
        self.held_out_label = hint("")
        self.held_out_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        evaluation.add(self.held_out_label)
        layout.addWidget(evaluation)
        layout.addStretch(1)
        for table in (self.zoona_doubling_table, self.zoona_eval_table):
            _fit_rows(table)
        self.result_tabs.addTab(_scroll(container), "Zoona's methods")
        self.result_tabs.setTabToolTip(
            2, "Zoona's comparison, doubling check, range sensitivity and rule-based recommender."
        )

    def _build_table_tab(self) -> None:
        container, layout = self._tab_container()
        layout.addWidget(
            hint(
                "Theoretical Big-O next to every measured value for the chosen list. "
                "Click a column header to sort."
            )
        )
        self.bigo_table = make_table(METRIC_HEADERS, tooltips=METRIC_TOOLTIPS)
        layout.addWidget(self.bigo_table, 1)
        self.result_tabs.addTab(container, "All metrics")
        self.result_tabs.setTabToolTip(3, "One row per algorithm with every theoretical and measured value.")

    # ------------------------------------------------------------------
    # Page 1 logic
    # ------------------------------------------------------------------
    def _on_task_changed(self, task: str) -> None:
        self._current_task = task
        self.target_row.setVisible(task == TASK_SEARCHING)
        self.task_caption.setText(TASK_CAPTIONS[task])
        self._refresh_algorithm_checklist()

    def _refresh_algorithm_checklist(self) -> None:
        self.algo_list.blockSignals(True)
        self.algo_list.clear()
        for spec in self.controller.registry.for_task(self._current_task):
            item = QtWidgets.QTreeWidgetItem(
                [
                    spec.name,
                    spec.owner_class,
                    pretty_complexity(spec.average_time),
                    pretty_complexity(spec.auxiliary_space),
                ]
            )
            item.setData(0, QtCore.Qt.ItemDataRole.UserRole, spec.key)
            item.setFlags(
                QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(0, QtCore.Qt.CheckState.Checked)
            item.setToolTip(0, f"{spec.name} · {spec.owner}\n{spec.key_condition}")
            for column in (2, 3):
                item.setToolTip(column, item.text(column))
            self.algo_list.addTopLevelItem(item)
        self.algo_list.blockSignals(False)
        for column in range(3):
            self.algo_list.resizeColumnToContents(column)
            self.algo_list.setColumnWidth(
                column, min(ALGORITHM_COLUMN_LIMIT, self.algo_list.columnWidth(column) + 14)
            )
        self._update_algorithm_count()

    def _algorithm_items(self) -> list[QtWidgets.QTreeWidgetItem]:
        return [self.algo_list.topLevelItem(i) for i in range(self.algo_list.topLevelItemCount())]

    def _selected_algorithm_keys(self) -> list[str]:
        return [
            item.data(0, QtCore.Qt.ItemDataRole.UserRole)
            for item in self._algorithm_items()
            if item.checkState(0) == QtCore.Qt.CheckState.Checked
        ]

    def _update_algorithm_count(self, *_: object) -> None:
        total = self.algo_list.topLevelItemCount()
        self.algo_count_label.setText(f"{len(self._selected_algorithm_keys())} of {total} selected")

    def _select_all_algorithms(self) -> None:
        for item in self._algorithm_items():
            item.setCheckState(0, QtCore.Qt.CheckState.Checked)

    def _select_scalable_algorithms(self) -> None:
        for item in self._algorithm_items():
            spec = self.controller.registry.get(item.data(0, QtCore.Qt.ItemDataRole.UserRole))
            item.setCheckState(
                0,
                QtCore.Qt.CheckState.Checked if spec.scalable else QtCore.Qt.CheckState.Unchecked,
            )

    def _build_current_dataset(self) -> Dataset:
        key = (self.dist_combo.currentData(), self.size_spin.value(), self.seed_spin.value())
        if self._dataset_cache is None or self._dataset_cache[0] != key:
            self._dataset_cache = (key, generate_dataset(key[0], key[1], seed=key[2]))
        return self._dataset_cache[1]

    def _update_dataset_preview(self, *_: object) -> None:
        try:
            dataset = self._build_current_dataset()
        except Exception as exc:
            self.status_label.setText(f"The list could not be generated: {exc}")
            return
        features = dataset.features
        set_pill(self.pill_n, f"n = {features.size:,}", "accent")
        set_pill(
            self.pill_k,
            f"key range {features.key_range:,}" if features.key_range is not None else "key range n/a",
        )
        set_pill(self.pill_sort, f"{features.sortedness_ratio:.0%} in order")
        set_pill(
            self.pill_runs,
            f"{features.run_count:,} run{'' if features.run_count == 1 else 's'}",
        )

        self.preview_chart.set_values(
            dataset.values,
            f"{self.dist_combo.currentText()} list",
            f"{features.size:,} elements  •  seed {self.seed_spin.value()}",
        )

        head = ", ".join(str(value) for value in dataset.values[:SAMPLE_PREVIEW_COUNT])
        more = ", …" if len(dataset.values) > SAMPLE_PREVIEW_COUNT else ""
        self.preview_sample_label.setText(f"[{head}{more}]")
        self.preview_sample_label.setToolTip(
            f"Profile {dataset.dataset_id}\nSHA-256 {dataset.profile.content_hash[:16]}…"
        )
        if features.is_all_int and features.key_range is not None:
            rule_choice = self.controller.zoona.recommend(features.size, features.key_range)
            self.zoona_preview_label.setText(
                f"Zoona's rule for this list: recommend(n = {features.size:,}, "
                f"k = {features.key_range:,}) → “{rule_choice}”"
            )
        else:
            self.zoona_preview_label.setText("Zoona's rule needs integer keys; this list has other values.")

        sizes = growth_sizes(dataset.size)
        if len(sizes) > 4:
            ladder = f"{sizes[0]:,}  ·  {sizes[1]:,}  ·  …  ·  {sizes[-1]:,}"
        else:
            ladder = "  ·  ".join(f"{size:,}" for size in sizes)
        message = f"Nothing larger than this is measured. The Big-O chart uses {len(sizes)} sizes up to it: {ladder}."
        if dataset.size >= LONG_RUN_SIZE:
            message += " A list this long takes several minutes to analyse."
        self.growth_hint.setText(message)

    def _start_analysis(self) -> None:
        selected = self._selected_algorithm_keys()
        if not selected:
            QtWidgets.QMessageBox.warning(
                self, "No algorithm selected", "Select at least one algorithm to measure."
            )
            return
        dataset = self._build_current_dataset()
        request = AnalysisRequest(
            task=self._current_task,
            dataset=dataset,
            distribution=self.dist_combo.currentData(),
            seed=self.seed_spin.value(),
            algorithm_keys=tuple(selected),
            target_mode=self.target_combo.currentData(),
            config=ExperimentConfig(
                warmup_runs=self.warmup_spin.value(),
                repetitions=self.reps_spin.value(),
                order_seed=self.seed_spin.value(),
            ),
            constraints=Constraints(
                require_stable=self.stable_cb.isChecked(),
                memory_preference=self.mem_combo.currentData(),
                include_sorting_cost=self.include_sort_cb.isChecked(),
                max_key_range=self.max_range_spin.value(),
            ),
            time_limit_seconds=self.limit_combo.currentData(),
        )
        controller = self.controller

        def job(on_progress: Callable[[int, int, str], None], should_cancel: Callable[[], bool]):
            return run_analysis(controller, request, on_progress, should_cancel)

        self.run_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.progress_bar.setValue(0)
        self.status_label.setText("Starting the benchmark…")
        self._worker = BackgroundTaskWorker(job, self)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _cancel_run(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.request_cancel()
            self.cancel_btn.setEnabled(False)
            self.status_label.setText("Cancelling: the finished runs are kept and marked incomplete…")

    def _on_progress(self, done: int, total: int, msg: str) -> None:
        if total > 0:
            self.progress_bar.setMaximum(total)
            self.progress_bar.setValue(min(done, total))
            self.status_label.setText(f"{min(done, total) / total:.0%}  •  {msg}")
        else:
            self.status_label.setText(msg)

    def _on_failed(self, err: str) -> None:
        self.run_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.status_label.setText(f"The analysis stopped with an error: {err}")
        QtWidgets.QMessageBox.critical(self, "The analysis stopped", err)

    def _on_finished(self, payload: dict[str, Any]) -> None:
        self.run_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.view_last_btn.setEnabled(True)
        self.step_results_btn.setEnabled(True)
        self.step_results_btn.setToolTip("")

        self._last_dataset = payload["dataset"]
        workflow = payload["workflow"]
        self._last_result = workflow["experiment"]
        recommendations = workflow["recommendations"]
        self._last_recommendation = recommendations[0] if recommendations else None
        self._last_zoona = payload.get("zoona")
        if self._last_zoona is None and payload.get("zoona_suite") is not None:
            self._last_zoona = zoona_study_from_suite(payload["zoona_suite"])
        self._last_growth = payload.get("growth")
        self._operation_samples = payload.get("operation_samples") or {}

        assert self._last_result is not None
        result = self._last_result
        self.progress_bar.setValue(self.progress_bar.maximum())
        self.status_label.setText(
            f"Finished ({result.status}): {result.completed_runs} of {result.planned_runs} measured runs."
        )
        self._populate_results_dashboard()
        self._set_page(PAGE_RESULTS)

    # ------------------------------------------------------------------
    # Results: shared helpers
    # ------------------------------------------------------------------
    def _main_aggregates(self) -> list[AggregateRecord]:
        if self._last_result is None:
            return []
        return list(self._last_result.aggregates)

    def _row_label(self, aggregate: AggregateRecord, aggregates: Sequence[AggregateRecord]) -> str:
        repeated = sum(1 for other in aggregates if other.algorithm == aggregate.algorithm) > 1
        name = aggregate.algorithm_name
        if aggregate.variant == VARIANT_WITH_SORTING_COST:
            name += " + sort"
        if repeated and aggregate.target_mode:
            return f"{name} ({aggregate.target_mode})"
        return name

    def _class_of(self, algorithm: str) -> GrowthClass:
        return growth_class(self.controller.registry.get(algorithm))

    def _legend(self, aggregates: Sequence[AggregateRecord]) -> list[LegendEntry]:
        classes = {self._class_of(aggregate.algorithm) for aggregate in aggregates}
        return [
            LegendEntry(cls.slot, cls.label) for cls in sorted(classes, key=lambda cls: cls.order)
        ]

    def _status_note(self, aggregate: AggregateRecord) -> str:
        if aggregate.reason:
            return aggregate.reason.replace(
                " (or include_sorting_cost=True)",
                "; tick “Let Binary Search sort an unsorted list first” to include it",
            )
        return aggregate.status.replace("_", " ")

    # ------------------------------------------------------------------
    # Results: population
    # ------------------------------------------------------------------
    def _populate_results_dashboard(self) -> None:
        if self._last_result is None or self._last_dataset is None:
            return
        result = self._last_result
        dataset = self._last_dataset
        recommendation = self._last_recommendation
        registry = self.controller.registry

        self.results_title.setText(f"Results · {result.task}")
        set_pill(
            self.res_dataset_pill,
            f"{dataset.profile.generator_name.replace('_', ' ')}  •  n = {dataset.size:,}  •  "
            f"{dataset.features.sortedness_ratio:.0%} in order",
            "accent",
        )
        complete = result.status == "complete"
        set_pill(
            self.res_status_pill,
            f"{'✓' if complete else '▲'} {result.status}  •  {len(result.raw_runs)} measured runs",
            "good" if complete else "warning",
        )
        self.res_status_pill.setToolTip(result.status_detail)

        if recommendation and recommendation.recommended:
            spec = registry.get(recommendation.recommended)
            caption = (
                f"{spec.owner_class}  •  {pretty_complexity(spec.average_time)}  •  "
                f"{recommendation.confidence} confidence"
            )
            if recommendation.zoona_rule_suggestion:
                caption += f"  •  Zoona's rule: “{recommendation.zoona_rule_suggestion}”"
            self.kpi_recommended.set_value(recommendation.recommended_name, caption)
        else:
            self.kpi_recommended.set_value("None", "No algorithm is eligible under these settings.")

        valid = [a for a in result.aggregates if a.status == RUN_OK and a.median_time_ns is not None]
        if valid:
            fastest = min(valid, key=lambda a: a.median_time_ns or float("inf"))
            spec = registry.get(fastest.algorithm)
            self.kpi_fastest.set_value(
                fastest.algorithm_name,
                f"{_time_text(fastest.median_time_ns)} median  •  {spec.owner_class}  •  "
                f"{pretty_complexity(spec.average_time)}",
            )
        else:
            self.kpi_fastest.set_value("–", "No timed run finished.")

        with_memory = [a for a in valid if a.median_memory_bytes is not None]
        if with_memory:
            leanest = min(with_memory, key=lambda a: a.median_memory_bytes or float("inf"))
            spec = registry.get(leanest.algorithm)
            self.kpi_memory.set_value(
                leanest.algorithm_name,
                f"{_bytes_text(leanest.median_memory_bytes)} peak  •  extra space "
                f"{pretty_complexity(spec.auxiliary_space)}",
            )
        else:
            self.kpi_memory.set_value("–", "Memory was not traced.")

        passed = sum(1 for a in result.aggregates if a.status == RUN_OK and a.failed_runs == 0)
        stable = sum(1 for s in result.stability_checks.values() if s.empirically_stable is True)
        caption = f"{len(result.defects)} defects"
        if result.task == TASK_SORTING:
            caption += f"  •  {stable} sorts passed the stability test"
        self.kpi_quality.set_value(f"{passed} of {len(result.aggregates)} verified", caption)

        self._refresh_all_charts()
        self._populate_bigo_table()
        self._populate_zoona_panel()

    def _refresh_all_charts(self, *_: object) -> None:
        if self._last_result is None:
            return
        self._refresh_box_plots()
        self._refresh_quality()
        self._refresh_growth()
        self._refresh_zoona_compare()
        self._refresh_zoona_range()

    def _box_items(self, metric: str) -> list[BoxItem]:
        assert self._last_result is not None
        result = self._last_result
        aggregates = self._main_aggregates()
        items: list[BoxItem] = []
        for aggregate in aggregates:
            runs = [
                run
                for run in result.raw_runs
                if run.algorithm == aggregate.algorithm
                and run.dataset_id == aggregate.dataset_id
                and run.target_mode == aggregate.target_mode
                and run.verified
            ]
            if metric == METRIC_TIME:
                values = [run.elapsed_ns for run in runs if run.elapsed_ns is not None]
            elif metric == METRIC_MEMORY:
                values = [run.peak_memory_bytes for run in runs if run.peak_memory_bytes is not None]
            else:
                attribute = "comparisons" if metric == METRIC_COMPARISONS else "data_movements"
                values = list(self._operation_samples.get(aggregate.algorithm, {}).get(metric, ()))
                if not values:
                    values = [
                        getattr(run, attribute) for run in runs if getattr(run, attribute) is not None
                    ]
            spec = self.controller.registry.get(aggregate.algorithm)
            detail = f"{spec.owner_class}  •  average {pretty_complexity(spec.average_time)}"
            if metric == METRIC_MOVEMENTS and aggregate.movement_definition:
                detail += f"\nCounts: {aggregate.movement_definition}"
            items.append(
                BoxItem(
                    key=f"{aggregate.algorithm}:{aggregate.target_mode}",
                    label=self._row_label(aggregate, aggregates),
                    values=tuple(float(value) for value in values),
                    slot=growth_class(spec).slot,
                    note=self._status_note(aggregate) if not values else "",
                    detail=detail,
                )
            )

        def rank(item: BoxItem) -> tuple[int, float]:
            stats = box_stats(item.values)
            return (0, stats.median) if stats is not None else (1, 0.0)

        return sorted(items, key=rank)

    def _sample_note(self, metric: str) -> str:
        counts = [
            len(entry.get(metric, ())) for entry in self._operation_samples.values() if entry.get(metric)
        ]
        lists = max(counts, default=1)
        if lists > 1:
            return f"Counted on up to {lists} lists of this type with different seeds"
        dataset = self._last_dataset
        if dataset is not None and dataset.profile.generator_name in SEED_INDEPENDENT:
            return "Counted once: this list is identical for every seed, so there is no spread"
        return "Counted once on this list; the count is the same in every repetition"

    def _refresh_box_plots(self, *_: object) -> None:
        if self._last_result is None:
            return
        result = self._last_result
        log_scale = self.log_scale_cb.isChecked()
        relative = self.box_spread_btn.isChecked()
        legend = self._legend(self._main_aggregates())
        repetitions = result.config.repetitions
        self.chart_elapsed.set_data(
            "Elapsed time",
            f"{repetitions} measured repetitions of each algorithm on the same list",
            self._box_items(METRIC_TIME),
            UNIT_TIME,
            METRIC_AXIS[METRIC_TIME],
            log_scale,
            legend,
            relative,
        )
        self.chart_comparisons.set_data(
            "Key comparisons",
            self._sample_note(METRIC_COMPARISONS),
            self._box_items(METRIC_COMPARISONS),
            UNIT_COUNT,
            METRIC_AXIS[METRIC_COMPARISONS],
            log_scale,
            legend,
            relative,
        )
        self.chart_movements.set_data(
            "Data movement",
            self._sample_note(METRIC_MOVEMENTS),
            self._box_items(METRIC_MOVEMENTS),
            UNIT_COUNT,
            METRIC_AXIS[METRIC_MOVEMENTS],
            log_scale,
            legend,
            relative,
        )
        self.chart_memory.set_data(
            "Peak memory",
            f"tracemalloc peak in each of the {repetitions} repetitions",
            self._box_items(METRIC_MEMORY),
            UNIT_BYTES,
            METRIC_AXIS[METRIC_MEMORY],
            log_scale,
            legend,
            relative,
        )

    def _correctness(self, aggregate: AggregateRecord) -> tuple[str, str]:
        if aggregate.status == RUN_OK and aggregate.failed_runs == 0:
            return "good", "Correct"
        if aggregate.status == RUN_INELIGIBLE:
            return "neutral", "Not eligible"
        if aggregate.status == RUN_SKIPPED:
            return "neutral", "Skipped"
        if aggregate.status == RUN_FAILED_VERIFICATION or aggregate.failed_runs > 0:
            return "critical", "Wrong output"
        return "serious", aggregate.status.replace("_", " ").capitalize()

    def _stability(self, algorithm: str) -> tuple[str, str, str]:
        assert self._last_result is not None
        spec = self.controller.registry.get(algorithm)
        check = self._last_result.stability_checks.get(algorithm)
        if spec.stable is None:
            return "n/a", "neutral", "Not a sort"
        declared = "Stable" if spec.stable else "Unstable"
        if check is None or not check.checked or check.empirically_stable is None:
            return declared, "neutral", "Not tested"
        if check.empirically_stable:
            return declared, "good", "Kept equal keys in order"
        if spec.stable:
            return declared, "critical", "Reordered equal keys"
        return declared, "neutral", "Reorders equal keys, as declared"

    def _refresh_quality(self) -> None:
        aggregates = self._main_aggregates()
        items: list[QualityItem] = []
        for aggregate in aggregates:
            spec = self.controller.registry.get(aggregate.algorithm)
            level, correctness = self._correctness(aggregate)
            declared, stability_level, stability = self._stability(aggregate.algorithm)
            items.append(
                QualityItem(
                    key=f"{aggregate.algorithm}:{aggregate.target_mode}",
                    algorithm=self._row_label(aggregate, aggregates),
                    owner=spec.owner_class,
                    level=level,
                    correctness=correctness,
                    verified_runs=aggregate.valid_runs,
                    total_runs=aggregate.valid_runs + aggregate.failed_runs,
                    declared=declared,
                    stability_level=stability_level,
                    stability=stability,
                    note=self._status_note(aggregate) if aggregate.reason else "",
                )
            )
        self.chart_quality.set_items(items)

    # ------------------------------------------------------------------
    # Results: Big-O growth
    # ------------------------------------------------------------------
    def _set_growth_metric(self, metric: str) -> None:
        self._growth_metric = metric
        self._refresh_growth()

    def _metric_value(self, aggregate: AggregateRecord, metric: str) -> float | None:
        if aggregate.status != RUN_OK:
            return None
        if metric == METRIC_TIME:
            return aggregate.median_time_ns
        if metric == METRIC_COMPARISONS:
            return aggregate.median_comparisons
        return aggregate.median_data_movements

    def _growth_points(self, metric: str) -> dict[str, list[GrowthPoint]]:
        study = self._last_growth
        if study is not None:
            return {algorithm: study.points(algorithm, metric) for algorithm in study.series}
        points: dict[str, list[GrowthPoint]] = {}
        for aggregate in self._main_aggregates():
            value = self._metric_value(aggregate, metric)
            if value is not None and aggregate.algorithm not in points:
                points[aggregate.algorithm] = [GrowthPoint(aggregate.size, float(value))]
        return points

    def _growth_order(self) -> list[str]:
        order = [aggregate.algorithm for aggregate in self._main_aggregates()]
        if self._last_growth is not None:
            order = list(self._last_growth.series) + order
        return list(dict.fromkeys(order))

    def _growth_label(self, algorithm: str) -> str:
        name = self.controller.registry.get(algorithm).name
        study = self._last_growth
        entry = study.series.get(algorithm) if study is not None else None
        if entry is not None and entry.variant == VARIANT_WITH_SORTING_COST:
            name += " + sort"
        return name

    def _refresh_growth(self) -> None:
        if self._last_result is None or self._last_dataset is None:
            return
        metric = self._growth_metric
        log_axes = self.log_scale_cb.isChecked()
        registry = self.controller.registry
        study = self._last_growth
        points = self._growth_points(metric)
        order = self._growth_order()
        sizes = (
            list(study.sizes)
            if study is not None
            else sorted({point.size for series in points.values() for point in series})
        )

        markers_used: dict[str, int] = {}
        series: list[LineSeries] = []
        for algorithm in order:
            cls = growth_class(registry.get(algorithm))
            index = markers_used.get(cls.key, 0)
            markers_used[cls.key] = index + 1
            drawn = points.get(algorithm, [])
            if not drawn:
                continue
            series.append(
                LineSeries(
                    key=algorithm,
                    label=self._growth_label(algorithm),
                    slot=cls.slot,
                    marker=MARKERS[index % len(MARKERS)],
                    points=tuple(
                        LinePoint(float(point.size), point.value, point.estimated) for point in drawn
                    ),
                )
            )

        metric_label = dict(GROWTH_METRICS)[metric].lower()
        self.chart_growth._empty_text = "Nothing was measured for this metric."
        self.chart_growth.set_data(
            f"Measured growth: {metric_label} against list size",
            "One line per algorithm; colour is the Big-O class, the marker tells lines of one class apart",
            series,
            METRIC_UNITS[metric],
            METRIC_AXIS[metric] if metric != METRIC_TIME else "Median time",
            "List size n",
            log_axes,
            log_axes,
            x_ticks=[float(size) for size in sizes],
        )
        self._refresh_theory(log_axes, sizes[-1] if sizes else self._last_dataset.size)
        self._refresh_growth_notes(points, order, sizes)
        self._populate_growth_table(points, order, sizes, metric)

    def _refresh_theory(self, log_axes: bool, largest: int) -> None:
        largest = max(THEORY_MINIMUM_N, largest)
        cap = float(largest) ** 2
        start = 2.0 if log_axes else 1.0
        if log_axes:
            ratio = (largest / start) ** (1 / (THEORY_SAMPLES - 1))
            xs = [start * ratio**index for index in range(THEORY_SAMPLES - 1)] + [float(largest)]
        else:
            step = (largest - start) / (THEORY_SAMPLES - 1)
            xs = [start + step * index for index in range(THEORY_SAMPLES - 1)] + [float(largest)]
        theory: list[LineSeries] = []
        leaves_at = float(largest)
        for cls in THEORY_CLASSES:
            curve: list[LinePoint] = []
            for x in xs:
                if class_cost(cls, x) > cap:
                    low, high = (curve[-1].x if curve else start), x
                    for _ in range(50):
                        middle = (low + high) / 2
                        if class_cost(cls, middle) > cap:
                            high = middle
                        else:
                            low = middle
                    curve.append(LinePoint(high, cap))
                    if cls is THEORY_CLASSES[-1]:
                        leaves_at = high
                    break
                curve.append(LinePoint(x, class_cost(cls, x)))
            theory.append(
                LineSeries(
                    key=cls.key,
                    label=cls.short,
                    slot=cls.slot,
                    marker=MARKER_CIRCLE,
                    points=tuple(curve),
                    markers=False,
                )
            )
        if log_axes:
            ticks = [2.0] + [10.0**power for power in range(1, 7) if 10.0**power < largest] + [float(largest)]
        else:
            ticks = [1.0] + [largest * share / 5 for share in range(1, 6)]
        self.chart_theory.set_data(
            "Theoretical Big-O curves",
            f"Same n as the measurement; cut at n² = {cap:,.0f}, O(2ⁿ) leaves at n ≈ {leaves_at:.0f}",
            theory,
            UNIT_COUNT,
            "Operations",
            "List size n",
            log_axes,
            log_axes,
            x_ticks=ticks,
            end_names=True,
        )

    def _refresh_growth_notes(
        self, points: dict[str, list[GrowthPoint]], order: Sequence[str], sizes: Sequence[int]
    ) -> None:
        study = self._last_growth
        if study is None or len(sizes) < 2:
            self.growth_caption.setText("Only the chosen list was measured in this run.")
            self.growth_notes.setVisible(False)
            return
        if len(sizes) > 4:
            ladder = f"{sizes[0]:,}, {sizes[1]:,}, …, {sizes[-1]:,}"
        else:
            ladder = ", ".join(f"{size:,}" for size in sizes)
        caption = (
            f"Every selected algorithm on {len(sizes)} evenly spaced list sizes up to yours: n = {ladder}. "
            "Tick “Logarithmic axes” to pull the fast algorithms apart."
        )
        estimated: list[str] = []
        stopped: list[str] = []
        for algorithm in order:
            entry = study.series.get(algorithm)
            if entry is None:
                continue
            first = next((point for point in entry.points[METRIC_TIME] if point.estimated), None)
            if first is not None:
                estimated.append(
                    f"{self._growth_label(algorithm)} from n = {first.size:,} "
                    f"(about {duration_text(first.value / 1e9)} per run)"
                )
            elif entry.stopped and entry.note:
                stopped.append(entry.note)
        lines: list[str] = []
        if estimated:
            limit = duration_text(study.limit_seconds or 0.0)
            lines.append(
                f"A run predicted to take longer than {limit} is not started; its point is estimated "
                "from the measured trend and drawn hollow on a dashed line. Estimated: "
                + "; ".join(estimated)
                + "."
            )
        lines.extend(stopped)
        lines.extend(study.notes)
        self.growth_caption.setText(caption)
        self.growth_notes.setText("\n".join(lines))
        self.growth_notes.setVisible(bool(lines))

    def _populate_growth_table(
        self,
        points: dict[str, list[GrowthPoint]],
        order: Sequence[str],
        sizes: Sequence[int],
        metric: str,
    ) -> None:
        unit_kind = METRIC_UNITS[metric]
        full = sizes[-1] if sizes else 0
        half = min(sizes, key=lambda size: abs(size - full / 2)) if len(sizes) >= 2 else None

        def shown(point: GrowthPoint | None) -> Cell:
            if point is None:
                return Cell("–", sort_key=None, numeric=True)
            text = _time_text(point.value) if unit_kind == UNIT_TIME else _count_text(point.value)
            if point.estimated:
                return Cell(
                    f"≈ {text}",
                    sort_key=point.value,
                    numeric=True,
                    tooltip="Estimated from the measured trend: this run was not started.",
                )
            return Cell(text, sort_key=point.value, numeric=True)

        headers = list(GROWTH_HEADERS)
        if half is not None:
            headers[3] = f"At n = {half:,}"
            headers[4] = f"At n = {full:,}"
        table = self.growth_table
        for column, name in enumerate(headers):
            table.horizontalHeaderItem(column).setText(name)

        rows: list[list[Cell]] = []
        for algorithm in order:
            spec = self.controller.registry.get(algorithm)
            cls = growth_class(spec)
            by_size = {point.size: point for point in points.get(algorithm, [])}
            measured = [point for point in points.get(algorithm, []) if not point.estimated]
            at_half = by_size.get(half) if half is not None else None
            at_full = by_size.get(full)
            step = None
            if at_half is not None and at_full is not None and at_half.value > 0:
                step = at_full.value / at_half.value
            expected = expected_ratio(cls, half, full) if half is not None else None
            exponent = fitted_exponent([(point.size, point.value) for point in measured])
            guessed = at_full is not None and at_full.estimated
            rows.append(
                [
                    Cell(self._growth_label(algorithm), bold=True),
                    Cell(spec.owner_class),
                    Cell(
                        pretty_complexity(spec.average_time),
                        sort_key=cls.order,
                        tooltip=pretty_complexity(spec.average_time),
                    ),
                    shown(at_half),
                    shown(at_full),
                    Cell(
                        f"{'≈ ' if guessed else ''}{step:.2f}×" if step is not None else "–",
                        sort_key=step,
                        numeric=True,
                        bold=True,
                    ),
                    Cell(
                        f"{expected:.2f}×" if expected is not None else "–",
                        sort_key=expected,
                        numeric=True,
                    ),
                    Cell(
                        f"{exponent:.2f}" if exponent is not None else "–",
                        sort_key=exponent,
                        numeric=True,
                        tooltip="Slope of log(value) against log(n) over the measured sizes.",
                    ),
                ]
            )
        fill_table(table, rows, resize=True)
        table.setColumnWidth(2, min(GROWTH_BIG_O_WIDTH, table.columnWidth(2)))
        table.setMinimumHeight(min(420, 44 + 30 * max(3, len(rows))))

    # ------------------------------------------------------------------
    # Results: metrics table
    # ------------------------------------------------------------------
    def _populate_bigo_table(self) -> None:
        if self._last_result is None:
            return
        aggregates = self._main_aggregates()
        rows: list[list[Cell]] = []
        for aggregate in aggregates:
            spec = self.controller.registry.get(aggregate.algorithm)
            level, correctness = self._correctness(aggregate)
            if level == "good":
                correctness = f"Correct ({aggregate.valid_runs}/{aggregate.valid_runs})"
            declared, stability_level, stability = self._stability(aggregate.algorithm)
            stability_text = stability if stability_level != "neutral" else f"{declared} (declared)"
            if spec.stable is None:
                stability_text = "n/a"
            rows.append(
                [
                    Cell(self._row_label(aggregate, aggregates), bold=True),
                    Cell(spec.owner_class),
                    Cell(pretty_complexity(spec.best_time)),
                    Cell(pretty_complexity(spec.average_time)),
                    Cell(pretty_complexity(spec.worst_time)),
                    Cell(pretty_complexity(spec.auxiliary_space)),
                    Cell(_time_text(aggregate.median_time_ns), aggregate.median_time_ns, numeric=True),
                    Cell(_time_text(aggregate.iqr_time_ns), aggregate.iqr_time_ns, numeric=True),
                    Cell(
                        _count_text(aggregate.median_comparisons),
                        aggregate.median_comparisons,
                        numeric=True,
                    ),
                    Cell(
                        _count_text(aggregate.median_data_movements),
                        aggregate.median_data_movements,
                        numeric=True,
                        tooltip=aggregate.movement_definition,
                    ),
                    Cell(
                        _bytes_text(aggregate.median_memory_bytes),
                        aggregate.median_memory_bytes,
                        numeric=True,
                    ),
                    Cell(correctness, level=level),
                    Cell(stability_text, level=stability_level if spec.stable is not None else ""),
                    Cell(aggregate.reason or spec.key_condition, tooltip=aggregate.reason or spec.key_condition),
                ]
            )
        fill_table(self.bigo_table, rows, resize=True)

    # ------------------------------------------------------------------
    # Results: Zoona
    # ------------------------------------------------------------------
    def _zoona_label(self, key: str) -> str:
        key = ZOONA_RULE_KEYS.get(key, key)
        study = self._last_zoona
        if study is not None and key in study.labels:
            return study.labels[key]
        registry = self.controller.registry
        return registry.get(key).name if key in registry.keys() else key

    def _populate_zoona_panel(self) -> None:
        self._populate_recommendation()
        study = self._last_zoona
        dataset = self._last_dataset
        zoona = self.controller.zoona

        def row(method: str, value: str) -> str:
            return f"<tr><td class='key'><code>{html.escape(method)}</code></td><td>{value}</td></tr>"

        parts: list[str] = ["<p class='label'>THIS LIST</p><table>"]
        if dataset is not None and dataset.features.is_all_int:
            size, key_range = zoona.features(dataset.values)
            choice = zoona.recommend(size, key_range)
            parts.append(row("Zoona.features(data)", f"n = {size:,}, &nbsp;k = {key_range:,}"))
            parts.append(row("Zoona.recommend(n, k)", f"<b>“{html.escape(choice)}”</b>"))
        else:
            parts.append(row("Zoona.features(data)", "needs integer keys; not available for this list"))
        parts.append("</table>")

        if study is None:
            parts.append(
                "<p class='muted'>Zoona's other methods were skipped because the run was cancelled.</p>"
            )
            self.zoona_summary_box.setHtml("".join(parts))
            self.zoona_dataset_combo.clear()
            for table in (self.zoona_doubling_table, self.zoona_eval_table):
                fill_table(table, [])
            self._refresh_zoona_compare()
            self._refresh_zoona_range()
            return

        own = study.compare.get(ZOONA_OWN_LIST)
        tests = [name for name in study.compare if name != ZOONA_OWN_LIST]
        where: list[str] = []
        if own is not None and study.size is not None:
            where.append(f"your list (n = {study.size:,})")
        if tests:
            where.append(f"her {len(tests)} test lists")
        algorithms = study.algorithms()
        parts.append(
            "<p class='label'>"
            + ("CALLED FOR EVERY SELECTED ALGORITHM" if own is not None else "HER BENCHMARK SUITE")
            + "</p><table>"
        )
        parts.append(
            row(
                "Zoona.compare_times()",
                f"<b>{len(algorithms)} algorithms</b> on {' and '.join(where)}, timed with "
                "<code>median_time()</code> (bar chart below)",
            )
        )
        if study.benchmark:
            parts.append(
                row(
                    "Zoona.benchmark()",
                    f"<b>{len(study.benchmark)} algorithms</b> on your list: <code>median_time()</code> "
                    "and <code>peak_memory_kib()</code> (table below)",
                )
            )
        pairs = {(entry.small, entry.large) for entry in study.doubling}
        if len(pairs) == 1:
            small, large = next(iter(pairs))
            doubling_text = (
                f"<b>{len(study.doubling)} algorithms</b>, each timed on n = {small:,} and "
                f"n = {large:,} (table below)"
            )
        elif study.doubling:
            doubling_text = (
                f"<b>{len(study.doubling)} algorithms</b>, each on its own pair of list sizes (table below)"
            )
        else:
            doubling_text = "not run: the list is too short to halve"
        parts.append(row("Zoona.doubling_check()", doubling_text))
        if study.ranges:
            if len(study.ranges) > ZOONA_NAMED_LIMIT:
                names = f"{len(study.ranges)} algorithms"
            else:
                names = ", ".join(html.escape(self._zoona_label(key)) for key in study.ranges)
            steps = max(len(rows) for rows in study.ranges.values())
            size_text = f" with n = {study.range_size:,}" if study.range_size is not None else ""
            range_text = (
                f"<b>{names}</b> at {steps} key ranges{size_text}, memory from "
                "<code>peak_memory_kib()</code> (line chart below)"
            )
        else:
            range_text = "no algorithm could be run on the key-range lists"
        parts.append(row("Zoona.range_sensitivity()", range_text))
        accuracy = study.evaluation["accuracy"]
        parts.append(
            row(
                "Zoona.recommender_eval()",
                (f"her rule agrees with the fastest algorithm on <b>{accuracy:.0%}</b> of the judged lists"
                 if accuracy is not None else "no list could be judged")
                + " (table below)",
            )
        )
        parts.append("</table>")
        for note in study.notes:
            parts.append(f"<p class='muted'>{html.escape(note)}</p>")
        self.zoona_summary_box.setHtml("".join(parts))

        self.zoona_dataset_combo.blockSignals(True)
        self.zoona_dataset_combo.clear()
        for name in study.compare:
            self.zoona_dataset_combo.addItem(study.lists.get(name, name.replace("_", " ")), name)
        preferred = next(
            (
                self.zoona_dataset_combo.findData(name)
                for name in ZOONA_PREFERRED_LISTS
                if self.zoona_dataset_combo.findData(name) >= 0
            ),
            0,
        )
        self.zoona_dataset_combo.setCurrentIndex(preferred)
        self.zoona_dataset_combo.blockSignals(False)
        self._refresh_zoona_compare()
        self._refresh_zoona_range()
        self._populate_zoona_doubling(study)
        self._populate_zoona_evaluation(study)

    def _populate_zoona_doubling(self, study: ZoonaStudy) -> None:
        registry = self.controller.registry
        doubling = {entry.algorithm: entry for entry in study.doubling}
        order = [key for key in study.labels if key in doubling or key in study.benchmark]
        order += [key for key in doubling if key not in order]
        missing = Cell("–", numeric=True)
        rows: list[list[Cell]] = []
        for algorithm in order:
            spec = registry.get(algorithm)
            entry = doubling.get(algorithm)
            measured = study.benchmark.get(algorithm)
            complexity = pretty_complexity(spec.average_time)
            if entry is not None and entry.with_sorting:
                complexity += "  after an O(n log n) sort"
            cells = [
                Cell(self._zoona_label(algorithm), bold=True),
                Cell(complexity, sort_key=growth_class(spec).order),
            ]
            if measured is None:
                cells += [missing, missing]
            else:
                nanoseconds = float(measured["time_s"]) * 1e9
                peak = float(measured["peak_kib"]) * 1024.0
                cells += [
                    Cell(_time_text(nanoseconds), sort_key=nanoseconds, numeric=True),
                    Cell(_bytes_text(peak), sort_key=peak, numeric=True),
                ]
            if entry is None:
                cells += [Cell("–"), missing, missing]
            else:
                cells += [
                    Cell(f"{entry.small:,} → {entry.large:,}", sort_key=entry.large),
                    Cell(f"{entry.ratio:.2f}×", sort_key=entry.ratio, numeric=True, bold=True),
                    Cell(
                        f"{entry.expected:.2f}×" if entry.expected is not None else "–",
                        sort_key=entry.expected,
                        numeric=True,
                        tooltip="The sort before the search dominates here." if entry.with_sorting else "",
                    ),
                ]
            rows.append(cells)
        fill_table(self.zoona_doubling_table, rows, resize=True)
        _fit_rows(self.zoona_doubling_table)

    def _populate_zoona_evaluation(self, study: ZoonaStudy) -> None:
        rows: list[list[Cell]] = []
        for entry in study.evaluation["rows"]:
            name = str(entry["dataset"])
            agrees = entry["agrees"]
            recommended = str(entry["recommended"])
            size, key_range = study.features.get(name, (None, None))
            fastest = sorted(entry["times"].items(), key=lambda item: item[1])[:3]
            if agrees is not None:
                tooltip = ""
            elif recommended == "other":
                tooltip = (
                    "Her rule answered “other”, which names no algorithm, so recommender_eval() "
                    "does not judge this list."
                )
            else:
                tooltip = (
                    f"“{recommended}” was not among the timed algorithms, so recommender_eval() "
                    "does not judge this list."
                )
            rows.append(
                [
                    Cell(study.lists.get(name, name.replace("_", " ")), bold=True),
                    Cell(f"{size:,}" if size is not None else "–", sort_key=size, numeric=True),
                    Cell(f"{key_range:,}" if key_range is not None else "–", sort_key=key_range, numeric=True),
                    Cell(f"“{recommended}”"),
                    Cell(self._zoona_label(str(entry["fastest"]))),
                    Cell(
                        "Not judged" if agrees is None else ("Agrees" if agrees else "Differs"),
                        level="neutral" if agrees is None else ("good" if agrees else "warning"),
                        tooltip=tooltip,
                    ),
                    Cell(
                        ",  ".join(
                            f"{self._zoona_label(key)} {_time_text(seconds * 1e9)}" for key, seconds in fastest
                        )
                    ),
                ]
            )
        fill_table(self.zoona_eval_table, rows, resize=True)
        _fit_rows(self.zoona_eval_table)

    def _populate_recommendation(self) -> None:
        recommendation = self._last_recommendation
        if recommendation is None:
            self.rec_explanation_box.setHtml("<p class='muted'>No recommendation was produced.</p>")
            fill_table(self.ranking_table, [])
            return
        parts = [
            f"<p class='lead'>{html.escape(recommendation.recommended_name or 'No eligible algorithm')}</p>",
            f"<p class='muted'>{html.escape(recommendation.confidence)} confidence  •  "
            f"{html.escape(recommendation.mode)}  •  explanation "
            f"{recommendation.explanation_completeness:.0%} complete</p>",
            f"<p>{html.escape(recommendation.explanation)}</p>",
        ]
        if recommendation.uncertainty_note:
            parts.append(f"<p class='muted'>{html.escape(recommendation.uncertainty_note)}</p>")
        if recommendation.excluded:
            parts.append("<p class='label'>LEFT OUT</p>")
            for excluded in recommendation.excluded:
                parts.append(
                    f"<p><b>{html.escape(excluded.algorithm_name)}</b>: "
                    f"{html.escape('; '.join(excluded.reasons))}</p>"
                )
        self.rec_explanation_box.setHtml("".join(parts))

        rows = [
            [
                Cell(str(candidate.rank), candidate.rank, numeric=True),
                Cell(candidate.algorithm_name, bold=candidate.rank == 1),
                Cell(f"{candidate.score:.3f}", candidate.score, numeric=True),
                Cell(f"{candidate.time_term:.2f}", candidate.time_term, numeric=True),
                Cell(f"{candidate.memory_term:.2f}", candidate.memory_term, numeric=True),
                Cell(f"{candidate.risk_term:.2f}", candidate.risk_term, numeric=True),
                Cell(f"{candidate.penalty_term:.2f}", candidate.penalty_term, numeric=True),
                Cell(
                    _time_text(candidate.median_time_ns) if candidate.median_time_ns is not None else "estimated",
                    candidate.median_time_ns,
                    numeric=True,
                ),
            ]
            for candidate in recommendation.ranking
        ]
        fill_table(self.ranking_table, rows, resize=True)

    def _refresh_zoona_compare(self, *_: object) -> None:
        study = self._last_zoona
        name = self.zoona_dataset_combo.currentData()
        times = study.compare.get(name, {}) if study is not None else {}
        items = [
            BarItem(key=key, label=self._zoona_label(key), value=seconds * 1e9)
            for key, seconds in sorted(times.items(), key=lambda entry: entry[1])
        ]
        self.chart_zoona_compare.set_data(
            "Zoona.compare_times()",
            "Median runtime of every algorithm on the chosen list; × is relative to the fastest",
            items,
            UNIT_TIME,
            "Median time",
            self.log_scale_cb.isChecked(),
            show_ratio=True,
        )

    def _refresh_zoona_range(self) -> None:
        study = self._last_zoona
        registry = self.controller.registry
        markers_used: dict[str, int] = {}
        series: list[LineSeries] = []
        for algorithm, rows in (study.ranges if study is not None else {}).items():
            if not rows:
                continue
            cls = growth_class(registry.get(algorithm))
            index = markers_used.get(cls.key, 0)
            markers_used[cls.key] = index + 1
            series.append(
                LineSeries(
                    key=algorithm,
                    label=self._zoona_label(algorithm),
                    slot=cls.slot,
                    marker=MARKERS[index % len(MARKERS)],
                    points=tuple(
                        LinePoint(float(row["k"]), float(row["peak_kib"]) * 1024.0) for row in rows
                    ),
                )
            )
        size = study.range_size if study is not None else None
        on_what = f"{size:,} values" if size is not None else "the list"
        self.chart_zoona_range._empty_text = "No algorithm could be run on the key-range lists."
        self.chart_zoona_range.set_data(
            "Zoona.range_sensitivity()",
            f"Peak memory of every algorithm on {on_what} as the key range k grows; colour is the "
            "Big-O class",
            series,
            UNIT_BYTES,
            "Peak traced memory",
            "Key range k",
            True,
            self.log_scale_cb.isChecked(),
        )

    def _run_held_out_eval(self) -> None:
        self.held_out_btn.setEnabled(False)
        self.held_out_label.setText("Running the held-out evaluation…")
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        QtWidgets.QApplication.processEvents()
        try:
            summary = self.controller.run_held_out_evaluation(
                calibration_sizes=(100, 300),
                held_out_sizes=(200,),
                config=ExperimentConfig(
                    warmup_runs=1, repetitions=2, measure_memory=False, measure_operations=False
                ),
            )
        except Exception as exc:
            self.held_out_label.setText(f"The held-out evaluation failed: {exc}")
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            self.held_out_btn.setEnabled(True)
        self.held_out_label.setText(
            f"Held-out evaluation (AT-10) on {summary.total_profiles} unseen lists: "
            f"best pick {summary.top1_hit_rate:.0%}  •  "
            f"within {summary.tolerance:.0%} of the best {summary.within_tolerance_rate:.0%}  •  "
            f"mean regret {summary.mean_regret:.3f}  •  "
            f"{summary.constraint_violations} constraint violations  •  "
            f"explanations {summary.mean_explanation_completeness:.0%} complete"
        )


def launch_gui(controller: WorkbenchController | None = None) -> int:
    app = QtWidgets.QApplication.instance()
    created = app is None
    if app is None:
        QtCore.QLocale.setDefault(
            QtCore.QLocale(QtCore.QLocale.Language.English, QtCore.QLocale.Country.UnitedStates)
        )
        app = QtWidgets.QApplication([])
        app.setApplicationName(WINDOW_TITLE)
    window = MainWindow(controller=controller)
    window.show()
    if created:
        return app.exec()
    return 0
