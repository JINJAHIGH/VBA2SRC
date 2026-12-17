"""Qtの標準部品に、ライト・ダーク共通の余白と形状を適用する。"""

from PySide6.QtCore import QEvent, QLibraryInfo, QObject, Qt, QTranslator
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QLineEdit, QPlainTextEdit, QStyleFactory, QTextEdit

from .motion import 画面の動き


def 標準画面書体():
    for 名前 in ("BIZ UDPゴシック", "BIZ UDPGothic"):
        if QFontDatabase.hasFamily(名前):
            return 名前
    return QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()


class CompositionHints(QObject):
    """未確定文字がある間だけ入力例を隠し、確定・取消時には元に戻す。"""

    def eventFilter(self, target, event):
        kind = event.type()
        if kind in (QEvent.Type.InputMethod, QEvent.Type.FocusOut) and isinstance(
                target, (QLineEdit, QPlainTextEdit, QTextEdit)):
            if kind == QEvent.Type.InputMethod and event.preeditString():
                if target.placeholderText():
                    target._ime_hint = target.placeholderText()
                    target.setPlaceholderText("")
            elif hasattr(target, "_ime_hint"):
                if not target.placeholderText():
                    target.setPlaceholderText(target._ime_hint)
                del target._ime_hint
        return False


def 基本スタイル(アプリ):
    if not hasattr(アプリ, "composition_hints"):
        アプリ.composition_hints = CompositionHints(アプリ)
        アプリ.installEventFilter(アプリ.composition_hints)
    # WindowsではQtのWindows 11スタイルを使う。
    アプリ.setStyle("windows11" if "windows11" in QStyleFactory.keys() else "Fusion")
    if not hasattr(アプリ, "Qt日本語訳"):
        翻訳 = QTranslator(アプリ)
        if 翻訳.load("qtbase_ja", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            アプリ.installTranslator(翻訳)
            アプリ.Qt日本語訳 = 翻訳


def 差分数を着色(件数, 符号, ダーク, *, 追加):
    色一覧 = ("#77d599", "#ff9298", "#b1b3be") if ダーク else ("#20723b", "#ad2730", "#5e6270")
    色 = 色一覧[0 if 追加 else 1] if 件数 else 色一覧[2]
    return f'<span style="color:{色}">{符号}{件数}</span>'


def コード書体(設定):
    書体 = QFont(設定.コードフォント)
    if not 設定.コードフォント:
        固定幅 = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()
        書体.setFamilies(["ＭＳ Ｐゴシック", "MS PGothic", 固定幅])
    書体.setPointSize(設定.コードサイズ)
    return 書体


def アクセント配色(value, dark, surface):
    # 文字や細い線が背景に埋もれる色は同じ色相のまま明度を補正する。
    if value.lower() == "#0065ce":
        return (("#4a9dff", "#263f61", "#42648e", "#72b2ff") if dark else
                ("#0065ce", "#e1edff", "#afcbed", "#0055af"))
    color = QColor(value)
    hue, saturation, lightness, _ = color.getHsl()
    limit = 167 if dark else 105
    if (dark and lightness < limit) or (not dark and lightness > limit):
        color.setHsl(hue, saturation, limit)
    target = QColor("white" if dark else "black")
    while True:
        rgb = [v / 255 for v in color.getRgb()[:3]]
        luminance = sum(w * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4)
                        for w, v in zip((.2126, .7152, .0722), rgb, strict=True))
        if (dark and luminance >= .45) or (not dark and luminance <= .15):
            break
        color = blend(color, target, .06)
    return (color.name(), blend(QColor(surface), color, .16 if dark else .10).name(),
            blend(QColor(surface), color, .41 if dark else .32).name(), blend(color, target, .14).name())


def blend(base, tint, amount):
    return QColor(*(round(a + (b - a) * amount) for a, b in zip(base.getRgb(), tint.getRgb(), strict=True)))


def ダーク判定(設定):
    if 設定.外観 == "auto":
        return QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    return 設定.外観 == "dark"


