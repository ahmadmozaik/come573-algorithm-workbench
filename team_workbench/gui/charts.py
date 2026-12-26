from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
import html
import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from team_workbench.gui.theme import (
    MARKER_CIRCLE,
    MARKER_CROSS,
    MARKER_DIAMOND,
    MARKER_SQUARE,
    MARKER_TRIANGLE,
    MARKER_TRIANGLE_DOWN,
    Theme,
    active_theme,
)

UNIT_TIME = "time"
UNIT_BYTES = "bytes"
UNIT_COUNT = "count"

COMPACT_THRESHOLD = 10_000
BAR_THICKNESS = 14.0
ROW_HEIGHT = 26.0
BAR_RADIUS = 4.0
LINE_WIDTH = 2.0
MARKER_RADIUS = 4.5
RING_WIDTH = 2.0
HOLLOW_STROKE = 1.8
ESTIMATE_LABEL = "estimated, not run"
DIRECT_LABEL_LIMIT = 4
RATIO_GAP = 8.0
RATIO_MINIMUM = 1.05
LABEL_COLLISION_GAP = 24.0


@dataclass(frozen=True)
class AxisUnit:
    label: str
    divisor: float


def pick_unit(kind: str, maximum: float) -> AxisUnit:
    if kind == UNIT_TIME:
        if maximum < 1e3:
            return AxisUnit("ns", 1.0)
        if maximum < 1e6:
            return AxisUnit("µs", 1e3)
        if maximum < 1e9:
            return AxisUnit("ms", 1e6)
        if maximum < 120e9:
            return AxisUnit("s", 1e9)
        if maximum < 7200e9:
            return AxisUnit("min", 60e9)
        return AxisUnit("h", 3600e9)
    if kind == UNIT_BYTES:
        if maximum < 1024:
            return AxisUnit("B", 1.0)
        if maximum < 1024**2:
            return AxisUnit("KiB", 1024.0)
        if maximum < 1024**3:
            return AxisUnit("MiB", 1024.0**2)
        return AxisUnit("GiB", 1024.0**3)
    return AxisUnit("", 1.0)


def nice_step(span: float, target: int = 5) -> float:
    if span <= 0:
        return 1.0
    raw = span / max(1, target)
    magnitude = 10 ** math.floor(math.log10(raw))
    for factor in (1, 2, 5, 10):
        if raw <= factor * magnitude:
            return factor * magnitude
    return 10 * magnitude


def linear_ticks(maximum: float, target: int = 5) -> list[float]:
    if maximum <= 0:
        return [0.0, 1.0]
    step = nice_step(maximum, target)
    count = math.ceil(maximum / step - 1e-9)
    return [round(index * step, 10) for index in range(count + 1)]


def log_bounds(minimum: float, maximum: float) -> tuple[int, int]:
    low = math.floor(math.log10(minimum))
    high = math.ceil(math.log10(maximum))
    if high == low:
        high += 1
    return low, high


def scaled_ticks(
    unit: AxisUnit, minimum: float | None, maximum: float, log_scale: bool
) -> tuple[list[float], float, float]:
    """Ticks that are round in the displayed unit; returns (ticks, low, high)."""
    divisor = unit.divisor
    if log_scale and minimum is not None and minimum > 0:
        low_power, high_power = log_bounds(minimum / divisor, max(maximum, minimum) / divisor)
        shift = math.log10(divisor)
        ticks = [10.0**power * divisor for power in range(low_power, high_power + 1)]
        return ticks, low_power + shift, high_power + shift
    ticks = [tick * divisor for tick in linear_ticks(maximum / divisor)]
    return ticks, 0.0, ticks[-1]


def compact_number(value: float) -> str:
    magnitude = abs(value)
    for threshold, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if magnitude >= threshold:
            scaled = value / threshold
            text = f"{scaled:.1f}".rstrip("0").rstrip(".") if abs(scaled) < 100 else f"{scaled:.0f}"
            return f"{text}{suffix}"
    return f"{value:g}"


def format_tick(value: float, compact: bool) -> str:
    if value == 0:
        return "0"
    if compact:
        return compact_number(value)
    if float(value).is_integer():
        return f"{int(value):,}"
    return f"{value:.3g}"


def time_tick_text(nanoseconds: float) -> str:
    """A power-of-ten time tick in the unit that keeps it short."""
    for limit, label, divisor in ((1e3, "ns", 1.0), (1e6, "µs", 1e3), (1e9, "ms", 1e6)):
        if nanoseconds < limit:
            return f"{nanoseconds / divisor:g} {label}"
    return f"{nanoseconds / 1e9:,.0f} s"


def format_value(value: float, unit: AxisUnit) -> str:
    scaled = value / unit.divisor
    if scaled != 0 and abs(scaled) < 100 and not float(scaled).is_integer():
        text = f"{scaled:.3g}"
    elif abs(scaled) >= COMPACT_THRESHOLD * 100:
        text = compact_number(scaled)
    else:
        text = f"{scaled:,.0f}"
    return f"{text} {unit.label}".strip()


def format_ratio_mark(ratio: float) -> str:
    if ratio >= 100:
        return f"{ratio:,.0f}×"
    if ratio >= 10:
        return f"{ratio:.0f}×"
    return f"{ratio:.1f}×"


def _finite(value: float | None) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return value


def _font(base: QFont, delta: float = 0.0, bold: bool = False) -> QFont:
    font = QFont(base)
    font.setPointSizeF(max(7.0, base.pointSizeF() + delta))
    if bold:
        font.setWeight(QFont.Weight.DemiBold)
    return font


