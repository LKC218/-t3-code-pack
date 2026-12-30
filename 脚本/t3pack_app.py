"""T3 Pack — a manual, local Windows desktop archiver for T3 Code."""

import os
import io
import sqlite3
import sys
import threading
from pathlib import Path

from PySide6.QtCore import (
    Qt,
    QSize,
    QRectF,
    QRect,
    QThread,
    QLockFile,
    Signal,
    QTimer,
    QStandardPaths,
    QUrl,
    QTranslator,
    QLibraryInfo,
)
from PySide6.QtGui import (
    QPainter,
    QPen,
    QColor,
    QFont,
    QIcon,
    QPixmap,
    QDesktopServices,
    QKeySequence,
    QShortcut,
    QPalette,
    QFontDatabase,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QMainWindow,
    QFrame,
    QHBoxLayout,
    QVBoxLayout,
    QStackedWidget,
    QLabel,
    QPushButton,
    QAbstractButton,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QProgressBar,
    QFileDialog,
    QDialog,
    QMessageBox,
    QPlainTextEdit,
    QComboBox,
)

import t3pack_core as core
import t3pack_version as versions

LIGHT = dict(
    bg="#f0f4fa",
    rail="#e6eef9",
    card="#ffffff",
    soft="#f2f5fa",
    text="#1a273c",
    sub="#56667c",
    dim="#7b889c",
    line="#e4eaf2",
    primary="#245db7",
    ink="#ffffff",
    hover="#e7effb",
    accent="#d6e6ff",
    selected="#eaf2ff",
    on="#16488b",
    warn="#a64a17",
    switch="#e3e8ee",
    off="#778496",
    edge="#c5d1e2",
)
DARK = dict(
    bg="#121820",
    rail="#171f2c",
    card="#1c2634",
    soft="#263346",
    text="#e0eaff",
    sub="#b0bed2",
    dim="#91a1bc",
    line="#304156",
    primary="#a3c8ff",
    ink="#003067",
    hover="#293d57",
    accent="#223f65",
    selected="#243955",
    on="#d3e5ff",
    warn="#ffba86",
    switch="#344259",
    off="#99a6bd",
    edge="#495b72",
)
C = dict(LIGHT)
GLYPHS = {
    "box": '<path d="M3 7 12 2.5 21 7v10l-9 4.5L3 17zM3 7l9 4.5L21 7m-9 4.5v10M7.5 4.8l9 4.5v4"/>',
    "verify": '<path d="M12 2 3.5 5.5v6c0 5 4 8 8.5 10.5 4.5-2.5 8.5-5.5 8.5-10.5v-6zM8.5 11.8l2.4 2.4 4.8-5"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 16v-5m0-3.4v.2"/>',
    "moon": '<path d="M20.6 14a9 9 0 1 1-10.7-10.7A8.4 8.4 0 0 0 20.6 14z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19M5 19l1.4-1.4M17.6 6.4 19 5"/>',
    "search": '<circle cx="10" cy="10" r="6.6"/><path d="m15 15 5.5 5.5"/>',
    "folder": '<path d="M2.5 7V6a2 2 0 0 1 2-2H10l2.5 2.5H20a1.5 1.5 0 0 1 1.5 1.5v10a2 2 0 0 1-2 2h-15a2 2 0 0 1-2-2zM3 10h18"/>',
    "open": '<path d="M3 17V5a1 1 0 0 1 1-1h5l2.5 2.5H19a1 1 0 0 1 1 1V9M3 19h16l3-9H6z"/>',
    "chat": '<path d="M6 4h12a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3h-7l-5 3v-3a3 3 0 0 1-3-3V7a3 3 0 0 1 3-3Z"/><path d="M8 9h8m-8 4h5"/>',
    "db": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14a8 3 0 0 0 16 0V5M4 12a8 3 0 0 0 16 0"/>',
    "refresh": '<path d="M20 10a8.5 8.5 0 1 0-1 7M20 4v6h-6"/>',
    "lock": '<rect x="4.5" y="10" width="15" height="11" rx="2.5"/><path d="M7.5 10V7a4.5 4.5 0 0 1 9 0v3m-4.5 4v3"/>',
    "unlock": '<rect x="4.5" y="10" width="15" height="11" rx="2.5"/><path d="M7.5 10V7a4.5 4.5 0 0 1 9 0m-4.5 7v3"/>',
    "arrow": '<path d="m9 6 6 6-6 6"/>',
    "check": '<path d="m4 12 5 5L20 6"/>',
    "dash": '<path d="M5 12h14"/>',
    "download": '<path d="M12 3v12m-5-5 5 5 5-5M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>',
    "clip": '<path d="m19.5 11-8.6 8.6a5.3 5.3 0 0 1-7.5-7.5l8.8-8.8a3.5 3.5 0 0 1 5 5L8.5 17a1.65 1.65 0 0 1-2.3-2.3L14 7"/>',
    "branch": '<circle cx="6" cy="5" r="2.5"/><circle cx="6" cy="19" r="2.5"/><circle cx="18" cy="5" r="2.5"/><path d="M6 7.5v9m0 0c2-7 12-2 12-9"/>',
    "trim": '<path d="M3 5h18M6 12h12m-9 7h6"/>',
    "files": '<path d="M6 6V4a1 1 0 0 1 1-1h8l5 5v10a1 1 0 0 1-1 1h-1M14 3v6h6"/><rect x="3" y="7" rx="2" width="12" height="14"/>',
    "archive": '<rect x="3" y="3" width="18" height="5" rx="1.5"/><path d="M5 8v11a1.5 1.5 0 0 0 1.5 1.5h11A1.5 1.5 0 0 0 19 19V8M10 12h4"/>',
}

LOGO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect x="1" y="1" width="62" height="62" fill="#285fbf" rx="19"/>
<path fill="#f7fcff" d="M11 21 32 10l21 11-21 11Z"/>
<path fill="#bedcff" d="m11 25 19 10v20L11 44Z"/>
<path fill="#81b5ff" d="M34 35 53 25v19L34 55Z"/>
<path fill="#3975d9" d="M23 14.7 44 25.8l-5.2 2.8-21-11.2Z"/>
<path fill="#fff" d="m39 32.5 5-2.7v8.4L39 41Z"/></svg>"""
ART = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 126 98">
<ellipse cx="66" cy="87" rx="45" ry="6" fill="#4780d4" opacity=".13"/>
<path d="M24 41 62 26 101 41 66 59Z" fill="#2555a4"/>
<path d="m24 41-12-9 38-15 12 9M62 26l13-9 36 14-10 10" fill="#8abadf"/>
<g transform="rotate(-13 50 28)"><rect x="32" y="9" width="32" height="44" rx="5" fill="#6fa0ef"/>
<rect x="39" y="17" width="19" height="3" rx="1.5" fill="#b9dbff"/></g>
<g transform="rotate(10 70 31)"><rect x="49" y="9" width="37" height="48" rx="5" fill="#fbfdff"/>
<path d="M57 19h18m-18 7h22m-22 7h12" stroke="#7cabf9" stroke-width="3.5" stroke-linecap="round"/></g>
<path d="M24 41 64 56 101 41v34L64 90 24 75Z" fill="#6799f1"/>
<path d="M64 56 101 41v34L64 90Z" fill="#346bc6"/>
<path d="M24 41 64 56 53 68 12 52Z" fill="#99c4ff"/>
<path d="m64 56 37-15 13 10-39 16Z" fill="#80b1fd"/>
<path d="m30 66 14 5" stroke="white" stroke-width="3.5" stroke-linecap="round"/>
<path d="M98 5v12m-6-6h12M14 16v7m-3.5-3.5h7" stroke="#6298e7" stroke-width="2.6" stroke-linecap="round"/></svg>"""


