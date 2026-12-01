"""VBA2SRCで使うライト／ダークテーマと書体。"""

import math
import tkinter as tk
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from tkinter import font, ttk

from .icons import アイコン画像

状態のスタイル = {"成功": "Success", "失敗": "Error", "一部成功": "Partial"}


@dataclass(frozen=True)
class 配色:
    背景: str
    パネル: str
    本文: str
    補足: str
    強調: str
    罫線: str
    ホバー: str
    選択: str
    成功: str
    エラー: str
    注意: str
    追加背景: str
    削除背景: str
    注意背景: str


配色一覧 = {
    "vba2src-light": 配色(
        "#F3F6FA", "#FFFFFF", "#192B40", "#50647B", "#0758AE", "#D6E0EB", "#EAF0F7",
        "#DCEBFC", "#176341", "#A4262C", "#755000", "#E5F6EC", "#FCE8EA", "#FFF1D3",
    ),
    "vba2src-dark": 配色(
        "#141B25", "#1C2633", "#EDF3FB", "#AEBFD2", "#8BBEFF", "#3A4A60", "#263548",
        "#324A65", "#A6E6BC", "#FFB1B7", "#F2D595", "#174838", "#562D3C", "#3C301D",
    ),
}


def 画面の配色(部品):
    return 配色一覧[ttk.Style(部品).theme_use()]


def テキスト欄(親, *, highlightthickness=1, **設定):
    設定.setdefault("font", "TkTextFont")
    欄 = tk.Text(親, relief="flat", borderwidth=0, highlightthickness=highlightthickness, **設定)

    def 配色を反映(イベント=None):
        色 = 画面の配色(欄)
        欄.configure(
            background=色.パネル, foreground=色.本文, insertbackground=色.本文,
            highlightbackground=色.罫線, highlightcolor=色.強調,
            selectbackground=色.選択, selectforeground=色.本文,
        )

    欄.bind("<<ThemeChanged>>", 配色を反映, add=True)
    欄.bind("<Map>", 配色を反映, add=True)
    配色を反映()
    return 欄


def フォント一覧を取得(ウィンドウ):
    return sorted({名前 for 名前 in font.families(ウィンドウ) if not 名前.startswith("@")}, key=str.casefold)


def フォントを適用(ウィンドウ, 設定, フォント一覧, 画面標準字体):
    使用可能 = {unicodedata.normalize("NFKC", 名前).casefold(): 名前 for 名前 in フォント一覧}
    画面候補 = (設定.画面フォント, "BIZ UDPゴシック", "BIZ UDPGothic")
    コード候補 = (設定.コードフォント, "MS ゴシック", "MS Gothic", "Consolas", "Menlo")
    for 候補一覧, 基準フォント, 設定サイズ, 既定字体 in (
        (画面候補, "TkDefaultFont", 設定.画面サイズ, 画面標準字体),
        (コード候補, "TkFixedFont", 設定.コードサイズ, None),
    ):
        for 名前 in 候補一覧:
            選択 = 使用可能.get(unicodedata.normalize("NFKC", 名前).casefold())
            if 選択:
                font.nametofont(基準フォント).configure(family=選択, size=設定サイズ)
                break
        else:
            フォント = font.nametofont(基準フォント)
            フォント.configure(family=既定字体 or フォント.actual("family"), size=設定サイズ)

    字体 = font.nametofont("TkDefaultFont").actual("family")
    サイズ = 設定.画面サイズ
    for 名前 in ("TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont",
                 "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont"):
        font.nametofont(名前, root=ウィンドウ).configure(family=字体, size=サイズ)
    for 部品 in ("Entry", "TEntry", "TCombobox", "TSpinbox"):
        ウィンドウ.option_add(f"*{部品}.font", "TkTextFont")
    スタイル = ttk.Style(ウィンドウ)
    for 名前, 大きさ, 太さ in (
        (".", サイズ, "normal"),
        ("Brand.TLabel", サイズ + 17, "bold"),
        ("Heading.TLabel", サイズ + 10, "bold"),
        ("Section.TLabel", サイズ + 1, "bold"),
        ("Metric.TLabel", サイズ + 7, "bold"),
        ("Treeview", サイズ, "normal"),
        ("Treeview.Heading", サイズ, "bold"),
        ("TButton", サイズ, "normal"),
        ("Important.TButton", サイズ, "bold"),
        ("Add.TButton", サイズ, "bold"),
        ("Update.TButton", サイズ, "bold"),
        ("Delete.TButton", サイズ, "bold"),
        ("Reset.TButton", サイズ, "bold"),
        ("Status.TLabel", サイズ, "bold"),
        ("DropTitle.TLabel", サイズ + 1, "bold"),
        ("Accent.TButton", サイズ, "bold"),
        ("Beta.TLabel", max(9, サイズ - 1), "bold"),
        ("DiffAdded.TLabel", サイズ, "bold"),
        ("DiffRemoved.TLabel", サイズ, "bold"),
        ("DiffComment.TLabel", サイズ, "bold"),
        ("TNotebook.Tab", サイズ, "bold"),
    ):
        スタイル.configure(名前, font=(字体, 大きさ, 太さ))
    スタイル.configure("Treeview", rowheight=サイズ + 18)