def _pen(color: str, width: float = 1.0) -> QPen:
    pen = QPen(QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _line_pen(color: str, dashed: bool) -> QPen:
    pen = _pen(color, LINE_WIDTH)
    if dashed:
        pen.setStyle(Qt.PenStyle.DashLine)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    return pen


def _draw_marker(
    painter: QPainter,
    center: QPointF,
    marker: str,
    color: QColor,
    surface: QColor,
    radius: float = MARKER_RADIUS,
    hollow: bool = False,
) -> None:
    layers = [(radius + RING_WIDTH, surface), (radius, color)]
    if hollow:
        layers.append((radius - HOLLOW_STROKE, surface))
    for size, fill in layers:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        if marker == MARKER_SQUARE:
            side = size * 0.9
            painter.drawRect(QRectF(center.x() - side, center.y() - side, 2 * side, 2 * side))
        elif marker == MARKER_DIAMOND:
            reach = size * 1.25
            path = QPainterPath()
            path.moveTo(center.x(), center.y() - reach)
            path.lineTo(center.x() + reach, center.y())
            path.lineTo(center.x(), center.y() + reach)
            path.lineTo(center.x() - reach, center.y())
            path.closeSubpath()
            painter.drawPath(path)
        elif marker in (MARKER_TRIANGLE, MARKER_TRIANGLE_DOWN):
            reach = size * 1.2
            sign = 1.0 if marker == MARKER_TRIANGLE else -1.0
            path = QPainterPath()
            path.moveTo(center.x(), center.y() - sign * reach)
            path.lineTo(center.x() + reach, center.y() + sign * reach * 0.8)
            path.lineTo(center.x() - reach, center.y() + sign * reach * 0.8)
            path.closeSubpath()
            painter.drawPath(path)
        elif marker == MARKER_CROSS:
            arm = size * 1.15
            thick = size * 0.42
            painter.drawRect(QRectF(center.x() - arm, center.y() - thick, 2 * arm, 2 * thick))
            painter.drawRect(QRectF(center.x() - thick, center.y() - arm, 2 * thick, 2 * arm))
        else:
            painter.drawEllipse(center, size, size)


class _Chart(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._title = ""
        self._subtitle = ""
        self._empty_text = "No measurements for this selection yet."

    @property
    def theme(self) -> Theme:
        return active_theme()

    def _header_height(self) -> float:
        title = QFontMetricsF(_font(self.font(), 1.5, True)).height()
        subtitle = QFontMetricsF(_font(self.font(), -0.5)).height() if self._subtitle else 0.0
        return 12.0 + title + subtitle + 10.0

    def _paint_frame(self, painter: QPainter) -> None:
        theme = self.theme
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.fillRect(self.rect(), QColor(theme.surface))

        title_font = _font(self.font(), 1.5, True)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.ink))
        top = 12.0
        height = QFontMetricsF(title_font).height()
        painter.drawText(
            QRectF(14.0, top, self.width() - 28.0, height),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._title,
        )
        if self._subtitle:
            subtitle_font = _font(self.font(), -0.5)
            painter.setFont(subtitle_font)
            painter.setPen(QColor(theme.ink_secondary))
            painter.drawText(
                QRectF(14.0, top + height, self.width() - 28.0, QFontMetricsF(subtitle_font).height()),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._subtitle,
            )

    def _paint_empty(self, painter: QPainter) -> None:
        painter.setFont(_font(self.font()))
        painter.setPen(QColor(self.theme.ink_muted))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._empty_text)


@dataclass(frozen=True)
class BarItem:
    key: str
    label: str
    value: float | None = None
    low: float | None = None
    high: float | None = None
    note: str = ""
    detail: str = ""
    slot: int = 0