def picture(svg, w, h):
    pm = QPixmap(2 * w, 2 * h)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(svg.encode()).render(p, QRectF(0, 0, 2 * w, 2 * h))
    p.end()
    pm.setDevicePixelRatio(2)
    return pm


def glyph(name, color, size=20):
    return picture(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" stroke="{color}" stroke-linejoin="round" stroke-linecap="round" stroke-width="1.8" fill="none">{GLYPHS[name]}</svg>',
        size,
        size,
    )


def box(parent, vertical=False, margin=0, gap=0):
    lay = (QVBoxLayout if vertical else QHBoxLayout)(parent)
    lay.setContentsMargins(*((margin,) * 4 if isinstance(margin, int) else margin))
    lay.setSpacing(gap)
    return lay


def surface(lay, kind="card", vertical=True, margin=18, gap=8, stretch=0):
    w = QFrame()
    w.setObjectName(kind)
    lay.addWidget(w, stretch)
    return box(w, vertical, margin, gap)


def label(lay, text, kind="", stretch=0, wrap=False):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(kind)
    w.setWordWrap(wrap)
    if stretch:
        w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    lay.addWidget(w, stretch)
    return w


def button(lay, text, callback, kind="soft", pic=None, tip="", stretch=0, height=38):
    w = QPushButton(text)
    w.setObjectName(kind)
    w.setMinimumHeight(height)
    w.setCursor(Qt.PointingHandCursor)
    if pic:
        w.setProperty("pic", pic)
        w.setIconSize(QSize(19, 19))
    if tip:
        w.setToolTip(tip)
        w.setAccessibleName(tip)
    w.clicked.connect(callback)
    lay.addWidget(w, stretch)
    return w


def divider(lay):
    line = QFrame()
    line.setObjectName("line")
    line.setFixedHeight(1)
    lay.addWidget(line)


class Switch(QAbstractButton):
    def __init__(self, title, checked=True):
        super().__init__()
        self.setAccessibleName(title)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(43, 28)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        if not self.isEnabled():
            p.setOpacity(0.35)
        p.setPen(QPen(QColor(C["primary" if on else "off"]), 1.4))
        p.setBrush(QColor(C["primary" if on else "switch"]))
        p.drawRoundedRect(QRectF(2, 3, 39, 22), 11, 11)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["ink" if on else "off"]))
        p.drawEllipse(QRectF(21, 5, 18, 18) if on else QRectF(7, 7, 14, 14))
        if self.hasFocus():
            p.setPen(QPen(QColor(C["primary"]), 1, Qt.DotLine))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(0.5, 0.5, 42, 27), 13, 13)
        p.end()


def checkbox(p, x, y, on, partial=False):
    p.setPen(QPen(QColor(C["primary" if on or partial else "off"]), 1.6))
    p.setBrush(QColor(C["primary"]) if on or partial else Qt.NoBrush)
    p.drawRoundedRect(QRectF(x, y, 17, 17), 4, 4)
    if on or partial:
        p.drawPixmap(x + 1, y + 1, glyph("dash" if partial else "check", C["ink"], 15))


class Row(QAbstractButton):
    def __init__(self, project=None):
        super().__init__()
        self.item, self.partial = project, False
        self.setCheckable(True)
        self.setFixedHeight(65 if project else 34)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        if project:
            self.setAccessibleName(project.title)
            self.setToolTip(
                f"{project.root}\n{project.threads} 个线程 · 已归档 {project.archived} 个 · {project.messages} 条消息\n最近活动 {project.updated[:10]}"
            )
        else:
            self.setAccessibleName("全选当前列表")

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, it = self.width(), self.item
        if it and (self.isChecked() or self.underMouse() or self.hasFocus()):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C["selected" if self.isChecked() else "soft"]))
            p.drawRoundedRect(QRectF(0, 1, w, 63), 14, 14)
        checkbox(p, 12, 24 if it else 8, self.isChecked(), self.partial)

        def txt(value, rect, color, size=13, bold=False, mode=Qt.ElideRight, align=Qt.AlignLeft):
            f = QFont(QApplication.font())
            f.setPixelSize(size)
            f.setBold(bold)
            p.setFont(f)
            p.setPen(QColor(C[color]))
            p.drawText(rect, align | Qt.AlignVCenter, p.fontMetrics().elidedText(value, mode, rect.width()))

        if it:
            tones = [
                ("#dfebff", "#3965b1"),
                ("#d8f3eb", "#17745f"),
                ("#ede5ff", "#7556b0"),
                ("#ffedda", "#a45724"),
                ("#dceffb", "#226995"),
            ]
            bg, fg = tones[int(core.slug(it.id)[:5], 16) % len(tones)]
            p.setBrush(QColor(bg if C == LIGHT else C["soft"]))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRectF(44, 13, 39, 39), 12, 12)
            p.drawPixmap(53, 22, glyph("folder", fg if C == LIGHT else bg, 21))
            left = 96
            available = w - left - 82
            txt(it.title, QRect(left, 8, available, 24), "text", 15, True)
            txt(it.root, QRect(left, 32, available, 22), "sub", 12, mode=Qt.ElideMiddle)
            p.drawPixmap(w - 65, 24, glyph("chat", C["dim"], 17))
            txt(str(it.threads), QRect(w - 48, 18, 36, 29), "sub", 13, False, align=Qt.AlignRight)
        else:
            txt(self.text(), QRect(39, 0, w - 39, 34), "sub", 13)
        if self.hasFocus():
            p.setPen(QPen(QColor(C["primary"]), 1, Qt.DotLine))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(1, 1, w - 2, self.height() - 2), 12, 12)
        p.end()


