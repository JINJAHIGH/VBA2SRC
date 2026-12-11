"""比較行を元ファイルに対応付け、一覧の並び順と絞り込みを管理する。"""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPropertyAnimation,
    QSignalBlocker,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from ..file_content import 通常ファイル情報
from ..formats import 対応拡張子
from .animated_widgets import チェックボックス
from .icon_button import 丸アイコンボタン
from .motion import 動きを開始

分類一覧 = ("通常ファイル", "Officeファイル")
並び順一覧 = ("名前（昇順）", "名前（降順）", "変更日時（新しい順）", "変更日時（古い順）",
          "サイズ（大きい順）", "サイズ（小さい順）")


def 名前順(パス):
    return パス.name.casefold(), パス.as_posix().casefold()


def 元ファイルの一覧(比較ファイル, 基準, 対象, モード):
    対応表 = []
    for 結果 in (基準, 対象):
        親 = 結果.パス
        元パス一覧 = set(結果.元ファイル情報)
        元パス一覧.update(明細[0].relative_to(親) for 明細 in 結果.処理明細 if 明細[0].is_relative_to(親))
        接頭辞 = {
            Path("Office抽出" if パス.suffix.lower() in 対応拡張子 else "通常ファイル") / パス: パス
            for パス in 元パス一覧
        } if モード == "自動" else {}
        対応表.append((結果, 接頭辞))
    一覧 = {}
    for パス, 差分 in 比較ファイル.items():
        結果, 接頭辞 = 対応表[int(差分.右 is not None or 差分.左 is None and 差分.状態 != "削除")]
        if 結果.処理明細:
            元パス = パス
            if 接頭辞:
                元パス = next((接頭辞[候補] for 候補 in (パス, *パス.parents) if 候補 in 接頭辞), パス)
            日時, サイズ = 結果.元ファイル情報.get(元パス, (None, None))
        else:
            元パス = Path(対象.パス.name if 差分.左 is not None and 差分.右 is not None else 結果.パス.name)
            日時, サイズ = 結果.元ファイル情報.get(Path(結果.パス.name), (結果.更新日時, None))
        内容 = 差分.右 if 差分.右 is not None else 差分.左
        if サイズ is None and isinstance(内容, 通常ファイル情報):
            サイズ = 内容.バイト数
        分類 = int(元パス.suffix.lower() in 対応拡張子)
        一覧[パス] = ((分類, 元パス), datetime.fromisoformat(日時) if 日時 else None, サイズ)
    return 一覧


def ファイル順(パス, 情報, 並び順):
    (_, 元パス), 日時, サイズ = 情報[パス]
    名前 = (*名前順(元パス), パス.as_posix().casefold(), パス.as_posix())
    if 並び順 < 2:
        return 名前
    値 = 日時.timestamp() if 並び順 < 4 and 日時 else サイズ if 並び順 >= 4 else None
    return 値 is None, (値 or 0) * (-1 if 並び順 in (2, 4) else 1), 名前


class 分類チェック(チェックボックス):
    def nextCheckState(自身):
        自身.setChecked(自身.checkState() != Qt.CheckState.Checked)


