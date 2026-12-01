"""比較結果の行番号と追加・削除をひとつの差分として表示する。"""

from itertools import groupby
from tkinter import Frame, Menu, font, ttk

from ..comparison_store import コメント範囲を割り当て
from .icons import アイコン画像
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
        自身.本文 = テキスト欄(自身, width=24, padx=7, exportselection=False, **設定)
        自身.範囲操作 = Menu(自身, tearoff=False, font="TkMenuFont")
        自身.桁数 = 0
        自身.コード表示 = False
        自身.行番号一覧 = []
        自身.コメントを開く = コメントを開く
        自身.アイコン = アイコン画像(自身, "comment")
        自身.コメント一覧 = {}
        自身.コメント位置 = {}
        自身.強調する差分行 = set()
        自身.差分の帯 = []
        自身.印一覧 = {}
        自身.固定 = set()
        自身.全固定 = False
        自身.アイコン非表示 = False
        自身.固定表示 = {}
        自身.固定の移動先 = {}
        自身.表示中の印 = None
        自身.プレビュー = None
        自身.印の更新 = None
        自身.番号.grid(row=1, column=0, sticky="ns")
        自身.本文.grid(row=1, column=1, sticky="nsew")
        縦 = ttk.Scrollbar(自身, orient="vertical", command=自身.本文.yview)
        横 = ttk.Scrollbar(自身, orient="horizontal", command=自身.本文.xview)
        縦.grid(row=1, column=2, sticky="ns")
        横.grid(row=2, column=1, sticky="ew")

        def 縦位置を反映(先頭, 末尾):
            縦.set(先頭, 末尾)
            自身.番号.yview_moveto(先頭)
            自身.印の更新を予約()

        def 横位置を反映(先頭, 末尾):
            横.set(先頭, 末尾)
            自身.印の更新を予約()

        自身.本文.configure(yscrollcommand=縦位置を反映, xscrollcommand=横位置を反映)
        自身.番号.bindtags((str(自身.番号),))
        自身.番号.bind("<Button-1>", 自身.行番号を選択)
        自身.本文.bind("<Button-3>", 自身.範囲メニュー)
        自身.本文.bind("<Control-Return>", 自身.選択範囲を開く)
        自身.本文.bind("<Configure>", 自身.印の更新を予約)
        自身.bind("<Unmap>", 自身.表示を終了)
        自身.bind("<Map>", 自身.印の更新を予約)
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
        アイコン画像(自身, "comment", 自身.アイコン)
        自身.番号.tag_configure("同一", foreground=色.補足, background=色.背景)
        自身.本文.tag_configure("項目", foreground=色.強調, background=色.ホバー)
        自身.番号.tag_configure("項目", background=色.ホバー)
        for 欄 in (自身.番号, 自身.本文):
            欄.tag_configure("追加", background=色.追加背景)
            欄.tag_configure("削除", background=色.削除背景)
            欄.tag_raise("sel")
        自身.本文.tag_configure("コメント付き", background="#F3CB58", foreground="#252015")
        自身.本文.tag_raise("コメント付き")
        自身.本文.tag_raise("sel")
        自身.印の更新を予約()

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
                    自身.コメントを開く(側, 値, 0, 値, len(自身.差分行[表示行番号 - 1][3]))
                    return "break"

    def 選択範囲を取得(自身, 側):
        選択 = 自身.本文.tag_ranges("sel")
        if len(選択) != 2:
            return None
        始点, 終点 = map(str, 選択)
        最初, 最後 = (int(位置.split(".")[0]) for 位置 in (始点, 終点))
        if 最後 == len(自身.行番号一覧) + 1 and 終点.endswith(".0"):
            最後 -= 1
            終点 = f"{最後}.end"
        番号列 = 0 if 側 == "old" else 1
        if not 1 <= 最初 <= 最後 <= len(自身.行番号一覧):
            return None
        開始行 = 自身.行番号一覧[最初 - 1][番号列]
        終了行 = 自身.行番号一覧[最後 - 1][番号列]
        if not 開始行 or not 終了行:
            return None
        開始 = len(自身.本文.get(f"{最初}.0", 始点))
        終了 = len(自身.本文.get(f"{最後}.0", 終点))
        if (開始行, 開始) < (終了行, 終了):
            return 側, 開始行, 開始, 終了行, 終了

    def 範囲メニュー(自身, イベント):
        メニュー = 自身.範囲操作
        メニュー.delete(0, "end")
        for 側, 名前 in (("old", "変更前"), ("new", "変更後")):
            範囲 = 自身.選択範囲を取得(側)
            if 範囲:
                メニュー.add_command(label=f"{名前}の選択範囲にコメント", command=lambda 範囲=範囲: 自身.コメントを開く(*範囲))
        if メニュー.index("end") is not None:
            メニュー.tk_popup(イベント.x_root, イベント.y_root)
        return "break"

    def 選択範囲を開く(自身, イベント):
        範囲 = 自身.選択範囲を取得("new") or 自身.選択範囲を取得("old")
        if 範囲:
            自身.コメントを開く(*範囲)
        return "break"

    def コメントを表示(自身, コメント):
        自身.プレビューを閉じる()
        自身.印を消す()
        自身.本文.tag_remove("sel", "1.0", "end")
        自身.コメント一覧 = コメント
        自身.コメント位置 = {位置: [] for 位置 in コメント}
        for 位置, 行, 開始, 終了 in コメント範囲を割り当て(自身.差分行, コメント):
            # 補助文字を含む位置は、実行中のTclが使う文字数に合わせる。
            内容 = 自身.差分行[行 - 1][3]
            開始列, 終了列 = (自身.tk.call("string", "length", 内容[:列]) for 列 in (開始, 終了))
            側の行 = 自身.差分行[行 - 1][1 if 位置.side == "old" else 2]
            空行 = not 内容 and (側の行 != 位置.end_line or 側の行 == 位置.line)
            終点 = f"{行 + 1}.0" if 空行 else f"{行}.{終了列}"
            自身.コメント位置[位置].append((行, f"{行}.{開始列}", 終点))
        for 欄 in (自身.番号, 自身.本文):
            欄.tag_remove("コメント開始", "1.0", "end")
            for 行 in {範囲[0][0] for 範囲 in 自身.コメント位置.values()}:
                欄.tag_add("コメント開始", f"{行}.0", f"{行 + 1}.0")
        自身.コメント件数.pack_forget()
        if コメント:
            自身.コメント件数.configure(text=str(len(コメント)))
            自身.コメント件数.pack(side="left", padx=(0, 4))
        自身.強調を反映()
        自身.印の更新を予約()

    def コメント設定を反映(自身, *, 全固定=None, アイコン非表示=None):
        if 全固定 is not None:
            自身.全固定 = 全固定
            自身.固定.clear()
            if not 全固定:
                自身.固定の移動先.clear()
        if アイコン非表示 is not None:
            自身.アイコン非表示 = アイコン非表示
        自身.プレビューを閉じる()
        自身.強調を反映()
        自身.印の更新を予約()

    def 固定されている(自身, 位置):
        return 自身.全固定 != (位置 in 自身.固定)

    def 固定位置を初期化(自身):
        自身.固定.clear()
        自身.固定の移動先.clear()

    def 固定を切り替える(自身, 位置):
        自身.固定.symmetric_difference_update({位置})
        if not 自身.固定されている(位置):
            自身.固定の移動先.pop(位置, None)
        自身.強調を反映()
        自身.印の更新を予約()

    def 固定を移動(自身, 位置, 座標):
        自身.固定の移動先[位置] = 座標
        自身.固定表示[位置].移動先を表示(座標)

    def 強調を反映(自身):
        自身.本文.tag_remove("コメント付き", "1.0", "end")
        自身.強調する差分行.clear()
        for 位置, 範囲 in 自身.コメント位置.items():
            if 位置 == 自身.表示中の印 or 自身.固定されている(位置):
                for 行, 開始, 終了 in 範囲:
                    if 開始 != 終了:
                        自身.本文.tag_add("コメント付き", 開始, 終了)
                        if 自身.差分行[行 - 1][0] in ("追加", "削除"):
                            自身.強調する差分行.add(行)
        自身.印の更新を予約()

    def 差分の帯を配置(自身):
        本文 = 自身.本文
        左 = int(本文.cget("padx"))
        幅 = max(1, 本文.winfo_width() - 左 * 2)
        色 = 画面の配色(自身)
        使用数 = 0
        # Tkの背景タグは行の余白も塗るため、上下の余白で差分色を描き直す。
        if 本文.winfo_ismapped() and 自身.強調する差分行:
            上端, 下端 = (int(本文.index(f"@0,{座標}").split(".")[0]) for 座標 in (0, 本文.winfo_height()))
            for 行 in sorted(自身.強調する差分行.intersection(range(上端, 下端 + 1))):
                領域 = 本文.dlineinfo(f"{行}.0")
                if 領域 is None:
                    continue
                _, 行上端, _, 行高, _ = 領域
                背景 = 色.追加背景 if 自身.差分行[行 - 1][0] == "追加" else 色.削除背景
                for 縦 in (行上端, 行上端 + 行高 - 3):
                    if 使用数 == len(自身.差分の帯):
                        帯 = Frame(本文, borderwidth=0, highlightthickness=0)
                        for 操作 in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                            帯.bind(操作, 自身.ホイールを転送)
                        自身.差分の帯.append(帯)
                    帯 = 自身.差分の帯[使用数]
                    帯.configure(background=背景)
                    帯.place(x=左, y=縦, width=幅, height=3, bordermode="outside")
                    帯.lower()
                    使用数 += 1
        for 帯 in 自身.差分の帯[使用数:]:
            帯.place_forget()

    def コメントへ移動(自身, 位置):
        範囲 = 自身.コメント位置.get(位置)
        if 範囲:
            自身.本文.see(範囲[0][1])
            if not 自身.固定されている(位置):
                自身.固定を切り替える(位置)

    def 印の更新を予約(自身, イベント=None):
        if 自身.印の更新 is None:
            自身.印の更新 = 自身.after_idle(自身.印を配置)

    def 表示を終了(自身, イベント):
        自身.プレビューを閉じる()
        自身.印を消す()

    def 印を消す(自身):
        for 部品 in (*自身.印一覧.values(), *自身.固定表示.values()):
            部品.destroy()
        自身.印一覧.clear()
        自身.固定表示.clear()
        for 帯 in 自身.差分の帯:
            帯.place_forget()

    def 印を配置(自身):
        自身.印の更新 = None
        自身.差分の帯を配置()
        本文 = 自身.本文
        使用位置 = {}
        固定の下端 = 0
        for 位置, 範囲 in sorted(自身.コメント位置.items(), key=lambda 項目: 項目[1][0][0]):
            座標 = 本文.bbox(範囲[0][1]) if 本文.winfo_ismapped() else None
            印 = 自身.印一覧.get(位置)
            固定 = 自身.固定表示.get(位置)
            if not 座標:
                if 印:
                    印.place_forget()
                if 固定 and (位置 not in 自身.固定の移動先 or not 自身.固定されている(位置)):
                    固定.destroy()
                    del 自身.固定表示[位置]
                if 位置 == 自身.表示中の印:
                    自身.プレビューを閉じる()
                continue
            横, 縦, _, 高さ = 座標
            同位置 = 使用位置.get((横, 縦), 0)
            使用位置[横, 縦] = 同位置 + 1
            横 += 同位置 * 22
            if not 自身.アイコン非表示:
                if not 印:
                    印 = 自身.印一覧[位置] = ttk.Label(本文, image=自身.アイコン, cursor="hand2")
                    印.bind("<Enter>", lambda イベント, 位置=位置: 自身.コメントをプレビュー(位置))
                    印.bind("<Leave>", 自身.プレビューを閉じる)
                    印.bind("<Button-1>", lambda イベント, 位置=位置: 自身.固定を切り替える(位置))
                    印.bind("<Button-3>", lambda イベント, 位置=位置: 自身.既存コメントを開く(位置))
                印.place(x=横, y=max(0, 縦 - 21), bordermode="outside")
            elif 印:
                印.place_forget()
            if 自身.固定されている(位置):
                画面横 = 本文.winfo_rootx() + 横 + 14
                画面縦 = max(本文.winfo_rooty() + 縦 + 高さ, 固定の下端)
                if not 固定:
                    固定 = 自身.固定表示[位置] = コメントプレビュー(
                        本文, 自身.コメント一覧[位置], 画面横, 画面縦,
                        移動=lambda 座標, 位置=位置: 自身.固定を移動(位置, 座標),
                        解除=lambda 位置=位置: 自身.固定を切り替える(位置),
                    )
                if 位置 in 自身.固定の移動先:
                    固定.移動先を表示(自身.固定の移動先[位置])
                else:
                    固定.位置を表示(本文, 画面横, 画面縦)
                    固定の下端 = 画面縦 + 固定.winfo_reqheight() + 8
            elif 固定:
                固定.destroy()
                del 自身.固定表示[位置]

    def 既存コメントを開く(自身, 位置):
        自身.プレビューを閉じる()
        自身.コメントを開く(位置.side, 位置.line, 位置.start_column, 位置.end_line, 位置.end_column)

    def 集計の説明を表示(自身, 欄, 説明):
        自身.プレビューを閉じる()
        自身.プレビュー = 補足プレビュー(欄)
        ttk.Label(自身.プレビュー.本文枠, text=説明, style="Comment.TLabel").pack()
        自身.プレビュー.位置を表示(欄, 欄.winfo_rootx(), 欄.winfo_rooty() + 欄.winfo_height())

    def コメントをプレビュー(自身, 位置):
        自身.プレビューを閉じる()
        if 自身.固定されている(位置):
            return
        自身.表示中の印 = 位置
        印 = 自身.印一覧[位置]
        自身.プレビュー = コメントプレビュー(
            印, 自身.コメント一覧[位置], 印.winfo_rootx() + 印.winfo_width(), 印.winfo_rooty()
        )
        自身.強調を反映()

    def プレビューを閉じる(自身, イベント=None):
        if 自身.プレビュー is not None:
            自身.プレビュー.destroy()
            自身.プレビュー = None
        if 自身.表示中の印 is not None:
            自身.表示中の印 = None
            自身.強調を反映()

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
        本文書体 = font.nametofont("TkFixedFont", root=自身) if 自身.コード表示 else 画面書体
        番号行高 = 画面書体.metrics("linespace")
        本文行高 = 本文書体.metrics("linespace")
        行高 = max(番号行高, 本文行高)
        # 書体やサイズが異なる場合も、行番号と本文が同じ位置でスクロールするようにする。
        for 欄, 書体, 高さ in ((自身.番号, 画面書体, 番号行高), (自身.本文, 本文書体, 本文行高)):
            余白 = 行高 - 高さ
            欄.configure(font=書体, spacing1=12 + 余白 // 2, spacing3=4 + (余白 + 1) // 2)
            欄.tag_configure("コメント開始", spacing1=22 + 余白 // 2)
        if not 自身.桁数:
            自身.番号.configure(width=3, tabs=())
            return
        印幅 = 画面書体.measure(" ")
        数値幅 = 自身.桁数 * max(画面書体.measure(数字) for 数字 in "0123456789") + 印幅
        間隔 = 画面書体.measure("00")
        自身.番号.configure(
            width=自身.桁数 * 2 + 8,
            tabs=(数値幅, "right", 数値幅 * 2 + 間隔, "right", 数値幅 * 2 + 間隔 * 2, "left"),
        )

    def 内容を設定(自身, 行一覧, *, コード表示=False):
        自身.プレビューを閉じる()
        自身.印を消す()
        自身.コメント一覧 = {}
        自身.コメント位置 = {}
        自身.強調する差分行.clear()
        自身.差分行 = 行一覧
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