class Nav(QAbstractButton):
    def __init__(self, icon, title):
        super().__init__()
        self.pic = icon
        self.setText(title)
        self.setFixedSize(88, 71)
        self.setCursor(Qt.PointingHandCursor)
        self.setCheckable(True)
        self.setAutoExclusive(True)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        selected = self.isChecked()
        if selected or self.underMouse() or self.hasFocus():
            p.setBrush(QColor(C["accent" if selected else "card"]))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRectF(14, 5, 60, 34), 17, 17)
        color = C["on" if selected else "sub"]
        p.drawPixmap(33, 11, glyph(self.pic, color, 22))
        p.setPen(QColor(color))
        f = QFont(QApplication.font())
        f.setPixelSize(12)
        f.setBold(selected)
        p.setFont(f)
        p.drawText(QRect(0, 43, 88, 20), Qt.AlignCenter, self.text())
        p.end()


class DropDown(QComboBox):
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["hover" if self.underMouse() or self.hasFocus() else "soft"]))
        p.drawRoundedRect(self.rect(), 16, 16)
        p.setPen(QColor(C["sub"]))
        p.drawText(self.rect().adjusted(13, 0, -20, 0), Qt.AlignVCenter | Qt.AlignLeft, self.currentText())
        p.setPen(QPen(QColor(C["sub"]), 1.7, Qt.SolidLine, Qt.RoundCap))
        mid = self.height() // 2
        p.drawLine(self.width() - 23, mid - 2, self.width() - 19, mid + 2)
        p.drawLine(self.width() - 19, mid + 2, self.width() - 15, mid - 2)
        p.end()


def pack_and_advance(store, home, ids, opts, path, password, job, version):
    """Keep the ZIP's version fixed. Only successful, versioned exports change preferences."""
    if not version:
        return core.pack(home, ids, opts, path, password, job)

    # One writer per selection. A long export must not lock the settings DB for other projects.
    lock = QLockFile(str(store.path.with_name(store.key(home, ids) + ".lock")))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        if lock.error() == QLockFile.LockFailedError:
            raise ValueError("另一个窗口正在打包这组项目，请等待完成后重试。")
        raise OSError("无法锁定包版本，请检查本地配置目录的写入权限。")
    try:
        if store.load(home, ids) != version:
            raise ValueError("包版本已在其他窗口更改，请按 F5 刷新后重试。")
        result = core.pack(home, ids, opts, path, password, job, version)
        # The verified ZIP is already in place. A preference error must not report a failed backup.
        try:
            result["next_version"] = store.advance(home, ids, version)
        except (OSError, sqlite3.Error, ValueError) as exc:
            result["version_warning"] = f"下次版本未自动递增。{exc} 请在下次打包前检查包版本。"
        return result
    finally:
        lock.unlock()


class Task(QThread):
    progress = Signal(str, str, int)
    result = Signal(object)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.stop = threading.Event()

    def run(self):
        try:
            value = self.fn(core.Job(self.progress.emit, self.stop.is_set))
        except core.Cancelled:
            value = None
        except Exception as e:
            value = None if self.stop.is_set() else e
        self.result.emit(value)


def css():
    return (
        """
    QWidget { font-family:'Microsoft YaHei UI'; color:%(text)s; font-size:14px; }
    QMainWindow, QDialog, QMessageBox, QWidget#page { background:%(bg)s; }
    QFrame#rail { background:%(rail)s; }
    QFrame#card { background:%(card)s; border-radius:22px; }
    QFrame#soft { background:%(soft)s; border-radius:16px; }
    QFrame#summary { background:%(accent)s; border-radius:22px; }
    QFrame#line { background:%(line)s; }
    QLabel { background:transparent; }
    QLabel#brand { font-weight:700; font-size:14px; color:%(on)s; }
    QLabel#title { font-size:25px; font-weight:700; }
    QLabel#h { font-size:17px; font-weight:700; }
    QLabel#strong { font-size:14px; font-weight:700; }
    QLabel#sub { color:%(sub)s; font-size:13px; }
    QLabel#hint { color:%(sub)s; font-size:12px; }
    QLabel#count { color:%(on)s; font-size:21px; font-weight:700; }
    QLabel#warn { color:%(warn)s; font-size:13px; }
    QLabel#badge { background:%(accent)s; color:%(on)s; border-radius:12px; padding:3px 11px; font-size:12px; }
    QPushButton, QComboBox, QToolButton { border:none; border-radius:18px; background:%(soft)s; padding:0 13px; color:%(sub)s; }
    QPushButton#chip {background:%(card)s;}
    QPushButton#link { background:transparent; padding:0 8px; color:%(primary)s; font-weight:600; font-size:13px; border-radius:13px; }
    QPushButton#quiet { background:transparent; padding:0 8px; border-radius:16px; font-size:13px; }
    QPushButton#soft { color:%(on)s; }
    QPushButton:hover,QComboBox:hover,QPushButton#link:hover,QPushButton#quiet:hover,QPushButton#chip:hover,QPushButton#soft:hover {background:%(hover)s;}
    QPushButton#quiet:checked,QPushButton#soft:checked {background:%(accent)s; color:%(on)s;}
    QPushButton#primary {background:%(primary)s; color:%(ink)s; border-radius:22px; font-weight:700; font-size:15px;}
    QPushButton#primary:hover { background:%(on)s; }
    QPushButton:disabled,QPushButton#primary:disabled,QPushButton#link:disabled {color:%(dim)s;background:%(soft)s;}
    QPushButton:focus,QComboBox:focus { border:1px solid %(primary)s; }
    QLineEdit { background:%(soft)s; color:%(text)s; padding:0 12px; border:1px solid transparent; border-radius:18px; selection-background-color:%(primary)s; }
    QLineEdit:focus { border:1px solid %(primary)s; }
    QLineEdit#search { background:transparent; padding:0; border:none; }
    QComboBox { padding:0 10px; border-radius:15px; font-size:13px; }
    QComboBox QAbstractItemView {background:%(card)s; color:%(text)s;selection-background-color:%(accent)s; selection-color:%(on)s; outline:0px;}
    QScrollArea,QScrollArea>QWidget>QWidget {border:none; background:transparent;}
    QScrollBar:vertical { background:transparent; width:7px; }
    QScrollBar::handle:vertical {background:%(edge)s; min-height:28px; border-radius:3px;}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0px;}
    QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:none;}
    QProgressBar { border-radius:4px; background:%(line)s; height:8px; }
    QProgressBar::chunk { background:%(primary)s; border-radius:4px; }
    QPlainTextEdit { background:%(card)s; color:%(sub)s; border:none; padding:8px; border-radius:12px; font-size:13px; }
    QToolTip { background:%(text)s; color:%(card)s; padding:6px; border:0; }
    """
        % C
    )


def scroller(lay, margin=0, gap=0):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    child = QWidget()
    scroll.setWidget(child)
    lay.addWidget(scroll, 1)
    return box(child, True, margin, gap), scroll


