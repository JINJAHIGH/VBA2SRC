"""比較ファイル一覧で、パスと変更状態を一つのセルに描く。"""

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from .git_controls import ファイルアイコン

差分状態役割 = Qt.ItemDataRole.UserRole


class 比較パスの描画(QStyledItemDelegate):
    def paint(self, 筆, オプション, 位置):
        表示 = QStyleOptionViewItem(オプション)
        self.initStyleOption(表示, 位置)
        スタイル = 表示.widget.style() if 表示.widget else QApplication.style()
        矩形 = スタイル.subElementRect(QStyle.SubElement.SE_ItemViewItemText, 表示, 表示.widget)
        接頭部, 区切り, ファイル名 = 表示.text.rpartition("/")
        表示.text = ""
        スタイル.drawControl(QStyle.ControlElement.CE_ItemViewItem, 表示, 筆, 表示.widget)
        ダーク = QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark

        種別 = {"追加": "A", "削除": "D", "変更": "M"}.get(位置.data(差分状態役割))
        if 種別:
            右 = QRect(表示.rect.right() - 19, 表示.rect.y(), 16, 表示.rect.height())
            ファイルアイコン(種別, ダーク).paint(筆, 右)
            矩形.setRight(min(矩形.right(), 右.left() - 5))
        矩形.adjust(3, 0, -3, 0)
        if 矩形.width() <= 0:
            return

        筆.save()
        筆.setClipRect(矩形)
        筆.setFont(表示.font)
        計測 = 筆.fontMetrics()
        末尾 = 計測.elidedText(ファイル名, Qt.TextElideMode.ElideRight, 矩形.width())
        残り幅 = max(0, 矩形.width() - 計測.horizontalAdvance(末尾) - 1)
        先頭 = 計測.elidedText(接頭部 + 区切り, Qt.TextElideMode.ElideLeft, 残り幅)
        上 = 矩形.y() + (矩形.height() - 計測.height()) // 2 + 計測.ascent()
        筆.setPen(QColor("#b1b3be" if ダーク else "#5e6270"))
        筆.drawText(QPoint(矩形.left(), 上), 先頭)
        名前位置 = 矩形.left() + (計測.horizontalAdvance(先頭) + 1 if 先頭 else 0)
        筆.setPen(表示.palette.color(QPalette.ColorRole.Text))
        筆.drawText(QPoint(名前位置, 上), 末尾)
        筆.restore()
