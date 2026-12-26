from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QIcon, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QButtonGroup,
    QGridLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLayout,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from team_workbench.gui.theme import active_theme

LEVEL_NEUTRAL = "neutral"

STATUS_ICON_SIZE = 12
PAGE_MARGIN = 18
PAGE_SPACING = 14
CARD_MARGIN = 16
STEP_BADGE_SIZE = 22
HEADER_PADDING = 20
COLLAPSED_MARK = "▸"
EXPANDED_MARK = "▾"

COMPLEXITY_GLYPHS = (("^2", "²"), ("log3", "log₃"))

@dataclass(frozen=True)
class Cell:
    text: str
    sort_key: Any = None
    numeric: bool = False
    tooltip: str = ""
    level: str = ""
    bold: bool = False


class SortableItem(QTableWidgetItem):
    def __lt__(self, other: QTableWidgetItem) -> bool:
        mine = self.data(Qt.ItemDataRole.UserRole)
        theirs = other.data(Qt.ItemDataRole.UserRole)
        if mine is None and theirs is None:
            return self.text() < other.text()
        if mine is None:
            return False
        if theirs is None:
            return True
        try:
            return bool(mine < theirs)
        except TypeError:
            return str(mine) < str(theirs)


_STATUS_ICONS: dict[tuple[str, str], QIcon] = {}


def status_icon(level: str) -> QIcon:
    theme = active_theme()
    key = (theme.name, level)
    if key not in _STATUS_ICONS:
        pixmap = QPixmap(STATUS_ICON_SIZE, STATUS_ICON_SIZE)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        center = QPointF(STATUS_ICON_SIZE / 2, STATUS_ICON_SIZE / 2)
        if level == LEVEL_NEUTRAL:
            pen = QPen(QColor(theme.ink_muted))
            pen.setWidthF(1.5)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(center, 3.5, 3.5)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.status_color(level)))
            painter.drawEllipse(center, 4.5, 4.5)
        painter.end()
        _STATUS_ICONS[key] = QIcon(pixmap)
    return _STATUS_ICONS[key]


def make_table(
    headers: Sequence[str],
    sortable: bool = True,
    tooltips: dict[str, str] | None = None,
) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(list(headers))
    for column, name in enumerate(headers):
        tooltip = (tooltips or {}).get(name)
        if tooltip:
            table.horizontalHeaderItem(column).setToolTip(tooltip)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setAlternatingRowColors(False)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(30)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setStretchLastSection(True)
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
    table.setSortingEnabled(sortable)
    table.resizeColumnsToContents()
    for column in range(table.columnCount() - 1):
        table.setColumnWidth(column, table.columnWidth(column) + HEADER_PADDING)
    return table


def fill_table(
    table: QTableWidget,
    rows: Sequence[Sequence[Cell]],
    resize: bool | None = None,
) -> None:
    if resize is None:
        resize = table.rowCount() == 0
    sortable = table.isSortingEnabled()
    table.setSortingEnabled(False)
    table.setRowCount(len(rows))
    for column, cell in enumerate(rows[0] if rows else ()):
        header_item = table.horizontalHeaderItem(column)
        if header_item is not None:
            header_item.setTextAlignment(
                Qt.AlignmentFlag.AlignVCenter
                | (Qt.AlignmentFlag.AlignRight if cell.numeric else Qt.AlignmentFlag.AlignLeft)
            )
    for row_index, row in enumerate(rows):
        for column, cell in enumerate(row):
            item = SortableItem(cell.text)
            item.setData(Qt.ItemDataRole.UserRole, cell.sort_key)
            alignment = Qt.AlignmentFlag.AlignVCenter | (
                Qt.AlignmentFlag.AlignRight if cell.numeric else Qt.AlignmentFlag.AlignLeft
            )
            item.setTextAlignment(alignment)
            if cell.tooltip:
                item.setToolTip(cell.tooltip)
            if cell.level:
                item.setIcon(status_icon(cell.level))
            if cell.bold:
                font = QFont(table.font())
                font.setWeight(QFont.Weight.DemiBold)
                item.setFont(font)
            table.setItem(row_index, column, item)
    table.setSortingEnabled(sortable)
    if resize:
        table.resizeColumnsToContents()
        for column in range(table.columnCount() - 1):
            table.setColumnWidth(column, min(320, table.columnWidth(column) + 18))


def pretty_complexity(text: str) -> str:
    for plain, glyph in COMPLEXITY_GLYPHS:
        text = text.replace(plain, glyph)
    return text


def heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Heading")
    label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    return label


