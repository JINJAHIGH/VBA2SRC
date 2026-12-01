"""差分のコメントのアイコン、プレビューと編集画面。"""

import tkinter as tk
from bisect import bisect_right
from dataclasses import replace
from getpass import getuser
from tkinter import font, ttk

from ..comparison_store import 日本日時を表示, 比較日時を取得, 行コメント
from .style import テキスト欄, 画面の配色


def 吹き出しアイコン(親, 画像=None):
    画像 = 画像 or tk.PhotoImage(master=親, width=15, height=13)
    色 = 画面の配色(親).注意
    輪郭 = (
        "   #########",
        "  #         #",
        " #           #",
        " #           #",
        " #  #  #  #  #",
        " #           #",
        " #           #",
        "  #         #",
        "  #  #######",
        "  # #",
        "  ##",
    )
    for 行, 形 in enumerate(輪郭, 1):
        for 列, 点 in enumerate(形):
            if 点 == "#":
                画像.put(色, to=(列, 行))
    return 画像


class 補足プレビュー(tk.Toplevel):
    def __init__(自身, 親):
        super().__init__(親)
        自身.withdraw()
        自身.overrideredirect(True)
        自身.枠 = ttk.Frame(自身, style="CommentBorder.TFrame", padding=1)
        自身.枠.pack(fill="both", expand=True)
        自身.本文枠 = ttk.Frame(自身.枠, style="Comment.TFrame", padding=(12, 9))
        自身.本文枠.pack(fill="both", expand=True)

    def 位置を表示(自身, 親, 横, 縦):
        自身.update_idletasks()
        幅, 高さ = 自身.winfo_reqwidth(), 自身.winfo_reqheight()
        左 = 横 + 12 if 横 + 幅 + 12 <= 親.winfo_screenwidth() else max(0, 横 - 幅 - 12)
        上 = max(0, min(縦 + 8, 親.winfo_screenheight() - 高さ))
        自身.geometry(f"+{左}+{上}")
        自身.deiconify()
        自身.lift()


class コメントプレビュー(補足プレビュー):
    def __init__(自身, 親, コメント, 横, 縦, *, 移動=None, 解除=None):
        super().__init__(親)
        自身.attributes("-alpha", 0.93)
        自身.移動 = 移動
        自身.つかんだ位置 = None
        枠 = 自身.本文枠
        if 解除 is not None:
            ttk.Button(枠, text="×", width=2, command=解除).pack(side="right", anchor="n", padx=(8, 0))
        ttk.Label(
            枠,
            text=f"{コメント.user_id}  ・  {日本日時を表示(コメント.created_at)}",
            style="CommentMeta.TLabel",
            wraplength=340,
        ).pack(anchor="w")
        if コメント.updated_at:
            ttk.Label(
                枠,
                text=f"更新  {コメント.updated_by}  ・  {日本日時を表示(コメント.updated_at)}",
                style="CommentMeta.TLabel",
                wraplength=340,
            ).pack(anchor="w")
        行一覧 = コメント.text[:601].split("\n", 10)
        概要 = "\n".join(行一覧[:10])
        if len(行一覧) > 10 or len(コメント.text) > 600:
            概要 = 概要[:600].rstrip() + "…"
        ttk.Label(枠, text=概要, style="Comment.TLabel", wraplength=340, justify="left").pack(
            anchor="w", pady=(6, 0)
        )
        if 移動 is not None:
            for 部品 in (自身.枠, 枠, *(欄 for 欄 in 枠.winfo_children() if not isinstance(欄, ttk.Button))):
                部品.configure(cursor="fleur")
            自身.bind("<ButtonPress-1>", 自身.移動を開始)
            自身.bind("<B1-Motion>", 自身.マウスで移動)
            自身.bind("<ButtonRelease-1>", 自身.移動を終える)
        自身.位置を表示(親, 横, 縦)

    def 移動を開始(自身, イベント):
        if isinstance(イベント.widget, ttk.Button):
            return
        自身.つかんだ位置 = イベント.x_root - 自身.winfo_x(), イベント.y_root - 自身.winfo_y()
        自身.lift()

    def マウスで移動(自身, イベント):
        if 自身.つかんだ位置 is None:
            return
        横, 縦 = 自身.つかんだ位置
        自身.移動((
            max(0, min(イベント.x_root - 横, 自身.winfo_screenwidth() - 自身.winfo_width())),
            max(0, min(イベント.y_root - 縦, 自身.winfo_screenheight() - 自身.winfo_height())),
        ))

    def 移動を終える(自身, イベント):
        自身.つかんだ位置 = None

    def 移動先を表示(自身, 位置):
        横, 縦 = 位置
        自身.geometry(f"+{横}+{縦}")


