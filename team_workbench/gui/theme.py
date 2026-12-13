from __future__ import annotations

import atexit
from dataclasses import dataclass
from pathlib import Path
import shutil
import tempfile

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle, QStyleOption, QWidget

MARKER_CIRCLE = "circle"
MARKER_SQUARE = "square"
MARKER_DIAMOND = "diamond"

MARKER_TRIANGLE = "triangle"
MARKER_TRIANGLE_DOWN = "triangle_down"
MARKER_CROSS = "cross"
MARKERS = (
    MARKER_CIRCLE,
    MARKER_SQUARE,
    MARKER_DIAMOND,
    MARKER_TRIANGLE,
    MARKER_TRIANGLE_DOWN,
    MARKER_CROSS,
)


@dataclass(frozen=True)
class Theme:
    name: str
    surface: str
    plane: str
    field: str
    raised: str
    ink: str
    ink_secondary: str
    ink_muted: str
    grid: str
    axis: str
    border: str
    hover: str
    series: tuple[str, ...]
    good: str
    warning: str
    serious: str
    critical: str
    on_accent: str
    accent_soft: str
    accent_hover: str
    accent_pressed: str
    good_soft: str
    warning_soft: str
    serious_soft: str
    critical_soft: str

    @property
    def accent(self) -> str:
        return self.series[0]

    def status_color(self, level: str) -> str:
        return {
            "good": self.good,
            "warning": self.warning,
            "serious": self.serious,
            "critical": self.critical,
        }.get(level, self.ink_muted)


LIGHT = Theme(
    name="light",
    surface="#fcfcfb",
    plane="#f9f9f7",
    field="#ffffff",
    raised="#f0efec",
    ink="#0b0b0b",
    ink_secondary="#52514e",
    ink_muted="#898781",
    grid="#e1e0d9",
    axis="#c3c2b7",
    border="#e1e0d9",
    hover="#f0efec",
    series=(
        "#2a78d6",
        "#eb6834",
        "#1baf7a",
        "#eda100",
        "#e87ba4",
        "#008300",
        "#6250d6",
        "#e34948",
    ),
    good="#0ca30c",
    warning="#fab219",
    serious="#ec835a",
    critical="#d03b3b",
    on_accent="#ffffff",
    accent_soft="#e4eefb",
    accent_hover="#236bc2",
    accent_pressed="#1d5ba6",
    good_soft="#e8f5e8",
    warning_soft="#fdf2d9",
    serious_soft="#fcebe2",
    critical_soft="#fae5e5",
)

DARK = Theme(
    name="dark",
    surface="#1a1a19",
    plane="#0d0d0d",
    field="#0d0d0d",
    raised="#2c2c2a",
    ink="#f0efec",
    ink_secondary="#c3c2b7",
    ink_muted="#898781",
    grid="#2c2c2a",
    axis="#383835",
    border="#383835",
    hover="#2c2c2a",
    series=(
        "#3987e5",
        "#d95926",
        "#199e70",
        "#c98500",
        "#d55181",
        "#0ca30c",
        "#9085e9",
        "#e66767",
    ),
    good="#0ca30c",
    warning="#fab219",
    serious="#ec835a",
    critical="#d03b3b",
    on_accent="#ffffff",
    accent_soft="#1b2d45",
    accent_hover="#4f95ea",
    accent_pressed="#2f76cc",
    good_soft="#14281a",
    warning_soft="#33290f",
    serious_soft="#352015",
    critical_soft="#351818",
)

_active = LIGHT
_style: QProxyStyle | None = None

INDICATOR_INSET = 1.5
INDICATOR_RADIUS = 3.0
DISABLED_OPACITY = 0.45


def active_theme() -> Theme:
    return _active


