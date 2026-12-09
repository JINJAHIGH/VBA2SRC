"""抽出結果の概要と、一覧から選んだコード・設定・ファイルを表示する。"""

import json
from collections import defaultdict
from pathlib import Path

from PySide6.QtCore import QPoint, QSignalBlocker, Qt
from PySide6.QtGui import QColor, QTextCursor
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QListWidget,
    QPlainTextEdit,
    QSplitter,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..console import 表示値
from .code_language import UTF16長, コードの言語
from .code_navigation import コード欄
from .diagnostics import VBA取得状況を取得, 診断の詳細を取得
from .minimap import ミニマップ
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

    def __init__(自身, 設定):
        super().__init__()
        自身.setReadOnly(True)
        自身.setProperty("code", True)
        自身.setFont(コード書体(設定))
        自身.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        自身.検索範囲 = {}
        自身.強調表示範囲 = None
        自身.表示本文 = ""
        自身.ミニマップ = ミニマップ(差分=False)
        自身.ミニマップ.hide()
        自身.ミニマップ.移動.connect(自身.移動)
        自身.textChanged.connect(自身.マップを更新)
        自身.updateRequest.connect(自身.表示位置を更新)

    def マップを更新(自身):
        # Qtが正規化した本文を使い、ミニマップの行とエディターの行を揃える。
        本文 = 自身.toPlainText()
        if 本文 == 自身.表示本文:
            return
        自身.表示本文 = 本文
        自身.検索範囲 = {}
        自身.強調表示範囲 = None
        行一覧 = 本文.split("\n") if 本文 else ()
        自身.ミニマップ.行を設定(("同一", "", "", 行) for 行 in 行一覧)
        自身.ミニマップ.setVisible(bool(本文))
        自身.表示位置を更新()

    def 表示位置を更新(自身, *_):
        if not 自身.ミニマップ.行一覧:
            return
        高さ = 自身.viewport().height()
        最初 = 自身.firstVisibleBlock().blockNumber()
        最後 = 自身.cursorForPosition(QPoint(0, max(0, 高さ - 1))).blockNumber()
        自身.ミニマップ.範囲を設定(最初, max(最初, 最後) + 1)
        範囲 = 最初, 最後
        if 範囲 == 自身.強調表示範囲:
            return
        自身.強調表示範囲 = 範囲
        選択 = []
        for 行 in range(最初, 最後 + 1):
            ブロック = 自身.document().findBlockByNumber(行)
            for 左, 右 in 自身.検索範囲.get(行, ()):
                装飾 = QTextEdit.ExtraSelection()
                装飾.cursor = QTextCursor(ブロック)
                装飾.cursor.setPosition(ブロック.position() + UTF16長(ブロック.text()[:左]))
                装飾.cursor.setPosition(ブロック.position() + UTF16長(ブロック.text()[:右]), QTextCursor.MoveMode.KeepAnchor)
                装飾.format.setBackground(QColor("#8bddf7"))
                装飾.format.setForeground(QColor("#123544"))
                選択.append(装飾)
        自身.setExtraSelections(選択)

    def 検索を表示(自身, 範囲):
        自身.検索範囲 = 範囲
        自身.強調表示範囲 = None
        自身.表示位置を更新()

    def ヒットへ移動(自身, 行, 左):
        ブロック = 自身.document().findBlockByNumber(行)
        if ブロック.isValid():
            カーソル = QTextCursor(ブロック)
            カーソル.setPosition(ブロック.position() + UTF16長(ブロック.text()[:左]))
            自身.setTextCursor(カーソル)
            自身.centerCursor()

    def 移動(自身, 割合):
        総数 = 自身.blockCount()
        表示数 = 自身.ミニマップ.終了 - 自身.ミニマップ.開始
        行 = min(総数 - 1, int(総数 * 割合))
        自身.verticalScrollBar().setValue(行 - 表示数 // 2)


class 一覧画面(QWidget):
    def __init__(自身, 列, 詳細名, 設定=None):
        super().__init__()
        配置 = QVBoxLayout(自身)
        自身.状態 = ラベル("", "muted")
        配置.addWidget(自身.状態)
        分割 = QSplitter(Qt.Orientation.Vertical)
        配置.addWidget(分割, 1)
        自身.一覧 = 表(列)
        分割.addWidget(自身.一覧)
        詳細, 枠 = パネル(余白=0)
        自身.詳細見出し = ラベル(詳細名, "section")
        自身.詳細見出し.setTextFormat(Qt.TextFormat.PlainText)
        自身.詳細見出し.setWordWrap(True)
        自身.詳細名 = 詳細名
        自身.言語 = None
        枠.addWidget(自身.詳細見出し)
        if 設定 is None:
            自身.詳細 = 読み取り欄()
            枠.addWidget(自身.詳細, 1)
        else:
            自身.詳細 = 抽出コード欄(設定)
            自身.先頭ボタン = 自身.詳細.先頭ボタン
            コード行 = QHBoxLayout()
            コード行.setSpacing(4)
            コード行.addWidget(自身.詳細, 1)
            コード行.addWidget(自身.詳細.ミニマップ)
            枠.addLayout(コード行, 1)
            自身.言語 = コードの言語(自身.詳細)
            枠.addWidget(自身.言語, 0, Qt.AlignmentFlag.AlignRight)
        分割.addWidget(詳細)
        分割.setStretchFactor(1, 2)
        自身.一覧.currentCellChanged.connect(自身.選択を表示)
        自身.詳細を取得 = None
        自身.詳細待ち = False

    def 行を設定(自身, 行, 状態, 詳細を取得, *, パス一覧=(), 識別子=None, 既定言語=None, 全文を取得=None):
        自身.詳細を取得 = 詳細を取得
        自身.全文を取得 = 全文を取得
        自身.パス一覧 = パス一覧
        自身.言語識別子 = 識別子
        自身.既定言語 = 既定言語
        自身.状態.setText(状態)
        with QSignalBlocker(自身.一覧):
            表を更新(自身.一覧, 行)
        自身.詳細.clear()
        if 自身.言語:
            自身.詳細.コピー本文 = 自身.詳細.toPlainText
            自身.言語.対象を設定(None)
        自身.詳細見出し.setText(自身.詳細名)
        自身.詳細待ち = bool(自身.一覧.rowCount())
        if 自身.詳細待ち:
            with QSignalBlocker(自身.一覧):
                自身.一覧.setCurrentCell(0, 0)
            if 自身.isVisible():
                自身.選択を表示(0)

    def showEvent(自身, イベント):
        super().showEvent(イベント)
        if 自身.詳細待ち:
            自身.選択を表示(自身.一覧.currentRow())

    def 詳細を表示(自身, 内容):
        自身.詳細.setPlainText(内容)

    def 選択を表示(自身, 番号, *_):
        if 番号 < 0 or 自身.詳細を取得 is None:
            return
        自身.詳細待ち = False
        if isinstance(自身.詳細, 抽出コード欄):
            項目 = 自身.一覧.item(番号, 0)
            if 項目:
                自身.詳細見出し.setText(項目.text())
        try:
            内容 = 自身.詳細を取得(番号)
        except (OSError, ValueError, KeyError) as 例外:
            内容 = f"ファイルを表示できませんでした。{例外}"
        if 自身.言語:
            def コピー本文():
                try:
                    return 自身.全文を取得(番号)
                except (OSError, ValueError, KeyError):
                    return 自身.詳細.toPlainText()

            if 自身.全文を取得 is not None:
                自身.詳細.コピー本文 = コピー本文
            パス = 自身.パス一覧[番号] if 番号 < len(自身.パス一覧) else None
            自身.言語.対象を設定(パス, 内容[:16384], 識別子=自身.言語識別子,
                           既定=自身.既定言語 if パス else None)
            自身.詳細.検索を表示({})
        自身.詳細を表示(内容)


class 結果ビュー(QWidget):
    def __init__(自身, 設定, 処理を開始=None):
        super().__init__()
        自身.処理を開始 = 処理を開始
        自身.検索窓 = None
        自身.検索世代 = 0
        自身.検索結果 = []
        自身.検索強調 = {}
        自身.モジュールパス = []
        自身.結果 = None
        自身.プロジェクト欄 = QComboBox()
        自身.プロジェクト欄.currentIndexChanged.connect(自身.プロジェクトを表示)
        配置 = QHBoxLayout(自身)
        配置.setContentsMargins(0, 0, 0, 0)
        自身.ナビ = QListWidget()
        自身.ナビ.setAccessibleName("抽出結果の表示項目")
        自身.ナビ.setObjectName("resultNavigation")
        自身.ナビ.setFixedWidth(max(150, 自身.fontMetrics().horizontalAdvance("条件付きコンパイル") + 38))
        自身.ページ = QStackedWidget()
        自身.ナビ.currentRowChanged.connect(自身.ページ.setCurrentIndex)
        配置.addWidget(自身.ナビ)
        配置.addWidget(自身.ページ, 1)
        自身.概要, 概要欄 = パネル()
        自身.指標 = [ラベル("", "section") for _ in range(4)]
        横並び(概要欄, *自身.指標, None)
        自身.詳細一覧 = 表(("項目", "値"))
        自身.詳細一覧.setColumnWidth(0, 180)
        概要欄.addWidget(自身.詳細一覧, 1)
        自身.診断本文 = 読み取り欄()
        自身.診断本文.setMaximumHeight(170)
        概要欄.addWidget(自身.診断本文)
        自身.ページ.addWidget(自身.概要)
        自身.ナビ.addItem("概要")

        一覧設定 = [
            ("VBAソース", ("モジュール名", "種類", "取得状態"), "ソースコード", 設定),
            ("参照設定", ("表示名", "保存パス"), "参照の詳細", None),
            ("条件付きコンパイル", ("定数名", "設定値"), "条件付きコンパイルの設定", None),
            ("名前定義", ("名前", "適用範囲", "シート", "参照範囲"), "名前定義の詳細", None),
            ("フォーム", ("ユーザーフォーム名", "取得状態"), "フォームの詳細", 設定),
            ("保存ファイル", ("相対パス",), "ファイルの内容", 設定),
        ]
        自身.画面一覧 = {}
        for 名前, 列, 詳細名, 書体設定 in 一覧設定:
            画面 = 一覧画面(列, 詳細名, 書体設定)
            if 名前 in {"参照設定", "条件付きコンパイル", "名前定義"}:
                画面.一覧.setWordWrap(False)
                見出し = 画面.一覧.horizontalHeader()
                見出し.setResizeContentsPrecision(-1)
                見出し.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
            if 名前 == "名前定義":
                自身.Excelシート = シートと名前定義(画面, 設定)
                自身.ページ.addWidget(自身.Excelシート)
                自身.ナビ.addItem("Excelシート")
            else:
                自身.ページ.addWidget(画面)
                自身.ナビ.addItem("抽出内容" if 名前 == "保存ファイル" else 名前)
            自身.画面一覧[名前] = 画面

    def クリア(自身):
        if 自身.検索窓 is not None:
            自身.検索窓.close()
        自身.結果 = None
        自身.プロジェクト欄.clear()
        表を更新(自身.詳細一覧, ())
        自身.診断本文.clear()
        自身.Excelシート.設定(None)
        for 画面 in 自身.画面一覧.values():
            画面.行を設定((), "", None)

    def 結果を表示(自身, 結果):
        if 自身.検索窓 is not None:
            自身.検索窓.条件変更()
        自身.結果 = 結果
        with QSignalBlocker(自身.プロジェクト欄):
            自身.プロジェクト欄.clear()
            自身.プロジェクト欄.addItems([
                f"{項目.情報.get('名前') or 'VBAProject'}  ({項目.識別子})"
                for 項目 in 結果.プロジェクト一覧
            ] or ["VBAプロジェクトなし"])
            自身.プロジェクト欄.setEnabled(bool(結果.プロジェクト一覧))

        名前定義 = 結果.名前定義.get("名前定義一覧", [])
        自身.Excelシート.設定(結果)
        自身.画面一覧["名前定義"].行を設定(
            [(行.get("名前"), 行.get("適用範囲"), 行.get("適用先シート名"), 行.get("参照先の保存式"))
             for 行 in 名前定義],
            結果.名前定義.get("取得状態", "情報なし"),
            lambda 番号: 明細文字列(名前定義[番号]),
        )
        画面 = 自身.画面一覧["保存ファイル"]
        閲覧 = 結果.閲覧内容 is not None
        画面.行を設定(
            [(パス.as_posix(),) for パス in 結果.保存ファイル],
            "閲覧のみ" if 閲覧 else "結果フォルダ内の出力",
            lambda 番号: 自身.ファイルを読む(結果.保存ファイル[番号]),
            パス一覧=結果.保存ファイル, 識別子=結果.フォルダ or 結果.入力.get("元ファイル名"),
            全文を取得=lambda 番号: ファイル本文を読む(結果, 結果.保存ファイル[番号], 全文=True),
        )
        自身.プロジェクトを表示(0)
        自身.ナビ.setCurrentRow(0)

    def ファイルを読む(自身, 相対パス):
        return ファイル本文を読む(自身.結果, 相対パス)

    def 検索を開く(自身):
        if 自身.結果 is None or not 自身.結果.保存ファイル or 自身.処理を開始 is None:
            return
        if 自身.検索窓 is None:
            from .find_dialog import 比較検索

            自身.検索窓 = 比較検索(自身, 自身.検索, 比較=False)
        自身.検索窓.show()
        自身.検索窓.raise_()
        自身.検索窓.activateWindow()
        自身.検索窓.語句.setFocus()
        自身.検索窓.語句.selectAll()

    def 現在ファイル(自身):
        現在画面 = 自身.ページ.currentWidget()
        for キー, 一覧 in (("VBAソース", 自身.モジュールパス), ("保存ファイル", 自身.結果.保存ファイル)):
            画面 = 自身.画面一覧[キー]
            行 = 画面.一覧.currentRow()
            if 現在画面 is 画面 and 0 <= 行 < len(一覧):
                return 一覧[行]
        return None

    def 検索(自身, 条件, 位置):
        if 位置 < 0:
            自身.検索世代 += 1
            自身.検索結果.clear()
            自身.検索強調.clear()
            for キー in ("VBAソース", "保存ファイル"):
                自身.画面一覧[キー].詳細.検索を表示({})
            return 0
        if 条件 is None:
            return 自身.検索結果へ移動(位置)
        パターン, 全件, _ = 条件
        結果 = 自身.結果
        現在 = 自身.現在ファイル()
        対象 = tuple(結果.保存ファイル) if 全件 else ((現在,) if 現在 else ())
        if not 対象:
            return 0
        世代 = 自身.検索世代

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
            if 世代 == 自身.検索世代 and 自身.検索窓.isVisible():
                自身.検索結果, 自身.検索強調 = 応答
                自身.検索窓.結果を反映(自身.検索結果へ移動(0))

        return None if 自身.処理を開始("抽出結果を検索しています…", 処理, 完了) else 0

    def 検索結果へ移動(自身, 位置):
        if not 自身.検索結果:
            return 0
        パス, 行, 左 = 自身.検索結果[位置]
        if パス in 自身.モジュールパス and 自身.ページ.currentIndex() == 1:
            画面 = 自身.画面一覧["VBAソース"]
            画面.一覧.setCurrentCell(自身.モジュールパス.index(パス), 0)
        else:
            自身.ナビ.setCurrentRow(自身.ナビ.count() - 1)
            画面 = 自身.画面一覧["保存ファイル"]
            画面.一覧.setCurrentCell(自身.結果.保存ファイル.index(パス), 0)
        コード = 画面.詳細
        コード.検索を表示(自身.検索強調[パス])
        コード.ヒットへ移動(行, 左)
        return len(自身.検索結果)

    def プロジェクトを表示(自身, 番号):
        結果 = 自身.結果
        if 結果 is None or 番号 < 0:
            return
        プロジェクト = 結果.プロジェクト一覧[番号] if 結果.プロジェクト一覧 else None
        情報 = プロジェクト.情報 if プロジェクト else {}
        モジュール情報 = プロジェクト.モジュール if プロジェクト else {}
        参照情報 = プロジェクト.参照 if プロジェクト else {}
        コンパイル = プロジェクト.コンパイル if プロジェクト else {}
        保護 = プロジェクト.保護 if プロジェクト else {}

        モジュール = モジュール情報.get("モジュール一覧", [])
        自身.モジュールパス = [Path(行["保存ファイル"]) if 行.get("保存ファイル") else None for 行 in モジュール]
        参照 = 参照情報.get("参照設定一覧", [])
        定数 = コンパイル.get("設定一覧", [])
        フォーム = 情報.get("フォーム一覧", [])

        自身.画面一覧["VBAソース"].行を設定(
            [(行.get("名前"), 行.get("種類"), 行.get("ソース取得状態")) for 行 in モジュール],
            情報.get("モジュール取得状態", "情報なし"),
            lambda 番号: 自身.ファイルを読む(モジュール[番号].get("保存ファイル")),
            パス一覧=自身.モジュールパス, 識別子=結果.フォルダ or 結果.入力.get("元ファイル名"), 既定言語="VBA",
            全文を取得=lambda 番号: ファイル本文を読む(結果, 自身.モジュールパス[番号], 全文=True),
        )
        自身.画面一覧["参照設定"].行を設定(
            [(行.get("表示名") or 行.get("名前"), 行.get("保存パス") or 行.get("外部プロジェクト相対パス"))
             for 行 in 参照],
            参照情報.get("取得状態", "情報なし"),
            lambda 番号: 明細文字列(参照[番号]),
        )
        コンパイル画面 = 自身.画面一覧["条件付きコンパイル"]
        コンパイル画面.行を設定(
            [(行.get("名前"), 行.get("設定値")) for 行 in 定数],
            コンパイル.get("取得状態", "情報なし"),
            lambda 番号: 明細文字列({
                **定数[番号], "元の値": コンパイル.get("元の値"), "Unicode原文": コンパイル.get("Unicode原文"),
            }),
        )
        if not 定数 and コンパイル.get("元の値"):
            コンパイル画面.詳細を表示(明細文字列(コンパイル))
        自身.画面一覧["フォーム"].行を設定(
            [(行.get("名前"), 行.get("取得状態")) for 行 in フォーム],
            "取得済みフォーム",
            lambda 番号: 自身.ファイルを読む(フォーム[番号].get("保存ファイル")),
            パス一覧=[行.get("保存ファイル") for 行 in フォーム],
            識別子=結果.フォルダ or 結果.入力.get("元ファイル名"),
            全文を取得=lambda 番号: ファイル本文を読む(結果, フォーム[番号].get("保存ファイル"), 全文=True),
        )
        自身.概要を表示(結果, プロジェクト, 情報, 保護, モジュール)

    def 概要を表示(自身, 結果, プロジェクト, 情報, 保護, モジュール):
        入力 = 結果.入力
        取得済み数 = sum(項目.get("ソース取得状態") == "取得済み" for 項目 in モジュール)
        件数 = str(取得済み数) if 取得済み数 == len(モジュール) else f"{取得済み数} / {len(モジュール)}"
        for 欄, 本文 in zip(自身.指標, (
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
        表を更新(自身.詳細一覧, [(名前, 表示値(値) if 値 is not None and 値 != "" else "—") for 名前, 値 in 概要])
        自身.診断本文.setVisible(bool(コード一覧 or 一部成功))
        説明 = [VBA取得状況を取得(結果)] if 一部成功 else []
        説明.extend("・" + 文 for 文 in 詳細 or ["事象の詳細が保存されていません。"])
        自身.診断本文.setPlainText("事象の詳細\n" + "\n".join(説明))
