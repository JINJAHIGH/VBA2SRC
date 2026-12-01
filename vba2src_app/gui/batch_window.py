"""一括抽出を使う比較画面と検索画面。"""

import tkinter as tk
import webbrowser
from collections import Counter
from pathlib import Path
from tkinter import filedialog, ttk

from tkinterdnd2 import COPY, DND_FILES, REFUSE_DROP

from ..batch import (
    パス一覧を読む,
    フォルダを検索,
    一括抽出,
    一致箇所を検索,
    作業フォルダを作成,
    対応拡張子,
)
from ..comparison_html import 現在の比較をHTML保存
from ..comparison_store import コメントを更新, 比較記録を読む, 行参照
from ..console import 表示値
from ..diff_rows import 差分一覧を取得
from ..file_compare import 比較を実行, 比較モード一覧
from .diff_view import 差分ビュー
from .icons import アイコン画像
from .line_comment import コメント一覧画面, コメント画面
from .style import テキスト欄, 画面の配色


def 表を作成(親, 列一覧, 高さ):
    枠 = ttk.Frame(親)
    枠.columnconfigure(0, weight=1)
    枠.rowconfigure(0, weight=1)
    表 = ttk.Treeview(
        枠, columns=tuple(range(len(列一覧))), show="headings", height=高さ, selectmode="browse"
    )
    表.grid(row=0, column=0, sticky="nsew")
    for 番号, (名前, 幅) in enumerate(列一覧):
        表.heading(番号, text=名前, anchor="w")
        表.column(番号, width=幅, minwidth=幅, stretch=番号 == len(列一覧) - 1)
    for 方向, 関数, 行, 列, 吸着 in (
        ("vertical", 表.yview, 0, 1, "ns"),
        ("horizontal", 表.xview, 1, 0, "ew"),
    ):
        バー = ttk.Scrollbar(枠, orient=方向, command=関数)
        バー.grid(row=行, column=列, sticky=吸着)
        表.configure(**{"yscrollcommand" if 行 == 0 else "xscrollcommand": バー.set})
    return 枠, 表


