"""抽出結果の概要と、一覧から選んだコード・設定・ファイルを表示する。"""

import json
from collections import defaultdict
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPoint, QRectF, QSignalBlocker, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QTextCursor
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QListWidget,
    QPlainTextEdit,
    QSplitter,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..console import 表示値
from .animated_widgets import glass_selection
from .code_language import UTF16長, コードの言語
from .code_navigation import コード欄
from .diagnostics import VBA取得状況を取得, 診断の詳細を取得
from .minimap import ミニマップ
from .motion import 動きを開始
from .results import 保存パスを取得
from .style import コード書体
from .widgets import パネル, ラベル, 横並び, 表, 表を更新, 読み取り欄
from .worksheet_view import シートと名前定義


def 明細文字列(データ):
    行一覧 = []
    for 名前, 値 in データ.items():
        if 値 is None:
            値 = "—"
        elif isinstance(値, (list, dict)):
            行一覧.append(f"{名前}\n{json.dumps(値, ensure_ascii=False, indent=2)}")
            continue
        elif isinstance(値, bool):
            値 = "はい" if 値 else "いいえ"
        行一覧.append(f"{名前}    {値}")
    return "\n".join(行一覧)


def ファイル本文を読む(結果, 相対パス, *, 全文=False):
    if not 相対パス:
        return "表示できる内容はありません。"
    # エディターの表示上限と検索範囲を揃える。
    上限 = 262_144
    if 結果.閲覧内容 is not None:
        内容 = 結果.閲覧内容[Path(相対パス)]
    else:
        パス = 保存パスを取得(結果.フォルダ, Path(相対パス))
        with パス.open(encoding="utf-8-sig") as ストリーム:
            内容 = ストリーム.read(-1 if 全文 else 上限 + 1)
    return 内容 if 全文 or len(内容) <= 上限 else 内容[:上限] + "\n\n… 表示上限に達しました。"


