"""比較結果の行番号と追加・削除をひとつの差分として表示する。"""

from itertools import groupby
from tkinter import font, ttk

from .line_comment import コメントプレビュー, 補足プレビュー
from .style import テキスト欄, 画面の配色


class 差分ビュー(ttk.Frame):
    def __init__(自身, 親, コメントを開く):
        super().__init__(親, style="Card.TFrame", padding=1)
        自身.columnconfigure(1, weight=1)
        自身.rowconfigure(1, weight=1)

        ヘッダー = ttk.Frame(自身, style="DiffHeader.TFrame")
        ヘッダー.grid(row=0, column=0, columnspan=3, sticky="ew")
        集計 = ttk.Frame(ヘッダー, style="DiffHeader.TFrame")
        集計.pack(side="right", padx=(0, 8))
        自身.件数 = ttk.Label(集計, style="DiffSummary.TLabel")
        自身.件数.pack(side="left")
        自身.追加件数 = ttk.Label(集計, style="DiffAdded.TLabel")
        自身.削除件数 = ttk.Label(集計, style="DiffRemoved.TLabel")
        自身.コメント件数 = ttk.Label(集計, style="DiffComment.TLabel")
        for 欄, 説明 in (
            (自身.追加件数, "コード追加"),
            (自身.削除件数, "コード削除"),
            (自身.コメント件数, "コメント数"),
        ):
            欄.bind("<Enter>", lambda イベント, 説明=説明: 自身.集計の説明を表示(イベント.widget, 説明))
            欄.bind("<Leave>", 自身.プレビューを閉じる)
            欄.bind("<Unmap>", 自身.プレビューを閉じる)
        自身.名前 = ttk.Label(ヘッダー, style="DiffHeader.TLabel")
        自身.名前.pack(side="left", fill="x", expand=True)

        設定 = dict(
            highlightthickness=0,
            wrap="none",
            height=8,
            font="TkDefaultFont",
            state="disabled",
            pady=5,
        )
        自身.番号 = テキスト欄(自身, width=13, padx=6, takefocus=False, tabstyle="wordprocessor", **設定)
        自身.本文 = テキスト欄(自身, width=24, padx=7, **設定)
        自身.桁数 = 0
        自身.コード表示 = False
        自身.行番号一覧 = []
        自身.コメントを開く = コメントを開く
        自身.印の書体 = font.Font(root=自身, size=7)
        自身.コメント印 = {}
        自身.表示中の印 = None
        自身.プレビュー = None
        自身.縦位置 = None
        自身.番号.grid(row=1, column=0, sticky="ns")
        自身.本文.grid(row=1, column=1, sticky="nsew")
        縦 = ttk.Scrollbar(自身, orient="vertical", command=自身.本文.yview)
        横 = ttk.Scrollbar(自身, orient="horizontal", command=自身.本文.xview)
        縦.grid(row=1, column=2, sticky="ns")
        横.grid(row=2, column=1, sticky="ew")

        def 縦位置を反映(先頭, 末尾):
            縦.set(先頭, 末尾)
            自身.番号.yview_moveto(先頭)
            if 自身.縦位置 != 先頭:
                自身.縦位置 = 先頭
                自身.プレビューを閉じる()

        自身.本文.configure(yscrollcommand=縦位置を反映, xscrollcommand=横.set)
        自身.番号.bindtags((str(自身.番号),))
        自身.番号.bind("<Double-Button-1>", 自身.行番号を選択)
        自身.番号.bind("<Motion>", 自身.プレビューを反映)
        for 操作 in ("<Leave>", "<Unmap>", "<Configure>"):
            自身.番号.bind(操作, 自身.プレビューを閉じる)
        for 操作 in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            自身.番号.bind(操作, 自身.ホイールを転送)
        自身.bind("<<ThemeChanged>>", 自身.配色を反映)
        自身.bind("<Map>", 自身.配色を反映)
        自身.配色を反映()
        自身.書体を反映()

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
        黄色 = "#FFD54A" if ttk.Style(自身).theme_use() == "vba2src-dark" else "#B58000"
        自身.番号.tag_configure("コメント付き", foreground=黄色)

    def 案内を表示(自身, 案内):
        自身.名前.configure(text="差分")
        自身.集計を表示("")
        自身.内容を設定([("同一", "", "", 案内)])

    def 表示(自身, 項目, コメント):
        行一覧 = list(項目.行を列挙())
        状態 = 項目.状態
        追加数 = sum(種類 == "追加" for 種類, *_ in 行一覧)
        削除数 = sum(種類 == "削除" for 種類, *_ in 行一覧)
        自身.名前.configure(text=項目.パス.as_posix())
        状態名 = "差分なし" if 状態 == "同一" else 状態
        if 項目.種類 == "バイナリファイル":
            自身.集計を表示(f"バイナリ  ・  {状態名}")
        elif 状態 == "同一":
            自身.集計を表示(状態名)
        else:
            自身.集計を表示(状態, 追加数, 削除数)
        自身.内容を設定(
            行一覧 or [("同一", "", "", "内容は空です。")],
            コード表示=bool(行一覧) and 項目.種類 == "VBAコード",
        )
        自身.コメントを表示(コメント)

    def 番号の位置を列挙(自身, 表示行番号, 旧番号, 新番号):
        旧桁 = len(str(旧番号))
        for 側, 値, 列 in (("old", 旧番号, 1), ("new", 新番号, 旧桁 + 3)):
            if 値:
                終端 = 列 + len(str(値))
                yield 側, 値, f"{表示行番号}.{列}", f"{表示行番号}.{終端}"

    def 行番号を選択(自身, イベント):
        表示行番号 = int(自身.番号.index(f"@{イベント.x},{イベント.y}").split(".")[0])
        if 表示行番号 > len(自身.行番号一覧):
            return
        旧番号, 新番号 = 自身.行番号一覧[表示行番号 - 1]
        for 側, 値, 開始, 終端 in 自身.番号の位置を列挙(表示行番号, 旧番号, 新番号):
            左端 = 自身.番号.bbox(開始)
            右端 = 自身.番号.bbox(f"{終端} - 1 char")
            if 左端 and 右端 and 左端[0] <= イベント.x < 右端[0] + 右端[2]:
                if 左端[1] <= イベント.y < 左端[1] + 左端[3]:
                    自身.プレビューを閉じる()
                    自身.コメントを開く(側, 値)
                    return "break"

    def コメントを表示(自身, コメント):
        自身.プレビューを閉じる()
        更新 = (
            {
                終端: コメント[側, 値]
                for 表示行番号, (旧, 新) in enumerate(自身.行番号一覧, 1)
                for 側, 値, _, 終端 in 自身.番号の位置を列挙(表示行番号, 旧, 新)
                if (側, 値) in コメント
            }
            if コメント
            else {}
        )
        if 更新.keys() != 自身.コメント印.keys():
            自身.番号.configure(state="normal")
            for 印 in 更新.keys() ^ 自身.コメント印.keys():
                タグ = tuple(名前 for 名前 in 自身.番号.tag_names(印) if 名前 != "コメント付き")
                記号 = " "
                if 印 in 更新:
                    タグ += ("コメント付き",)
                    記号 = "●"
                自身.番号.replace(印, f"{印} + 1 char", 記号, タグ)
            自身.番号.configure(state="disabled")
            自身.番号.tag_raise("コメント付き")
        自身.コメント印 = 更新
        自身.コメント件数.pack_forget()
        if コメント:
            自身.コメント件数.configure(text=f"・{len(コメント)}")
            自身.コメント件数.pack(side="left", padx=(0, 4))

    def 集計の説明を表示(自身, 欄, 説明):
        自身.プレビューを閉じる()
        自身.プレビュー = 補足プレビュー(欄)
        ttk.Label(自身.プレビュー.本文枠, text=説明, style="Comment.TLabel").pack()
        自身.プレビュー.位置を表示(欄, 欄.winfo_rootx(), 欄.winfo_rooty() + 欄.winfo_height())

    def プレビューを反映(自身, イベント):
        if not 自身.コメント印:
            return
        印 = 自身.番号.index(f"@{イベント.x},{イベント.y}")
        座標 = 自身.番号.bbox(印) if 印 in 自身.コメント印 else None
        if 座標 is None:
            自身.プレビューを閉じる()
            return
        横, 縦, 幅, 高さ = 座標
        if not (横 <= イベント.x < 横 + 幅 and 縦 <= イベント.y < 縦 + 高さ):
            自身.プレビューを閉じる()
            return
        if 印 != 自身.表示中の印:
            自身.プレビューを閉じる()
            自身.表示中の印 = 印
            自身.プレビュー = コメントプレビュー(
                自身.番号,
                自身.コメント印[印],
                自身.番号.winfo_rootx() + 横 + 幅,
                自身.番号.winfo_rooty() + 縦,
            )

    def プレビューを閉じる(自身, イベント=None):
        if 自身.プレビュー is not None:
            自身.プレビュー.destroy()
            自身.プレビュー = None
        自身.表示中の印 = None

    def 集計を表示(自身, 状態, 追加数=None, 削除数=None):
        自身.件数.configure(text=状態)
        for 欄, 数, 記号 in ((自身.追加件数, 追加数, "+"), (自身.削除件数, 削除数, "−")):
            if 数 is None:
                欄.pack_forget()
            else:
                欄.configure(text=f"{記号}{数}")
                欄.pack(side="left", padx=(0, 4))

    def 書体を反映(自身):
        画面書体 = font.nametofont("TkDefaultFont", root=自身)
        自身.印の書体.configure(family=画面書体.actual("family"))
        自身.番号.tag_configure("コメント付き", font=自身.印の書体)
        本文書体 = font.nametofont("TkFixedFont", root=自身) if 自身.コード表示 else 画面書体
        番号行高 = 画面書体.metrics("linespace")
        本文行高 = 本文書体.metrics("linespace")
        行高 = max(番号行高, 本文行高)
        # 書体やサイズが異なる場合も、行番号と本文が同じ位置でスクロールするようにする。
        for 欄, 書体, 高さ in ((自身.番号, 画面書体, 番号行高), (自身.本文, 本文書体, 本文行高)):
            余白 = 行高 - 高さ
            欄.configure(font=書体, spacing1=2 + 余白 // 2, spacing3=2 + (余白 + 1) // 2)
        if not 自身.桁数:
            自身.番号.configure(width=3, tabs=())
            return
        印幅 = max(画面書体.measure(" "), 自身.印の書体.measure("●"))
        数値幅 = 自身.桁数 * max(画面書体.measure(数字) for 数字 in "0123456789") + 印幅
        間隔 = 画面書体.measure("00")
        自身.番号.configure(
            width=自身.桁数 * 2 + 8,
            tabs=(数値幅, "right", 数値幅 * 2 + 間隔, "right", 数値幅 * 2 + 間隔 * 2, "left"),
        )

    def 内容を設定(自身, 行一覧, *, コード表示=False):
        自身.プレビューを閉じる()
        自身.コメント印 = {}
        自身.コメント件数.pack_forget()
        自身.行番号一覧 = [(旧, 新) for _, 旧, 新, _ in 行一覧]
        最大桁数 = max(len(str(番号)) for 行 in 行一覧 for 番号 in 行[1:3])
        自身.桁数 = max(3, 最大桁数) if 最大桁数 else 0
        自身.コード表示 = コード表示
        自身.書体を反映()
        番号部分, 本文部分 = [], []
        最初の差分 = None
        行番号 = 1
        for 種類, グループ in groupby(行一覧, key=lambda 行: 行[0]):
            if 種類 in ("追加", "削除", "項目") and 最初の差分 is None:
                最初の差分 = 行番号
            記号 = {"追加": "+", "削除": "−"}.get(種類, " ")
            番号一覧, 本文一覧 = [], []
            for _, 旧番号, 新番号, 内容 in グループ:
                番号一覧.append(f"\t{旧番号} \t{新番号} \t{記号}\n" if 自身.桁数 else f"{記号}\n")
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