class RankedBarChart(_Chart):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[BarItem] = []
        self._unit_kind = UNIT_COUNT
        self._axis_label = ""
        self._log_scale = False
        self._hover = -1
        self._plot = QRectF()
        self._scale_low = 0.0
        self._scale_high = 1.0
        self._show_ratio = False

    def set_data(
        self,
        title: str,
        subtitle: str,
        items: Sequence[BarItem],
        unit_kind: str,
        axis_label: str,
        log_scale: bool,
        show_ratio: bool = False,
    ) -> None:
        self._title = title
        self._subtitle = subtitle
        self._show_ratio = show_ratio
        self._items = [
            replace(
                item,
                value=_finite(item.value),
                low=_finite(item.low),
                high=_finite(item.high),
                note=item.note or ("" if _finite(item.value) is not None else "no valid measurement"),
            )
            for item in items
        ]
        self._unit_kind = unit_kind
        self._axis_label = axis_label
        self._log_scale = log_scale
        self._hover = -1
        self.setMinimumHeight(int(self.sizeHint().height()))
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        rows = max(1, len(self._items))
        return QSize(640, int(self._header_height() + rows * ROW_HEIGHT + 58))

    def _measured(self) -> list[BarItem]:
        return [item for item in self._items if item.value is not None]

    def _ratio_marks(self) -> dict[str, str]:
        if not self._show_ratio:
            return {}
        positive = [item.value for item in self._measured() if item.value and item.value > 0]
        if len(positive) < 2:
            return {}
        lowest = min(positive)
        marks: dict[str, str] = {}
        for item in self._measured():
            if item.value and item.value / lowest >= RATIO_MINIMUM:
                marks[item.key] = format_ratio_mark(item.value / lowest)
        return marks

    def _position(self, value: float) -> float:
        plot = self._plot
        if self._log_scale:
            if value <= 0:
                return plot.left()
            span = self._scale_high - self._scale_low
            share = (math.log10(value) - self._scale_low) / span if span else 0.0
        else:
            span = self._scale_high - self._scale_low
            share = (value - self._scale_low) / span if span else 0.0
        return plot.left() + max(0.0, min(1.0, share)) * plot.width()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        self._paint_frame(painter)
        if not self._items:
            self._paint_empty(painter)
            return

        theme = self.theme
        measured = self._measured()
        values = [item.value for item in measured if item.value is not None]
        highs = [item.high if item.high is not None else item.value for item in measured]
        maximum = max([value for value in highs if value is not None], default=1.0)
        unit = pick_unit(self._unit_kind, maximum)

        label_font = _font(self.font())
        small_font = _font(self.font(), -1.0)
        label_metrics = QFontMetricsF(label_font)
        small_metrics = QFontMetricsF(small_font)

        label_width = min(
            220.0, max((label_metrics.horizontalAdvance(item.label) for item in self._items), default=60.0)
        )
        value_texts = {
            item.key: format_value(item.value, unit) for item in measured if item.value is not None
        }
        ratio_marks = self._ratio_marks()
        value_width = max(
            (
                label_metrics.horizontalAdvance(text)
                + (
                    RATIO_GAP + small_metrics.horizontalAdvance(ratio_marks[key])
                    if key in ratio_marks
                    else 0.0
                )
                for key, text in value_texts.items()
            ),
            default=40.0,
        )

        top = self._header_height()
        left = 14.0 + label_width + 12.0
        right = self.width() - 14.0 - value_width - 12.0
        bottom = top + len(self._items) * ROW_HEIGHT
        self._plot = QRectF(left, top, max(40.0, right - left), bottom - top)
        plot = self._plot

        positive = [value for value in values if value > 0]
        ticks, self._scale_low, self._scale_high = scaled_ticks(
            unit, min(positive) if positive else None, maximum, self._log_scale
        )

        tick_values = [tick / unit.divisor for tick in ticks]
        compact = max(tick_values) >= COMPACT_THRESHOLD
        painter.setFont(small_font)
        for tick, shown in zip(ticks, tick_values):
            x = self._position(tick)
            painter.setPen(_pen(theme.grid))
            painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
            painter.setPen(QColor(theme.ink_muted))
            painter.drawText(
                QRectF(x - 40.0, plot.bottom() + 4.0, 80.0, small_metrics.height()),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                format_tick(shown, compact),
            )
        painter.setPen(_pen(theme.axis))
        painter.drawLine(plot.topLeft(), plot.bottomLeft())

        axis_title = f"{self._axis_label} ({unit.label})" if unit.label else self._axis_label
        if self._log_scale:
            axis_title += ", log scale"
        painter.setPen(QColor(theme.ink_secondary))
        painter.drawText(
            QRectF(plot.left(), plot.bottom() + 6.0 + small_metrics.height(), plot.width(), small_metrics.height()),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
            axis_title,
        )

        surface = QColor(theme.surface)
        for row, item in enumerate(self._items):
            accent = QColor(theme.series[item.slot % len(theme.series)])
            center = plot.top() + row * ROW_HEIGHT + ROW_HEIGHT / 2
            if row == self._hover:
                painter.fillRect(
                    QRectF(8.0, center - ROW_HEIGHT / 2, self.width() - 16.0, ROW_HEIGHT),
                    QColor(theme.hover),
                )

            painter.setFont(label_font)
            painter.setPen(QColor(theme.ink))
            painter.drawText(
                QRectF(14.0, center - ROW_HEIGHT / 2, label_width, ROW_HEIGHT),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                label_metrics.elidedText(item.label, Qt.TextElideMode.ElideRight, label_width),
            )

            if item.value is None:
                painter.setFont(small_font)
                painter.setPen(QColor(theme.ink_muted))
                painter.drawText(
                    QRectF(plot.left() + 8.0, center - ROW_HEIGHT / 2, plot.width() + value_width, ROW_HEIGHT),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    small_metrics.elidedText(
                        item.note, Qt.TextElideMode.ElideRight, plot.width() + value_width - 8.0
                    ),
                )
                continue

            end = self._position(item.value)
            fill = accent.lighter(118) if row == self._hover else accent
            tip = end
            if item.low is not None and item.high is not None and item.high > item.low:
                tip = max(tip, self._position(item.high))

            if not self._log_scale:
                width = end - plot.left()
                if width >= 1.0:
                    radius = min(BAR_RADIUS, width)
                    rect = QRectF(plot.left(), center - BAR_THICKNESS / 2, width, BAR_THICKNESS)
                    path = QPainterPath()
                    path.moveTo(rect.left(), rect.top())
                    path.lineTo(rect.right() - radius, rect.top())
                    path.quadTo(rect.right(), rect.top(), rect.right(), rect.top() + radius)
                    path.lineTo(rect.right(), rect.bottom() - radius)
                    path.quadTo(rect.right(), rect.bottom(), rect.right() - radius, rect.bottom())
                    path.lineTo(rect.left(), rect.bottom())
                    path.closeSubpath()
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(fill)
                    painter.drawPath(path)

            if item.low is not None and item.high is not None and item.high > item.low:
                start_x = self._position(item.low)
                end_x = self._position(item.high)
                painter.setPen(_pen(theme.ink_secondary, 1.5))
                painter.drawLine(QPointF(start_x, center), QPointF(end_x, center))
                for cap in (start_x, end_x):
                    painter.drawLine(QPointF(cap, center - 4.0), QPointF(cap, center + 4.0))

            if self._log_scale:
                _draw_marker(painter, QPointF(end, center), MARKER_CIRCLE, fill, surface, 5.0)

            painter.setFont(label_font)
            painter.setPen(QColor(theme.ink))
            painter.drawText(
                QRectF(tip + 8.0, center - ROW_HEIGHT / 2, value_width + 12.0, ROW_HEIGHT),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                value_texts[item.key],
            )
            if item.key in ratio_marks:
                offset = label_metrics.horizontalAdvance(value_texts[item.key]) + RATIO_GAP
                painter.setFont(small_font)
                painter.setPen(QColor(theme.ink_muted))
                painter.drawText(
                    QRectF(tip + 8.0 + offset, center - ROW_HEIGHT / 2, value_width, ROW_HEIGHT),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    ratio_marks[item.key],
                )

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        position = event.position()
        row = -1
        if self._items and self._plot.top() <= position.y() < self._plot.bottom():
            row = int((position.y() - self._plot.top()) // ROW_HEIGHT)
        if row != self._hover:
            self._hover = row
            self.update()
        if 0 <= row < len(self._items):
            QToolTip.showText(event.globalPosition().toPoint(), self._tooltip(self._items[row]), self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, event: object) -> None:
        if self._hover != -1:
            self._hover = -1
            self.update()

    def _tooltip(self, item: BarItem) -> str:
        label = html.escape(item.label)
        if item.value is None:
            return f"<b>{label}</b><br>{html.escape(item.note)}"
        maximum = max(
            (other.high if other.high is not None else other.value or 0.0 for other in self._measured()),
            default=item.value,
        )
        unit = pick_unit(self._unit_kind, maximum)
        lines = [f"<b>{html.escape(format_value(item.value, unit))}</b>&nbsp;&nbsp;{label}"]
        if item.low is not None and item.high is not None:
            lines.append(
                f"Q1–Q3: {html.escape(format_value(item.low, unit))} – "
                f"{html.escape(format_value(item.high, unit))}"
            )
        ratio = self._ratio_marks().get(item.key)
        if ratio:
            lines.append(f"{html.escape(ratio)} the lowest value")
        if item.detail:
            lines.extend(html.escape(line) for line in item.detail.splitlines())
        return "<br>".join(lines)


@dataclass(frozen=True)
class LinePoint:
    x: float
    y: float | None
    estimated: bool = False


@dataclass(frozen=True)
class LineSeries:
    key: str
    label: str
    slot: int
    marker: str
    points: tuple[LinePoint, ...]
    dashed: bool = False
    markers: bool = True


class LineChart(_Chart):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._series: list[LineSeries] = []
        self._unit_kind = UNIT_COUNT
        self._y_label = ""
        self._x_label = ""
        self._log_x = True
        self._log_y = False
        self._plot = QRectF()
        self._x_values: list[float] = []
        self._hover_x: float | None = None
        self._y_low = 0.0
        self._y_high = 1.0
        self._unit = AxisUnit("", 1.0)
        self._x_ticks: list[float] = []
        self._y_log_active = False
        self._end_names = False
        self.setMinimumHeight(360)

    def set_data(
        self,
        title: str,
        subtitle: str,
        series: Sequence[LineSeries],
        unit_kind: str,
        y_label: str,
        x_label: str,
        log_x: bool,
        log_y: bool,
        x_ticks: Sequence[float] | None = None,
        end_names: bool = False,
    ) -> None:
        self._title = title
        self._subtitle = subtitle
        self._x_ticks = list(x_ticks or ())
        self._end_names = end_names
        cleaned = [
            replace(
                item,
                points=tuple(
                    LinePoint(point.x, _finite(point.y), point.estimated)
                    for point in item.points
                    if math.isfinite(point.x)
                ),
            )
            for item in series
        ]
        self._series = [item for item in cleaned if any(point.y is not None for point in item.points)]
        self._unit_kind = unit_kind
        self._y_label = y_label
        self._x_label = x_label
        self._log_x = log_x
        self._log_y = log_y
        self._hover_x = None
        self._x_values = sorted(
            {point.x for item in self._series for point in item.points if point.y is not None}
        )
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(720, 420)

    def _map_x(self, value: float) -> float:
        plot = self._plot
        values = self._x_values
        if len(values) <= 1:
            return plot.center().x()
        low, high = values[0], values[-1]
        if self._log_x and low > 0:
            share = (math.log10(value) - math.log10(low)) / (math.log10(high) - math.log10(low))
        else:
            share = (value - low) / (high - low)
        inset = 18.0
        return plot.left() + inset + share * (plot.width() - 2 * inset)

    def _map_y(self, value: float) -> float:
        plot = self._plot
        span = self._y_high - self._y_low
        if self._y_log_active:
            if value <= 0:
                return plot.bottom()
            share = (math.log10(value) - self._y_low) / span if span else 0.0
        else:
            share = (value - self._y_low) / span if span else 0.0
        return plot.bottom() - max(0.0, min(1.0, share)) * plot.height()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        self._paint_frame(painter)
        if not self._series:
            self._paint_empty(painter)
            return

        theme = self.theme
        surface = QColor(theme.surface)
        values = [point.y for item in self._series for point in item.points if point.y is not None]
        maximum = max(values)
        positive = [value for value in values if value > 0]
        unit = pick_unit(self._unit_kind, maximum)
        self._unit = unit

        label_font = _font(self.font())
        small_font = _font(self.font(), -1.0)
        label_metrics = QFontMetricsF(label_font)
        small_metrics = QFontMetricsF(small_font)

        self._y_log_active = self._log_y and bool(positive)
        own_units = self._unit_kind == UNIT_TIME and self._y_log_active
        ticks, self._y_low, self._y_high = scaled_ticks(
            AxisUnit("", 1.0) if own_units else unit,
            min(positive) if positive else None,
            maximum,
            self._log_y,
        )
        if own_units:
            tick_labels = [time_tick_text(tick) for tick in ticks]
        else:
            tick_values = [tick / unit.divisor for tick in ticks]
            compact = max(tick_values) >= COMPACT_THRESHOLD
            tick_labels = [format_tick(shown, compact) for shown in tick_values]
        tick_width = max(small_metrics.horizontalAdvance(text) for text in tick_labels)

        show_legend = len(self._series) >= 2
        has_estimates = any(point.estimated for item in self._series for point in item.points)
        legend_width = 0.0
        if show_legend:
            legend_labels = [item.label for item in self._series]
            if has_estimates:
                legend_labels.append(ESTIMATE_LABEL)
            legend_width = 46.0 + max(label_metrics.horizontalAdvance(text) for text in legend_labels)

        top = self._header_height() + small_metrics.height() + 4.0
        left = 14.0 + tick_width + 10.0
        right = self.width() - 14.0 - legend_width - (8.0 if show_legend else 0.0)
        bottom = self.height() - 14.0 - 2 * small_metrics.height() - 14.0
        self._plot = QRectF(left, top, max(60.0, right - left), max(60.0, bottom - top))
        plot = self._plot

        y_title = f"{self._y_label} ({unit.label})" if unit.label and not own_units else self._y_label
        if self._y_log_active:
            y_title += ", log scale"
        painter.setFont(small_font)
        painter.setPen(QColor(theme.ink_secondary))
        painter.drawText(
            QRectF(14.0, plot.top() - small_metrics.height() - 6.0, plot.width() + tick_width, small_metrics.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            y_title,
        )

        for tick, text in zip(ticks, tick_labels):
            y = self._map_y(tick)
            painter.setPen(_pen(theme.grid))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(QColor(theme.ink_muted))
            painter.drawText(
                QRectF(14.0, y - small_metrics.height() / 2, tick_width, small_metrics.height()),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                text,
            )
        painter.setPen(_pen(theme.axis))
        painter.drawLine(plot.bottomLeft(), plot.bottomRight())

        x_compact = max(self._x_values) >= COMPACT_THRESHOLD
        last_label_right = -1e9
        for value in self._x_ticks or self._x_values:
            x = self._map_x(value)
            text = format_tick(value, x_compact)
            width = small_metrics.horizontalAdvance(text)
            painter.setPen(_pen(theme.axis))
            painter.drawLine(QPointF(x, plot.bottom()), QPointF(x, plot.bottom() + 4.0))
            if x - width / 2 > last_label_right + 6.0:
                painter.setPen(QColor(theme.ink_muted))
                painter.drawText(
                    QRectF(x - width / 2 - 2.0, plot.bottom() + 6.0, width + 4.0, small_metrics.height()),
                    Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                    text,
                )
                last_label_right = x + width / 2
        x_title = self._x_label + (", log scale" if self._log_x and len(self._x_values) > 1 else "")
        painter.setPen(QColor(theme.ink_secondary))
        painter.drawText(
            QRectF(plot.left(), plot.bottom() + 8.0 + small_metrics.height(), plot.width(), small_metrics.height()),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
            x_title,
        )

        if self._hover_x is not None:
            x = self._map_x(self._hover_x)
            painter.setPen(_pen(theme.axis))
            painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))

        ends: list[tuple[float, LineSeries]] = []
        for item in self._series:
            color = QColor(theme.series[item.slot])
            sources = [point for point in item.points if point.y is not None]
            located = [QPointF(self._map_x(point.x), self._map_y(point.y)) for point in sources]
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for dashed in (False, True):
                path = QPainterPath()
                for index in range(1, len(located)):
                    if sources[index].estimated != dashed:
                        continue
                    path.moveTo(located[index - 1])
                    path.lineTo(located[index])
                if not path.isEmpty():
                    painter.setPen(_line_pen(theme.series[item.slot], dashed or item.dashed))
                    painter.drawPath(path)
            for point, source in zip(located, sources):
                hovered = source.x == self._hover_x
                if not item.markers and not hovered:
                    continue
                radius = MARKER_RADIUS + (1.5 if hovered else 0.0)
                _draw_marker(painter, point, item.marker, color, surface, radius, source.estimated)
            if located:
                ends.append((located[-1].y(), item))

        if show_legend:
            x = plot.right() + 16.0
            y = plot.top()
            painter.setFont(label_font)
            for item in self._series:
                color = QColor(theme.series[item.slot])
                middle = y + label_metrics.height() / 2
                painter.setPen(_line_pen(theme.series[item.slot], item.dashed))
                painter.drawLine(QPointF(x, middle), QPointF(x + 22.0, middle))
                if item.markers:
                    _draw_marker(painter, QPointF(x + 11.0, middle), item.marker, color, surface, 3.5)
                painter.setPen(QColor(theme.ink))
                painter.drawText(
                    QRectF(x + 30.0, y, legend_width - 30.0, label_metrics.height()),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    item.label,
                )
                y += label_metrics.height() + 5.0
            if has_estimates:
                y += 6.0
                middle = y + label_metrics.height() / 2
                painter.setPen(_line_pen(theme.ink_muted, True))
                painter.drawLine(QPointF(x, middle), QPointF(x + 22.0, middle))
                _draw_marker(
                    painter, QPointF(x + 11.0, middle), MARKER_CIRCLE, QColor(theme.ink_muted), surface, 3.5, True
                )
                painter.setPen(QColor(theme.ink_secondary))
                painter.drawText(
                    QRectF(x + 30.0, y, legend_width - 30.0, label_metrics.height()),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    ESTIMATE_LABEL,
                )

        if self._end_names:
            painter.setFont(small_font)
            painter.setPen(QColor(theme.ink))
            placed: list[QRectF] = []
            for item in sorted(self._series, key=lambda entry: entry.slot):
                last = [point for point in item.points if point.y is not None][-1]
                end = QPointF(self._map_x(last.x), self._map_y(last.y))
                width = small_metrics.horizontalAdvance(item.label)
                height = small_metrics.height()
                if end.x() < plot.right() - width - 24.0:
                    box = QRectF(end.x() + 8.0, max(plot.top(), end.y() - 2.0), width, height)
                else:
                    box = QRectF(end.x() - width - 8.0, end.y() - height - 5.0, width, height)
                if any(box.adjusted(-4, -1, 4, 1).intersects(other) for other in placed):
                    continue
                placed.append(box)
                painter.drawText(box, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, item.label)
        elif len(ends) <= DIRECT_LABEL_LIMIT and len(self._x_values) > 1:
            ordered = sorted(ends, key=lambda entry: entry[0])
            separated = all(
                second[0] - first[0] >= LABEL_COLLISION_GAP
                for first, second in zip(ordered, ordered[1:])
            )
            if separated:
                painter.setFont(small_font)
                painter.setPen(QColor(theme.ink_secondary))
                for y, item in ordered:
                    last = [point for point in item.points if point.y is not None][-1]
                    text = self._value_text(last.y)
                    width = small_metrics.horizontalAdvance(text)
                    x = self._map_x(last.x)
                    painter.drawText(
                        QRectF(x - width - 10.0, y - small_metrics.height() - 6.0, width, small_metrics.height()),
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                        text,
                    )

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        position = event.position()
        nearest: float | None = None
        if self._x_values and self._plot.adjusted(-20, -10, 20, 30).contains(position):
            nearest = min(self._x_values, key=lambda value: abs(self._map_x(value) - position.x()))
        if nearest != self._hover_x:
            self._hover_x = nearest
            self.update()
        if nearest is None:
            QToolTip.hideText()
            return
        QToolTip.showText(event.globalPosition().toPoint(), self._tooltip(nearest), self)

    def leaveEvent(self, event: object) -> None:
        if self._hover_x is not None:
            self._hover_x = None
            self.update()

    def _value_text(self, value: float) -> str:
        if self._unit_kind == UNIT_TIME:
            return format_value(value, pick_unit(UNIT_TIME, value))
        return format_value(value, self._unit)

    def _tooltip(self, x_value: float) -> str:
        theme = self.theme
        rows: list[tuple[float, str]] = []
        for item in self._series:
            for point in item.points:
                if point.x == x_value and point.y is not None:
                    key = f"<span style='color:{theme.series[item.slot]}'>━━</span>"
                    value = html.escape(self._value_text(point.y))
                    mark = " <i>(estimated)</i>" if point.estimated else ""
                    rows.append(
                        (point.y, f"{key} <b>{value}</b>&nbsp;&nbsp;{html.escape(item.label)}{mark}")
                    )
        rows.sort(key=lambda row: row[0])
        heading = f"{html.escape(self._x_label)}: {format_tick(x_value, False)}"
        return "<br>".join([heading] + [text for _, text in rows])