class 抽出コード欄(コード欄):
    """コードのスクロール位置と右側の概要を同期する。"""

    def __init__(self, 設定):
        super().__init__()
        self.setReadOnly(True)
        self.setProperty("code", True)
        self.setFont(コード書体(設定))
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.検索範囲 = {}
        self.強調表示範囲 = None
        self.表示本文 = ""
        self.ミニマップ = ミニマップ(差分=False)
        self.ミニマップ.hide()
        self.ミニマップ.移動.connect(self.移動)
        self.textChanged.connect(self.マップを更新)
        self.updateRequest.connect(self.表示位置を更新)

    def マップを更新(self):
        # Qtが正規化した本文を使い、ミニマップの行とエディターの行を揃える。
        本文 = self.toPlainText()
        if 本文 == self.表示本文:
            return
        self.表示本文 = 本文
        self.検索範囲 = {}
        self.強調表示範囲 = None
        行一覧 = 本文.split("\n") if 本文 else ()
        self.ミニマップ.行を設定(("同一", "", "", 行) for 行 in 行一覧)
        self.ミニマップ.setVisible(bool(本文))
        self.表示位置を更新()

    def 表示位置を更新(self, *_):
        if not self.ミニマップ.行一覧:
            return
        高さ = self.viewport().height()
        最初 = self.firstVisibleBlock().blockNumber()
        最後 = self.cursorForPosition(QPoint(0, max(0, 高さ - 1))).blockNumber()
        self.ミニマップ.範囲を設定(最初, max(最初, 最後) + 1)
        範囲 = 最初, 最後
        if 範囲 == self.強調表示範囲:
            return
        self.強調表示範囲 = 範囲
        選択 = []
        for 行 in range(最初, 最後 + 1):
            ブロック = self.document().findBlockByNumber(行)
            for 左, 右 in self.検索範囲.get(行, ()):
                装飾 = QTextEdit.ExtraSelection()
                装飾.cursor = QTextCursor(ブロック)
                装飾.cursor.setPosition(ブロック.position() + UTF16長(ブロック.text()[:左]))
                装飾.cursor.setPosition(ブロック.position() + UTF16長(ブロック.text()[:右]), QTextCursor.MoveMode.KeepAnchor)
                装飾.format.setBackground(QColor("#8bddf7"))
                装飾.format.setForeground(QColor("#123544"))
                選択.append(装飾)
        self.setExtraSelections(選択)

    def 検索を表示(self, 範囲):
        self.検索範囲 = 範囲
        self.強調表示範囲 = None
        self.表示位置を更新()

    def ヒットへ移動(self, 行, 左):
        ブロック = self.document().findBlockByNumber(行)
        if ブロック.isValid():
            カーソル = QTextCursor(ブロック)
            カーソル.setPosition(ブロック.position() + UTF16長(ブロック.text()[:左]))
            self.setTextCursor(カーソル)
            self.centerCursor()

    def 移動(self, 割合):
        総数 = self.blockCount()
        表示数 = self.ミニマップ.終了 - self.ミニマップ.開始
        行 = min(総数 - 1, int(総数 * 割合))
        self.verticalScrollBar().setValue(行 - 表示数 // 2)


class 一覧画面(QWidget):
    def __init__(self, 列, 詳細名, 設定=None):
        super().__init__()
        配置 = QVBoxLayout(self)
        self.状態 = ラベル("", "muted")
        配置.addWidget(self.状態)
        分割 = QSplitter(Qt.Orientation.Vertical)
        配置.addWidget(分割, 1)
        self.一覧 = 表(列)
        分割.addWidget(self.一覧)
        詳細, 枠 = パネル(余白=0)
        self.詳細見出し = ラベル(詳細名, "section")
        self.詳細見出し.setTextFormat(Qt.TextFormat.PlainText)
        self.詳細見出し.setWordWrap(True)
        self.詳細名 = 詳細名
        self.言語 = None
        枠.addWidget(self.詳細見出し)
        if 設定 is None:
            self.詳細 = 読み取り欄()
            枠.addWidget(self.詳細, 1)
        else:
            self.詳細 = 抽出コード欄(設定)
            self.先頭ボタン = self.詳細.先頭ボタン
            コード行 = QHBoxLayout()
            コード行.setSpacing(4)
            コード行.addWidget(self.詳細, 1)
            コード行.addWidget(self.詳細.ミニマップ)
            枠.addLayout(コード行, 1)
            self.言語 = コードの言語(self.詳細)
            枠.addWidget(self.言語, 0, Qt.AlignmentFlag.AlignRight)
        分割.addWidget(詳細)
        分割.setStretchFactor(1, 2)
        self.一覧.currentCellChanged.connect(self.選択を表示)
        self.詳細を取得 = None
        self.詳細待ち = False

    def 行を設定(self, 行, 状態, 詳細を取得, *, パス一覧=(), 識別子=None, 既定言語=None, 全文を取得=None):
        self.詳細を取得 = 詳細を取得
        self.全文を取得 = 全文を取得
        self.パス一覧 = パス一覧
        self.言語識別子 = 識別子
        self.既定言語 = 既定言語
        self.状態.setText(状態)
        with QSignalBlocker(self.一覧):
            表を更新(self.一覧, 行)
            if self.一覧.grid.fit_first and self.一覧.rowCount():
                self.一覧.grid.initial_width(0)
                self.一覧.grid.fit()
        self.詳細.clear()
        if self.言語:
            self.詳細.コピー本文 = self.詳細.toPlainText
            self.言語.対象を設定(None)
        self.詳細見出し.setText(self.詳細名)
        self.詳細待ち = bool(self.一覧.rowCount())
        if self.詳細待ち:
            with QSignalBlocker(self.一覧):
                self.一覧.setCurrentCell(0, 0)
            if self.isVisible():
                self.選択を表示(0)

    def showEvent(self, イベント):
        super().showEvent(イベント)
        if self.詳細待ち:
            self.選択を表示(self.一覧.currentRow())

    def 詳細を表示(self, 内容):
        self.詳細.setPlainText(内容)

    def 選択を表示(self, 番号, *_):
        if 番号 < 0 or self.詳細を取得 is None:
            self.詳細.clear()
            self.詳細見出し.setText(self.詳細名)
            return
        self.詳細待ち = False
        if isinstance(self.詳細, 抽出コード欄):
            項目 = self.一覧.item(番号, 0)
            if 項目:
                self.詳細見出し.setText(項目.text())
        try:
            内容 = self.詳細を取得(番号)
        except (OSError, ValueError, KeyError) as 例外:
            内容 = f"ファイルを表示できませんでした。{例外}"
        if self.言語:
            def コピー本文():
                try:
                    return self.全文を取得(番号)
                except (OSError, ValueError, KeyError):
                    return self.詳細.toPlainText()

            if self.全文を取得 is not None:
                self.詳細.コピー本文 = コピー本文
            パス = self.パス一覧[番号] if 番号 < len(self.パス一覧) else None
            self.言語.対象を設定(パス, 内容[:16384], 識別子=self.言語識別子,
                           既定=self.既定言語 if パス else None)
            self.詳細.検索を表示({})
        self.詳細を表示(内容)


class ResultNavigation(QListWidget):
    def __init__(self):
        super().__init__()
        self.slide = QVariantAnimation(self, duration=245)
        self.slide.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.slide.valueChanged.connect(lambda _: self.viewport().update())
        self.currentItemChanged.connect(self.move_selection)
        self.verticalScrollBar().valueChanged.connect(lambda _: self.slide.stop())

    def move_selection(self, item, previous):
        if previous is None or item is None or not self.isVisible():
            return
        start = self.slide.currentValue() if self.slide.state() == self.slide.State.Running else self.visualItemRect(previous)
        self.slide.stop()
        self.slide.setStartValue(start)
        self.slide.setEndValue(self.visualItemRect(item))
        動きを開始(self.slide)

    def paintEvent(self, event):
        if self.currentItem() is not None:
            rect = (self.slide.currentValue() if self.slide.state() == self.slide.State.Running
                    else self.visualItemRect(self.currentItem()))
            painter = QPainter(self.viewport())
            glass_selection(painter, QRectF(rect).adjusted(4, 5, -4, -5), 10)
            painter.end()
        super().paintEvent(event)


class 結果ビュー(QWidget):
    def __init__(self, 設定, 処理を開始=None):
        super().__init__()
        self.処理を開始 = 処理を開始
        self.検索窓 = None
        self.検索世代 = 0
        self.検索結果 = []
        self.検索強調 = {}
        self.モジュールパス = []
        self.結果 = None
        self.プロジェクト欄 = QComboBox()
        self.プロジェクト欄.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.プロジェクト欄.currentIndexChanged.connect(self.プロジェクトを表示)
        配置 = QHBoxLayout(self)
        配置.setContentsMargins(0, 0, 0, 0)
        self.ナビ = ResultNavigation()
        self.ナビ.setAccessibleName("抽出結果の表示項目")
        self.ナビ.setObjectName("resultNavigation")
        self.ナビ.setFixedWidth(max(164, self.fontMetrics().horizontalAdvance("条件付きコンパイル") + 52))
        self.ページ = QStackedWidget()
        self.ナビ.currentRowChanged.connect(self.ページ.setCurrentIndex)
        配置.addWidget(self.ナビ)
        配置.addWidget(self.ページ, 1)
        self.概要, 概要欄 = パネル()
        self.指標 = [ラベル("", "section") for _ in range(4)]
        indicators = 横並び(概要欄)
        indicators.setSpacing(12)
        for index, label in enumerate(self.指標):
            if index:
                line = QWidget()
                line.setObjectName("metricDivider")
                line.setFixedSize(1, 17)
                indicators.addWidget(line)
            indicators.addWidget(label)
        indicators.addStretch()
        self.詳細一覧 = 表(("項目", "値"))
        self.詳細一覧.setColumnWidth(0, 180)
        概要欄.addWidget(self.詳細一覧, 1)
        self.診断本文 = 読み取り欄()
        self.診断本文.setMaximumHeight(170)
        概要欄.addWidget(self.診断本文)
        self.ページ.addWidget(self.概要)
        self.ナビ.addItem("概要")

        一覧設定 = [
            ("VBAソース", ("モジュール名", "種類", "取得状態"), "ソースコード", 設定),
            ("参照設定", ("表示名", "保存パス"), "参照の詳細", None),
            ("条件付きコンパイル", ("定数名", "設定値"), "条件付きコンパイルの設定", None),
            ("名前定義", ("名前", "適用範囲", "シート", "参照範囲"), "名前定義の詳細", None),
            ("フォーム", ("ユーザーフォーム名", "取得状態"), "フォームの詳細", 設定),
            ("保存ファイル", ("相対パス",), "ファイルの内容", 設定),
        ]
        self.画面一覧 = {}
        for 名前, 列, 詳細名, 書体設定 in 一覧設定:
            画面 = 一覧画面(列, 詳細名, 書体設定)
            if 名前 in {"参照設定", "条件付きコンパイル", "名前定義"}:
                画面.一覧.setWordWrap(False)
                見出し = 画面.一覧.horizontalHeader()
                見出し.setResizeContentsPrecision(-1)
                画面.一覧.grid.fit_first = True
            if 名前 == "名前定義":
                self.Excelシート = シートと名前定義(画面, 設定)
                self.ページ.addWidget(self.Excelシート)
                self.ナビ.addItem("Excelシート")
            else:
                self.ページ.addWidget(画面)
                self.ナビ.addItem("抽出データ" if 名前 == "保存ファイル" else 名前)
            self.画面一覧[名前] = 画面

        height = max(40, self.ナビ.fontMetrics().height() + 24)
        for index in range(self.ナビ.count()):
            self.ナビ.item(index).setSizeHint(QSize(0, height))

    def クリア(self):
        self.ナビ.setCurrentRow(0)
        for label in self.指標:
            label.clear()
        if self.検索窓 is not None:
            self.検索窓.close()
        self.結果 = None
        self.プロジェクト欄.clear()
        表を更新(self.詳細一覧, ())
        self.診断本文.clear()
        self.Excelシート.設定(None)
        for 画面 in self.画面一覧.values():
            画面.行を設定((), "", None)

    def 結果を表示(self, 結果):
        if self.検索窓 is not None:
            self.検索窓.条件変更()
        self.結果 = 結果
        with QSignalBlocker(self.プロジェクト欄):
            self.プロジェクト欄.clear()
            self.プロジェクト欄.addItems([
                f"{項目.情報.get('名前') or 'VBAProject'}  ({項目.識別子})"
                for 項目 in 結果.プロジェクト一覧
            ] or ["VBAプロジェクトなし"])
            self.プロジェクト欄.setEnabled(bool(結果.プロジェクト一覧))

        名前定義 = 結果.名前定義.get("名前定義一覧", [])
        self.Excelシート.設定(結果)
        self.画面一覧["名前定義"].行を設定(
            [(行.get("名前"), 行.get("適用範囲"), 行.get("適用先シート名"), 行.get("参照先の保存式"))
             for 行 in 名前定義],
            結果.名前定義.get("取得状態", "情報なし"),
            lambda 番号: 明細文字列(名前定義[番号]),
        )
        画面 = self.画面一覧["保存ファイル"]
        閲覧 = 結果.閲覧内容 is not None
        画面.行を設定(
            [(パス.as_posix(),) for パス in 結果.保存ファイル],
            "抽出データ" if 閲覧 else "結果フォルダ内の出力",
            lambda 番号: self.ファイルを読む(結果.保存ファイル[番号]),
            パス一覧=結果.保存ファイル, 識別子=結果.フォルダ or 結果.入力.get("元ファイル名"),
            全文を取得=lambda 番号: ファイル本文を読む(結果, 結果.保存ファイル[番号], 全文=True),
        )
        self.プロジェクトを表示(0)
        self.ナビ.setCurrentRow(0)

    def ファイルを読む(self, 相対パス):
        return ファイル本文を読む(self.結果, 相対パス)

    def 検索を開く(self):
        if self.結果 is None or not self.結果.保存ファイル or self.処理を開始 is None:
            return
        if self.検索窓 is None:
            from .find_dialog import 比較検索

            self.検索窓 = 比較検索(self, self.検索, 比較=False)
        self.検索窓.show()
        self.検索窓.raise_()
        self.検索窓.activateWindow()
        self.検索窓.語句.setFocus()
        self.検索窓.語句.selectAll()

    def 現在ファイル(self):
        現在画面 = self.ページ.currentWidget()
        for キー, 一覧 in (("VBAソース", self.モジュールパス), ("保存ファイル", self.結果.保存ファイル)):
            画面 = self.画面一覧[キー]
            行 = 画面.一覧.currentRow()
            if 現在画面 is 画面 and 0 <= 行 < len(一覧):
                return 一覧[行]
        return None

    def 検索(self, 条件, 位置):
        if 位置 < 0:
            self.検索世代 += 1
            self.検索結果.clear()
            self.検索強調.clear()
            for キー in ("VBAソース", "保存ファイル"):
                self.画面一覧[キー].詳細.検索を表示({})
            return 0
        if 条件 is None:
            return self.検索結果へ移動(位置)
        パターン, 全件, _ = 条件
        結果 = self.結果
        現在 = self.現在ファイル()
        対象 = tuple(結果.保存ファイル) if 全件 else ((現在,) if 現在 else ())
        if not 対象:
            return 0
        世代 = self.検索世代

        # 保存済みファイルの読み込みをワーカーに任せる。閉じた検索窓に古い結果を反映しない。
        def 処理():
            一致一覧 = []
            強調 = defaultdict(lambda: defaultdict(list))
            for パス in 対象:
                try:
                    本文 = ファイル本文を読む(結果, パス)
                except (OSError, ValueError, KeyError):
                    continue
                本文 = 本文.replace("\r\n", "\n").replace("\r", "\n").replace("\u2028", "\n").replace("\u2029", "\n")
                for 行, 内容 in enumerate(本文.split("\n")):
                    for 一致 in パターン.finditer(内容):
                        左, 右 = 一致.span()
                        if 左 < 右:
                            一致一覧.append((パス, 行, 左))
                            強調[パス][行].append((左, 右))
            return 一致一覧, 強調

        def 完了(応答):
            if 世代 == self.検索世代 and self.検索窓.isVisible():
                self.検索結果, self.検索強調 = 応答
                self.検索窓.結果を反映(self.検索結果へ移動(0))

        return None if self.処理を開始("抽出結果を検索しています…", 処理, 完了) else 0

    def 検索結果へ移動(self, 位置):
        if not self.検索結果:
            return 0
        パス, 行, 左 = self.検索結果[位置]
        if パス in self.モジュールパス and self.ページ.currentIndex() == 1:
            画面 = self.画面一覧["VBAソース"]
            画面.一覧.grid.reveal(self.モジュールパス.index(パス))
        else:
            self.ナビ.setCurrentRow(self.ナビ.count() - 1)
            画面 = self.画面一覧["保存ファイル"]
            画面.一覧.grid.reveal(self.結果.保存ファイル.index(パス))
        コード = 画面.詳細
        コード.検索を表示(self.検索強調[パス])
        コード.ヒットへ移動(行, 左)
        return len(self.検索結果)

    def プロジェクトを表示(self, 番号):
        結果 = self.結果
        if 結果 is None or 番号 < 0:
            return
        プロジェクト = 結果.プロジェクト一覧[番号] if 結果.プロジェクト一覧 else None
        情報 = プロジェクト.情報 if プロジェクト else {}
        モジュール情報 = プロジェクト.モジュール if プロジェクト else {}
        参照情報 = プロジェクト.参照 if プロジェクト else {}
        コンパイル = プロジェクト.コンパイル if プロジェクト else {}
        保護 = プロジェクト.保護 if プロジェクト else {}

        モジュール = モジュール情報.get("モジュール一覧", [])
        self.モジュールパス = [Path(行["保存ファイル"]) if 行.get("保存ファイル") else None for 行 in モジュール]
        参照 = 参照情報.get("参照設定一覧", [])
        定数 = コンパイル.get("設定一覧", [])
        フォーム = 情報.get("フォーム一覧", [])

        self.画面一覧["VBAソース"].行を設定(
            [(行.get("名前"), 行.get("種類"), 行.get("ソース取得状態")) for 行 in モジュール],
            情報.get("モジュール取得状態", "情報なし"),
            lambda 番号: self.ファイルを読む(モジュール[番号].get("保存ファイル")),
            パス一覧=self.モジュールパス, 識別子=結果.フォルダ or 結果.入力.get("元ファイル名"), 既定言語="VBA",
            全文を取得=lambda 番号: ファイル本文を読む(結果, self.モジュールパス[番号], 全文=True),
        )
        self.画面一覧["参照設定"].行を設定(
            [(" ".join((行.get("表示名") or 行.get("名前") or "").splitlines()), 行.get("保存パス") or 行.get("外部プロジェクト相対パス"))
             for 行 in 参照],
            参照情報.get("取得状態", "情報なし"),
            lambda 番号: 明細文字列(参照[番号]),
        )
        コンパイル画面 = self.画面一覧["条件付きコンパイル"]
        コンパイル画面.行を設定(
            [(行.get("名前"), 行.get("設定値")) for 行 in 定数],
            コンパイル.get("取得状態", "情報なし"),
            lambda 番号: 明細文字列({
                **定数[番号], "元の値": コンパイル.get("元の値"), "Unicode原文": コンパイル.get("Unicode原文"),
            }),
        )
        if not 定数 and コンパイル.get("元の値"):
            コンパイル画面.詳細を表示(明細文字列(コンパイル))
        self.画面一覧["フォーム"].行を設定(
            [(行.get("名前"), 行.get("取得状態")) for 行 in フォーム],
            "取得済みフォーム",
            lambda 番号: self.ファイルを読む(フォーム[番号].get("保存ファイル")),
            パス一覧=[行.get("保存ファイル") for 行 in フォーム],
            識別子=結果.フォルダ or 結果.入力.get("元ファイル名"),
            全文を取得=lambda 番号: ファイル本文を読む(結果, フォーム[番号].get("保存ファイル"), 全文=True),
        )
        self.概要を表示(結果, プロジェクト, 情報, 保護, モジュール)

    def 概要を表示(self, 結果, プロジェクト, 情報, 保護, モジュール):
        入力 = 結果.入力
        取得済み数 = sum(項目.get("ソース取得状態") == "取得済み" for 項目 in モジュール)
        件数 = str(取得済み数) if 取得済み数 == len(モジュール) else f"{取得済み数} / {len(モジュール)}"
        for 欄, 本文 in zip(self.指標, (
            f"取得状態  {入力.get('取得状態', '不明')}",
            f"VBA  {入力.get('VBA有無', '不明')}",
            f"モジュール  {件数} 件",
            f"名前定義  {len(結果.名前定義.get('名前定義一覧', []))} 件",
        ), strict=True):
            欄.setText(本文)
        シート一覧 = [
            f"{行.get('表示名') or '—'} ({行.get('コードネーム') or '—'})"
            for 行 in 情報.get("シート一覧", [])
        ]
        概要 = [
            ("対象ファイル", 入力.get("元ファイル名")),
            ("ファイル形式", 入力.get("ファイル形式")),
            ("プロジェクト名", 情報.get("名前") or (プロジェクト.識別子 if プロジェクト else None)),
            ("説明", 情報.get("説明")),
            ("コードページ", 情報.get("コードページ")),
            ("VBA保護状態", 保護.get("VBA保護状態")),
        ]
        if 保護.get("VBA保護状態") == "あり":
            概要.append(("VBAパスワード", 保護.get("一致したパスワード") or "不明"))
        概要.extend((
            ("名前定義の取得状態", 結果.名前定義.get("取得状態")),
            ("シート / コードネーム", "  /  ".join(シート一覧)),
        ))
        コード一覧, 詳細 = 診断の詳細を取得(結果)
        一部成功 = 入力.get("取得状態") == "一部成功"
        概要.append(("失敗・診断コード", "  /  ".join(コード一覧)))
        表を更新(self.詳細一覧, [(名前, 表示値(値) if 値 is not None and 値 != "" else "—") for 名前, 値 in 概要])
        self.診断本文.setVisible(bool(コード一覧 or 一部成功))
        説明 = [VBA取得状況を取得(結果)] if 一部成功 else []
        説明.extend("・" + 文 for 文 in 詳細 or ["事象の詳細が保存されていません。"])
        self.診断本文.setPlainText("事象の詳細\n" + "\n".join(説明))
