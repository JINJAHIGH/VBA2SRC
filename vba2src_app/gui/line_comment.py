"""差分の行に付けるコメントを編集する。"""

import tkinter as tk
from dataclasses import replace
from getpass import getuser
from tkinter import ttk

from ..comparison_store import 日本日時を表示, 比較日時を取得, 行コメント
from .style import テキスト欄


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
    def __init__(自身, 親, コメント, 横, 縦):
        super().__init__(親)
        枠 = 自身.本文枠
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
        自身.位置を表示(親, 横, 縦)


class コメント画面(tk.Toplevel):
    def __init__(自身, 親, 位置, 既存, 確定):
        super().__init__(親)
        自身.title("行コメント")
        自身.transient(親.winfo_toplevel())
        自身.minsize(420, 240)
        自身.確定 = 確定
        自身.既存 = 既存
        自身.ユーザー = getuser()
        枠 = ttk.Frame(自身, padding=16)
        枠.pack(fill="both", expand=True)
        側 = "変更前" if 位置.side == "old" else "変更後"
        ttk.Label(枠, text=f"{側} {位置.line}行", style="Section.TLabel").pack(anchor="w")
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