class 一括画面:
    def __init__(自身, アプリ, 検索):
        自身.アプリ = アプリ
        自身.検索 = 検索
        自身.結果 = []
        自身.ルート = None
        自身.画面 = アプリ.見出しを作成(
            "検索" if 検索 else "比較",
            "Officeファイルから情報を抽出して検索します。"
            if 検索
            else "ファイルやフォルダの差分を比較します。",
            beta=検索,
        )
        自身.タブ = ttk.Notebook(自身.画面)
        自身.タブ.pack(fill="both", expand=True)
        条件 = ttk.Frame(自身.タブ, padding=12)
        自身.結果欄 = ttk.Frame(自身.タブ, padding=12)
        自身.タブ.add(条件, text="条件")
        自身.タブ.add(自身.結果欄, text="結果", state="disabled")
        if not 検索:
            自身.記録 = None
            自身.読込パス = tk.StringVar()
            アプリ.読込ページを作成(
                自身.タブ, 自身.読込パス, 自身.比較フォルダを参照, 自身.比較結果を開く,
                "VBA2SRCが出力した比較結果フォルダを指定してください。",
            )
        自身.タブ.enable_traversal()
        自身.入力方式 = tk.StringVar(value="フォルダ指定" if 検索 else "フルパス指定")
        自身.入力フォルダ = tk.StringVar()
        自身.出力先 = tk.StringVar(value=アプリ.設定.保存先)
        自身.出力名 = tk.StringVar()
        自身.再帰 = tk.BooleanVar()
        自身.キーワード = tk.StringVar()
        自身.まとめ = tk.BooleanVar()
        自身.ログ = tk.BooleanVar()
        自身.種類 = tk.StringVar(value="すべて")
        自身.案内 = tk.StringVar()
        if 検索:
            切替 = ttk.Combobox(
                条件, textvariable=自身.入力方式, values=("フォルダ指定", "フルパス指定"), state="readonly"
            )
            切替.pack(anchor="w", pady=(0, 8))
            切替.bind("<<ComboboxSelected>>", 自身.入力を切替)
        else:
            自身.比較モード = tk.StringVar(value=比較モード一覧[0])
            自身.閲覧のみ = tk.BooleanVar(value=True)
            モード欄 = ttk.Frame(条件)
            モード欄.pack(fill="x", pady=(0, 6))
            ttk.Label(モード欄, text="比較モード", style="Section.TLabel").pack(side="left", padx=(0, 8))
            切替 = ttk.Combobox(
                モード欄, textvariable=自身.比較モード, values=比較モード一覧, state="readonly", width=15
            )
            切替.pack(side="left", padx=(0, 16))
            切替.bind("<<ComboboxSelected>>", 自身.比較モードを反映)
            閲覧切替 = ttk.Checkbutton(
                モード欄, text="閲覧のみ", style="Switch.TCheckbutton",
                variable=自身.閲覧のみ, command=自身.比較モードを反映,
            )
            閲覧切替.pack(side="left")
            アプリ.操作部品.extend((切替, 閲覧切替))
        自身.入力領域 = ttk.Frame(条件)
        自身.入力領域.pack(fill="x")
        自身.フォルダ欄 = ttk.Frame(自身.入力領域)
        自身.パス欄 = ttk.Frame(自身.入力領域)
        パス操作 = ttk.Frame(自身.パス欄)
        パス操作.pack(fill="x", pady=(0, 4))
        ttk.Button(パス操作, text="ファイルを追加", command=自身.ファイルを選ぶ).pack(side="right")
        if not 検索:
            ttk.Button(パス操作, text="フォルダを追加", command=自身.比較フォルダを選ぶ).pack(
                side="right", padx=(0, 8)
            )
        ttk.Label(パス操作, text="対象ファイル" if 検索 else "対象ファイル・フォルダ",
                  style="Section.TLabel").pack(side="left")
        枠 = ttk.Frame(自身.パス欄)
        枠.pack(fill="x")
        自身.ファイル一覧 = テキスト欄(枠, height=4, width=25, wrap="none", padx=8, pady=6)
        スクロール = ttk.Scrollbar(枠, orient="vertical", command=自身.ファイル一覧.yview)
        スクロール.pack(side="right", fill="y")
        自身.ファイル一覧.configure(yscrollcommand=スクロール.set)
        自身.ファイル一覧.pack(fill="x", expand=True)
        クリア = ttk.Button(パス操作, text="クリア", command=lambda: 自身.ファイル一覧.delete("1.0", "end"))
        クリア.pack(side="right", padx=(0, 8))
        アプリ.操作部品.append(クリア)
        案内 = "フルパスを1行に1件ずつ入力"
        if アプリ.ドロップ有効:
            案内 += "、またはドロップ"
            自身.ファイル一覧.drop_target_register(DND_FILES)
            自身.ファイル一覧.dnd_bind("<<Drop>>", 自身.ファイルをドロップ)
        if not 検索:
            案内 += "。フォルダはサブフォルダも対象です。"
        ttk.Label(自身.パス欄, text=案内, style="Muted.TLabel").pack(anchor="w", pady=(4, 0))
        自身.ファイル一覧.bind("<<Modified>>", 自身.末尾に空行を確保)
        自身.ファイル一覧.bind("<Return>", 自身.次の行に移る)
        自身.ファイル一覧.bind("<<Paste>>", 自身.ペースト後の位置を予約)
        if 検索:
            自身.フォルダ入力(自身.フォルダ欄, "検索フォルダ", 自身.入力フォルダ, クリア=True)
            ttk.Checkbutton(自身.フォルダ欄, text="サブフォルダを含める", variable=自身.再帰).pack(anchor="w")
            除外欄 = ttk.Frame(自身.フォルダ欄)
            除外欄.pack(fill="x", pady=5)
            自身.除外 = []
            for 名前 in ("除外フォルダ名", "除外ファイル名"):
                枠 = ttk.Frame(除外欄)
                枠.pack(side="left", expand=True, fill="x", padx=(0, 8))
                ttk.Label(枠, text=名前 + "（1行に1件）").pack(anchor="w")
                入力 = テキスト欄(枠, height=2, width=18, padx=5, pady=4)
                入力.pack(fill="x")
                自身.除外.append(入力)
        自身.入力を切替()
        自身.出力欄 = ttk.Frame(条件)
        自身.フォルダ入力(自身.出力欄, "出力先フォルダ", 自身.出力先)
        if 検索:
            自身.出力欄.pack(fill="x")
            検索条件 = ttk.Frame(条件)
            検索条件.pack(fill="x")
            検索条件.columnconfigure(0, weight=1)
            ttk.Label(検索条件, text="キーワード（大文字と小文字を区別しない部分一致）").grid(
                row=0, column=0, sticky="w"
            )
            ttk.Label(検索条件, text="情報の種類").grid(row=0, column=1, sticky="w", padx=(12, 0))
            ttk.Entry(検索条件, textvariable=自身.キーワード).grid(row=1, column=0, sticky="ew", pady=(4, 0))
            種類欄 = ttk.Combobox(
                検索条件,
                textvariable=自身.種類,
                state="readonly",
                values=(
                    "すべて",
                    "VBAコード",
                    "名前定義一覧",
                    "参照設定",
                    "条件付きコンパイル引数",
                    "フォーム情報",
                    "保護情報",
                    "入力情報",
                    "プロジェクト情報",
                    "モジュール一覧",
                    "SHA256",
                    "実行ログ",
                ),
            )
            種類欄.grid(row=1, column=1, sticky="ew", padx=(12, 0), pady=(4, 0))
        else:
            ttk.Label(自身.出力欄, text="比較結果フォルダ名（空欄で日時を使用）").pack(anchor="w")
            ttk.Entry(自身.出力欄, textvariable=自身.出力名).pack(fill="x", pady=(4, 2))
        オプション = 自身.抽出オプション = ttk.Frame(条件 if 検索 else 自身.出力欄)
        if 検索:
            オプション.pack(fill="x", pady=6)
        ttk.Checkbutton(オプション, text="モジュール別テキストファイル生成", variable=自身.まとめ).pack(
            side="left"
        )
        ttk.Checkbutton(オプション, text="詳細ログを保存する", variable=自身.ログ).pack(side="left", padx=12)
        実行 = 自身.実行ボタン = ttk.Button(
            条件, text="検索を実行" if 検索 else "比較を実行", style="Accent.TButton", command=自身.開始
        )
        実行.pack(anchor="e")
        アプリ.操作部品.append(実行)
        if not 検索:
            自身.比較モードを反映()
        結果操作 = ttk.Frame(自身.結果欄)
        結果操作.pack(fill="x", pady=(0, 8))
        自身.フォルダボタン = ttk.Button(
            結果操作, text="出力フォルダを開く", command=lambda: アプリ.フォルダを表示(自身.ルート)
        )
        ttk.Label(結果操作, textvariable=自身.案内, style="Muted.TLabel").pack(side="left")
        自身.結果画面を作成()

    def 比較モードを反映(自身, イベント=None):
        if 自身.閲覧のみ.get():
            自身.出力欄.pack_forget()
        else:
            自身.出力欄.pack(fill="x", before=自身.実行ボタン)
        if 自身.比較モード.get() == "通常ファイル":
            自身.抽出オプション.pack_forget()
        else:
            自身.抽出オプション.pack(fill="x", pady=6)

    def フォルダ入力(自身, 親, 名前, 変数, *, クリア=False):
        ttk.Label(親, text=名前, style="Section.TLabel").pack(anchor="w")
        自身.アプリ.パス欄を作成(親, 変数, lambda: 自身.フォルダを選ぶ(変数), クリア=クリア)

    def 比較フォルダを参照(自身):
        パス = filedialog.askdirectory(
            parent=自身.画面, title="保存済みの比較結果フォルダを選択",
            initialdir=自身.読込パス.get() or 自身.出力先.get() or None,
        )
        if パス:
            自身.読込パス.set(パス)

    def 比較結果を開く(自身):
        if 自身.アプリ.処理中:
            return
        パス = 自身.読込パス.get().strip().strip('"')
        if not パス:
            自身.アプリ.状態を表示("比較結果フォルダを指定してください。", 状態="失敗")
            return
        自身.アプリ.処理を開始(
            "比較結果を読み込んでいます…", lambda: 比較記録を読む(パス), 自身.完了
        )

    def フォルダを選ぶ(自身, 変数):
        パス = filedialog.askdirectory(parent=自身.画面, initialdir=変数.get() or None)
        if パス:
            変数.set(パス)

    def ファイルを選ぶ(自身):
        from .window import 対応形式

        種類 = 対応形式 if 自身.検索 or 自身.比較モード.get() == "Officeファイル" else (
            ("すべてのファイル", "*"), *対応形式
        )
        パス一覧 = filedialog.askopenfilenames(parent=自身.画面, filetypes=種類)
        if パス一覧:
            自身.パスを追加(パス一覧)

    def 比較フォルダを選ぶ(自身):
        パス = filedialog.askdirectory(parent=自身.画面, title="比較対象のフォルダを選択")
        if パス:
            自身.パスを追加((パス,))

    def ファイルをドロップ(自身, イベント):
        if 自身.アプリ.処理中:
            return REFUSE_DROP
        try:
            パス一覧 = tuple(map(Path, 自身.画面.tk.splitlist(イベント.data)))
            if not パス一覧 or not all(
                (not 自身.検索 and パス.is_dir())
                or (パス.is_file() and (not 自身.検索 or パス.suffix.lower() in 対応拡張子))
                for パス in パス一覧
            ):
                raise ValueError
        except (OSError, ValueError, tk.TclError):
            種類 = "対応するOfficeファイル" if 自身.検索 else "ファイルまたはフォルダ"
            自身.アプリ.状態を表示(f"{種類}をドロップしてください。", 状態="失敗")
            return REFUSE_DROP
        自身.パスを追加(map(str, パス一覧))
        return COPY

    def パスを追加(自身, パス一覧):
        欄 = 自身.ファイル一覧
        自身.末尾に空行を確保()
        欄.insert("end-1c", "\n".join(パス一覧) + "\n")
        欄.mark_set("insert", "end-1c")
        欄.see("insert")
        欄.focus_set()

    def 末尾に空行を確保(自身, イベント=None):
        欄 = 自身.ファイル一覧
        if 欄.get("end-2c", "end-1c") not in ("", "\n"):
            # 入力中のカーソル位置を維持したまま、次の行を用意する。
            位置 = 欄.index("insert")
            欄.insert("end-1c", "\n")
            欄.mark_set("insert", 位置)
        if 欄.edit_modified():
            欄.edit_modified(False)

    def 次の行に移る(自身, イベント):
        欄 = 自身.ファイル一覧
        自身.末尾に空行を確保()
        if not 欄.tag_ranges("sel") and 欄.compare("insert", "==", "end-2c"):
            欄.mark_set("insert", "end-1c")
            欄.see("insert")
            return "break"

    def ペースト後の位置を予約(自身, イベント):
        自身.ファイル一覧.after_idle(自身.次の行に移る, イベント)

    def 入力を切替(自身, イベント=None):
        for 枠 in (自身.フォルダ欄, 自身.パス欄):
            枠.pack_forget()
        選択 = 自身.フォルダ欄 if 自身.入力方式.get() == "フォルダ指定" else 自身.パス欄
        選択.pack(fill="x", pady=(0, 8))

    def 開始(自身):
        if 自身.アプリ.処理中:
            return
        出力先 = 自身.出力先.get().strip().strip('"')
        保存 = 自身.検索 or not 自身.閲覧のみ.get()
        キーワード = 自身.キーワード.get()
        if 保存 and not 出力先:
            自身.アプリ.状態を表示("出力先フォルダを指定してください。", 状態="失敗")
            return
        if 自身.検索 and not キーワード.strip():
            自身.アプリ.状態を表示("検索キーワードを入力してください。", 状態="失敗")
            return
        本文 = 自身.ファイル一覧.get("1.0", "end")
        フォルダ方式 = 自身.入力方式.get() == "フォルダ指定"
        入力フォルダ = 自身.入力フォルダ.get().strip().strip('"')
        再帰, 名前, まとめ, 種類 = (
            自身.再帰.get(),
            自身.出力名.get().strip(),
            自身.まとめ.get(),
            自身.種類.get(),
        )
        除外 = [入力.get("1.0", "end").splitlines() for 入力 in 自身.除外] if 自身.検索 else []
        検索 = 自身.検索
        ログ = 自身.ログ.get()
        モード = None if 検索 else 自身.比較モード.get()

        def 処理():
            進捗 = 自身.アプリ.進捗を通知
            if not 検索:
                return 比較を実行(
                    本文, モード, Path(出力先).resolve() if 保存 else None, 名前, 進捗,
                    まとめ=まとめ and 保存, 詳細ログ=ログ and 保存,
                )
            if フォルダ方式 and not 入力フォルダ:
                raise ValueError("検索フォルダを指定してください。")
            パス一覧 = (
                list(フォルダを検索(Path(入力フォルダ), 再帰, *除外))
                if フォルダ方式
                else パス一覧を読む(本文)
            )
            if not パス一覧:
                raise ValueError("検索対象のファイルがありません。")
            フォルダ = 作業フォルダを作成(Path(出力先).resolve(), 名前, "検索作業")
            結果 = 一括抽出(パス一覧, フォルダ, 進捗, まとめ=まとめ, 詳細ログ=ログ)
            一致 = 一致箇所を検索(結果, キーワード, 種類, 進捗)
            return フォルダ, 結果, 一致

        自身.アプリ.処理を開始("対象ファイルを確認しています…", 処理, 自身.完了)

    def 結果画面を作成(自身):
        タブ = 自身.結果タブ = ttk.Notebook(自身.結果欄)
        タブ.pack(fill="both", expand=True)
        内容 = ttk.Frame(タブ, padding=8)
        タブ.add(内容, text="一致箇所" if 自身.検索 else "差分")
        枠, 自身.処理一覧 = 表を作成(タブ, [("ファイル", 260), ("状態", 90), ("理由", 240)], 8)
        タブ.add(枠, text="ファイル別の処理結果")
        タブ.enable_traversal()
        if 自身.検索:
            枠, 自身.一致表 = 表を作成(
                内容, [("ファイル", 170), ("種類", 110), ("場所", 200), ("抜粋", 240)], 6
            )
            枠.pack(fill="both", expand=True)
            自身.一致表.bind("<<TreeviewSelect>>", 自身.一致詳細を表示)
            自身.詳細 = テキスト欄(内容, height=5, width=25, wrap="word", state="disabled", padx=8, pady=6)
            自身.詳細.pack(fill="x", pady=(5, 0))
            return
        選択欄 = ttk.Frame(内容)
        選択欄.pack(fill="x", pady=(0, 10))
        自身.比較欄 = []
        for 名前 in ("基準", "比較対象"):
            ttk.Label(選択欄, text=名前).pack(side="left", padx=(0, 5))
            欄 = ttk.Combobox(選択欄, state="readonly", width=16)
            欄.pack(side="left", expand=True, fill="x", padx=(0, 8))
            欄.bind("<<ComboboxSelected>>", 自身.比較を表示)
            自身.比較欄.append(欄)
        自身.HTMLボタン = ttk.Button(選択欄, text="HTML出力", style="Accent.TButton", command=自身.HTMLを出力)
        自身.HTMLボタン.pack(side="right")
        自身.アプリ.操作部品.append(自身.HTMLボタン)
        ttk.Button(選択欄, text="コメント一覧", command=自身.コメント一覧を開く).pack(side="right", padx=(0, 6))
        自身.アイコン非表示 = tk.BooleanVar()
        コメント設定 = ttk.Menubutton(選択欄, text="コメント設定")
        メニュー = tk.Menu(コメント設定, tearoff=False, font="TkMenuFont")
        メニュー.add_command(label="全てのコメントを表示", command=lambda: 自身.差分.コメント設定を反映(全固定=True))
        メニュー.add_command(label="全てのコメントを非表示", command=lambda: 自身.差分.コメント設定を反映(全固定=False))
        メニュー.add_separator()
        メニュー.add_checkbutton(label="コメントアイコンを非表示", variable=自身.アイコン非表示, command=自身.印を切替)
        コメント設定.configure(menu=メニュー)
        コメント設定.pack(side="right", padx=(0, 6))
        ttk.Label(内容, text="行番号をクリックで行にコメント  ・  文字を選択して右クリックで範囲にコメント",
                  style="Muted.TLabel").pack(
            side="bottom", anchor="w", pady=(5, 0)
        )
        左右 = 自身.差分領域 = ttk.Panedwindow(内容, orient="horizontal")
        左右.pack(fill="both", expand=True)
        サイドバー = ttk.Frame(左右, padding=(0, 0, 4, 0), width=265)
        左右.add(サイドバー, weight=0)
        自身.差分 = 差分ビュー(左右, 自身.行コメントを開く)
        左右.add(自身.差分, weight=1)
        自身.コメント欄 = コメント一覧画面(左右, 自身.コメント一覧を閉じる, 自身.コメントへ移動)
        自身.コメント欄の幅 = 320
        自身.全件表示 = tk.BooleanVar()
        ttk.Checkbutton(
            サイドバー, text="すべてのファイルを表示", variable=自身.全件表示, command=自身.一覧を表示
        ).pack(anchor="w", pady=(0, 4))
        枠, 自身.差分一覧 = 表を作成(サイドバー, [("ファイル", 205), ("差分", 50)], 8)
        枠.pack(fill="both", expand=True)
        自身.差分一覧.configure(show=("tree", "headings"))
        自身.差分一覧.column("#0", width=34, minwidth=34, stretch=False)
        自身.ファイル印 = アイコン画像(自身.差分一覧, "comment")
        自身.差分一覧.column(0, stretch=True, minwidth=125)
        自身.差分一覧.column(1, stretch=False)
        自身.差分一覧.bind("<<TreeviewSelect>>", 自身.差分を表示)
        自身.差分一覧.bind("<<ThemeChanged>>", 自身.一覧の配色を反映)
        自身.比較ファイル = {}
        自身.表示中のパス = None
        自身.一覧の配色を反映()

    def 一覧の配色を反映(自身, イベント=None):
        色 = 画面の配色(自身.差分一覧)
        アイコン画像(自身.差分一覧, "comment", 自身.ファイル印)
        for 状態, 文字色 in (("追加", 色.成功), ("削除", 色.エラー), ("変更", 色.強調)):
            自身.差分一覧.tag_configure(状態, foreground=文字色)

    def 完了(自身, 応答):
        if 自身.検索:
            自身.ルート, 自身.結果, 自身.一致 = 応答
        else:
            if 自身.記録 is None or 自身.記録.識別子 != 応答.識別子:
                自身.差分.固定位置を初期化()
            自身.記録 = 応答
            自身.ルート, 自身.結果 = 応答.フォルダ, 応答.結果
            if 自身.ルート is not None:
                自身.読込パス.set(str(自身.ルート))
        if 自身.ルート is None:
            自身.フォルダボタン.pack_forget()
        else:
            自身.フォルダボタン.pack(side="right", padx=(10, 0))
        自身.処理一覧.delete(*自身.処理一覧.get_children())
        for 項目 in 自身.結果:
            for パス, 状態, 診断 in 項目.処理明細 or ((項目.パス, 項目.状態, 項目.診断),):
                自身.処理一覧.insert("", "end", values=(str(パス), 状態, 診断))
        自身.タブ.tab(自身.結果欄, state="normal")
        自身.タブ.select(自身.結果欄)
        自身.結果タブ.select(0)
        if 自身.検索:
            自身.案内.set(f"{len(自身.一致)} 件一致")
            自身.一致表.delete(*自身.一致表.get_children())
            for 番号, (パス, 種類, 場所, 値) in enumerate(自身.一致):
                自身.一致表.insert(
                    "", "end", iid=str(番号), values=(Path(パス).name, 種類, 場所, 表示値(値[:240]))
                )
            自身.詳細を設定("")
        else:
            件数 = Counter(項目.パス.name for 項目 in 自身.結果)
            表示名 = [str(項目.パス) if 件数[項目.パス.name] > 1 else 項目.パス.name for 項目 in 自身.結果]
            選択肢 = [f"{位置}. {名前}" for 位置, 名前 in enumerate(表示名, 1)]
            基準欄, 対象欄 = 自身.比較欄
            if 自身.記録.旧版差分 is not None:
                基準欄.configure(values=選択肢[:1], state="disabled")
                対象欄.configure(values=選択肢[1:], state="readonly")
                基準欄.current(0)
                対象欄.current(0)
            else:
                for 番号, 欄 in enumerate(自身.比較欄):
                    欄.configure(values=選択肢, state="readonly")
                    欄.current(番号)
            自身.比較を表示()
        失敗数 = sum(項目.状態 != "成功" for 項目 in 自身.結果)
        閲覧案内 = "  ・  閲覧のみ" if 自身.ルート is None else ""
        自身.アプリ.状態を表示(
            f"処理完了  {len(自身.結果)} 件  ・  確認が必要な対象 {失敗数} 件{閲覧案内}"
        )

    def 詳細を設定(自身, 内容):
        自身.詳細.configure(state="normal")
        自身.詳細.delete("1.0", "end")
        自身.詳細.insert("end", 内容)
        自身.詳細.configure(state="disabled")

    def 一致詳細を表示(自身, イベント):
        選択 = 自身.一致表.selection()
        if 選択:
            自身.詳細を設定("\n".join(自身.一致[int(選択[0])]))

    def 比較を表示(自身, イベント=None):
        if not 自身.結果:
            return
        基準番号, 対象番号 = (欄.current() for 欄 in 自身.比較欄)
        if 自身.記録.旧版差分 is not None:
            対象番号 += 1
        自身.比較組 = 基準番号, 対象番号
        基準, 対象 = 自身.結果[基準番号], 自身.結果[対象番号]
        自身.表示中のパス = None
        if "失敗" in (基準.状態, 対象.状態):
            自身.比較ファイル = {}
            自身.案内.set("比較できません")
            自身.一覧を表示()
            return
        自身.比較ファイル = {
            パス.as_posix(): 項目
            for パス, 項目 in 差分一覧を取得(自身.記録, *自身.比較組).items()
        }
        変更数 = sum(項目.状態 != "同一" for 項目 in 自身.比較ファイル.values())
        閲覧案内 = "閲覧のみ  ・  " if 自身.ルート is None else ""
        if 自身.記録.旧版差分 is not None:
            閲覧案内 = "旧版の保存済み差分  ・  "
        自身.案内.set(f"{閲覧案内}差分のあるファイル {変更数}件 / 全{len(自身.比較ファイル)}件")
        自身.一覧を表示()

    def 一覧を表示(自身):
        選択 = 自身.差分一覧.selection()
        自身.差分一覧.delete(*自身.差分一覧.get_children())
        全件 = 自身.全件表示.get()
        for 名前, 項目 in 自身.比較ファイル.items():
            パス, 状態 = 項目.パス, 項目.状態
            コメントあり = bool(自身.記録.ファイルのコメント(*自身.比較組, パス))
            if 全件 or 状態 != "同一" or コメントあり:
                表示名 = (
                    パス.name if パス.parent == Path(".") else f"{パス.name}  /  {パス.parent.as_posix()}"
                )
                自身.差分一覧.insert(
                    "",
                    "end",
                    iid=名前,
                    values=(表示名, 状態),
                    tags=(状態,),
                    image=自身.ファイル印 if コメントあり and not 自身.アイコン非表示.get() else "",
                )
        一覧 = 自身.差分一覧.get_children()
        if 一覧:
            初期選択 = 選択[0] if 選択 and 自身.差分一覧.exists(選択[0]) else 一覧[0]
            自身.差分一覧.selection_set(初期選択)
            自身.差分一覧.focus(初期選択)
            自身.差分一覧.see(初期選択)
            自身.差分を表示()
        else:
            自身.表示中のパス = None
            if 自身.案内.get() == "比較できません":
                案内 = "「ファイル別の処理結果」で理由を確認してください。"
            elif 自身.比較ファイル:
                案内 = "差分のあるファイルはありません。"
            else:
                案内 = "比較できるファイルはありません。"
            自身.差分.案内を表示(案内)
        自身.コメント一覧を反映()

    def コメント一覧を開く(自身):
        if str(自身.コメント欄) not in map(str, 自身.差分領域.panes()):
            自身.差分領域.add(自身.コメント欄, weight=0)
            自身.差分領域.update_idletasks()
            幅 = 自身.差分領域.winfo_width()
            自身.差分領域.sashpos(1, max(幅 // 2, 幅 - 自身.コメント欄の幅))
        自身.コメント一覧を反映()

    def コメント一覧を閉じる(自身):
        自身.コメント欄の幅 = 自身.コメント欄.winfo_width()
        自身.差分領域.forget(自身.コメント欄)

    def コメント一覧を反映(自身):
        if str(自身.コメント欄) not in map(str, 自身.差分領域.panes()):
            return
        一覧 = [
            (位置, コメント)
            for 項目 in 自身.比較ファイル.values()
            for 位置, コメント in 自身.記録.ファイルのコメント(*自身.比較組, 項目.パス).items()
        ]
        自身.コメント欄.表示(sorted(一覧, key=lambda 項目: (
            項目[0].path, 項目[0].line, 項目[0].start_column or 0, 項目[0].side
        )))

    def コメントへ移動(自身, 位置):
        自身.差分一覧.selection_set(位置.path)
        自身.差分一覧.focus(位置.path)
        自身.差分一覧.see(位置.path)
        自身.差分を表示()
        自身.差分.コメントへ移動(位置)

    def 印を切替(自身):
        非表示 = 自身.アイコン非表示.get()
        自身.差分.コメント設定を反映(アイコン非表示=非表示)
        自身.一覧を表示()

    def 差分を表示(自身, イベント=None):
        選択 = 自身.差分一覧.selection()
        if not 選択:
            return
        項目 = 自身.比較ファイル[選択[0]]
        パス = 項目.パス
        if パス == 自身.表示中のパス:
            return
        自身.差分.表示(項目, 自身.記録.ファイルのコメント(*自身.比較組, パス))
        自身.表示中のパス = パス

    def 行コメントを開く(自身, 側, 番号, 開始列=None, 終了行=None, 終了列=None):
        if 自身.アプリ.処理中 or 自身.表示中のパス is None:
            return
        記録, パス, 比較組 = 自身.記録, 自身.表示中のパス, 自身.比較組
        位置 = 行参照(*比較組, パス.as_posix(), 側, 番号, 開始列, 終了行, 終了列)
        if 位置 not in 記録.コメント and 開始列 == 0 and 終了行 == 番号:
            旧位置 = 行参照(*比較組, パス.as_posix(), 側, 番号)
            if 旧位置 in 記録.コメント:
                番号列 = 1 if 側 == "old" else 2
                行 = next(行 for 行 in 自身.差分.差分行 if 行[番号列] == 番号)
                if 終了列 == len(行[3]):
                    位置 = 旧位置
        既存 = 記録.コメント.get(位置)

        def 確定(コメント):
            try:
                コメントを更新(記録, 位置, コメント, 既存)
            finally:
                コメント一覧 = 記録.ファイルのコメント(*比較組, パス)
                自身.差分.コメントを表示(コメント一覧)
                if 自身.差分一覧.exists(パス.as_posix()):
                    印 = 自身.ファイル印 if コメント一覧 and not 自身.アイコン非表示.get() else ""
                    自身.差分一覧.item(パス.as_posix(), image=印)
                if not コメント一覧 and 自身.比較ファイル[パス.as_posix()].状態 == "同一":
                    自身.一覧を表示()
                自身.コメント一覧を反映()
            自身.アプリ.状態を表示(
                "コメントを削除しました。" if コメント is None else "コメントを更新しました。"
            )

        コメント画面(自身.画面, 位置, 既存, 確定)

    def HTMLを出力(自身):
        if 自身.アプリ.処理中 or 自身.記録 is None:
            return
        保存先 = filedialog.asksaveasfilename(
            parent=自身.画面,
            initialdir=自身.ルート or 自身.出力先.get() or None,
            initialfile="現在の比較.html",
            defaultextension=".html",
            filetypes=[("HTML", "*.html")],
        )
        if not 保存先:
            return
        パス = Path(保存先).resolve()
        記録, 比較組 = 自身.記録, 自身.比較組
        全件, 選択 = 自身.全件表示.get(), 自身.表示中のパス
        自身.アプリ.処理を開始(
            "現在の比較をHTMLに出力しています…",
            lambda: 現在の比較をHTML保存(パス, 記録, *比較組, 全件=全件, 選択=選択),
            lambda _: 自身.出力したHTMLを開く(パス),
        )

    def 出力したHTMLを開く(自身, パス):
        try:
            開いた = webbrowser.open(パス.as_uri())
        except (OSError, webbrowser.Error):
            開いた = False
        案内 = "HTMLを保存しました。" if 開いた else "HTMLを保存しました。ブラウザーで自動表示できませんでした。"
        自身.アプリ.状態を表示(f"{案内}{パス}")