class ファイル絞り込み(QFrame):
    変更 = Signal()

    def __init__(自身, 親):
        super().__init__(親, Qt.WindowType.Popup)
        自身.setObjectName("comparisonFileFilter")
        自身.setAutoFillBackground(True)
        自身.setFrameShape(QFrame.Shape.StyledPanel)
        自身.分類 = [set(), set()]
        自身.選択 = set()
        自身.親チェック = []
        自身.矢印 = []
        自身.行 = []
        自身.子チェック = {}
        自身.展開中 = None
        自身.待機中 = None
        自身.待機 = QTimer(自身, interval=1000, singleShot=True, timerType=Qt.TimerType.PreciseTimer)
        自身.待機.timeout.connect(自身.ホバーで展開)
        配置 = QHBoxLayout(自身)
        配置.setContentsMargins(5, 5, 5, 5)
        配置.setSpacing(5)
        配置.setAlignment(Qt.AlignmentFlag.AlignTop)
        親欄 = QVBoxLayout()
        配置.addLayout(親欄)
        for 番号, 名前 in enumerate(分類一覧):
            行 = QWidget()
            行.setObjectName("comparisonFilterRow")
            行.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            行.installEventFilter(自身)
            行配置 = QHBoxLayout(行)
            行配置.setContentsMargins(7, 1, 3, 1)
            チェック = 分類チェック(名前, 青=True)
            チェック.setTristate(True)
            チェック.checkStateChanged.connect(lambda 状態, 分類=番号: 自身.分類を選択(分類, 状態))
            矢印 = 丸アイコンボタン("angles-left", f"{名前}の一覧", lambda _, 分類=番号: 自身.切替(分類))
            矢印.表示を設定("angles-left", f"{名前}の一覧", 傾き=180)
            行配置.addWidget(チェック, 1)
            行配置.addWidget(矢印)
            親欄.addWidget(行)
            自身.行.append(行)
            自身.親チェック.append(チェック)
            自身.矢印.append(矢印)
        親欄.addStretch()
        自身.子欄 = QScrollArea()
        自身.子欄.setObjectName("comparisonFilterChildren")
        自身.子の透明度 = QGraphicsOpacityEffect(自身.子欄, opacity=1.0)
        自身.子欄.setGraphicsEffect(自身.子の透明度)
        自身.子欄.setWidgetResizable(True)
        自身.子欄.setMaximumHeight(248)
        自身.子欄.hide()
        配置.addWidget(自身.子欄)
        自身.幅の動き = QVariantAnimation(自身, duration=155)
        自身.幅の動き.setEasingCurve(QEasingCurve.Type.OutCubic)
        自身.幅の動き.valueChanged.connect(自身.幅を更新)
        自身.幅の動き.finished.connect(自身.幅を確定)
        自身.透明度 = QPropertyAnimation(自身, b"windowOpacity", 自身, duration=125)
        自身.透明度.setEasingCurve(QEasingCurve.Type.OutCubic)
        自身.透明度.valueChanged.connect(自身.位置を更新)
        自身.透明度.finished.connect(自身.表示を確定)

    def 対象を設定(自身, 一覧):
        自身.hide()
        自身.分類 = [set(), set()]
        for 識別, _, _ in 一覧.values():
            自身.分類[識別[0]].add(識別)
        自身.選択 = 自身.分類[0] | 自身.分類[1]
        for 番号, 候補 in enumerate(自身.分類):
            自身.親チェック[番号].setEnabled(bool(候補))
            自身.矢印[番号].setEnabled(bool(候補))
            自身.分類を更新(番号)

    def 分類を更新(自身, 番号):
        候補 = 自身.分類[番号]
        選択数 = len(候補 & 自身.選択)
        状態 = (Qt.CheckState.Unchecked if not 選択数 else
              Qt.CheckState.Checked if 選択数 == len(候補) else Qt.CheckState.PartiallyChecked)
        チェック = 自身.親チェック[番号]
        if チェック.checkState() != 状態:
            with QSignalBlocker(チェック):
                チェック.setCheckState(状態)
            チェック.チェックを描く(状態)

    def 分類を選択(自身, 番号, 状態):
        候補 = 自身.分類[番号]
        if 状態 == Qt.CheckState.Checked:
            自身.選択.update(候補)
        else:
            自身.選択.difference_update(候補)
        if 自身.展開中 == 番号:
            for 識別, チェック in 自身.子チェック.items():
                with QSignalBlocker(チェック):
                    チェック.setChecked(識別 in 自身.選択)
                チェック.チェックを描く(チェック.checkState())
        自身.変更.emit()

    def 個別に選択(自身, 識別, 選択済み):
        if 選択済み:
            自身.選択.add(識別)
        else:
            自身.選択.discard(識別)
        自身.分類を更新(識別[0])
        自身.変更.emit()

    def 開閉(自身):
        自身.透明度.stop()
        if 自身.isVisible():
            開始, 終了 = 自身.windowOpacity(), 0.0
        else:
            開始, 終了 = 0.0, 1.0
            自身.parentWidget().setChecked(True)
            自身.setWindowOpacity(開始)
            自身.adjustSize()
            自身.大きさを更新()
            自身.show()
            for チェック in 自身.親チェック:
                if チェック.isEnabled():
                    チェック.setFocus()
                    break
        自身.透明度.setStartValue(開始)
        自身.透明度.setEndValue(終了)
        動きを開始(自身.透明度)

    def 表示を確定(自身):
        if 自身.windowOpacity() == 0:
            自身.hide()

    def hideEvent(自身, イベント):
        自身.待機.stop()
        自身.透明度.stop()
        自身.幅の動き.stop()
        自身.展開中 = None
        自身.子欄.hide()
        自身.子チェック.clear()
        自身.parentWidget().setChecked(False)
        super().hideEvent(イベント)

    def mousePressEvent(自身, イベント):
        ボタン = 自身.parentWidget()
        if ボタン.rect().contains(ボタン.mapFromGlobal(イベント.globalPosition().toPoint())):
            自身.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
            自身.開閉()
            return
        super().mousePressEvent(イベント)

    def eventFilter(自身, 対象, イベント):
        if 対象 in 自身.行:
            if イベント.type() == QEvent.Type.Enter:
                自身.待機中 = 自身.行.index(対象)
                自身.待機.start()
            elif イベント.type() == QEvent.Type.Leave:
                自身.待機.stop()
        return super().eventFilter(対象, イベント)

    def ホバーで展開(自身):
        if 自身.待機中 != 自身.展開中:
            自身.切替(自身.待機中)

    def 切替(自身, 番号):
        自身.待機.stop()
        if not 自身.分類[番号]:
            return
        開始 = 自身.子欄.width() if 自身.子欄.isVisible() else 0
        自身.幅の動き.stop()
        if 自身.展開中 == 番号:
            自身.展開中 = None
            終了 = 0
        else:
            自身.展開中 = 番号
            中身 = QWidget()
            配置 = QVBoxLayout(中身)
            配置.setContentsMargins(6, 4, 6, 4)
            自身.子チェック.clear()
            for 識別 in sorted(自身.分類[番号], key=lambda 項目: 名前順(項目[1])):
                名前 = 識別[1].as_posix()
                チェック = チェックボックス(名前, 青=True)
                チェック.setToolTip(名前)
                チェック.setChecked(識別 in 自身.選択)
                チェック.toggled.connect(lambda 選択, 項目=識別: 自身.個別に選択(項目, 選択))
                配置.addWidget(チェック)
                自身.子チェック[識別] = チェック
            配置.addStretch()
            自身.子欄.setWidget(中身)
            自身.子欄.setFixedHeight(min(248, 中身.sizeHint().height() + 22))
            終了 = max(180, min(380, 中身.sizeHint().width() + 22))
            自身.子の透明度.setOpacity(0.0)
            自身.子欄.setFixedWidth(開始)
            自身.子欄.show()
        自身.子欄の目標幅 = 終了 or 開始
        自身.幅の動き.setStartValue(開始)
        自身.幅の動き.setEndValue(終了)
        動きを開始(自身.幅の動き)

    def 幅を更新(自身, 幅):
        自身.子欄.setFixedWidth(幅)
        自身.子の透明度.setOpacity(min(1.0, 幅 / max(1, 自身.子欄の目標幅)))
        自身.大きさを更新()

    def 大きさを更新(自身):
        自身.resize(自身.layout().sizeHint().expandedTo(自身.minimumSizeHint()))
        自身.位置を更新(自身.windowOpacity())

    def 位置を更新(自身, 透明度):
        範囲 = 自身.parentWidget().screen().availableGeometry()
        基点 = 自身.parentWidget().mapToGlobal(QPoint(0, 自身.parentWidget().height() + 4))
        下に表示 = 基点.y() + 自身.height() <= 範囲.bottom() + 1
        上端 = 基点.y() if 下に表示 else 基点.y() - 自身.parentWidget().height() - 自身.height() - 8
        上端 += round((1.0 - 透明度) * (-6 if 下に表示 else 6))
        自身.move(max(範囲.left(), min(基点.x(), 範囲.right() - 自身.width() + 1)),
                max(範囲.top(), min(上端, 範囲.bottom() - 自身.height() + 1)))

    def 幅を確定(自身):
        if 自身.展開中 is None:
            自身.子欄.hide()
        else:
            自身.子の透明度.setOpacity(1.0)
        自身.大きさを更新()