class WorkbenchStyle(QProxyStyle):
    def __init__(self) -> None:
        super().__init__("Fusion")

    def drawPrimitive(
        self,
        element: QStyle.PrimitiveElement,
        option: QStyleOption,
        painter: QPainter,
        widget: QWidget | None = None,
    ) -> None:
        if element in (
            QStyle.PrimitiveElement.PE_IndicatorCheckBox,
            QStyle.PrimitiveElement.PE_IndicatorItemViewItemCheck,
        ):
            self._draw_indicator(option, painter, round_shape=False)
        elif element == QStyle.PrimitiveElement.PE_IndicatorRadioButton:
            self._draw_indicator(option, painter, round_shape=True)
        else:
            super().drawPrimitive(element, option, painter, widget)

    def _draw_indicator(self, option: QStyleOption, painter: QPainter, round_shape: bool) -> None:
        theme = active_theme()
        state = option.state
        checked = bool(state & QStyle.StateFlag.State_On)
        partial = bool(state & QStyle.StateFlag.State_NoChange)
        rect = QRectF(option.rect).adjusted(
            INDICATOR_INSET, INDICATOR_INSET, -INDICATOR_INSET, -INDICATOR_INSET
        )
        side = min(rect.width(), rect.height())
        rect = QRectF(
            rect.center().x() - side / 2, rect.center().y() - side / 2, side, side
        )
        radius = side / 2 if round_shape else INDICATOR_RADIUS

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not state & QStyle.StateFlag.State_Enabled:
            painter.setOpacity(DISABLED_OPACITY)

        if checked or partial:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.accent))
            painter.drawRoundedRect(rect, radius, radius)
            mark = QPen(QColor(theme.on_accent))
            mark.setWidthF(max(1.6, side / 7))
            mark.setCapStyle(Qt.PenCapStyle.RoundCap)
            mark.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(mark)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if round_shape:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(theme.on_accent))
                painter.drawEllipse(rect.center(), side * 0.2, side * 0.2)
            elif checked:
                path = QPainterPath()
                path.moveTo(rect.left() + side * 0.24, rect.top() + side * 0.54)
                path.lineTo(rect.left() + side * 0.43, rect.top() + side * 0.72)
                path.lineTo(rect.left() + side * 0.77, rect.top() + side * 0.30)
                painter.drawPath(path)
            else:
                painter.drawLine(
                    QPointF(rect.left() + side * 0.27, rect.center().y()),
                    QPointF(rect.right() - side * 0.27, rect.center().y()),
                )
        else:
            outline = QPen(QColor(theme.ink_muted))
            outline.setWidthF(1.2)
            painter.setPen(outline)
            painter.setBrush(QColor(theme.field))
            painter.drawRoundedRect(rect, radius, radius)
        painter.restore()


def _system_prefers_dark() -> bool:
    hints = QGuiApplication.styleHints()
    scheme = getattr(hints, "colorScheme", None)
    if scheme is not None:
        return scheme() == Qt.ColorScheme.Dark
    window = QGuiApplication.palette().color(QPalette.ColorRole.Window)
    return window.lightness() < 128


def _palette(theme: Theme) -> QPalette:
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: theme.plane,
        QPalette.ColorRole.WindowText: theme.ink,
        QPalette.ColorRole.Base: theme.field,
        QPalette.ColorRole.AlternateBase: theme.surface,
        QPalette.ColorRole.Text: theme.ink,
        QPalette.ColorRole.Button: theme.raised,
        QPalette.ColorRole.ButtonText: theme.ink,
        QPalette.ColorRole.BrightText: theme.on_accent,
        QPalette.ColorRole.ToolTipBase: theme.surface,
        QPalette.ColorRole.ToolTipText: theme.ink,
        QPalette.ColorRole.Highlight: theme.accent_soft,
        QPalette.ColorRole.HighlightedText: theme.ink,
        QPalette.ColorRole.PlaceholderText: theme.ink_muted,
        QPalette.ColorRole.Link: theme.accent,
        QPalette.ColorRole.Mid: theme.axis,
        QPalette.ColorRole.Midlight: theme.grid,
        QPalette.ColorRole.Dark: theme.axis,
        QPalette.ColorRole.Light: theme.surface,
        QPalette.ColorRole.Shadow: theme.axis,
    }
    for role, color in roles.items():
        palette.setColor(role, QColor(color))
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(theme.ink_muted))
    return palette


ICON_SIZE = 10
_icon_folder: Path | None = None


def _icon_directory() -> Path:
    global _icon_folder
    if _icon_folder is None:
        _icon_folder = Path(tempfile.mkdtemp(prefix="team-workbench-icons-"))
        atexit.register(shutil.rmtree, _icon_folder, True)
    return _icon_folder