def 外観を適用(設定):
    アプリ = QApplication.instance()
    画面の動き().設定する(設定.アニメーション)
    色合い = {"auto": Qt.ColorScheme.Unknown, "dark": Qt.ColorScheme.Dark}
    アプリ.styleHints().setColorScheme(色合い.get(設定.外観, Qt.ColorScheme.Light))
    ダーク = ダーク判定(設定)
    背景, サイド, 面, 文字, 補助, 枠 = (
        ("#202124", "#28292c", "#303136", "#f1f1f5", "#b1b3be", "#45464d")
        if ダーク else
        ("#f7f7fa", "#eeeef3", "#ffffff", "#202128", "#5e6270", "#dadbe3")
    )
    強調, 選択, 選択枠, ホバー = アクセント配色(設定.アクセントカラー, ダーク, 面)
    XP = 設定.外観 == "xp"
    if XP:
        背景, サイド, 面, 文字, 補助, 枠 = "#ece9d8", "#d6e5fc", "#ffffff", "#142342", "#415775", "#7f9db9"
        強調, 選択, 選択枠, ホバー = "#1259bd", "#cde3ff", "#3671bb", "#164da2"
    elif 設定.外観 == "win7":
        背景, サイド, 面, 文字, 補助, 枠 = "#f0f4fa", "#dcecfb", "#ffffff", "#152638", "#445d75", "#9fbad0"
        強調, 選択, 選択枠, ホバー = "#1667a6", "#d8effd", "#62a9db", "#07518e"
    色 = QPalette()
    for 役割, 値 in {
        "Window": 背景, "WindowText": 文字, "Base": 面, "AlternateBase": 背景,
        "Text": 文字, "Button": 面, "ButtonText": 文字, "Highlight": 選択,
        "HighlightedText": 文字, "ToolTipBase": 面, "ToolTipText": 文字, "Accent": 強調, "Midlight": サイド,
    }.items():
        色.setColor(getattr(QPalette.ColorRole, 役割), QColor(値))
    for 役割 in ("WindowText", "Text", "ButtonText"):
        色.setColor(QPalette.ColorGroup.Disabled, getattr(QPalette.ColorRole, 役割), QColor(補助))
    アプリ.setPalette(色)
    書体 = QFont(設定.画面フォント or 標準画面書体())
    書体.setPointSize(設定.画面サイズ)
    アプリ.setFont(書体)
    リンク = "#ffda75" if ダーク else "#825500"
    成功, 注意, エラー = ("#81d7a2", "#ffda75", "#ff9298") if ダーク else ("#20723b", "#8a5d00", "#ad2730")
    アプリ.setStyleSheet(f"""
        QWidget#sidebar {{ background: {サイド}; border-right: 1px solid {枠}; }}
        QFrame#sidebarLine {{ background: {枠}; margin: 0 9px; }}
        QPushButton#sidebarToggle {{ background: transparent; border: 1px solid {枠}; border-radius: 10px; padding: 0; }}
        QPushButton#sidebarToggle:hover {{ background: {選択}; border-color: {選択枠}; }}
        QLabel#brand {{ font-size: 13pt; font-weight: 700; }}
        QLabel#sidebarVersion {{ color: {補助}; font-size: 8pt; }}
        QFrame#filterHighlight {{ background: {選択}; border-radius: 7px; }}
        QToolButton#filterArrow {{ background: transparent; padding: 0; border: none; }}
        QScrollArea#comparisonFilterChildren {{ background: {面}; border: none; }}
        QLabel#heading {{ font-size: 22pt; font-weight: 700; }}
        QLabel#dropTitle {{ font-size: 13pt; font-weight: 650; }}
        QLabel#beta {{ background: {選択}; color: {強調}; border-radius: 9px;
                       min-height: 23px; max-height: 23px; padding: 3px 8px;
                       font-size: 8pt; font-weight: 700; }}
        QLabel#gitFetchTime {{ color: {補助}; font-size: 8pt; }}
        QPushButton#gitCompact, QToolButton#gitCompact {{ padding: 2px 6px; min-height: 16px; font-size: 8pt; }}
        QToolButton#gitCompact {{ padding-right: 15px; }}
        QToolButton#gitCompact::menu-indicator {{ subcontrol-origin: padding; subcontrol-position: right center; right: 4px; }}
        QPushButton#gitCompact:checked {{ background: {強調}; border-color: {強調};
                                          color: {'#14171d' if ダーク else 'white'}; }}
        QSplitter#gitPaneSplitter::handle:horizontal {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 transparent, stop:0.43 transparent, stop:0.44 {枠}, stop:0.56 {枠},
                stop:0.57 transparent, stop:1 transparent); }}
        QSplitter#gitPaneSplitter::handle:vertical {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 transparent, stop:0.43 transparent, stop:0.44 {枠}, stop:0.56 {枠},
                stop:0.57 transparent, stop:1 transparent); }}
        QSplitter#gitPaneSplitter::handle:hover {{ background: {選択}; }}
        QLabel#gitUploadDrop {{ background: {面}; color: {強調}; border: 2px dashed {強調};
                               border-radius: 8px; font-weight: 650; }}
        QLabel#extractHeading {{ font-size: 13pt; font-weight: 650; }}
        QLabel#section {{ font-weight: 650; }}
        QLabel#muted {{ color: {補助}; }}
        QLabel#hint[age="older"] {{ color: {エラー}; }}
        QLabel#hint[age="newer"] {{ color: {成功}; }}
        QLabel#hint {{ color: {補助}; font-size: 8pt; }}
        QToolButton#helpIcon {{ padding: 0; background: {面}; color: {補助};
                                border: 1px solid {枠}; border-radius: 10px; font-weight: 700; }}
        QToolButton#helpIcon:hover, QToolButton#helpIcon:focus {{ background: {選択}; color: {強調}; }}
        QFrame#helpBubble {{ background: {面}; border: 1px solid {枠}; border-radius: 8px; }}
        QFrame#card, QFrame#drop {{ background: {面}; border: 1px solid {枠}; border-radius: 13px; }}
        QTreeWidget#comparisonTree {{ selection-background-color: {選択}; background: {面}; color: {文字}; outline: none;
            border: 1px solid {枠}; border-radius: 8px; }}
        QTreeWidget#comparisonTree::item {{ height: 30px; padding: 0 3px; border-radius: 5px; }}
        QTreeWidget#comparisonTree::item:hover {{ background: {サイド}; }}
        QTreeWidget#comparisonTree::item:selected {{ background: transparent; color: {文字}; }}
        QFrame#diffToolbar, QFrame#gitToolbar {{ background: {サイド}; border: 1px solid {枠}; border-radius: 9px; }}
        QToolButton#gitMenuButton {{ background: {面}; border: 1px solid {枠}; border-radius: 8px;
                                      padding: 6px 16px 6px 10px; min-height: 16px; }}
        QToolButton#gitMenuButton:hover {{ background: {選択}; }}
        QToolButton#gitMenuButton:focus {{ border-color: {強調}; }}
        QToolButton#gitMenuButton:disabled {{ background: {背景}; color: {補助}; }}
        QToolButton#gitMenuButton[syncState="pending"]:enabled {{ background: {強調}; border-color: {強調};
                         color: {'#14171d' if ダーク else 'white'}; }}
        QToolButton#gitMenuButton[syncState="attention"], QPushButton#gitAttention:enabled {{
                         background: #b5263a; color: white; border-color: #b5263a; }}
        QToolButton#gitMenuButton[syncState="attention"]:hover, QPushButton#gitAttention:hover:enabled {{
                         background: #982033; }}
        QToolButton#codeLanguage {{ color: {補助}; background: transparent; border: 1px solid transparent;
                                   border-radius: 4px; padding: 2px 8px; }}
        QToolButton#codeLanguage:hover {{ color: {文字}; background: {選択}; }}
        QToolButton#codeLanguage:focus {{ border-color: {強調}; }}
        QFrame#drop {{ background: {選択}; border: 1px dashed {強調}; }}
        QPushButton {{ background: {面}; border: 1px solid {枠}; border-radius: 8px;
                       padding: 6px 12px; min-height: 16px; }}
        QPushButton:hover {{ background: {選択}; }}
        QPushButton:focus, QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {強調}; }}
        QPushButton#accent {{ background: {強調}; color: {'#14171d' if ダーク else 'white'};
                              border-color: {強調}; font-weight: 650; }}
        QPushButton#accent:hover {{ background: {ホバー}; }}
        QPushButton:disabled {{ background: {背景}; color: {補助}; border-color: {枠}; }}
        QPushButton#accent:disabled {{ background: {背景}; color: {補助}; border-color: {枠}; }}
        QPushButton#navigation {{ background: transparent; border: none; padding: 0; min-height: 44px; max-height: 44px; }}
        QLineEdit:disabled {{ background: {"#30343b" if ダーク else "#e8eaef"}; color: {補助}; border-color: {枠}; }}
        QPushButton#deleteServer:hover:enabled, QPushButton#resetDefaults:hover {{ background: {'#a83242' if ダーク else '#bc2938'}; color: white; }}
        QLineEdit, QPlainTextEdit, QTableView, QListView {{
            background: {面}; border: 1px solid {枠}; border-radius: 8px; padding: 4px;
        }}
        QListWidget#resultNavigation {{ outline: none; }}
        QListWidget#resultNavigation::item {{ padding: 0 12px; background: transparent; }}
        QListWidget#resultNavigation::item:selected {{ color: {強調}; background: transparent; }}
        QListWidget#gitCommitHistory::item {{ border-radius: 6px; }}
        QListWidget#gitCommitHistory::item:selected {{ background: {選択}; }}
        QTableView {{ outline: none; selection-color: {文字}; selection-background-color: {選択}; }}
        QTableView::item:selected {{ background: {選択}; color: {文字}; border-radius: 0; padding: 0 5px; }}
        QPushButton#columnAction {{ text-align: left; border: none; background: transparent; padding: 6px 12px; border-radius: 6px; }}
        QPushButton#columnAction:hover:enabled {{ background: {選択}; }}
        QPushButton#columnAction:disabled {{ color: {補助}; }}
        QWidget#columnDivider {{ background: {枠}; }}
        QDialog#columnDialog {{ background: {面}; border: 1px solid {枠}; }}
        QWidget#metricDivider {{ background: {補助}; }}
        QLineEdit {{ min-height: 20px; padding: 4px 8px; }}
        QComboBox, QSpinBox {{ min-height: 26px; }}
        QTabWidget::pane {{ border: none; background: transparent; }}
        QTabBar {{ background: transparent; border: none; }}
        QTabBar::tab {{ color: {補助}; background: transparent; border: none; padding: 8px 15px; }}
        QTabBar#compareTabs::tab {{ padding: 8px 24px; }}
        QTabBar::tab:hover {{ color: {文字}; }}
        QTabBar::tab:selected {{ color: {文字}; font-weight: 700; }}
        QTabBar::tab:disabled {{ color: {補助}; }}
        QFrame#commentCard {{ background: transparent; border: none; }}
        QFrame#commentCard QPlainTextEdit {{ background: transparent; padding: 0; border: none; }}
        QFrame#commentRow {{ border-bottom: 1px solid {枠}; }}
        QPushButton#commentLink {{ color: {リンク}; background: transparent; border: none;
                                    padding: 0; text-align: left; font-weight: 700; font-size: {設定.画面サイズ + 1}pt; }}
        QPushButton#commentLink:hover {{ text-decoration: underline; }}
        QPushButton#commentLink:focus {{ border: 1px solid {強調}; }}
        QLabel#commentMeta {{ color: {補助}; font-size: {設定.画面サイズ - 3}pt; }}
        QMenu {{ background: {面}; color: {文字}; border: 1px solid {枠}; border-radius: 10px; padding: 5px; }}
        QMenu::item {{ padding: 6px 22px 6px 28px; border-radius: 6px; }}
        QMenu#gitFilterMenu::item {{ padding: 5px 12px 5px 9px; }}
        QMenu::item:selected {{ background: {選択}; color: {文字}; }}
        QMenu::item:disabled {{ color: {補助}; }}
        QMenu::separator {{ background: {枠}; height: 1px; margin: 4px 5px; }}
        QHeaderView::section {{ background: {背景}; color: {補助}; border: none;
                                border-bottom: 1px solid {枠}; padding: 6px; }}
        QSplitter::handle {{ background: {背景}; }}
        QFrame#detachedDiff {{ background: {背景}; border: 1px solid {枠}; border-radius: 8px; }}
        QToolTip {{ background: {面}; color: {文字}; border: 1px solid {枠}; padding: 6px 9px; }}
        QPlainTextEdit#diffCode QScrollBar:vertical {{ background: {背景}; width: 10px; margin: 2px; }}
        QPlainTextEdit#diffCode QScrollBar::handle:vertical {{ background: {補助}; border-radius: 3px; min-height: 22px; }}
        QPlainTextEdit#diffCode QScrollBar::add-line:vertical,
        QPlainTextEdit#diffCode QScrollBar::sub-line:vertical {{ height: 0; }}
        QPlainTextEdit#diffCode QScrollBar::add-page:vertical,
        QPlainTextEdit#diffCode QScrollBar::sub-page:vertical {{ background: transparent; }}
        QStatusBar {{ background: {サイド}; }}
        QFrame#toast {{ background: {面}; border: 1px solid {枠}; border-radius: 11px; }}
        QFrame#toast QLabel {{ background: transparent; }}
        QLabel#toastTitle, QLabel#toastMark {{ font-weight: 700; }}
        QLabel#toastBody {{ color: {補助}; }}
        QFrame#toast QLabel#toastMark {{ background: {背景}; color: {成功}; border-radius: 10px; }}
        QFrame#toast QLabel#toastMark[level="WARNING"] {{ color: {注意}; }}
        QFrame#toast QLabel#toastMark[level="ERROR"] {{ color: {エラー}; }}
        QFrame#toast[level="UPDATE"] {{ background: {"#292f38" if ダーク else "#f6f9fc"}; border-color: {"#434e60" if ダーク else "#d6dfea"}; }}
        QFrame#notificationDrawer {{ background: {背景}; border-left: 1px solid {枠}; }}
        QFrame#toast QPushButton#updateDismiss {{ background: {面}; border: 1px solid {枠}; color: {文字}; padding: 6px 10px; }}
        QFrame#toast QPushButton#updateRestart {{ background: {強調}; color: {"#14171d" if ダーク else "white"};
            font-weight: 700; border: 1px solid {強調}; padding: 6px 15px; }}
        QFrame#toast QPushButton#updateDismiss:hover {{ background: {選択}; border-color: {強調}; }}
        QFrame#toast QPushButton#updateRestart:hover {{ background: {ホバー}; }}
        QFrame#toast QLabel#toastMark[level="UPDATE"] {{ color: {補助}; }}
        QFrame#toast QPushButton {{ padding: 3px 7px; min-height: 16px; }}
        QFrame#toast QPushButton#toastClose {{ padding: 2px 5px; }}
        QPlainTextEdit#runtimeLog {{ background: #111921; color: #d6e3ec; padding: 8px;
                                     font-family: Consolas, monospace; }}
    """ + {"xp": XP配色, "win7": Win7配色}.get(設定.外観, ""))
    for 部品 in アプリ.allWidgets():
        if isinstance(部品, QPlainTextEdit) and 部品.property("code"):
            部品.setFont(コード書体(設定))
            if 強調 := getattr(部品, "構文強調", None):
                強調.配色を反映(ダーク)