class コメント一覧画面(ttk.Frame):
    def __init__(自身, 親, 閉じる, 移動):
        super().__init__(親, padding=(10, 4, 4, 4), width=320)
        見出し = ttk.Frame(自身)
        見出し.pack(fill="x", pady=(0, 8))
        ttk.Button(見出し, text="×", width=3, command=閉じる).pack(side="left", padx=(0, 7))
        ttk.Label(見出し, text="コメント一覧", style="Section.TLabel").pack(side="left")
        自身.件数 = ttk.Label(見出し, text="0", style="DiffComment.TLabel")
        自身.件数.pack(side="left", padx=(8, 0))
        枠 = ttk.Frame(自身)
        枠.pack(fill="both", expand=True)
        自身.本文 = テキスト欄(枠, width=20, height=8, wrap="none", padx=8, pady=5, state="disabled")
        縦 = ttk.Scrollbar(枠, orient="vertical", command=自身.本文.yview)
        自身.本文.configure(yscrollcommand=縦.set)
        縦.pack(side="right", fill="y")
        自身.本文.pack(fill="both", expand=True)
        自身.移動 = 移動
        自身.項目 = []
        自身.補足書体 = font.Font(root=自身)
        自身.本文.bind("<Configure>", 自身.描画)
        自身.本文.bind("<<ThemeChanged>>", 自身.描画)

    def 表示(自身, 項目):
        自身.項目 = 項目
        自身.件数.configure(text=str(len(項目)))
        自身.描画()

    def 描画(自身, イベント=None):
        本文 = 自身.本文
        標準 = font.nametofont("TkDefaultFont", root=自身)
        自身.補足書体.configure(family=標準.actual("family"), size=max(7, abs(標準.actual("size")) - 2))
        暗色 = ttk.Style(自身).theme_use() == "vba2src-dark"
        本文.tag_configure("リンク", foreground="#FFD65A" if 暗色 else "#785500", underline=True, spacing1=5)
        本文.tag_configure("補足", foreground="#B3C4D7" if 暗色 else "#52667C",
                         font=自身.補足書体, spacing3=6)
        先頭 = 本文.yview()[0]
        本文.configure(state="normal")
        本文.delete("1.0", "end")
        for タグ in 本文.tag_names():
            if タグ.startswith("位置"):
                本文.tag_delete(タグ)
        幅 = max(0, 本文.winfo_width() - 22)
        for 番号, (位置, コメント) in enumerate(自身.項目):
            タグ = f"位置{番号}"
            抜粋 = " ".join(コメント.text.split())
            補足 = f"{位置.path.rsplit('/', 1)[-1]} · {位置.行表示()} · {コメント.user_id} · {日本日時を表示(コメント.created_at)}"
            for 文字列, 書体, 種類 in ((抜粋, 標準, "リンク"), (補足, 自身.補足書体, "補足")):
                # 横幅に合わせて文字列を詰めても、各項目は必ず2行で表示する。
                表示 = 文字列
                if 書体.measure(表示) > 幅:
                    切断 = bisect_right(range(len(文字列)), 幅 - 書体.measure("…"),
                                      key=lambda 文字数: 書体.measure(文字列[:文字数])) - 1
                    表示 = 文字列[:max(0, 切断)].rstrip() + "…"
                本文.insert("end", 表示 + "\n", (種類, タグ) if 種類 == "リンク" else (種類,))
            本文.tag_bind(タグ, "<Button-1>", lambda イベント, 位置=位置: 自身.移動(位置))
            本文.tag_bind(タグ, "<Enter>", lambda イベント: 本文.configure(cursor="hand2"))
            本文.tag_bind(タグ, "<Leave>", lambda イベント: 本文.configure(cursor=""))
        if not 自身.項目:
            本文.insert("end", "コメントはありません。")
        本文.configure(state="disabled")
        本文.yview_moveto(先頭)


