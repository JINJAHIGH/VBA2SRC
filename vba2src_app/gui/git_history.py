"""最近開いたGitリポジトリをVBA2SRCの一時設定フォルダに保存する。"""

from time import time

from PySide6.QtCore import QSettings

from ..git_repository import Git設定フォルダ


class Git履歴:
    def __init__(self, 設定=None):
        self._設定 = 設定 if 設定 is not None else QSettings(
            str(Git設定フォルダ() / "git-history.ini"), QSettings.Format.IniFormat,
        )

    def 一覧(self):
        return self._設定.value("repositories", [], type=list)

    def 接続先(self, パス):
        return self._辞書("cloneSources").get(str(パス), "")

    def クローン先(self, 既定):
        return self._設定.value("cloneParent", str(既定), type=str)

    def 開いた場所を記録(self, パス, *, 旧パス=None, クローン先=None, 接続先=None, 取得先=None):
        パス = str(パス)
        旧パス = str(旧パス) if 旧パス is not None else パス
        一覧 = [パス, *(項目 for 項目 in self.一覧() if 項目 not in (パス, 旧パス))][:10]
        接続先一覧 = self._辞書("cloneSources")
        取得一覧 = self._辞書("lastFetch")
        if パス != 旧パス and クローン先 is None:
            if 旧パス in 接続先一覧:
                接続先一覧.setdefault(パス, 接続先一覧[旧パス])
            for キー, 時刻 in tuple(取得一覧.items()):
                場所, _, リモート = キー.partition("\n")
                if 場所 == 旧パス:
                    取得一覧.setdefault(self._取得キー(パス, リモート), 時刻)
            if not 接続先:
                接続先 = None
        self._接続先を更新(接続先一覧, パス, 接続先)
        if 取得先:
            取得一覧[self._取得キー(パス, 取得先)] = time()
        self._一覧を保存(一覧, 接続先一覧, 取得一覧)
        if クローン先 is not None:
            self._設定.setValue("cloneParent", str(クローン先))

    def 削除(self, パス):
        一覧 = [項目 for 項目 in self.一覧() if 項目 != str(パス)]
        self._一覧を保存(一覧, self._辞書("cloneSources"), self._辞書("lastFetch"))

    def 同期を記録(self, パス, *, 接続先=None, 取得先=None):
        if 接続先 is not None:
            一覧 = self._辞書("cloneSources")
            self._接続先を更新(一覧, str(パス), 接続先)
            self._設定.setValue("cloneSources", 一覧)
        if 取得先:
            一覧 = self._辞書("lastFetch")
            一覧[self._取得キー(パス, 取得先)] = time()
            self._設定.setValue("lastFetch", 一覧)

    def 最終取得(self, パス, リモート):
        return self._辞書("lastFetch").get(self._取得キー(パス, リモート))

    def _一覧を保存(self, 一覧, 接続先, 取得):
        self._設定.setValue("repositories", 一覧)
        self._設定.setValue("cloneSources", {パス: URL for パス, URL in 接続先.items() if パス in 一覧})
        self._設定.setValue("lastFetch", {キー: 時刻 for キー, 時刻 in 取得.items() if キー.partition("\n")[0] in 一覧})

    def _辞書(self, キー):
        値 = self._設定.value(キー)
        return 値 if isinstance(値, dict) else {}

    @staticmethod
    def _接続先を更新(一覧, パス, 接続先):
        if 接続先:
            一覧[パス] = 接続先
        elif 接続先 is not None:
            一覧.pop(パス, None)

    @staticmethod
    def _取得キー(パス, リモート):
        return f"{パス}\n{リモート}"