BOX_ROW_HEIGHT = 30.0
BOX_THICKNESS = 14.0
BOX_FILL_ALPHA = 70
WHISKER_FACTOR = 1.5
OUTLIER_RADIUS = 2.6
LEGEND_SWATCH = 10.0


@dataclass(frozen=True)
class LegendEntry:
    slot: int
    label: str


@dataclass(frozen=True)
class BoxStats:
    count: int
    minimum: float
    q1: float
    median: float
    q3: float
    maximum: float
    whisker_low: float
    whisker_high: float
    outliers: tuple[float, ...]

    @property
    def spread(self) -> float:
        return self.maximum - self.minimum


def box_stats(values: Sequence[float]) -> BoxStats | None:
    """Five-number summary using the same quartile rule as the benchmark engine."""
    ordered = sorted(float(value) for value in values if math.isfinite(float(value)))
    if not ordered:
        return None
    count = len(ordered)
    middle = count // 2
    median = _median(ordered)
    if count == 1:
        q1 = q3 = ordered[0]
    else:
        lower = ordered[:middle]
        upper = ordered[middle:] if count % 2 == 0 else ordered[middle + 1 :]
        q1 = _median(lower) if lower else ordered[0]
        q3 = _median(upper) if upper else ordered[-1]
    fence = WHISKER_FACTOR * (q3 - q1)
    inside = [value for value in ordered if q1 - fence <= value <= q3 + fence]
    whisker_low = min(inside) if inside else q1
    whisker_high = max(inside) if inside else q3
    outliers = tuple(value for value in ordered if value < whisker_low or value > whisker_high)
    return BoxStats(
        count=count,
        minimum=ordered[0],
        q1=q1,
        median=median,
        q3=q3,
        maximum=ordered[-1],
        whisker_low=whisker_low,
        whisker_high=whisker_high,
        outliers=outliers,
    )