class コメント画面(tk.Toplevel):
    def __init__(自身, 親, 位置, 既存, 確定):
        super().__init__(親)
        自身.title("コメント")
        自身.transient(親.winfo_toplevel())
        自身.minsize(420, 240)
        自身.確定 = 確定
        自身.既存 = 既存
        自身.ユーザー = getuser()
        枠 = ttk.Frame(自身, padding=16)
        枠.pack(fill="both", expand=True)
        側 = "変更前" if 位置.side == "old" else "変更後"
        範囲 = (
            位置.行表示() if 位置.start_column is None else
            f"{位置.line}行 {位置.start_column + 1}文字目から {位置.end_line}行 {位置.end_column + 1}文字目の手前まで"
        )
        ttk.Label(枠, text=f"{側} {範囲}", style="Section.TLabel", wraplength=460).pack(anchor="w")
        ttk.Label(枠, text=位置.path, wraplength=460, style="Muted.TLabel").pack(anchor="w", pady=(2, 6))
        作者 = (
            f"{既存.user_id}  ・  {日本日時を表示(既存.created_at)}"
            if 既存
            else f"ユーザーID  {自身.ユーザー}"
        )
        ttk.Label(枠, text=作者, style="Muted.TLabel").pack(anchor="w")
        if 既存 and 既存.updated_at:
            ttk.Label(
                枠,
                text=f"更新  {既存.updated_by}  ・  {日本日時を表示(既存.updated_at)}",
                style="Muted.TLabel",
            ).pack(anchor="w")

        自身.入力 = テキスト欄(枠, height=7, width=50, wrap="word", font="TkDefaultFont", padx=8, pady=7)
        自身.入力.pack(fill="both", expand=True, pady=(8, 0))
        if 既存:
            自身.入力.insert("1.0", 既存.text)
        自身.エラー = tk.StringVar()
        ttk.Label(枠, textvariable=自身.エラー, anchor="w", wraplength=450).pack(fill="x")
        操作 = ttk.Frame(枠)
        操作.pack(fill="x", pady=(8, 0))
        ttk.Button(
            操作,
            text="削除",
            command=lambda: 自身.保存(None),
            style="Delete.TButton",
            state="normal" if 既存 else "disabled",
        ).pack(side="left")
        ttk.Button(
            操作, text="変更" if 既存 else "追加", command=自身.入力を保存, style="Accent.TButton"
        ).pack(side="right")
        ttk.Button(操作, text="閉じる", command=自身.destroy).pack(side="right", padx=(0, 8))
        自身.bind("<Escape>", lambda イベント: 自身.destroy())
        自身.grab_set()
        自身.入力.focus_set()

    def 入力を保存(自身):
        本文 = 自身.入力.get("1.0", "end-1c")
        if not 本文.strip():
            自身.エラー.set("コメントを入力してください。")
            return
        日時 = 比較日時を取得()
        if 自身.既存:
            新規 = replace(自身.既存, text=本文, updated_at=日時, updated_by=自身.ユーザー)
        else:
            新規 = 行コメント(本文, 自身.ユーザー, 日時)
        自身.保存(新規)

    def 保存(自身, コメント):
        try:
            自身.確定(コメント)
        except (OSError, ValueError) as 例外:
            自身.エラー.set(str(例外))
            return
        自身.destroy()
