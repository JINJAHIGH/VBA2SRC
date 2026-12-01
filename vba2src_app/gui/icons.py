"""Tkの各テーマで使うFont Awesome Freeの画像。"""

from tkinter import PhotoImage, ttk

from ..icons import アイコンフォルダ


def アイコン画像(親, 名前, 画像=None):
    外観 = "dark" if ttk.Style(親).theme_use() == "vba2src-dark" else "light"
    ファイル名 = "app.png" if 名前 == "app" else f"{名前}-{外観}.png"
    パス = アイコンフォルダ / "png" / ファイル名
    if 画像 is None:
        return PhotoImage(master=親, file=パス)
    画像.configure(file=パス)
    return 画像