def muted(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setObjectName("Muted")
    label.setWordWrap(True)
    label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
    return label


def hint(text: str = "") -> QLabel:
    label = muted(text)
    label.setObjectName("Hint")
    return label


def field_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("FieldLabel")
    return label


def card(*widgets: QWidget, margins: int = CARD_MARGIN, spacing: int = 10) -> QFrame:
    frame = QFrame()
    frame.setObjectName("Card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(margins, margins, margins, margins)
    layout.setSpacing(spacing)
    for widget in widgets:
        layout.addWidget(widget)
    return frame


def page_header(title: str, caption: str) -> QWidget:
    holder = QWidget()
    layout = QVBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(2)
    title_label = QLabel(title)
    title_label.setObjectName("PageTitle")
    caption_label = QLabel(caption)
    caption_label.setObjectName("PageCaption")
    caption_label.setWordWrap(True)
    layout.addWidget(title_label)
    layout.addWidget(caption_label)
    holder.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
    return holder


def styled_browser(placeholder: str = "") -> QTextBrowser:
    theme = active_theme()
    browser = QTextBrowser()
    browser.setOpenExternalLinks(False)
    browser.document().setDocumentMargin(6)
    browser.document().setDefaultStyleSheet(
        f"h3 {{ font-size: 15px; font-weight: 600; margin-top: 0; margin-bottom: 6px; }}"
        f"h4 {{ font-size: 13px; font-weight: 600; margin-top: 14px; margin-bottom: 4px; }}"
        f"p {{ margin-top: 0; margin-bottom: 8px; }}"
        f"td {{ padding: 3px 14px 3px 0; }}"
        f"td.key {{ color: {theme.ink_secondary}; }}"
        f".label {{ color: {theme.ink_muted}; font-size: 11px; font-weight: 700; }}"
        f".muted {{ color: {theme.ink_muted}; }}"
        f".lead {{ font-size: 14px; font-weight: 600; }}"
    )
    if placeholder:
        browser.setPlaceholderText(placeholder)
    return browser


class Section(QFrame):
    def __init__(
        self,
        title: str,
        caption: str = "",
        step: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(CARD_MARGIN, 14, CARD_MARGIN, CARD_MARGIN)
        outer.setSpacing(12)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(10)
        if step is not None:
            badge = QLabel(str(step))
            badge.setObjectName("StepBadge")
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setFixedSize(STEP_BADGE_SIZE, STEP_BADGE_SIZE)
            header.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        titles = QVBoxLayout()
        titles.setContentsMargins(0, 0, 0, 0)
        titles.setSpacing(1)
        self._title = QLabel(title)
        self._title.setObjectName("SectionTitle")
        titles.addWidget(self._title)
        if caption:
            caption_label = QLabel(caption)
            caption_label.setObjectName("Muted")
            caption_label.setWordWrap(True)
            titles.addWidget(caption_label)
        header.addLayout(titles, 1)
        self._header = header
        outer.addLayout(header)

        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(10)
        outer.addLayout(self.body)

    def add(self, item: QWidget | QLayout, stretch: int = 0) -> None:
        if isinstance(item, QLayout):
            self.body.addLayout(item, stretch)
        else:
            self.body.addWidget(item, stretch)

    def add_header_widget(self, widget: QWidget) -> None:
        self._header.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)


class Disclosure(QWidget):
    def __init__(
        self,
        title: str,
        content: QWidget,
        expanded: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._content = content
        self._toggle = QPushButton()
        self._toggle.setObjectName("Disclosure")
        self._toggle.setCheckable(True)
        self._toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._toggle.toggled.connect(self.set_expanded)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self._toggle, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(content)
        self._toggle.setChecked(expanded)
        self.set_expanded(expanded)


    def set_expanded(self, expanded: bool) -> None:
        if self._toggle.isChecked() != expanded:
            self._toggle.setChecked(expanded)
            return
        mark = EXPANDED_MARK if expanded else COLLAPSED_MARK
        verb = "Hide" if expanded else "Show"
        self._toggle.setText(f"{mark}  {verb} {self._title}")
        self._content.setVisible(expanded)


def segmented(*buttons: QPushButton) -> QFrame:
    frame = QFrame()
    frame.setObjectName("Segmented")
    layout = QHBoxLayout(frame)
    layout.setContentsMargins(3, 3, 3, 3)
    layout.setSpacing(2)
    group = QButtonGroup(frame)
    group.setExclusive(True)
    for button in buttons:
        button.setObjectName("Segment")
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        group.addButton(button)
        layout.addWidget(button)
    frame.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    return frame


class StatTile(QFrame):
    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Tile")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(2)
        self._label = QLabel(label)
        self._label.setObjectName("Secondary")
        self._value = QLabel("–")
        self._value.setObjectName("TileValue")
        self._caption = QLabel("")
        self._caption.setObjectName("Hint")
        self._caption.setWordWrap(True)
        layout.addWidget(self._label)
        layout.addWidget(self._value)
        layout.addWidget(self._caption)

    def set_value(self, value: str, caption: str = "") -> None:
        self._value.setText(value)
        self._caption.setText(caption)


def pill(text: str = "", level: str = "") -> QLabel:
    label = QLabel(text)
    label.setObjectName("Pill")
    label.setProperty("level", level)
    label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    return label


def set_pill(label: QLabel, text: str, level: str = "") -> None:
    label.setText(text)
    if label.property("level") != level:
        label.setProperty("level", level)
        label.style().unpolish(label)
        label.style().polish(label)


def chart_card(chart: QWidget) -> QFrame:
    frame = QFrame()
    frame.setObjectName("ChartCard")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(3, 3, 3, 3)
    layout.addWidget(chart)
    return frame


TILE_HEIGHT = 60
TILE_GLYPH_WIDTH = 44.0
TILE_GLYPH_HEIGHT = 28.0
TILE_RADIUS = 8.0


@dataclass(frozen=True)
class ShapeOption:
    key: str
    title: str
    caption: str
    tooltip: str
    pattern: tuple[float, ...]


class ShapeTile(QAbstractButton):
    """Selectable tile with a miniature bar sketch of a list order."""

    def __init__(self, option: ShapeOption, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.option = option
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(option.tooltip)
        self.setFixedHeight(TILE_HEIGHT)
        self.setMinimumWidth(150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def sizeHint(self) -> QSize:
        return QSize(190, TILE_HEIGHT)

    def paintEvent(self, event: QPaintEvent) -> None:
        theme = active_theme()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not self.isEnabled():
            painter.setOpacity(0.45)
        checked = self.isChecked()
        frame = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        if checked:
            background, border, width = theme.accent_soft, theme.accent, 1.6
        elif self.underMouse() and self.isEnabled():
            background, border, width = theme.hover, theme.axis, 1.0
        else:
            background, border, width = theme.field, theme.border, 1.0
        outline = QPen(QColor(border))
        outline.setWidthF(width)
        painter.setPen(outline)
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(frame, TILE_RADIUS, TILE_RADIUS)
        if self.hasFocus() and not checked:
            focus = QPen(QColor(theme.accent))
            focus.setWidthF(1.0)
            painter.setPen(focus)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(frame, TILE_RADIUS, TILE_RADIUS)

        glyph = QRectF(
            frame.left() + 12.0,
            frame.center().y() - TILE_GLYPH_HEIGHT / 2,
            TILE_GLYPH_WIDTH,
            TILE_GLYPH_HEIGHT,
        )
        pattern = self.option.pattern
        slot = glyph.width() / max(1, len(pattern))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.accent if checked else theme.ink_muted))
        for index, share in enumerate(pattern):
            height = max(2.0, glyph.height() * share)
            painter.drawRoundedRect(
                QRectF(glyph.left() + index * slot, glyph.bottom() - height, max(1.5, slot - 1.5), height),
                1.0,
                1.0,
            )

        title_font = QFont(self.font())
        title_font.setWeight(QFont.Weight.DemiBold)
        caption_font = QFont(self.font())
        caption_font.setPointSizeF(max(7.0, self.font().pointSizeF() - 1.5))
        title_metrics = QFontMetricsF(title_font)
        caption_metrics = QFontMetricsF(caption_font)
        text_left = glyph.right() + 12.0
        text_width = max(10.0, frame.right() - 10.0 - text_left)
        block = title_metrics.height() + caption_metrics.height()
        top = frame.center().y() - block / 2
        painter.setFont(title_font)
        painter.setPen(QColor(theme.accent if checked else theme.ink))
        painter.drawText(
            QRectF(text_left, top, text_width, title_metrics.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            title_metrics.elidedText(self.option.title, Qt.TextElideMode.ElideRight, text_width),
        )
        painter.setFont(caption_font)
        painter.setPen(QColor(theme.ink_secondary if checked else theme.ink_muted))
        painter.drawText(
            QRectF(text_left, top + title_metrics.height(), text_width, caption_metrics.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            caption_metrics.elidedText(self.option.caption, Qt.TextElideMode.ElideRight, text_width),
        )


class ShapePicker(QWidget):
    """Exclusive grid of ShapeTiles with a combo-box-like interface."""

    currentIndexChanged = Signal(int)

    def __init__(
        self,
        options: Sequence[ShapeOption],
        columns: int = 3,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._options = list(options)
        self._tiles: list[ShapeTile] = []
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        for index, option in enumerate(self._options):
            tile = ShapeTile(option)
            self._tiles.append(tile)
            self._group.addButton(tile, index)
            layout.addWidget(tile, index // columns, index % columns)
        if self._tiles:
            self._tiles[0].setChecked(True)
        self._group.idToggled.connect(self._on_toggled)

    def _on_toggled(self, index: int, checked: bool) -> None:
        if checked:
            self.currentIndexChanged.emit(index)

    def count(self) -> int:
        return len(self._options)

    def currentIndex(self) -> int:
        return self._group.checkedId()

    def setCurrentIndex(self, index: int) -> None:
        if 0 <= index < len(self._tiles):
            self._tiles[index].setChecked(True)

    def currentData(self) -> str:
        return self._options[self.currentIndex()].key

    def currentText(self) -> str:
        return self._options[self.currentIndex()].title