def 丸角の画像を作成(ウィンドウ, 塗り色, 枠色):
    """角を固定したまま伸ばせる小さなボタン背景を作る。"""
    大きさ, 半径 = 53, 6
    画像 = tk.PhotoImage(master=ウィンドウ, width=大きさ, height=大きさ)
    for 行 in range(大きさ):
        角まで = max(半径 - 行, 行 - (大きさ - 1 - 半径), 0)
        左端 = 半径 - int(math.sqrt(半径**2 - 角まで**2))
        右端 = 大きさ - 左端
        画像.put(枠色, to=(左端, 行, 右端, 行 + 1))
        if 0 < 行 < 大きさ - 1 and 右端 - 左端 > 2:
            画像.put(塗り色, to=(左端 + 1, 行, 右端 - 1, 行 + 1))
    return 画像


def 外観を設定(ウィンドウ, 外観, テーマ画像):
    スタイル = ttk.Style(ウィンドウ)
    if not テーマ画像:
        テーマ = Path(__file__).with_name("assets") / "azure" / "azure.tcl"
        ウィンドウ.tk.call("source", str(テーマ))
        for 名前 in 配色一覧:
            スタイル.theme_create(名前, parent="clam")
        ウィンドウ.bind_class("TCombobox", "<<ThemeChanged>>", プルダウン一覧に配色を反映, add=True)
        ウィンドウ.bind_class("TCombobox", "<Map>", プルダウン一覧に配色を反映, add=True)
    テーマ名 = f"vba2src-{外観}"
    スタイル.theme_use(テーマ名)
    色 = 配色一覧[テーマ名]
    for 項目, 値 in (
        ("background", 色.パネル), ("foreground", 色.本文),
        ("selectBackground", 色.選択), ("selectForeground", 色.本文),
    ):
        ウィンドウ.option_add(f"*Listbox.{項目}", 値)
    ウィンドウ.option_add("*TCombobox*Listbox.font", "TkTextFont")
    ウィンドウ.option_add("*TCombobox*Listbox.selectBorderWidth", 0)
    ウィンドウ.option_add("*TCombobox*Listbox.activeStyle", "none")
    if テーマ名 not in テーマ画像:
        テーマ画像[テーマ名] = スタイルを作成(ウィンドウ, スタイル, 色, f"azure-{外観}")


def プルダウン一覧に配色を反映(イベント):
    部品 = イベント.widget
    # Tkは一度開いた選択肢ウィンドウを再利用する。
    一覧 = f"{部品}.popdown.f.l"
    if 部品.tk.call("winfo", "exists", 一覧):
        色 = 画面の配色(部品)
        部品.tk.call(
            一覧, "configure", "-background", 色.パネル, "-foreground", 色.本文,
            "-selectbackground", 色.選択, "-selectforeground", 色.本文,
        )