class Window(QMainWindow):
    def __init__(self, home=None):
        super().__init__()
        self.setWindowTitle(f"T3 Pack v{versions.VERSION}   ·   T3 Code 项目打包工具")
        self.setWindowIcon(QIcon(picture(LOGO, 64, 64)))
        area = QApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(900, 580)
        self.resize(min(1190, area.width() - 40), min(800, area.height() - 56))
        self.home = home or core.default_home()
        self.destination = Path(QStandardPaths.writableLocation(QStandardPaths.DownloadLocation))
        if not self.destination.is_dir():
            self.destination = Path.home()
        self.projects = []
        self.rows = []
        self.chosen = set()
        self.package_versions = versions.PackageVersions()
        self.package_version = ""
        self.version_error = ""
        self.task = None
        self.dark = False
        self.settings = {}
        self.icons = []
        self.size_hint = ""
        self.nav = []
        frame = QWidget()
        self.setCentralWidget(frame)
        root = box(frame)
        rail = surface(root, "rail", True, (5, 25, 5, 18), 4)
        rail.parentWidget().setFixedWidth(100)
        logo = label(rail, "")
        logo.setPixmap(picture(LOGO, 43, 43))
        logo.setAlignment(Qt.AlignCenter)
        label(rail, "T3 Pack", "brand").setAlignment(Qt.AlignCenter)
        rail.addSpacing(23)
        self.pages = QStackedWidget()
        root.addWidget(self.pages, 1)
        for i, (pic, name) in enumerate(
            [("box", "项目打包"), ("verify", "验包与解包"), ("info", "使用说明")]
        ):
            nav = Nav(pic, name)
            nav.clicked.connect(lambda _, n=i: self.show_page(n))
            self.nav.append(nav)
            rail.addWidget(nav, 0, Qt.AlignHCenter)
        rail.addStretch()
        self.theme_btn = button(rail, "", self.toggle_theme, "quiet", "moon", "切换深色主题")
        self.theme_btn.setFixedWidth(46)
        rail.setAlignment(self.theme_btn, Qt.AlignHCenter)
        self.version_btn = button(
            rail, f"v{versions.VERSION}", self.show_history, "link", tip="查看版本记录", height=30
        )
        self.version_btn.setMaximumWidth(90)
        self.make_pack()
        self.make_check()
        self.make_help()
        self.show_page(0)
        self.apply_theme()
        self.reload()
        for key, act in [("Ctrl+F", self.focus_search), ("F5", self.reload)]:
            QShortcut(QKeySequence(key), self, activated=act)

    def focus_search(self):
        self.show_page(0)
        self.search.setFocus()
        self.search.selectAll()

    def show_page(self, i):
        self.nav[i].setChecked(True)
        self.pages.setCurrentIndex(i)

    def new_page(self, title):
        page = QWidget()
        page.setObjectName("page")
        self.pages.addWidget(page)
        col = box(page, True, (24, 18, 24, 22), 16)
        bar = box(None, False, 0, 10)
        col.addLayout(bar)
        label(bar, title, "title")
        return col, bar

    def icon(self, lay, pic, size=19, color="sub"):
        w = label(lay, "")
        w.setFixedSize(size, size)
        self.icons.append((w, pic, size, color))
        return w

    def make_pack(self):
        page, bar = self.new_page("项目打包")
        self.badge = label(bar, "本地", "badge")
        bar.addStretch()
        self.source = button(bar, "", self.choose_home, "chip", "db", height=39)
        self.source.setMaximumWidth(300)
        button(bar, "", self.reload, "chip", "refresh", "刷新项目  F5", height=39).setFixedWidth(42)
        body = box(None, False, 0, 16)
        page.addLayout(body, 1)
        left = surface(body, "card", True, (16, 17, 16, 12), 8, 1)
        top = box(None, False, (5, 0, 3, 5), 8)
        left.addLayout(top)
        label(top, "选择项目", "h")
        top.addStretch()
        self.filter = DropDown()
        self.filter.setMinimumHeight(33)
        self.filter.setMinimumWidth(110)
        self.filter.addItems(["全部项目", "仅看已选", "包含对话"])
        self.filter.currentIndexChanged.connect(self.filter_rows)
        top.addWidget(self.filter)
        self.order = DropDown()
        self.order.setMinimumHeight(33)
        self.order.setMinimumWidth(108)
        self.order.addItems(["最近活动", "项目名称", "线程数量"])
        self.order.currentIndexChanged.connect(self.sort_rows)
        top.addWidget(self.order)
        search = surface(left, "soft", False, (14, 2, 10, 2), 10)
        self.icon(search, "search")
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setFixedHeight(39)
        self.search.setPlaceholderText("搜索项目名称或路径    Ctrl + F")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter_rows)
        search.addWidget(self.search, 1)
        select = box(None, False, 0, 5)
        left.addLayout(select)
        self.all = Row()
        self.all.clicked.connect(self.toggle_visible)
        select.addWidget(self.all, 1)
        button(select, "清空选择", self.clear, "link", height=30)
        divider(left)
        self.list, self.scroll = scroller(left, (0, 0, 4, 0))
        self.empty = label(self.list, "正在读取项目…", "sub", wrap=True)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setMinimumHeight(150)
        self.list.addStretch()
        divider(left)
        self.footer = label(left, "", "hint")
        self.footer.setContentsMargins(7, 1, 0, 0)
        right = box(None, True, 0, 12)
        body.addLayout(right)
        summary = surface(right, "summary", False, (21, 14, 14, 14), 2)
        summary.parentWidget().setFixedHeight(109)
        summary.parentWidget().setMinimumWidth(326)
        summary.parentWidget().setMaximumWidth(372)
        numbers = box(None, True, 0, 4)
        summary.addLayout(numbers, 1)
        self.count = label(numbers, "已选 0 个项目", "count")
        self.scope = label(numbers, "0 个线程   ·   0 条消息", "sub")
        art = label(summary, "")
        art.setPixmap(picture(ART, 105, 82))
        options = surface(right, "card", True, (17, 13, 12, 12), 4, 1)
        options.parentWidget().setMinimumWidth(326)
        options.parentWidget().setMaximumWidth(372)
        h = box(None, False, (2, 0, 3, 4), 4)
        options.addLayout(h)
        label(h, "打包内容", "h")
        h.addStretch()
        button(h, "恢复默认", self.reset, "link", height=30)
        toggles, self.settings_scroll = scroller(options, (0, 0, 5, 0), 2)
        for key, pic, title, tip in [
            ("files", "folder", "项目文件", "整个工作目录及现存的 T3 工作树，含未提交的文件和隐藏文件。"),
            ("git", "branch", "保留 Git 历史", "包含 .git 目录、索引和本地提交。Git 文件可能含私有地址。"),
            (
                "trim",
                "trim",
                "跳过常见缓存",
                "排除 node_modules、.venv 等目录及 Unity 的 Library、Temp 等，详见使用说明。",
            ),
            ("chat", "chat", "对话记录", "按项目和线程生成 Markdown，包含归档线程、子对话，不含已删除记录。"),
            ("attachments", "clip", "包含附件", "导出所选线程的本地附件及关联文件。"),
            ("native", "db", "独立数据库", "实验性 V2 子集，仅供新环境试用。不能合并进已有 T3 数据库。"),
            ("store", "archive", "仅存储，不压缩", "适合以视频、大型资源为主的项目。仍会校验文件。"),
        ]:
            if key in {"chat", "store"}:
                divider(toggles)
            row = box(None, False, (2, 5, 0, 5), 10)
            toggles.addLayout(row)
            self.icon(row, pic, 18, "primary" if key in {"files", "chat"} else "sub")
            text = label(row, title, "strong" if key in {"files", "chat"} else "")
            text.setToolTip(tip)
            if key == "native":
                label(row, "实验性", "hint")
            row.addStretch()
            sw = Switch(title, key != "store")
            sw.setToolTip(tip)
            sw.toggled.connect(self.changed)
            self.settings[key] = sw
            row.addWidget(sw)
        toggles.addStretch()
        self.note = label(options, "包含未提交文件和隐藏文件", "hint", wrap=True)
        self.note.setContentsMargins(3, 1, 8, 1)
        output = surface(right, "card", True, (18, 14, 18, 15), 8)
        output.parentWidget().setMinimumWidth(326)
        output.parentWidget().setMaximumWidth(372)
        head = box(None, False, 0, 3)
        output.addLayout(head)
        label(head, "输出位置", "h")
        head.addStretch()
        self.package_btn = button(head, "包版本", self.edit_version, "link", height=31)
        self.package_btn.setMaximumWidth(112)
        self.lock = button(head, "加密", self.set_lock, "quiet", "unlock", "设置 ZIP 加密密码", height=31)
        self.lock.setCheckable(True)
        self.dest = button(output, "", self.choose_output, "soft", "open", height=39)
        self.dest.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.set_output(self.destination)
        ops = box(None, False, 0, 8)
        output.addLayout(ops)
        self.estimate = button(ops, "估算大小", self.measure, "soft", height=44)
        self.start = button(ops, "开始打包", self.pack, "primary", "box", stretch=1, height=44)
        self.password = ""

    def make_check(self):
        page, bar = self.new_page("验包与解包")
        bar.addStretch()
        cards, _ = scroller(page, 0, 14)
        intro = surface(cards, "summary", False, (24, 18, 24, 18), 18)
        label(intro, "").setPixmap(picture(ART, 106, 83))
        overview = box(None, True, 0, 6)
        intro.addLayout(overview, 1)
        label(overview, "先校验，再迁移", "h")
        label(
            overview,
            "逐个核对文件清单和 SHA-256。解包只会新建目录，不会写入现有的 T3 数据库。",
            "sub",
            wrap=True,
        )
        section = surface(cards, "card", True, 22, 12)
        label(section, "选择 T3 Pack 压缩包", "h")
        path = box(None, False, 0, 10)
        section.addLayout(path)
        self.zip_path = QLineEdit()
        self.zip_path.setPlaceholderText("选择或粘贴 ZIP 文件路径")
        self.zip_path.setMinimumHeight(42)
        path.addWidget(self.zip_path, 1)
        button(path, "浏览", self.choose_zip, "soft", "open")
        pw = box(None, False, 0, 12)
        section.addLayout(pw)
        self.pw = QLineEdit()
        self.pw.setMinimumHeight(42)
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setPlaceholderText("仅加密包需要密码")
        pw.addWidget(self.pw, 1)
        button(pw, "仅校验", lambda: self.check_zip(False), "soft", "verify", height=44)
        button(pw, "校验并解包", lambda: self.check_zip(True), "primary", "download", height=44)
        details = surface(cards, "card", True, 22, 10)
        label(details, "迁移步骤", "h")
        for n, (title, desc) in enumerate(
            [
                ("核对打包结果", "检查项目数量、原始路径和跳过项。确认附件、Git 历史与工作树齐全。"),
                ("将项目放回原路径", "按迁移说明复制项目。盘符变更时，需要重新关联路径和 Git 工作树。"),
                (
                    "在隔离环境试用对话库",
                    "Markdown 可以直接查阅。如需验证独立数据库，先阅读包内说明。请保留原机数据直至完成验证。",
                ),
            ],
            1,
        ):
            label(details, f"{n}    {title}", "strong")
            label(details, desc, "sub", wrap=True)
        cards.addStretch()

    def make_help(self):
        page, bar = self.new_page("使用说明")
        bar.addStretch()
        button(bar, "版本记录", self.show_history, "chip", "info")
        cards, _ = scroller(page, 0, 12)
        for title, body in [
            (
                "项目选择",
                "点击项目行即可勾选。搜索后「全选」只作用于当前可见项目，其他勾选会保留。可用「仅看已选」复核范围。右上角可以切换 .t3 数据目录。",
            ),
            (
                "包版本",
                "勾选项目后，点击「包版本」设置本次版本。打包并校验成功后，修订号自动加一并保存。例如本次使用 1.2.3，下次使用 1.2.4。每组项目分别记忆。取消、失败、估算、验包或解包都不会递增。点击「清除」再确认可恢复时间戳命名。",
            ),
            (
                "备份范围",
                "仅在手动点击后打包，不会联网或设置定时任务。请先保存工作并暂停构建。按所选项目复制隐藏文件、未提交文件和仍存在的 T3 工作树。外部链接、其他登记项目的子目录和已移除的工作树会列入提示。额外挂载的外部资源需另存。",
            ),
            (
                "缓存与磁盘空间",
                "默认跳过 "
                + "、".join(sorted(core.CACHE))
                + " 及 Unity 项目根目录中的 Library、Temp、Logs、Obj。需要完整目录时关闭该选项。估算会实际读取对话并生成临时数据库，不生成压缩包。建议在系统临时目录与输出盘都预留足够空间。",
            ),
            (
                "对话与附件",
                "以数据库中未删除的线程为准，含已归档、子代理和工作流线程，数量可能高于侧栏。只导出用户和助手消息正文到 Markdown。附件按消息引用与线程文件名收集，不下载外链。",
            ),
            (
                "独立数据库的限制",
                "仅支持本机所用 T3 Code V2 结构。实验性子库保留项目、对话及相关历史，不移植账号、定时任务和提供商运行环境。仅可在隔离的新环境试用，不保证直接续聊。源库只读，打包文件不是同一时刻的磁盘快照。",
            ),
            (
                "加密与隐私",
                "ZIP 默认不加密。项目代码、.env、Git 配置和对话可能含敏感信息。可启用 AES-256 加密，文件名仍可见，密码无法找回。请使用本工具或支持 AES ZIP 的解压软件。完整性校验不能证明文件来源可信。",
            ),
        ]:
            c = surface(cards, "card", True, 19, 7)
            label(c, title, "h")
            label(c, body, "sub", wrap=True)
        cards.addStretch()

    def show_history(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("T3 Pack  ·  版本记录")
        dialog.resize(540, min(540, 180 + 120 * len(versions.HISTORY)))
        col = box(dialog, True, 20, 14)
        title = box(None, False, 0, 10)
        col.addLayout(title)
        label(title, "").setPixmap(picture(LOGO, 46, 46))
        label(title, f"T3 Pack v{versions.VERSION}", "h")
        title.addStretch()
        label(title, f"压缩包格式  {core.FORMAT}", "badge").setFixedHeight(28)
        cards, _ = scroller(col, (0, 0, 5, 0), 10)
        for release in versions.HISTORY:
            card = surface(cards, "card", True, 16, 7)
            row = box(None, False, 0, 8)
            card.addLayout(row)
            label(row, f"v{release.version}", "strong")
            if release.version == versions.VERSION:
                label(row, "当前版本", "badge").setFixedHeight(26)
            row.addStretch()
            label(row, release.day.isoformat(), "hint")
            for note in release.notes:
                label(card, "•  " + note, "sub", wrap=True)
        cards.addStretch()
        button(col, "关闭", dialog.accept, "soft")
        dialog.exec()
        dialog.deleteLater()

    def load_package_version(self):
        self.version_error = ""
        try:
            self.package_version = self.package_versions.load(self.home, self.chosen)
        except (OSError, sqlite3.Error, ValueError) as exc:
            self.package_version = ""
            self.version_error = str(exc)

    def selection_changed(self):
        self.load_package_version()
        self.changed()

    def edit_version(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("设置包版本")
        dialog.setFixedWidth(446)
        col = box(dialog, True, 22, 12)
        label(col, "包版本", "h")
        label(
            col,
            "本次打包使用下方版本。打包并校验成功后，修订号自动加一，保存为这组项目的下次版本。",
            "sub",
            wrap=True,
        )
        field = QLineEdit(self.package_version)
        field.setPlaceholderText("例如 1.0.0，留空可清除")
        field.setFixedHeight(42)
        field.setAccessibleName("包版本号")
        col.addWidget(field)
        increments = box(None, False, 0, 8)
        col.addLayout(increments)
        hint = label(col, "", "hint", wrap=True)

        def increment(part):
            field.setText(versions.bump(field.text().strip() or "0.0.0", part))

        buttons = []
        for part, name in zip(versions.PARTS, ("主版本 +1", "次版本 +1", "修订号 +1")):
            buttons.append(button(increments, name, lambda _, p=part: increment(p), stretch=1))
        actions = box(None, False, 0, 8)
        col.addLayout(actions)
        button(actions, "清除", field.clear, "link")
        actions.addStretch()
        button(actions, "取消", dialog.reject)
        save = button(actions, "确定", dialog.accept, "primary", height=44)
        for btn in dialog.findChildren(QPushButton):
            btn.setAutoDefault(False)
        save.setDefault(True)

        def refresh():
            value = field.text().strip()
            try:
                parts = versions.numbers(value or "0.0.0")
                hint.setText("默认文件名  " + core.archive_name(value) + ".zip")
            except ValueError as exc:
                parts = None
                hint.setText(str(exc))
            save.setEnabled(parts is not None)
            for i, btn in enumerate(buttons):
                btn.setEnabled(parts is not None and parts[i] < 65535)

        field.textChanged.connect(refresh)
        refresh()
        field.selectAll()
        if dialog.exec() == QDialog.Accepted and save.isEnabled():
            value = field.text().strip()
            try:
                self.package_versions.save(self.home, self.chosen, value)
            except (OSError, sqlite3.Error, ValueError) as exc:
                QMessageBox.warning(
                    self,
                    "包版本未保存",
                    f"当前版本未更改。请检查本地配置目录后重试。\n{self.package_versions.path}\n{exc}",
                )
            else:
                self.package_version = value
                self.version_error = ""
                self.update_summary()
        dialog.deleteLater()

    def apply_theme(self):
        C.update(DARK if self.dark else LIGHT)
        app = QApplication.instance()
        palette = app.palette()
        for key, color in [
            (QPalette.Window, "bg"),
            (QPalette.WindowText, "text"),
            (QPalette.Base, "card"),
            (QPalette.Button, "soft"),
            (QPalette.ButtonText, "text"),
            (QPalette.Text, "text"),
            (QPalette.PlaceholderText, "dim"),
            (QPalette.Highlight, "primary"),
            (QPalette.HighlightedText, "ink"),
        ]:
            palette.setColor(key, QColor(C[color]))
        app.setPalette(palette)
        app.setStyleSheet(css())
        for w, pic, size, color in self.icons:
            w.setPixmap(glyph(pic, C[color], size))
        self.theme_btn.setProperty("pic", "sun" if self.dark else "moon")
        self.theme_btn.setToolTip("切换浅色主题" if self.dark else "切换深色主题")
        for b in self.findChildren(QPushButton):
            if b.property("pic"):
                b.setIcon(QIcon(glyph(b.property("pic"), C["ink" if b.objectName() == "primary" else "on"])))
        self.update()

    def toggle_theme(self):
        self.dark = not self.dark
        self.apply_theme()

    def reload(self):
        try:
            self.projects = core.read_projects(self.home)
            error = ""
        except Exception as exc:
            self.projects = []
            error = str(exc)
        self.chosen.intersection_update(p.id for p in self.projects)
        self.source.setText(" " + self.source.fontMetrics().elidedText(str(self.home), Qt.ElideMiddle, 218))
        self.source.setToolTip("切换数据目录\n" + str(self.home))
        self.badge.setText(f"{len(self.projects)} 个项目")
        self.error = error
        self.sort_rows()
        self.selection_changed()

    def sort_rows(self):
        for row in self.rows:
            self.list.removeWidget(row)
            row.hide()
            row.deleteLater()
        self.rows = []
        projects = sorted(
            self.projects,
            key=lambda p: [p.updated, p.title.casefold(), p.threads][self.order.currentIndex()],
            reverse=self.order.currentIndex() != 1,
        )
        for p in projects:
            row = Row(p)
            row.setChecked(p.id in self.chosen)
            row.clicked.connect(lambda checked, pid=p.id: self.pick(pid, checked))
            self.list.insertWidget(len(self.rows), row)
            self.rows.append(row)
        self.filter_rows()

    def pick(self, pid, on):
        (self.chosen.add if on else self.chosen.discard)(pid)
        self.selection_changed()

    def toggle_visible(self, on):
        for w in self.rows:
            if not w.isHidden():
                w.setChecked(on)
                (self.chosen.add if on else self.chosen.discard)(w.item.id)
        self.selection_changed()

    def clear(self):
        self.chosen.clear()
        for w in self.rows:
            w.setChecked(False)
        self.selection_changed()

    def filter_rows(self):
        value = self.search.text().strip().casefold()
        mode = self.filter.currentIndex()
        count = checked = 0
        for w in self.rows:
            p = w.item
            visible = value in (p.title + " " + p.root).casefold() and (
                mode == 0 or (mode == 1 and w.isChecked()) or (mode == 2 and p.threads > 0)
            )
            w.setVisible(visible)
            count += int(visible)
            checked += int(visible and w.isChecked())
        self.empty.setText(
            self.error or ("当前没有已选项目" if mode == 1 else "无匹配项目，请调整搜索或筛选条件。")
        )
        self.empty.setVisible(not count)
        self.all.setEnabled(count > 0)
        self.all.setChecked(checked == count and count > 0)
        self.all.partial = 0 < checked < count
        self.all.setText(f"全选当前列表  ({count})")
        self.all.update()
        self.update_summary()

    def update_summary(self):
        selected = [p for p in self.projects if p.id in self.chosen]
        tag = f"v{self.package_version}" if self.package_version else "包版本"
        self.package_btn.setEnabled(bool(selected))
        self.package_btn.setText(self.package_btn.fontMetrics().elidedText(tag, Qt.ElideMiddle, 91))
        self.package_btn.setToolTip(
            f"设置包版本  ·  {tag}"
            if self.package_version
            else "为本次打包设置版本号"
            if selected
            else "请先勾选项目"
        )
        self.count.setText(f"已选 {len(selected)} 个项目")
        self.scope.setText(
            f"{sum(p.threads for p in selected):,} 个线程   ·   {sum(p.messages for p in selected):,} 条消息"
            if self.settings["chat"].isChecked()
            else "仅项目文件"
        )
        valid = bool(selected) and any(self.settings[k].isChecked() for k in ("chat", "files"))
        self.estimate.setEnabled(valid)
        self.start.setEnabled(valid)
        opt = self.options()
        self.note.setText(
            ("包含未提交文件和隐藏文件" if opt.files else "仅导出对话，不含项目文件")
            if opt.files or opt.chat
            else "请打开项目文件或对话记录。"
        )
        if self.version_error:
            self.note.setText("包版本读取失败，请重新设置或按 F5 重试。")
        self.note.setToolTip(self.version_error)
        self.footer.setText(
            self.size_hint
            or (
                f"共 {sum(p.threads for p in self.projects):,} 个线程，含归档和子对话"
                if not selected
                else f"已选 {len(selected)} / {len(self.projects)}   ·   "
                + ("ZIP 已设置密码" if self.password else "ZIP 未加密，请妥善保管")
            )
        )

    def reset(self):
        for k, s in self.settings.items():
            s.setChecked(k != "store")

    def changed(self):
        self.size_hint = ""
        for key in ("git", "trim"):
            self.settings[key].setEnabled(self.settings["files"].isChecked())
        for key in ("attachments", "native"):
            self.settings[key].setEnabled(self.settings["chat"].isChecked())
        self.filter_rows()

    def options(self):
        return core.Options(**{k: w.isChecked() and w.isEnabled() for k, w in self.settings.items()})

    def choose_home(self):
        value = QFileDialog.getExistingDirectory(self, "选择含 userdata 的 .t3 目录", str(self.home))
        if value:
            self.home = Path(value).resolve()
            if self.home.name == "userdata":
                self.home = self.home.parent
            self.clear()
            self.search.clear()
            self.filter.setCurrentIndex(0)
            self.reload()

    def set_output(self, dest):
        self.destination = Path(dest)
        self.dest.setText("  " + self.dest.fontMetrics().elidedText(str(dest), Qt.ElideMiddle, 225))
        self.dest.setToolTip(str(dest))

    def choose_output(self):
        folder = QFileDialog.getExistingDirectory(self, "选择输出文件夹", str(self.destination))
        if folder:
            self.set_output(folder)

    def set_lock(self, checked):
        self.password = ""
        if checked:
            dialog = QDialog(self)
            dialog.setWindowTitle("设置压缩包密码")
            dialog.setMinimumWidth(432)
            col = box(dialog, True, 22, 12)
            label(col, "ZIP · AES-256 加密", "h")
            label(col, "至少 8 个字符。文件名仍可见，密码无法找回。", "sub")
            fields = []
            for hint in ["输入密码", "再次输入密码"]:
                f = QLineEdit()
                f.setMinimumHeight(42)
                f.setEchoMode(QLineEdit.Password)
                f.setPlaceholderText(hint)
                col.addWidget(f)
                fields.append(f)
            hint = label(col, "", "warn")

            def submit():
                if fields[0].text() != fields[1].text() or len(fields[0].text()) < 8:
                    hint.setText("请检查密码长度和两次输入是否相同。")
                    return
                self.password = fields[0].text()
                dialog.accept()

            button(col, "启用加密", submit, "primary", height=44)
            dialog.exec()
        self.lock.setChecked(bool(self.password))
        self.lock.setProperty("pic", "lock" if self.password else "unlock")
        self.lock.setIcon(QIcon(glyph(self.lock.property("pic"), C["on"])))
        self.lock.setText("已加密" if self.password else "加密")
        self.update_summary()

    def choose_zip(self):
        path = QFileDialog.getOpenFileName(
            self, "打开 T3 Pack 压缩包", str(self.destination), "ZIP 文件 (*.zip)"
        )[0]
        if path:
            self.zip_path.setText(path)
            self.pw.clear()

    def check_zip(self, extract):
        source = Path(self.zip_path.text().strip().strip('"'))
        if not source.is_file():
            QMessageBox.warning(self, "无法打开", "请先选择压缩包。")
            return
        parent = None
        if extract:
            directory = QFileDialog.getExistingDirectory(
                self, "选择解包位置，工具将在其中新建目录", str(source.parent)
            )
            if not directory:
                return
            parent = Path(directory)
        password = self.pw.text()
        self.run_job("解包" if extract else "校验", lambda j: core.verify(source, password, j, parent))

    def measure(self):
        home, ids, opts = self.home, set(self.chosen), self.options()
        version = self.package_version
        self.run_job("估算", lambda j: core.measure(home, ids, opts, j, version))

    def pack(self):
        home, ids, opts = self.home, set(self.chosen), self.options()
        self.load_package_version()
        self.update_summary()
        version = self.package_version
        name = core.archive_name(version) + ".zip"
        value = QFileDialog.getSaveFileName(
            self,
            "另存为新压缩包",
            str(self.destination / name),
            "ZIP 文件 (*.zip)",
            options=QFileDialog.DontConfirmOverwrite,
        )[0]
        if not value:
            return
        path = Path(value)
        if path.suffix.lower() != ".zip":
            path = Path(value + ".zip")
        self.set_output(path.parent)
        pwd = self.password
        detail = [
            f"共 {len(ids)} 个项目" + (f"    ·    包版本 v{version}" if version else ""),
            str(path),
            " · ".join(
                t
                for k, t in [
                    ("files", "项目文件"),
                    ("git", "Git 历史"),
                    ("chat", "对话"),
                    ("attachments", "附件"),
                    ("native", "独立数据库"),
                ]
                if getattr(opts, k)
            ),
            "打包前请先保存项目，并暂停其他写入。",
        ]
        if self.version_error:
            detail.append("无法读取已保存的包版本，本次将不带版本号。可取消后按 F5 重试。")
        detail.append(
            "已启用 AES 加密，文件名仍可见。" if pwd else "ZIP 未加密，项目和对话可能包含密钥或隐私。"
        )
        dialog = QMessageBox(self)
        dialog.setWindowTitle("确认打包")
        dialog.setTextFormat(Qt.PlainText)
        dialog.setText("\n\n".join(detail))
        yes = dialog.addButton("开始打包", QMessageBox.AcceptRole)
        dialog.addButton("取消", QMessageBox.RejectRole)
        if not opts.chat and not opts.files:
            return
        dialog.exec()
        if dialog.clickedButton() == yes:
            store = self.package_versions
            self.run_job("打包", lambda j: pack_and_advance(store, home, ids, opts, path, pwd, j, version))

    def run_job(self, action, fn):
        if self.task:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("T3 Pack  ·  " + action)
        dialog.setMinimumWidth(516)
        lay = box(dialog, True, 23, 14)
        heading = label(lay, "正在准备…", "h")
        note = label(lay, "", "sub")
        note.setFixedWidth(470)
        bar = QProgressBar()
        bar.setFixedHeight(8)
        bar.setTextVisible(False)
        bar.setRange(0, 0)
        lay.addWidget(bar)
        cancel = button(lay, "取消", lambda: stop(), "soft")
        self.task = Task(fn)

        def stop():
            if self.task:
                self.task.stop.set()
            cancel.setEnabled(False)
            cancel.setText("正在安全停止…")

        def progress(stage, detail, pct):
            heading.setText(stage + ("   " + str(pct) + "%" if pct >= 0 else ""))
            note.setText(note.fontMetrics().elidedText(detail, Qt.ElideMiddle, 465))
            bar.setRange(0, 100 if pct >= 0 else 0)
            bar.setValue(max(0, pct))

        result = []

        def done(value):
            result.append(value)
            dialog.accept()

        self.task.progress.connect(progress, Qt.QueuedConnection)
        self.task.result.connect(done, Qt.QueuedConnection)
        self.task.start()
        dialog.reject = stop
        dialog.exec()
        self.task.wait()
        self.task.deleteLater()
        self.task = None
        dialog.deleteLater()
        if not result or result[0] is None:
            return
        value = result[0]
        if isinstance(value, Exception):
            QMessageBox.warning(self, action + "失败", str(value)[:1500])
            return
        if action == "估算":
            self.size_hint = f"压缩前约 {core.human(value['total'])}   ·   {value['count']:,} 项"
            self.update_summary()
        elif action == "打包":
            self.zip_path.setText(str(value["path"]))
            self.pw.clear()
            self.load_package_version()
            self.update_summary()
        self.details(action, value)

    def details(self, action, value):
        d = QDialog(self)
        d.setWindowTitle("T3 Pack  ·  " + action)
        d.resize(574, 438)
        col = box(d, True, 22, 12)
        m = value["manifest"]
        title = {
            "估算": "估算完成",
            "解包": "校验通过，已解包",
            "校验": "文件校验通过",
            "打包": "打包完成，校验通过",
        }[action]
        label(col, title, "h")
        label(col, core.version_summary(m), "sub", wrap=True)
        if "next_version" in value:
            label(col, f"下次包版本  v{value['next_version']}    ·    已自动保存", "strong")
        elif "version_warning" in value:
            label(col, value["version_warning"], "warn", wrap=True)
        unit = {"估算": "压缩前", "打包": "压缩包"}.get(action, "文件合计")
        label(
            col,
            f"{len(m['projects'])} 个项目    ·    {value['count']:,} 项    ·    {unit} {core.human(value['total'])}",
            "strong",
        )
        warnings = m["warnings"]
        label(
            col,
            f"{len(warnings)} 条提示    ·    按选项排除 {len(m['excluded'])} 项    ·    {len(m['worktrees'])} 个工作树",
            "warn" if warnings else "sub",
        )
        notes = QPlainTextEdit()
        notes.setReadOnly(True)
        lines = [str(value["path"]), ""] if "path" in value else ["估算不含清单及 ZIP 开销。", ""]
        lines += ["• " + p["title"] + "    " + p["root"] for p in m["projects"]]
        if warnings:
            lines += ["", "请核对以下提示"] + warnings[:120]
        if m["excluded"]:
            lines += ["", "跳过的目录"] + m["excluded"][:80]
        notes.setPlainText("\n".join(lines))
        col.addWidget(notes, 1)
        btns = box(None, False, 0, 10)
        col.addLayout(btns)
        btns.addStretch()
        if "path" in value:
            folder = value["path"] if action == "解包" else value["path"].parent
            button(
                btns, "打开文件夹", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))), "soft"
            )
        button(btns, "完成", d.accept, "primary", height=44)
        d.exec()