def _median(ordered: Sequence[float]) -> float:
    count = len(ordered)
    middle = count // 2
    if count % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


@dataclass(frozen=True)
class BoxItem:
    key: str
    label: str
    values: tuple[float, ...] = ()
    slot: int = 0
    note: str = ""
    detail: str = ""


def _paint_legend(
    painter: QPainter,
    theme: Theme,
    entries: Sequence[LegendEntry],
    font: QFont,
    left: float,
    top: float,
) -> None:
    metrics = QFontMetricsF(font)
    painter.setFont(font)
    x = left
    for entry in entries:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.series[entry.slot % len(theme.series)]))
        painter.drawRoundedRect(
            QRectF(x, top + (metrics.height() - LEGEND_SWATCH) / 2, LEGEND_SWATCH, LEGEND_SWATCH),
            2.5,
            2.5,
        )
        painter.setPen(QColor(theme.ink_secondary))
        width = metrics.horizontalAdvance(entry.label)
        painter.drawText(
            QRectF(x + LEGEND_SWATCH + 6.0, top, width + 2.0, metrics.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            entry.label,
        )
        x += LEGEND_SWATCH + 6.0 + width + 16.0


class BoxPlotChart(_Chart):
    """Horizontal box plots: one row per algorithm, box = Q1-Q3, line = median."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[BoxItem] = []
        self._stats: dict[str, BoxStats] = {}
        self._legend: list[LegendEntry] = []
        self._unit_kind = UNIT_COUNT
        self._axis_label = ""
        self._log_scale = False
        self._relative = False
        self._log_active = False
        self._shape: dict[str, BoxStats] = {}
        self._hover = -1
        self._plot = QRectF()
        self._scale_low = 0.0
        self._scale_high = 1.0
        self._empty_text = "Run an analysis to see the distribution."

    def set_data(
        self,
        title: str,
        subtitle: str,
        items: Sequence[BoxItem],
        unit_kind: str,
        axis_label: str,
        log_scale: bool,
        legend: Sequence[LegendEntry] = (),
        relative: bool = False,
    ) -> None:
        self._title = title
        self._subtitle = subtitle
        self._items = list(items)
        self._relative = relative
        self._stats = {}
        self._shape = {}
        for item in self._items:
            stats = box_stats(item.values)
            if stats is None:
                continue
            self._stats[item.key] = stats
            shape = stats
            if relative:
                if stats.median > 0:
                    shape = box_stats([value / stats.median for value in item.values]) or stats
                else:
                    shape = box_stats([1.0] * stats.count) or stats
            self._shape[item.key] = shape
        self._legend = list(legend)
        self._unit_kind = unit_kind
        self._axis_label = axis_label
        self._log_scale = log_scale
        self._hover = -1
        self.setMinimumHeight(int(self.sizeHint().height()))
        self.updateGeometry()
        self.update()

    def _legend_height(self) -> float:
        if not self._legend:
            return 0.0
        return QFontMetricsF(_font(self.font(), -1.0)).height() + 8.0

    def sizeHint(self) -> QSize:
        rows = max(1, len(self._items))
        height = self._header_height() + self._legend_height() + rows * BOX_ROW_HEIGHT + 58
        return QSize(560, int(height))

    def _position(self, value: float) -> float:
        plot = self._plot
        span = self._scale_high - self._scale_low
        if self._logarithmic():
            if value <= 0:
                return plot.left()
            share = (math.log10(value) - self._scale_low) / span if span else 0.0
        else:
            share = (value - self._scale_low) / span if span else 0.0
        return plot.left() + max(0.0, min(1.0, share)) * plot.width()

    def _logarithmic(self) -> bool:
        return self._log_active

    def _relative_ticks(self) -> list[float]:
        low = min((shape.minimum for shape in self._shape.values()), default=1.0)
        high = max((shape.maximum for shape in self._shape.values()), default=1.0)
        low, high = min(low, 1.0), max(high, 1.0)
        padding = max(0.01, (high - low) * 0.08)
        low, high = max(0.0, low - padding), high + padding
        step = nice_step(high - low, 5)
        first = math.floor(low / step + 1e-9)
        last = math.ceil(high / step - 1e-9)
        return [round(index * step, 10) for index in range(first, last + 1)]

    def _unit(self) -> AxisUnit:
        maximum = max((stats.maximum for stats in self._stats.values()), default=1.0)
        return pick_unit(self._unit_kind, maximum)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        self._paint_frame(painter)
        if not self._items:
            self._paint_empty(painter)
            return

        theme = self.theme
        unit = self._unit()
        label_font = _font(self.font())
        small_font = _font(self.font(), -1.0)
        label_metrics = QFontMetricsF(label_font)
        small_metrics = QFontMetricsF(small_font)

        if self._legend:
            _paint_legend(painter, theme, self._legend, small_font, 14.0, self._header_height() - 4.0)

        label_width = min(
            200.0,
            max((label_metrics.horizontalAdvance(item.label) for item in self._items), default=60.0),
        )
        value_texts = {
            key: format_value(stats.median, pick_unit(self._unit_kind, stats.median))
            for key, stats in self._stats.items()
        }
        value_width = max(
            (label_metrics.horizontalAdvance(text) for text in value_texts.values()), default=40.0
        )

        top = self._header_height() + self._legend_height()
        left = 14.0 + label_width + 12.0
        right = self.width() - 14.0 - value_width - 14.0
        bottom = top + len(self._items) * BOX_ROW_HEIGHT
        self._plot = QRectF(left, top, max(40.0, right - left), bottom - top)
        plot = self._plot

        maximum = max((stats.maximum for stats in self._stats.values()), default=1.0)
        positive = [
            value
            for stats in self._stats.values()
            for value in (stats.minimum, stats.maximum)
            if value > 0
        ]
        self._log_active = self._log_scale and not self._relative and bool(positive)
        if self._relative:
            ticks = self._relative_ticks()
            self._scale_low, self._scale_high = ticks[0], ticks[-1]
            decimals = 3 if len(ticks) > 1 and ticks[1] - ticks[0] < 0.01 else 2
            tick_texts = [f"{tick:.{decimals}f}×" for tick in ticks]
        else:
            ticks, self._scale_low, self._scale_high = scaled_ticks(
                unit,
                min(positive) if positive else None,
                maximum if maximum > 0 else unit.divisor,
                self._log_scale,
            )
            tick_values = [tick / unit.divisor for tick in ticks]
            compact = max(tick_values) >= COMPACT_THRESHOLD
            tick_texts = [format_tick(shown, compact) for shown in tick_values]
        painter.setFont(small_font)
        last_right = -1e9
        for tick, text in zip(ticks, tick_texts):
            x = self._position(tick)
            painter.setPen(_pen(theme.axis if self._relative and tick == 1.0 else theme.grid))
            painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
            width = small_metrics.horizontalAdvance(text)
            if x - width / 2 > last_right + 6.0:
                painter.setPen(QColor(theme.ink_muted))
                painter.drawText(
                    QRectF(x - 40.0, plot.bottom() + 4.0, 80.0, small_metrics.height()),
                    Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                    text,
                )
                last_right = x + width / 2
        if not self._relative:
            painter.setPen(_pen(theme.axis))
            painter.drawLine(plot.topLeft(), plot.bottomLeft())

        axis_title = f"{self._axis_label} ({unit.label})" if unit.label else self._axis_label
        if self._relative:
            axis_title = f"{self._axis_label}, relative to each algorithm's own median (1.00×)"
        elif self._logarithmic():
            axis_title += ", log scale"
        painter.setFont(small_font)
        painter.setPen(QColor(theme.ink_secondary))
        painter.drawText(
            QRectF(plot.left(), plot.bottom() + 6.0 + small_metrics.height(), plot.width(), small_metrics.height()),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
            axis_title,
        )

        surface = QColor(theme.surface)
        for row, item in enumerate(self._items):
            center = plot.top() + row * BOX_ROW_HEIGHT + BOX_ROW_HEIGHT / 2
            if row == self._hover:
                painter.fillRect(
                    QRectF(8.0, center - BOX_ROW_HEIGHT / 2, self.width() - 16.0, BOX_ROW_HEIGHT),
                    QColor(theme.hover),
                )
            painter.setFont(label_font)
            painter.setPen(QColor(theme.ink))
            painter.drawText(
                QRectF(14.0, center - BOX_ROW_HEIGHT / 2, label_width, BOX_ROW_HEIGHT),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                label_metrics.elidedText(item.label, Qt.TextElideMode.ElideRight, label_width),
            )

            stats = self._stats.get(item.key)
            if stats is None:
                painter.setFont(small_font)
                painter.setPen(QColor(theme.ink_muted))
                painter.drawText(
                    QRectF(plot.left() + 8.0, center - BOX_ROW_HEIGHT / 2, plot.width() + value_width, BOX_ROW_HEIGHT),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    small_metrics.elidedText(
                        item.note or "not measured",
                        Qt.TextElideMode.ElideRight,
                        plot.width() + value_width - 8.0,
                    ),
                )
                continue

            color = QColor(theme.series[item.slot % len(theme.series)])
            shape = self._shape.get(item.key, stats)
            low = self._position(shape.whisker_low)
            high = self._position(shape.whisker_high)
            first = self._position(shape.q1)
            third = self._position(shape.q3)
            middle = self._position(shape.median)
            tip = max([high, middle] + [self._position(value) for value in shape.outliers])
            if self._relative:
                tip = plot.right()

            if high - low >= 1.0:
                painter.setPen(_pen(theme.ink_secondary, 1.4))
                painter.drawLine(QPointF(low, center), QPointF(high, center))
                for cap in (low, high):
                    painter.drawLine(QPointF(cap, center - 4.0), QPointF(cap, center + 4.0))

            if third - first >= 2.0:
                box = QRectF(first, center - BOX_THICKNESS / 2, third - first, BOX_THICKNESS)
                fill = QColor(color)
                fill.setAlpha(BOX_FILL_ALPHA + (30 if row == self._hover else 0))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(surface)
                painter.drawRoundedRect(box, 3.0, 3.0)
                painter.setBrush(fill)
                painter.setPen(_pen(color.name(), 1.5))
                painter.drawRoundedRect(box, 3.0, 3.0)
                painter.setPen(_pen(theme.ink, 2.0))
                painter.drawLine(
                    QPointF(middle, center - BOX_THICKNESS / 2 - 2.0),
                    QPointF(middle, center + BOX_THICKNESS / 2 + 2.0),
                )
            else:
                painter.setPen(_pen(color.name(), 3.0))
                painter.drawLine(
                    QPointF(middle, center - BOX_THICKNESS / 2 - 1.0),
                    QPointF(middle, center + BOX_THICKNESS / 2 + 1.0),
                )

            painter.setBrush(surface)
            painter.setPen(_pen(color.name(), 1.4))
            for value in shape.outliers:
                painter.drawEllipse(QPointF(self._position(value), center), OUTLIER_RADIUS, OUTLIER_RADIUS)

            painter.setFont(label_font)
            painter.setPen(QColor(theme.ink))
            painter.drawText(
                QRectF(tip + 9.0, center - BOX_ROW_HEIGHT / 2, value_width + 14.0, BOX_ROW_HEIGHT),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                value_texts[item.key],
            )

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        position = event.position()
        row = -1
        if self._items and self._plot.top() <= position.y() < self._plot.bottom():
            row = int((position.y() - self._plot.top()) // BOX_ROW_HEIGHT)
        if row != self._hover:
            self._hover = row
            self.update()
        if 0 <= row < len(self._items):
            QToolTip.showText(event.globalPosition().toPoint(), self._tooltip(self._items[row]), self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, event: object) -> None:
        if self._hover != -1:
            self._hover = -1
            self.update()

    def _tooltip(self, item: BoxItem) -> str:
        label = html.escape(item.label)
        stats = self._stats.get(item.key)
        if stats is None:
            return f"<b>{label}</b><br>{html.escape(item.note or 'not measured')}"
        def shown(value: float) -> str:
            return html.escape(format_value(value, pick_unit(self._unit_kind, value)))

        lines = [
            f"<b>{label}</b>",
            f"Median: <b>{shown(stats.median)}</b>",
            f"Q1 – Q3: {shown(stats.q1)} – {shown(stats.q3)}",
            f"Min – max: {shown(stats.minimum)} – {shown(stats.maximum)}",
            f"Samples: {stats.count}"
            + (f" ({len(stats.outliers)} beyond the whiskers)" if stats.outliers else ""),
        ]
        if stats.spread == 0 and stats.count > 1:
            lines.append("Identical in every sample")
        elif stats.median > 0:
            lines.append(f"IQR is {(stats.q3 - stats.q1) / stats.median:.1%} of the median")
        if item.detail:
            lines.extend(html.escape(line) for line in item.detail.splitlines())
        return "<br>".join(lines)


QUALITY_ROW_HEIGHT = 30.0
QUALITY_HEADER_HEIGHT = 26.0
QUALITY_COLUMNS = ("Algorithm", "Correctness", "Verified runs", "Declared", "Stability test")
QUALITY_GLYPHS = {"good": "✓", "warning": "▲", "serious": "◆", "critical": "✕", "neutral": "–"}


@dataclass(frozen=True)
class QualityItem:
    key: str
    algorithm: str
    owner: str
    level: str
    correctness: str
    verified_runs: int
    total_runs: int
    declared: str
    stability_level: str
    stability: str
    note: str = ""


class QualityMatrix(_Chart):
    """Pass/fail matrix for correctness and stability, one row per algorithm."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[QualityItem] = []
        self._hover = -1
        self._top = 0.0
        self._title = "Correctness and stability"
        self._subtitle = (
            "Every measured run is checked against Python's sorted() or a direct search; "
            "stability is tested on records with equal keys."
        )
        self._empty_text = "Run an analysis to see the verification results."
        self.setMinimumHeight(160)

    def set_items(self, items: Sequence[QualityItem]) -> None:
        self._items = list(items)
        self._hover = -1
        self.setMinimumHeight(int(self.sizeHint().height()))
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        rows = max(1, len(self._items))
        height = self._header_height() + QUALITY_HEADER_HEIGHT + rows * QUALITY_ROW_HEIGHT + 14
        return QSize(640, int(height))

    def _columns(self) -> list[tuple[float, float]]:
        usable = self.width() - 28.0
        shares = (0.27, 0.17, 0.22, 0.13, 0.21)
        columns: list[tuple[float, float]] = []
        x = 14.0
        for share in shares:
            columns.append((x, usable * share))
            x += usable * share
        return columns

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        self._paint_frame(painter)
        if not self._items:
            self._paint_empty(painter)
            return

        theme = self.theme
        label_font = _font(self.font())
        bold_font = _font(self.font(), 0.0, True)
        small_font = _font(self.font(), -1.0, True)
        metrics = QFontMetricsF(label_font)
        columns = self._columns()
        top = self._header_height()
        self._top = top + QUALITY_HEADER_HEIGHT

        painter.setFont(small_font)
        painter.setPen(QColor(theme.ink_muted))
        for (x, width), name in zip(columns, QUALITY_COLUMNS):
            painter.drawText(
                QRectF(x, top, width - 8.0, QUALITY_HEADER_HEIGHT),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                name.upper(),
            )
        painter.setPen(_pen(theme.axis))
        painter.drawLine(QPointF(14.0, self._top), QPointF(self.width() - 14.0, self._top))

        for row, item in enumerate(self._items):
            y = self._top + row * QUALITY_ROW_HEIGHT
            cell = QRectF(0.0, y, 0.0, QUALITY_ROW_HEIGHT)
            if row == self._hover:
                painter.fillRect(QRectF(8.0, y, self.width() - 16.0, QUALITY_ROW_HEIGHT), QColor(theme.hover))
            if row:
                painter.setPen(_pen(theme.grid))
                painter.drawLine(QPointF(14.0, y), QPointF(self.width() - 14.0, y))

            x, width = columns[0]
            painter.setFont(bold_font)
            painter.setPen(QColor(theme.ink))
            name_width = QFontMetricsF(bold_font).horizontalAdvance(item.algorithm)
            painter.drawText(
                QRectF(x, y, width - 8.0, cell.height()),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                item.algorithm,
            )
            painter.setFont(label_font)
            painter.setPen(QColor(theme.ink_muted))
            painter.drawText(
                QRectF(x + name_width + 8.0, y, max(0.0, width - name_width - 16.0), cell.height()),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                metrics.elidedText(item.owner, Qt.TextElideMode.ElideRight, max(0.0, width - name_width - 16.0)),
            )

            x, width = columns[1]
            self._paint_status(painter, QRectF(x, y, width - 8.0, cell.height()), item.level, item.correctness)

            x, width = columns[2]
            meter = QRectF(x, y + cell.height() / 2 - 3.0, min(90.0, width * 0.5), 6.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.grid))
            painter.drawRoundedRect(meter, 3.0, 3.0)
            if item.total_runs > 0 and item.verified_runs > 0:
                share = min(1.0, item.verified_runs / item.total_runs)
                painter.setBrush(QColor(theme.status_color(item.level)))
                painter.drawRoundedRect(
                    QRectF(meter.left(), meter.top(), max(6.0, meter.width() * share), meter.height()),
                    3.0,
                    3.0,
                )
            painter.setFont(label_font)
            painter.setPen(QColor(theme.ink_secondary))
            painter.drawText(
                QRectF(meter.right() + 10.0, y, width - meter.width() - 18.0, cell.height()),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                f"{item.verified_runs} / {item.total_runs}" if item.total_runs else "–",
            )

            x, width = columns[3]
            painter.setPen(QColor(theme.ink_secondary))
            painter.drawText(
                QRectF(x, y, width - 8.0, cell.height()),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                item.declared,
            )

            x, width = columns[4]
            self._paint_status(
                painter, QRectF(x, y, width - 4.0, cell.height()), item.stability_level, item.stability
            )

    def _paint_status(self, painter: QPainter, rect: QRectF, level: str, text: str) -> None:
        theme = self.theme
        glyph = QUALITY_GLYPHS.get(level, QUALITY_GLYPHS["neutral"])
        glyph_font = _font(self.font(), 0.0, True)
        painter.setFont(glyph_font)
        painter.setPen(QColor(theme.status_color(level)))
        painter.drawText(
            QRectF(rect.left(), rect.top(), 16.0, rect.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            glyph,
        )
        label_font = _font(self.font())
        painter.setFont(label_font)
        painter.setPen(QColor(theme.ink if level != "neutral" else theme.ink_secondary))
        painter.drawText(
            QRectF(rect.left() + 18.0, rect.top(), rect.width() - 18.0, rect.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            QFontMetricsF(label_font).elidedText(text, Qt.TextElideMode.ElideRight, rect.width() - 18.0),
        )

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        position = event.position()
        row = -1
        if self._items and position.y() >= self._top:
            row = int((position.y() - self._top) // QUALITY_ROW_HEIGHT)
            if row >= len(self._items):
                row = -1
        if row != self._hover:
            self._hover = row
            self.update()
        if row >= 0:
            item = self._items[row]
            lines = [
                f"<b>{html.escape(item.algorithm)}</b> · {html.escape(item.owner)}",
                f"Correctness: {html.escape(item.correctness)}",
                f"Stability: {html.escape(item.stability)} (declared {html.escape(item.declared.lower())})",
            ]
            if item.note:
                lines.append(html.escape(item.note))
            QToolTip.showText(event.globalPosition().toPoint(), "<br>".join(lines), self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, event: object) -> None:
        if self._hover != -1:
            self._hover = -1
            self.update()


PREVIEW_POINT_LIMIT = 260
PREVIEW_DOT_RADIUS = 1.9


def sample_evenly(values: Sequence[float], limit: int) -> list[tuple[int, float]]:
    count = len(values)
    if count <= limit:
        return [(index, float(values[index])) for index in range(count)]
    step = (count - 1) / (limit - 1)
    picks = sorted({int(round(index * step)) for index in range(limit)})
    return [(index, float(values[index])) for index in picks]


class ShapePreview(_Chart):
    """Dot plot of the list itself: position on x, value on y."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._points: list[tuple[int, float]] = []
        self._size = 0
        self._low = 0.0
        self._high = 1.0
        self._plot = QRectF()
        self._empty_text = "The list is empty or not numeric."
        self.setMinimumHeight(190)
        self.setMouseTracking(True)

    def set_values(self, values: Sequence[object], title: str, subtitle: str) -> None:
        self._title = title
        self._subtitle = subtitle
        numeric: list[float] = []
        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                numeric = []
                break
            numeric.append(float(value))
        self._size = len(numeric)
        self._points = sample_evenly(numeric, PREVIEW_POINT_LIMIT) if numeric else []
        if numeric:
            self._low, self._high = min(numeric), max(numeric)
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(420, 220)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        self._paint_frame(painter)
        if not self._points:
            self._paint_empty(painter)
            return

        theme = self.theme
        small_font = _font(self.font(), -1.0)
        metrics = QFontMetricsF(small_font)
        low_text = format_tick(self._low, abs(self._low) >= COMPACT_THRESHOLD)
        high_text = format_tick(self._high, abs(self._high) >= COMPACT_THRESHOLD)
        tick_width = max(metrics.horizontalAdvance(low_text), metrics.horizontalAdvance(high_text))

        top = self._header_height() + 4.0
        left = 14.0 + tick_width + 8.0
        right = self.width() - 16.0
        bottom = self.height() - 12.0 - metrics.height() - 6.0
        self._plot = QRectF(left, top, max(40.0, right - left), max(30.0, bottom - top))
        plot = self._plot

        painter.setPen(_pen(theme.grid))
        painter.drawLine(plot.topLeft(), plot.topRight())
        painter.setPen(_pen(theme.axis))
        painter.drawLine(plot.bottomLeft(), plot.bottomRight())

        painter.setFont(small_font)
        painter.setPen(QColor(theme.ink_muted))
        painter.drawText(
            QRectF(14.0, plot.top() - metrics.height() / 2, tick_width, metrics.height()),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            high_text,
        )
        painter.drawText(
            QRectF(14.0, plot.bottom() - metrics.height() / 2, tick_width, metrics.height()),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            low_text,
        )
        painter.drawText(
            QRectF(plot.left(), plot.bottom() + 5.0, plot.width(), metrics.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
            "position 0",
        )
        painter.drawText(
            QRectF(plot.left(), plot.bottom() + 5.0, plot.width(), metrics.height()),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop,
            f"position {max(0, self._size - 1):,}",
        )

        span = self._high - self._low
        last = max(1, self._size - 1)
        inset = 5.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.accent))
        for index, value in self._points:
            x = plot.left() + inset + (index / last) * (plot.width() - 2 * inset)
            share = (value - self._low) / span if span else 0.5
            y = plot.bottom() - inset - share * (plot.height() - 2 * inset)
            painter.drawEllipse(QPointF(x, y), PREVIEW_DOT_RADIUS, PREVIEW_DOT_RADIUS)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        position = event.position()
        if not self._points or not self._plot.adjusted(-4, -4, 4, 4).contains(position):
            QToolTip.hideText()
            return
        last = max(1, self._size - 1)
        share = (position.x() - self._plot.left() - 5.0) / max(1.0, self._plot.width() - 10.0)
        target = max(0.0, min(1.0, share)) * last
        index, value = min(self._points, key=lambda point: abs(point[0] - target))
        QToolTip.showText(
            event.globalPosition().toPoint(),
            f"position {index:,}<br><b>{format_tick(value, False)}</b>",
            self,
        )