def スタイルを作成(ウィンドウ, スタイル, 色, Azureテーマ):
    スタイル.configure(
        ".", background=色.パネル, foreground=色.本文, fieldbackground=色.パネル,
        bordercolor=色.罫線, lightcolor=色.罫線, darkcolor=色.罫線,
        selectbackground=色.選択, selectforeground=色.本文, insertcolor=色.本文,
        focuscolor=色.強調, troughcolor=色.背景,
    )
    スタイル.map(".", foreground=[("disabled", 色.補足)])
    スタイル.configure("Workspace.TFrame", background=色.背景)
    スタイル.configure("Brand.TLabel", background=色.背景)
    スタイル.configure("Heading.TLabel", background=色.背景)
    スタイル.configure("Muted.TLabel", foreground=色.補足)
    スタイル.configure("WorkspaceMuted.TLabel", foreground=色.補足, background=色.背景)
    スタイル.configure("Error.TLabel", foreground=色.エラー, background=色.背景)
    for 名前, 文字色 in (("Success", 色.成功), ("Error", 色.エラー), ("Partial", 色.注意)):
        スタイル.configure(f"{名前}.Status.TLabel", foreground=文字色, background=色.背景)
        スタイル.configure(f"{名前}.Metric.TLabel", foreground=文字色)
    スタイル.configure("Drop.TFrame", background=色.ホバー)
    スタイル.configure("DropTitle.TLabel", background=色.ホバー)
    スタイル.configure("DropHint.TLabel", foreground=色.補足, background=色.ホバー)
    スタイル.configure("Drop.TEntry", padding=(10, 7))
    スタイル.configure("Metric.TLabel", foreground=色.強調)
    スタイル.configure("Beta.TLabel", foreground=色.強調, background=色.選択, padding=(7, 2))
    スタイル.configure("DiffHeader.TLabel", background=色.ホバー, padding=(8, 6))
    スタイル.configure("DiffSummary.TLabel", foreground=色.補足, background=色.ホバー, padding=(8, 6))
    スタイル.configure("DiffAdded.TLabel", foreground=色.成功, background=色.追加背景, padding=(6, 2))
    スタイル.configure("DiffRemoved.TLabel", foreground=色.エラー, background=色.削除背景, padding=(6, 2))
    スタイル.configure("DiffComment.TLabel", foreground=色.注意, background=色.注意背景, padding=(6, 2))
    スタイル.configure("CommentBorder.TFrame", background=色.注意)
    スタイル.configure("Comment.TFrame", background=色.注意背景)
    スタイル.configure("Comment.TLabel", background=色.注意背景, foreground=色.本文)
    スタイル.configure("CommentMeta.TLabel", background=色.注意背景, foreground=色.注意)
    スタイル.layout("Icon.TButton", [("Button.border", {"children": [
        ("Button.padding", {"children": [("Button.label", {})]}),
    ]})])
    スタイル.configure("Icon.TButton", padding=4, borderwidth=0, relief="flat", background=色.パネル)
    スタイル.map("Icon.TButton", background=[("active", 色.ホバー), ("focus", 色.選択)])
    スタイル.configure("CommentClose.Icon.TButton", background=色.注意背景)
    スタイル.configure("DiffHeader.TFrame", background=色.ホバー)
    スタイル.configure("Treeview", fieldbackground=色.パネル, borderwidth=1)
    スタイル.configure("Treeview.Heading", padding=(6, 5), background=色.ホバー, relief="flat")
    スタイル.map(
        "Treeview", background=[("selected", 色.選択)], foreground=[("selected", 色.本文)]
    )
    スタイル.map("Treeview.Heading", background=[("active", 色.選択)])
    スタイル.configure("TScrollbar", background=色.罫線, arrowcolor=色.本文, borderwidth=0, arrowsize=12)
    スタイル.map("TScrollbar", background=[("active", 色.選択)])
    スタイル.configure("TProgressbar", background=色.強調, borderwidth=0)
    スタイル.configure("TSeparator", background=色.罫線)
    for 名前 in ("TEntry", "TSpinbox"):
        スタイル.configure(名前, padding=(8, 5), borderwidth=1, arrowcolor=色.補足)
        スタイル.map(
            名前, bordercolor=[("focus", 色.強調)], lightcolor=[("focus", 色.強調)],
            darkcolor=[("focus", 色.強調)],
            fieldbackground=[("disabled", 色.背景), ("readonly", 色.パネル)],
            background=[("active", 色.ホバー)],
        )
    for 名前, 要素 in (("TCheckbutton", "Checkbutton.indicator"), ("Switch.TCheckbutton", "Switch.indicator")):
        スタイル.element_create(要素, "from", Azureテーマ, 要素)
        スタイル.layout(
            名前, [("Checkbutton.padding", {"children": [
                (要素, {"side": "left", "sticky": "w"}),
                ("Checkbutton.focus", {"side": "left", "children": [
                    ("Checkbutton.label", {"sticky": "w"}),
                ]}),
            ]})],
        )
        スタイル.configure(名前, padding=2)

    # 大きな面は色で描き、ウィンドウのリサイズごとの画像描画を避ける。
    スタイル.element_create("Surface.border", "from", "clam", "border")
    スタイル.layout("Card.TFrame", [("Surface.border", {"sticky": "nsew"})])
    スタイル.configure("Card.TFrame", borderwidth=1)
    スタイル.layout("TNotebook", [("Surface.border", {"sticky": "nsew"})])
    スタイル.configure("TNotebook", borderwidth=1, tabmargins=(0, 0, 0, 4))
    スタイル.configure("Workspace.TNotebook", background=色.背景, borderwidth=0, tabmargins=(0, 0, 0, 12))

    画像一覧 = プルダウンのスタイルを作成(ウィンドウ, スタイル, 色)
    ボタン設定 = (
        ("TButton", "RegularAction", 色.本文, 色.パネル, 色.罫線, 色.ホバー, 色.選択),
        ("Accent.TButton", "PrimaryAction", "#FFFFFF", "#0965C7", "#0965C7", "#0758AE", "#064B96"),
        ("Add.TButton", "AddAction", 色.成功, 色.追加背景, 色.罫線, 色.ホバー, 色.選択),
        ("Update.TButton", "UpdateAction", 色.強調, 色.選択, 色.罫線, 色.ホバー, 色.選択),
        ("Delete.TButton", "DeleteAction", 色.エラー, 色.削除背景, 色.罫線, 色.ホバー, 色.選択),
        ("Reset.TButton", "ResetAction", 色.注意, 色.注意背景, 色.罫線, 色.ホバー, 色.選択),
    )
    for 名前, 要素名, 文字色, 通常色, 枠色, ホバー色, 押下色 in ボタン設定:
        通常, ホバー, 押下, 無効, フォーカス = [
            丸角の画像を作成(ウィンドウ, 塗り色, 輪郭色)
            for 塗り色, 輪郭色 in (
                (通常色, 枠色),
                (ホバー色, 枠色),
                (押下色, 枠色),
                (色.背景, 色.罫線),
                (通常色, 色.強調),
            )
        ]
        画像一覧.extend((通常, ホバー, 押下, 無効, フォーカス))
        スタイル.element_create(
            要素名,
            "image",
            通常,
            ("disabled", 無効),
            ("pressed", 押下),
            ("focus", フォーカス),
            ("active", ホバー),
            border=7,
            width=21,
            height=21,
            sticky="nsew",
        )
        スタイル.layout(
            名前,
            [
                (
                    要素名,
                    {
                        "sticky": "nsew",
                        "children": [
                            (
                                "Button.padding",
                                {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]},
                            )
                        ],
                    },
                )
            ],
        )
        スタイル.configure(名前, padding=(14, 5), anchor="center")
        スタイル.map(名前, foreground=[("disabled", 色.補足), ("!disabled", 文字色)])

    タブ通常, タブ選択, タブホバー, タブフォーカス = [
        タブ画像を作成(ウィンドウ, 背景, 下線, 太さ)
        for 背景, 下線, 太さ in (
            (None, 色.罫線, 1),
            (None, 色.強調, 3),
            (色.ホバー, 色.罫線, 1),
            (色.選択, 色.強調, 3),
        )
    ]
    画像一覧.extend((タブ通常, タブ選択, タブホバー, タブフォーカス))
    スタイル.element_create(
        "Navigation.tab",
        "image",
        タブ通常,
        ("disabled", タブ通常),
        ("selected focus", タブフォーカス),
        ("selected", タブ選択),
        ("active", タブホバー),
        border=(0, 0, 0, 3),
        width=4,
        height=5,
        sticky="nsew",
    )
    スタイル.layout(
        "TNotebook.Tab",
        [
            (
                "Navigation.tab",
                {
                    "sticky": "nsew",
                    "children": [
                        (
                            "Notebook.padding",
                            {"sticky": "nsew", "children": [("Notebook.label", {"sticky": "nsew"})]},
                        )
                    ],
                },
            ),
        ],
    )
    スタイル.configure("TNotebook.Tab", padding=(11, 6, 11, 8), foreground=色.補足)
    スタイル.map("TNotebook.Tab", foreground=[("disabled", 色.補足), ("selected", 色.強調)])
    return 画像一覧