XP配色 = """
QWidget#sidebar { background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #dcecff,stop:1 #96b9ee); border-right:1px solid #7196cf; }
QLabel#heading, QLabel#brand { color:white; border-radius:5px; padding:3px 7px;
    background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #5195ff,stop:0.2 #0869f6,stop:0.8 #0954d6,stop:1 #02389e); }
QPushButton { border:1px solid #33547d; border-radius:4px;
    background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 white,stop:0.8 #f2f1e8,stop:1 #d2ceb9); }
QPushButton:hover:enabled { border-color:#ec9800; background:#fff7dd; }
QPushButton#accent:enabled { color:white; border:1px solid #287322; border-radius:6px;
    background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #65b640,stop:0.35 #359927,stop:1 #237220); }
QPushButton#accent:hover:enabled { background:#388f29; }
QTabBar::tab { background:#f2f1e8; border:1px solid #99a8bc; border-top-left-radius:4px; border-top-right-radius:4px; }
QTabBar::tab:selected { background:#fff; border-top:3px solid #ffad35; color:#003c74; }
QLineEdit, QComboBox, QPlainTextEdit, QTreeWidget { border-radius:2px; }
QHeaderView::section { background:#ece9d8; color:#17375f; border:1px solid #cbc7b8; }
QToolTip { background:#ffffe1; border:1px solid #333; }
"""

Win7配色 = """
QWidget#sidebar { border-right:1px solid #8eb2d2;
    background:qlineargradient(x1:0,y1:0,x2:0.35,y2:1,stop:0 #bbdaf7,stop:0.26 #f0f9ff,stop:0.28 #d9edff,stop:1 #c6dff3); }
QLabel#heading, QLabel#brand { color:#003f78; }
QPushButton { border:1px solid #8196a8; border-radius:4px;
    background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ffffff,stop:0.49 #f2f5f8,stop:0.5 #e2e7ec,stop:1 #cfd9e4); }
QPushButton:hover:enabled { border-color:#3c7fb1; background:#daf1ff; }
QPushButton#accent:enabled { color:#00375e; border:1px solid #2879aa;
    background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #f5fcff,stop:0.49 #d4f1ff,stop:0.5 #a4daf8,stop:1 #bfeaff); }
QPushButton#accent:hover:enabled { background:#98dcff; }
QHeaderView::section { background:#eaf3fc; color:#234e73; border:1px solid #c4d6e7; }
QLineEdit, QComboBox, QPlainTextEdit, QTreeWidget { border-radius:3px; }
QStatusBar { background:#d4e6f6; }
"""
