"""比較結果の行番号と追加・削除をひとつの差分として表示する。"""

from itertools import groupby
from tkinter import ttk

from ..batch import 差分行
from .style import テキスト欄, 画面の配色


def 表示行(左, 右, 状態):
    JSON = isinstance(左, dict) or isinstance(右, dict)
    行一覧 = 差分行(左, 右, 同一の項目を含む=状態 == "同一")
    if JSON:
        for 種類, 項目, 旧値, _, 新値 in 行一覧:
            yield "項目", "", "", 項目
            if 種類 == "同一":
                for 行 in 旧値.split("\n"):
                    yield 種類, "", "", 行
            else:
                for 差分, 値 in (("削除", 旧値), ("追加", 新値)):
                    if 種類 in (差分, "変更"):
                        for 行 in 値.split("\n"):
                            yield 差分, "", "", 行
        return
    for 種類, グループ in groupby(行一覧, key=lambda 行: 行[0]):
        if 種類 == "同一":
            for _, 旧番号, 内容, 新番号, _ in グループ:
                yield 種類, 旧番号, 新番号, 内容
            continue
        行グループ = list(グループ)
        for _, 旧番号, 内容, _, _ in 行グループ:
            if 旧番号:
                yield "削除", 旧番号, "", 内容
        for _, _, _, 新番号, 内容 in 行グループ:
            if 新番号:
                yield "追加", "", 新番号, 内容


class 差分ビュー(ttk.Frame):
    def __init__(自身, 親):
        super().__init__(親, style="Card.TFrame", padding=1)
        自身.columnconfigure(1, weight=1)
        自身.rowconfigure(1, weight=1)

        ヘッダー = ttk.Frame(自身, style="DiffHeader.TFrame")
        ヘッダー.grid(row=0, column=0, columnspan=3, sticky="ew")
        自身.件数 = ttk.Label(ヘッダー, style="DiffSummary.TLabel")
        自身.件数.pack(side="right")
        自身.名前 = ttk.Label(ヘッダー, style="DiffHeader.TLabel")
        自身.名前.pack(side="left", fill="x", expand=True)

        設定 = dict(
            highlightthickness=0, wrap="none", height=8, font="TkFixedFont",
            state="disabled", pady=5, spacing1=2, spacing3=2,
        )
        自身.番号 = テキスト欄(自身, width=13, padx=6, takefocus=False, **設定)
        自身.本文 = テキスト欄(自身, width=24, padx=7, **設定)
        自身.番号.grid(row=1, column=0, sticky="ns")
        自身.本文.grid(row=1, column=1, sticky="nsew")
        縦 = ttk.Scrollbar(自身, orient="vertical", command=自身.本文.yview)
        横 = ttk.Scrollbar(自身, orient="horizontal", command=自身.本文.xview)
        縦.grid(row=1, column=2, sticky="ns")
        横.grid(row=2, column=1, sticky="ew")

        def 縦位置を反映(先頭, 末尾):
            縦.set(先頭, 末尾)
            自身.番号.yview_moveto(先頭)

        自身.本文.configure(yscrollcommand=縦位置を反映, xscrollcommand=横.set)
        自身.番号.bindtags((str(自身.番号),))
        for 操作 in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            自身.番号.bind(操作, 自身.ホイールを転送)
        自身.bind("<<ThemeChanged>>", 自身.配色を反映)
        自身.配色を反映()

    def ホイールを転送(自身, イベント):
        if イベント.num in (4, 5):
            自身.本文.event_generate(f"<Button-{イベント.num}>")
        else:
            自身.本文.event_generate("<MouseWheel>", delta=イベント.delta)

    def 配色を反映(自身, イベント=None):
        色 = 画面の配色(自身)
        自身.番号.tag_configure("同一", foreground=色.補足, background=色.背景)
        自身.本文.tag_configure("項目", foreground=色.強調, background=色.ホバー)
        自身.番号.tag_configure("項目", background=色.ホバー)
        for 欄 in (自身.番号, 自身.本文):
            欄.tag_configure("追加", background=色.追加背景)
            欄.tag_configure("削除", background=色.削除背景)
            欄.tag_raise("sel")

    def 案内を表示(自身, 案内):
        自身.名前.configure(text="差分")
        自身.件数.configure(text="")
        自身.内容を設定([("同一", "", "", 案内)])

    def 表示(自身, パス, 左, 右, 状態):
        行一覧 = list(表示行(左, 右, 状態))
        追加数 = sum(種類 == "追加" for 種類, *_ in 行一覧)
        削除数 = sum(種類 == "削除" for 種類, *_ in 行一覧)
        自身.名前.configure(text=パス.as_posix())
        自身.件数.configure(text="差分なし" if 状態 == "同一" else f"{状態}    +{追加数}  −{削除数}")
        自身.内容を設定(行一覧 or [("同一", "", "", "内容は空です。")])

    def 内容を設定(自身, 行一覧):
        桁数 = max(4, max(len(str(番号)) for 行 in 行一覧 for 番号 in 行[1:3]))
        自身.番号.configure(width=桁数 * 2 + 5)
        番号部分, 本文部分 = [], []
        最初の差分 = None
        行番号 = 1
        for 種類, グループ in groupby(行一覧, key=lambda 行: 行[0]):
            if 種類 in ("追加", "削除", "項目") and 最初の差分 is None:
                最初の差分 = 行番号
            記号 = {"追加": "+", "削除": "−"}.get(種類, " ")
            番号一覧, 本文一覧 = [], []
            for _, 旧番号, 新番号, 内容 in グループ:
                番号一覧.append(f"{旧番号:>{桁数}}  {新番号:>{桁数}}  {記号}\n")
                本文一覧.append(内容 + "\n")
                行番号 += 1
            番号部分.extend(("".join(番号一覧), (種類,)))
            本文部分.extend(("".join(本文一覧), (種類,)))
        for 欄, 部分 in ((自身.番号, 番号部分), (自身.本文, 本文部分)):
            欄.configure(state="normal")
            欄.delete("1.0", "end")
            欄.insert("1.0", *部分)
            欄.configure(state="disabled")
            欄.xview_moveto(0)
        自身.本文.yview(f"{max(1, (最初の差分 or 1) - 2)}.0")