def プルダウンのスタイルを作成(ウィンドウ, スタイル, 色):
    通常, ホバー, フォーカス, 無効 = [
        丸角の画像を作成(ウィンドウ, 背景, 枠)
        for 背景, 枠 in (
            (色.パネル, 色.罫線), (色.ホバー, 色.罫線), (色.パネル, 色.強調), (色.背景, 色.罫線)
        )
    ]
    矢印 = アイコン画像(ウィンドウ, "chevron-down")
    強調矢印 = アイコン画像(ウィンドウ, "chevron-down-focus")
    スタイル.element_create(
        "Combobox.field", "image", 通常, ("disabled", 無効), ("pressed", フォーカス),
        ("focus", フォーカス), ("hover", ホバー), border=7, padding=2, width=21, height=21, sticky="nsew",
    )
    スタイル.element_create(
        "Combobox.downarrow", "image", 矢印, ("disabled", 矢印),
        ("pressed", 強調矢印), ("focus", 強調矢印),
    )
    スタイル.layout("TCombobox", [
        ("Combobox.field", {"sticky": "nsew", "children": [
            ("Combobox.downarrow", {"side": "right", "sticky": "e"}),
            ("Combobox.padding", {"expand": True, "sticky": "nsew", "children": [
                ("Combobox.textarea", {"sticky": "nsew"}),
            ]}),
        ]}),
    ])
    スタイル.configure("TCombobox", padding=(10, 6, 2, 6), borderwidth=0)
    スタイル.map(
        "TCombobox", selectbackground=[("readonly", 色.パネル)],
        selectforeground=[("readonly", 色.本文)],
    )
    スタイル.configure("ComboboxPopdownFrame", padding=(3, 4), borderwidth=1, relief="solid")
    return [通常, ホバー, フォーカス, 無効, 矢印, 強調矢印]


def タブ画像を作成(ウィンドウ, 背景, 下線, 太さ):
    幅, 高さ = 112, 28
    画像 = tk.PhotoImage(master=ウィンドウ, width=幅, height=高さ)
    if 背景:
        画像.put(背景, to=(0, 0, 幅, 高さ))
    画像.put(下線, to=(0, 高さ - 太さ, 幅, 高さ))
    return 画像