def smoke_test(app, win):
    # All data used to check frozen ZIP and AES modules is synthetic and in memory.
    try:
        if not win.projects and core.dbfile(win.home).is_file() and win.error:
            return app.exit(2)
        for password in ("", "test-only"):
            stream = io.BytesIO()
            sample = core.Entry.data("自检/样本.txt", b"t3pack" * 64)
            with core.zip_open(stream, "w", password) as z:
                core.write_entry(z, sample, core.Job(), lambda n: None, False)
            stream.seek(0)
            with core.zip_open(stream, "r", password) as z:
                if z.read(sample.name) != sample.src:
                    return app.exit(3)
        app.exit(0)
    except Exception:
        app.exit(4)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("T3 Pack")
    app.setApplicationVersion(versions.VERSION)
    app.setStyle("Fusion")
    translator = QTranslator()
    if translator.load("qtbase_zh_CN", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
    if app.platformName() == "offscreen" and "WINDIR" in os.environ:
        for name in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf"):
            QFontDatabase.addApplicationFont(os.path.join(os.environ["WINDIR"], "Fonts", name))
    app.setFont(QFont("Microsoft YaHei UI", 10))
    win = Window()
    win.show()
    if "--smoke-test" in sys.argv:
        QTimer.singleShot(650, lambda: smoke_test(app, win))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