def _chevron_icon(name: str, color: str, upward: bool) -> str:
    target = _icon_directory() / f"{name}.png"
    for scale, path in ((1, target), (2, target.with_name(f"{name}@2x.png"))):
        side = ICON_SIZE * scale
        pixmap = QPixmap(side, side)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor(color))
        pen.setWidthF(1.6 * scale)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        near, far = (0.66, 0.34) if upward else (0.34, 0.66)
        path_shape = QPainterPath()
        path_shape.moveTo(side * 0.2, side * near)
        path_shape.lineTo(side * 0.5, side * far)
        path_shape.lineTo(side * 0.8, side * near)
        painter.drawPath(path_shape)
        painter.end()
        pixmap.save(str(path), "PNG")
    return target.as_posix()


def _stylesheet(theme: Theme) -> str:
    down = _chevron_icon(f"{theme.name}-down", theme.ink_secondary, upward=False)
    up = _chevron_icon(f"{theme.name}-up", theme.ink_secondary, upward=True)
    down_off = _chevron_icon(f"{theme.name}-down-off", theme.axis, upward=False)
    up_off = _chevron_icon(f"{theme.name}-up-off", theme.axis, upward=True)
    return f"""
    QToolTip {{
        background: {theme.surface};
        color: {theme.ink};
        border: 1px solid {theme.border};
        border-radius: 4px;
        padding: 6px 8px;
    }}

    QFrame#TopBar {{
        background: {theme.surface};
        border: none;
        border-bottom: 1px solid {theme.border};
    }}
    QLabel#BrandMark {{
        background: {theme.accent};
        color: {theme.on_accent};
        border-radius: 7px;
        font-size: 13px;
        font-weight: 700;
    }}
    QLabel#Brand {{
        font-size: 15px;
        font-weight: 700;
    }}
    QLabel#BrandCaption {{
        color: {theme.ink_muted};
        font-size: 11px;
    }}
    QTabBar#NavBar {{
        qproperty-drawBase: 0;
        background: transparent;
    }}
    QTabBar#NavBar::tab {{
        background: transparent;
        color: {theme.ink_secondary};
        border: none;
        border-bottom: 3px solid transparent;
        padding: 15px 16px 12px 16px;
        margin: 0 2px;
        font-size: 13px;
        font-weight: 600;
    }}
    QTabBar#NavBar::tab:hover {{
        color: {theme.ink};
        border-bottom-color: {theme.axis};
    }}
    QTabBar#NavBar::tab:selected {{
        color: {theme.accent};
        border-bottom-color: {theme.accent};
    }}

    QFrame#Card {{
        background: {theme.surface};
        border: 1px solid {theme.border};
        border-radius: 10px;
    }}
    QFrame#Tile {{
        background: {theme.field};
        border: 1px solid {theme.border};
        border-radius: 8px;
    }}
    QFrame#Segmented {{
        background: {theme.raised};
        border-radius: 8px;
    }}
    QFrame#Rule {{
        background: {theme.border};
        border: none;
        max-height: 1px;
        min-height: 1px;
    }}

    QLabel#PageTitle {{
        font-size: 19px;
        font-weight: 700;
    }}
    QLabel#PageCaption {{
        color: {theme.ink_secondary};
    }}
    QLabel#Heading {{
        font-size: 15px;
        font-weight: 600;
    }}
    QLabel#SectionTitle {{
        font-size: 14px;
        font-weight: 600;
    }}
    QLabel#FieldLabel {{
        color: {theme.ink_secondary};
        font-weight: 600;
    }}
    QLabel#Muted {{
        color: {theme.ink_muted};
    }}
    QLabel#Hint {{
        color: {theme.ink_muted};
        font-size: 11px;
    }}
    QLabel#Secondary {{
        color: {theme.ink_secondary};
    }}
    QLabel#StepBadge {{
        background: {theme.accent_soft};
        color: {theme.accent};
        border-radius: 11px;
        font-size: 12px;
        font-weight: 700;
    }}
    QLabel#TileValue {{
        font-size: 22px;
        font-weight: 600;
    }}
    QLabel#StatValue {{
        font-size: 18px;
        font-weight: 700;
    }}
    QLabel#StatValue[emphasis="true"] {{
        color: {theme.accent};
    }}

    QPushButton {{
        background: {theme.field};
        color: {theme.ink};
        border: 1px solid {theme.axis};
        border-radius: 6px;
        padding: 5px 12px;
        min-height: 18px;
    }}
    QPushButton:hover {{
        background: {theme.hover};
    }}
    QPushButton:pressed {{
        background: {theme.grid};
    }}
    QPushButton:focus {{
        border-color: {theme.accent};
    }}
    QPushButton:disabled {{
        background: {theme.plane};
        color: {theme.ink_muted};
        border-color: {theme.border};
    }}
    QPushButton#Primary {{
        background: {theme.accent};
        color: {theme.on_accent};
        border: 1px solid {theme.accent};
        padding: 7px 18px;
        font-weight: 600;
    }}
    QPushButton#Primary:hover {{
        background: {theme.accent_hover};
        border-color: {theme.accent_hover};
    }}
    QPushButton#Primary:pressed {{
        background: {theme.accent_pressed};
        border-color: {theme.accent_pressed};
    }}
    QPushButton#Primary:disabled {{
        background: {theme.raised};
        color: {theme.ink_muted};
        border-color: {theme.border};
    }}
    QPushButton#Segment {{
        background: transparent;
        color: {theme.ink_secondary};
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 6px 22px;
        font-weight: 600;
    }}
    QPushButton#Segment:hover {{
        color: {theme.ink};
    }}
    QPushButton#Segment:checked {{
        background: {theme.field};
        color: {theme.accent};
        border-color: {theme.border};
    }}
    QPushButton#Disclosure {{
        background: transparent;
        color: {theme.accent};
        border: none;
        padding: 4px 0;
        font-weight: 600;
        text-align: left;
    }}
    QPushButton#Disclosure:hover {{
        color: {theme.accent_hover};
    }}

    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background: {theme.field};
        color: {theme.ink};
        border: 1px solid {theme.axis};
        border-radius: 6px;
        padding: 4px 8px;
        min-height: 18px;
        max-height: 18px;
        selection-background-color: {theme.accent};
        selection-color: {theme.on_accent};
    }}
    QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
        border-color: {theme.accent};
    }}
    QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{
        background: {theme.plane};
        color: {theme.ink_muted};
        border-color: {theme.border};
    }}
    QAbstractSpinBox QLineEdit, QComboBox QLineEdit {{
        background: transparent;
        border: none;
        padding: 0;
        min-height: 0;
        max-height: 16777215px;
    }}
    QSpinBox, QDoubleSpinBox {{
        padding-right: 22px;
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        width: 20px;
        height: 11px;
        border: none;
        margin: 2px 2px 0 0;
    }}
    QSpinBox::down-button, QDoubleSpinBox::down-button {{
        subcontrol-origin: border;
        subcontrol-position: bottom right;
        width: 20px;
        height: 11px;
        border: none;
        margin: 0 2px 2px 0;
    }}
    QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
    QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
        background: {theme.hover};
        border-radius: 3px;
    }}
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
        image: url("{up}");
        width: {ICON_SIZE}px;
        height: {ICON_SIZE}px;
    }}
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
        image: url("{down}");
        width: {ICON_SIZE}px;
        height: {ICON_SIZE}px;
    }}
    QSpinBox::up-arrow:disabled, QDoubleSpinBox::up-arrow:disabled,
    QSpinBox::up-arrow:off, QDoubleSpinBox::up-arrow:off {{
        image: url("{up_off}");
    }}
    QSpinBox::down-arrow:disabled, QDoubleSpinBox::down-arrow:disabled,
    QSpinBox::down-arrow:off, QDoubleSpinBox::down-arrow:off {{
        image: url("{down_off}");
    }}
    QComboBox {{
        padding-right: 26px;
    }}
    QComboBox:hover {{
        border-color: {theme.ink_muted};
    }}
    QComboBox::drop-down {{
        subcontrol-origin: border;
        subcontrol-position: center right;
        width: 26px;
        border: none;
    }}
    QComboBox::down-arrow {{
        image: url("{down}");
        width: {ICON_SIZE}px;
        height: {ICON_SIZE}px;
    }}
    QComboBox::down-arrow:disabled {{
        image: url("{down_off}");
    }}
    QComboBox QAbstractItemView {{
        background: {theme.field};
        color: {theme.ink};
        border: 1px solid {theme.border};
        border-radius: 6px;
        padding: 4px;
        outline: 0;
        selection-background-color: {theme.accent_soft};
        selection-color: {theme.ink};
    }}

    QCheckBox, QRadioButton {{
        spacing: 8px;
    }}
    QCheckBox::indicator, QRadioButton::indicator {{
        width: 16px;
        height: 16px;
    }}
    QCheckBox:disabled, QRadioButton:disabled {{
        color: {theme.ink_muted};
    }}

    QTableWidget, QTreeWidget, QListWidget, QTextBrowser, QPlainTextEdit {{
        background: {theme.field};
        border: 1px solid {theme.border};
        border-radius: 6px;
        gridline-color: {theme.grid};
    }}
    QTextBrowser, QPlainTextEdit {{
        padding: 6px;
    }}
    QTableWidget::item {{
        padding-left: 8px;
        padding-right: 8px;
    }}
    QAbstractScrollArea::corner {{
        background: transparent;
        border: none;
    }}
    QPlainTextEdit#Log {{
        color: {theme.ink_secondary};
        font-family: "Menlo", "Consolas", "DejaVu Sans Mono", monospace;
        font-size: 11px;
    }}
    QHeaderView {{
        background: transparent;
    }}
    QHeaderView::section {{
        background: {theme.field};
        color: {theme.ink_secondary};
        border: none;
        border-bottom: 1px solid {theme.border};
        padding: 7px 10px;
        font-weight: 600;
    }}
    QTableCornerButton::section {{
        background: {theme.field};
        border: none;
        border-bottom: 1px solid {theme.border};
    }}

    QTabWidget::pane {{
        background: {theme.surface};
        border: 1px solid {theme.border};
        border-radius: 10px;
        top: 4px;
    }}
    QTabBar {{
        qproperty-drawBase: 0;
        background: transparent;
    }}
    QTabBar::tab {{
        background: transparent;
        color: {theme.ink_secondary};
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 6px 14px;
        margin: 0 4px 2px 0;
        font-weight: 600;
    }}
    QTabBar::tab:hover {{
        background: {theme.hover};
        color: {theme.ink};
    }}
    QTabBar::tab:selected {{
        background: {theme.accent_soft};
        color: {theme.accent};
    }}

    QProgressBar {{
        background: {theme.raised};
        border: none;
        border-radius: 4px;
        min-height: 8px;
        max-height: 8px;
    }}
    QProgressBar::chunk {{
        background: {theme.accent};
        border-radius: 4px;
    }}

    QSlider::groove:horizontal {{
        background: {theme.raised};
        height: 4px;
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {theme.accent};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: {theme.field};
        border: 2px solid {theme.accent};
        width: 12px;
        height: 12px;
        margin: -6px 0;
        border-radius: 8px;
    }}
    QSlider::handle:horizontal:disabled {{
        border-color: {theme.axis};
    }}
    QSlider::sub-page:horizontal:disabled {{
        background: {theme.axis};
    }}

    QScrollArea {{
        background: transparent;
        border: none;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 12px;
        margin: 2px;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 12px;
        margin: 2px;
    }}
    QScrollBar::handle {{
        background: {theme.axis};
        border-radius: 4px;
    }}
    QScrollBar::handle:hover {{
        background: {theme.ink_muted};
    }}
    QScrollBar::handle:vertical {{
        min-height: 32px;
    }}
    QScrollBar::handle:horizontal {{
        min-width: 32px;
    }}
    QScrollBar::add-line, QScrollBar::sub-line {{
        width: 0;
        height: 0;
        border: none;
        background: none;
    }}
    QScrollBar::add-page, QScrollBar::sub-page {{
        background: transparent;
    }}

    QSplitter::handle {{
        background: transparent;
    }}
    QSplitter::handle:vertical {{
        height: 10px;
    }}
    QSplitter::handle:horizontal {{
        width: 10px;
    }}

    QStatusBar {{
        background: {theme.surface};
        border-top: 1px solid {theme.border};
        color: {theme.ink_secondary};
    }}
    QStatusBar::item {{
        border: none;
    }}
    QLabel#StatusMessage {{
        color: {theme.ink_secondary};
        padding: 3px 10px;
    }}

    QPushButton#Step {{
        background: transparent;
        color: {theme.ink_secondary};
        border: 1px solid transparent;
        border-radius: 15px;
        padding: 5px 14px 5px 8px;
        font-weight: 600;
    }}
    QPushButton#Step:hover {{
        color: {theme.ink};
        background: {theme.hover};
    }}
    QPushButton#Step:checked {{
        background: {theme.accent_soft};
        color: {theme.accent};
        border-color: {theme.accent_soft};
    }}
    QPushButton#Step:disabled {{
        background: transparent;
        color: {theme.ink_muted};
        border-color: transparent;
    }}
    QLabel#StepArrow {{
        color: {theme.ink_muted};
    }}
    QPushButton#Chip {{
        background: {theme.raised};
        color: {theme.ink_secondary};
        border: 1px solid transparent;
        border-radius: 11px;
        padding: 2px 10px;
        min-height: 16px;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton#Chip:hover {{
        background: {theme.accent_soft};
        color: {theme.accent};
    }}
    QPushButton#Chip:disabled {{
        color: {theme.ink_muted};
        background: {theme.raised};
    }}
    QPushButton#Danger {{
        color: {theme.critical};
        border-color: {theme.critical};
        font-weight: 600;
    }}
    QPushButton#Danger:hover {{
        background: {theme.critical_soft};
    }}
    QPushButton#Danger:disabled {{
        color: {theme.ink_muted};
        border-color: {theme.border};
    }}
    QPushButton#Hero {{
        background: {theme.accent};
        color: {theme.on_accent};
        border: 1px solid {theme.accent};
        border-radius: 8px;
        padding: 9px 22px;
        font-size: 14px;
        font-weight: 700;
    }}
    QPushButton#Hero:hover {{
        background: {theme.accent_hover};
        border-color: {theme.accent_hover};
    }}
    QPushButton#Hero:pressed {{
        background: {theme.accent_pressed};
        border-color: {theme.accent_pressed};
    }}
    QPushButton#Hero:disabled {{
        background: {theme.raised};
        color: {theme.ink_muted};
        border-color: {theme.border};
    }}
    QLabel#Pill {{
        background: {theme.raised};
        color: {theme.ink_secondary};
        border-radius: 8px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#Pill[level="good"] {{
        background: {theme.good_soft};
        color: {theme.ink};
    }}
    QLabel#Pill[level="warning"] {{
        background: {theme.warning_soft};
        color: {theme.ink};
    }}
    QLabel#Pill[level="critical"] {{
        background: {theme.critical_soft};
        color: {theme.ink};
    }}
    QLabel#Pill[level="accent"] {{
        background: {theme.accent_soft};
        color: {theme.accent};
    }}
    QLabel#Mono {{
        background: {theme.field};
        color: {theme.ink_secondary};
        border: 1px solid {theme.border};
        border-radius: 6px;
        padding: 7px 9px;
        font-family: "Menlo", "Consolas", "DejaVu Sans Mono", monospace;
        font-size: 11px;
    }}
    QFrame#Tile[accent="true"] {{
        background: {theme.accent_soft};
        border-color: {theme.accent_soft};
    }}
    QLabel#SizeUnit {{
        color: {theme.ink_muted};
        font-size: 12px;
    }}
    QSpinBox#SizeInput {{
        font-size: 18px;
        font-weight: 600;
        min-height: 26px;
        max-height: 26px;
        padding: 6px 10px;
    }}
    QSpinBox#SizeInput::up-button, QSpinBox#SizeInput::down-button {{
        height: 18px;
    }}
    QFrame#FooterBar {{
        background: {theme.surface};
        border: none;
        border-top: 1px solid {theme.border};
    }}
    QFrame#ChartCard {{
        background: {theme.surface};
        border: 1px solid {theme.border};
        border-radius: 10px;
    }}
    """


def apply_theme(application: QApplication, name: str | None = None) -> Theme:
    global _active, _style
    if name is None:
        name = DARK.name if _system_prefers_dark() else LIGHT.name
    _active = DARK if name == DARK.name else LIGHT
    if _style is None:
        _style = WorkbenchStyle()
        application.setStyle(_style)
    application.setPalette(_palette(_active))
    application.setStyleSheet(_stylesheet(_active))
    return _active


def ensure_applied(name: str | None = None) -> Theme:
    application = QApplication.instance()
    if isinstance(application, QApplication) and _style is None:
        return apply_theme(application, name)
    return _active
