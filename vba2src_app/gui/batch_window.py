"""一括抽出を使う比較画面と検索画面。"""

import tkinter as tk
from collections import Counter
from pathlib import Path
from tkinter import filedialog, ttk

from tkinterdnd2 import COPY, DND_FILES, REFUSE_DROP

from ..batch import (
    HTMLを保存,
    パス一覧を読む,
    フォルダを検索,
    一括抽出,
    一致箇所を検索,
    作業フォルダを作成,
    対応拡張子,
    情報の種類,
    比較に使う内容,
    比較対象一覧,
)
from ..console import 表示値
from ..file_compare import 比較を実行, 比較モード一覧
from .diff_view import 差分ビュー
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
            自身.閲覧のみ = tk.BooleanVar()
            モード欄 = ttk.Frame(条件)
            モード欄.pack(fill="x", pady=(0, 6))
            ttk.Label(モード欄, text="比較モード", style="Section.TLabel").pack(side="left", padx=(0, 8))
            切替 = ttk.Combobox(
                モード欄, textvariable=自身.比較モード, values=比較モード一覧, state="readonly", width=15
            )
            切替.pack(side="left", padx=(0, 16))
            切替.bind("<<ComboboxSelected>>", 自身.比較モードを反映)
            閲覧切替 = ttk.Checkbutton(
                モード欄, text="閲覧Only（保存せずに表示）", style="Switch.TCheckbutton",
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
            自身.フォルダ入力(自身.フォルダ欄, "検索フォルダ", 自身.入力フォルダ)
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

    def フォルダ入力(自身, 親, 名前, 変数):
        ttk.Label(親, text=名前, style="Section.TLabel").pack(anchor="w")
        行 = ttk.Frame(親)
        行.pack(fill="x", pady=(4, 8))
        ttk.Entry(行, textvariable=変数).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ttk.Button(行, text="参照", command=lambda: 自身.フォルダを選ぶ(変数)).pack(side="right")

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
                フォルダ, 結果 = 比較を実行(
                    本文, モード, Path(出力先).resolve() if 保存 else None, 名前, 進捗,
                    まとめ=まとめ and 保存, 詳細ログ=ログ and 保存,
                )
                return フォルダ, 結果, []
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
        自身.HTMLボタン = ttk.Button(選択欄, text="HTML出力", style="Accent.TButton", command=自身.HTML設定を開く)
        自身.アプリ.操作部品.append(自身.HTMLボタン)
        左右 = ttk.Panedwindow(内容, orient="horizontal")
        左右.pack(fill="both", expand=True)
        サイドバー = ttk.Frame(左右, padding=(0, 0, 4, 0), width=265)
        左右.add(サイドバー, weight=0)
        自身.差分 = 差分ビュー(左右)
        左右.add(自身.差分, weight=1)
        自身.全件表示 = tk.BooleanVar()
        ttk.Checkbutton(
            サイドバー, text="すべてのファイルを表示", variable=自身.全件表示, command=自身.一覧を表示
        ).pack(anchor="w", pady=(0, 4))
        枠, 自身.差分一覧 = 表を作成(サイドバー, [("ファイル", 205), ("差分", 50)], 8)
        枠.pack(fill="both", expand=True)
        自身.差分一覧.column(0, stretch=True, minwidth=125)
        自身.差分一覧.column(1, stretch=False)
        自身.差分一覧.bind("<<TreeviewSelect>>", 自身.差分を表示)
        自身.差分一覧.bind("<<ThemeChanged>>", 自身.一覧の配色を反映)
        自身.比較ファイル = {}
        自身.表示中のパス = None
        自身.一覧の配色を反映()

    def 一覧の配色を反映(自身, イベント=None):
        色 = 画面の配色(自身.差分一覧)
        for 状態, 文字色 in (("追加", 色.成功), ("削除", 色.エラー), ("変更", 色.強調)):
            自身.差分一覧.tag_configure(状態, foreground=文字色)

    def 完了(自身, 応答):
        自身.ルート, 自身.結果, 自身.一致 = 応答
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
            if 自身.ルート is None:
                自身.HTMLボタン.pack_forget()
            else:
                自身.HTMLボタン.pack(side="right")
            件数 = Counter(項目.パス.name for 項目 in 自身.結果)
            表示名 = [str(項目.パス) if 件数[項目.パス.name] > 1 else 項目.パス.name for 項目 in 自身.結果]
            選択肢 = [f"{位置}. {名前}" for 位置, 名前 in enumerate(表示名, 1)]
            for 番号, 欄 in enumerate(自身.比較欄):
                欄.configure(values=選択肢)
                欄.current(番号)
            自身.比較を表示()
        失敗数 = sum(項目.状態 != "成功" for 項目 in 自身.結果)
        閲覧案内 = "  ・  閲覧Only" if 自身.ルート is None else ""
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
        基準, 対象 = (自身.結果[欄.current()] for 欄 in 自身.比較欄)
        自身.表示中のパス = None
        if "失敗" in (基準.状態, 対象.状態):
            自身.比較ファイル = {}
            自身.案内.set("比較できません")
            自身.一覧を表示()
            return
        自身.比較内容 = 比較に使う内容(基準, 対象)
        自身.比較ファイル = {
            パス.as_posix(): (パス, 状態)
            for パス, 状態 in 比較対象一覧(*自身.比較内容, 同一を含む=True)
        }
        変更数 = sum(状態 != "同一" for _, 状態 in 自身.比較ファイル.values())
        閲覧案内 = "閲覧Only  ・  " if 自身.ルート is None else ""
        自身.案内.set(f"{閲覧案内}差分のあるファイル {変更数}件 / 全{len(自身.比較ファイル)}件")
        自身.一覧を表示()

    def 一覧を表示(自身):
        選択 = 自身.差分一覧.selection()
        自身.差分一覧.delete(*自身.差分一覧.get_children())
        全件 = 自身.全件表示.get()
        for 名前, (パス, 状態) in 自身.比較ファイル.items():
            if 全件 or 状態 != "同一":
                表示名 = パス.name if パス.parent == Path(".") else f"{パス.name}  /  {パス.parent.as_posix()}"
                自身.差分一覧.insert("", "end", iid=名前, values=(表示名, 状態), tags=(状態,))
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

    def 差分を表示(自身, イベント=None):
        選択 = 自身.差分一覧.selection()
        if not 選択:
            return
        パス, 状態 = 自身.比較ファイル[選択[0]]
        if パス == 自身.表示中のパス:
            return
        基準, 対象 = 自身.比較内容
        自身.差分.表示(パス, 基準.get(パス), 対象.get(パス), 状態)
        自身.表示中のパス = パス

    def HTML設定を開く(自身):
        if 自身.アプリ.処理中 or 自身.ルート is None:
            return
        基準番号, 対象番号 = (欄.current() for 欄 in 自身.比較欄)
        基準 = 自身.結果[基準番号]
        画面 = tk.Toplevel(自身.画面)
        画面.title("HTML出力範囲")
        画面.transient(自身.画面.winfo_toplevel())
        枠 = ttk.Frame(画面, padding=16)
        枠.pack(fill="both", expand=True)
        ttk.Label(枠, text="比較対象（複数選択可）").pack(anchor="w")
        選択欄 = tk.Listbox(枠, selectmode="extended", exportselection=False, height=5, width=48)
        選択欄.pack(fill="x", pady=(4, 8))
        対象一覧 = [(番号, 項目) for 番号, 項目 in enumerate(自身.結果) if 番号 != 基準番号]
        for 位置, (番号, 項目) in enumerate(対象一覧):
            選択欄.insert("end", f"{番号 + 1}. {項目.パス.name}")
            if 番号 == 対象番号:
                選択欄.selection_set(位置)
        if not 選択欄.curselection() and 対象一覧:
            選択欄.selection_set(0)
        成果物一覧 = sorted({パス for 項目 in 自身.結果 for パス in 項目.比較内容})
        分類一覧 = {情報の種類(パス, 内容) for 項目 in 自身.結果 for パス, 内容 in 項目.比較内容.items()}
        種類 = ttk.Combobox(枠, values=["すべて", *sorted(分類一覧)], state="readonly")
        ttk.Label(枠, text="情報の種類").pack(anchor="w")
        種類.pack(fill="x", pady=(4, 8))
        種類.current(0)
        ttk.Label(枠, text="成果物の指定（空欄ですべて、複数選択可）").pack(anchor="w")
        成果物欄 = tk.Listbox(枠, selectmode="extended", exportselection=False, height=6, width=48)
        成果物欄.pack(fill="x", pady=(4, 8))
        for パス in 成果物一覧:
            成果物欄.insert("end", パス.as_posix())

        def 保存():
            対象 = [対象一覧[番号][1] for 番号 in 選択欄.curselection()]
            if not 対象:
                return
            パス = filedialog.asksaveasfilename(
                parent=画面,
                initialdir=自身.ルート,
                initialfile="比較結果.html",
                defaultextension=".html",
                filetypes=[("HTML", "*.html")],
            )
            if not パス:
                return
            分類 = 種類.get()
            成果物 = {成果物一覧[番号] for 番号 in 成果物欄.curselection()} or None
            画面.destroy()
            自身.アプリ.処理を開始(
                "HTMLを出力しています…",
                lambda: HTMLを保存(Path(パス), 基準, 対象, 分類, 成果物),
                lambda _: 自身.アプリ.状態を表示(f"HTMLを保存しました。{パス}"),
            )

        ttk.Button(枠, text="保存", style="Accent.TButton", command=保存).pack(anchor="e")
        画面.grab_set()
