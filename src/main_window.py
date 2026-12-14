import os
import ctypes
from ctypes import wintypes
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QMenu, QAction,
    QFileDialog, QInputDialog, QMessageBox, QApplication, QSizePolicy,
    QSystemTrayIcon, QWidgetAction
)
from PyQt5.QtCore import (
    Qt, QPoint, QTimer, QRect, QRectF, QSize, QEvent
)
from PyQt5.QtGui import QPainter, QPainterPath, QColor, QBrush, QPen, QFontMetrics, QIcon, QFont

from .config import (
    ConfigManager, DOCK_MODE_FLOAT, DOCK_MODE_FULLSCREEN, DOCK_MODE_CENTER,
    DOCK_MODE_LEFT, DOCK_MODE_RIGHT, DOCK_MODE_TOP, DOCK_MODE_BOTTOM,
    DOCK_MODE_BOTTOM_LEFT, DOCK_MODE_BOTTOM_RIGHT
)
from .shortcut import scan_shortcuts, clear_icon_cache
from .groups_container import GroupsContainer
from .shortcut_item import ui_scale
from .styles import GLOBAL_QSS
from .app_icon import get_app_icon
from . import autostart


def _make_icon_pixmap(draw_fn, size=16, color="#333", pen_width=1.2):
    """用 QPainter 绘制图标，确保大小和线条粗细统一"""
    from PyQt5.QtGui import QPixmap
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color))
    pen.setWidthF(pen_width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    draw_fn(painter, size)
    painter.end()
    return pixmap


def _refresh_icon(size=16, color="#333", pen_width=1.2):
    """绘制刷新图标（缺口朝右，上端箭头沿顺时针方向）"""
    def draw(painter, s):
        import math
        from PyQt5.QtGui import QPolygonF
        from PyQt5.QtCore import QPointF

        cx, cy = s / 2, s / 2
        r = s / 2 - 2  # 半径

        # 圆弧：缺口朝右，60° 缺口
        # 起点在右下（-30°），顺时针扫过 300°，终点在右上（30°）
        # 经过下方、左方、上方
        start_angle = -30   # 起始角度（Qt 坐标：0°=右，90°=顶）
        span_angle = -300   # 负 = 顺时针

        rect = QRectF(cx - r, cy - r, r * 2, r * 2)
        painter.drawArc(rect, int(start_angle * 16), int(span_angle * 16))

        # 上端箭头：在圆弧终点（30°，右上）
        # 三角形底边沿径向，尖端沿顺时针切线方向
        # 圆弧端点 = 底边中点，径向线平分三角形
        arrow_angle = 30  # 上端点角度
        arrow_angle_rad = math.radians(arrow_angle)

        # 底边中点 = 圆弧端点
        base_mid_x = cx + r * math.cos(arrow_angle_rad)
        base_mid_y = cy - r * math.sin(arrow_angle_rad)

        arrow_len = 4.2         # 箭头长度（从底边中点到尖端的距离）
        arrow_half_width = 2.6  # 底边半宽

        # 尖端：从底边中点沿顺时针切线方向前进 arrow_len
        forward_angle = math.radians(arrow_angle - 90)
        tip_x = base_mid_x + arrow_len * math.cos(forward_angle)
        tip_y = base_mid_y - arrow_len * math.sin(forward_angle)

        # 底边两端：从底边中点沿径向方向 ± half_width
        radial_angle = math.radians(arrow_angle)
        base_outer_x = base_mid_x + arrow_half_width * math.cos(radial_angle)
        base_outer_y = base_mid_y - arrow_half_width * math.sin(radial_angle)
        base_inner_x = base_mid_x - arrow_half_width * math.cos(radial_angle)
        base_inner_y = base_mid_y + arrow_half_width * math.sin(radial_angle)

        arrow = QPolygonF()
        arrow.append(QPointF(tip_x, tip_y))
        arrow.append(QPointF(base_outer_x, base_outer_y))
        arrow.append(QPointF(base_inner_x, base_inner_y))
        painter.setBrush(QColor(color))
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(arrow)
        # 恢复画笔
        pen = painter.pen()
        pen.setWidthF(pen_width)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)

    return _make_icon_pixmap(draw, size, color, pen_width)


def _settings_icon(size=16, color="#333", pen_width=1.2):
    """绘制齿轮设置图标（线条风格）"""
    def draw(painter, s):
        import math
        cx, cy = s / 2, s / 2
        outer_r = s / 2 - 1.5
        inner_r = outer_r * 0.65
        hole_r = outer_r * 0.3
        teeth = 8

        # 齿轮外轮廓（8 齿）—— 线条风格
        from PyQt5.QtGui import QPolygonF
        from PyQt5.QtCore import QPointF
        points = QPolygonF()
        for i in range(teeth * 2):
            angle = i * math.pi / teeth - math.pi / 2
            r = outer_r if i % 2 == 0 else inner_r
            x = cx + r * math.cos(angle)
            y = cy + r * math.sin(angle)
            points.append(QPointF(x, y))

        pen = painter.pen()
        pen.setJoinStyle(Qt.MiterJoin)
        painter.setPen(pen)
        painter.drawPolygon(points)

        # 中心圆孔
        painter.drawEllipse(QPointF(cx, cy), hole_r, hole_r)
    return _make_icon_pixmap(draw, size, color, pen_width)


# Windows 消息/命中测试常量
_WM_NCHITTEST = 0x0084
_HTCLIENT = 1
_HTCAPTION = 2
_HTLEFT = 10
_HTRIGHT = 11
_HTTOP = 12
_HTTOPLEFT = 13
_HTTOPRIGHT = 14
_HTBOTTOM = 15
_HTBOTTOMLEFT = 16
_HTBOTTOMRIGHT = 17

_IS_WINDOWS = os.name == "nt"

# ---- Win32：任务栏条目由窗口扩展样式控制（运行时热切换，无需重建窗口/重启）----
_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW = 0x00000080   # 工具窗口：不在任务栏/Alt+Tab 显示
_WS_EX_APPWINDOW = 0x00040000     # 应用窗口：强制在任务栏显示
_SWP_NOMOVE = 0x0002
_SWP_NOSIZE = 0x0001
_SWP_NOZORDER = 0x0004
_SWP_NOACTIVATE = 0x0010
_SWP_FRAMECHANGED = 0x0020


class TrayMenuItem(QWidget):
    """设置菜单中勾选项的“显示部分”：文字靠左、对勾靠右。

    重要：本 widget 不处理任何鼠标事件（WA_TransparentForMouseEvents），
    点击全部穿透给 QMenu，由标准 checkable QAction 接管交互。否则 QMenu
    的鼠标捕获与自定义 mousePress/Release 会竞争事件，导致需要点好几次
    才生效。
    """

    def __init__(self, text, checked=False, parent=None):
        super().__init__(parent)
        self._checked = checked
        self.setObjectName("trayMenuItem")
        self.setAttribute(Qt.WA_StyledBackground, True)
        # 鼠标事件全部穿透到下层 QMenu，交互由 QAction 处理
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        # 宽度由内容（文字+紧跟的对勾）决定，避免撑出右侧大片空白
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        # 左 24px：QWidgetAction 不受 QMenu::item 的 padding 影响，
        # 这里补齐到与普通菜单项文字同一左边缘（菜单 padding 4 + 24）
        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 8, 12, 8)
        layout.setSpacing(8)

        self._text_label = QLabel(text, self)
        self._text_label.setStyleSheet("font-size: 10pt; color: #333; background: transparent;")
        layout.addWidget(self._text_label)

        # 对勾紧跟文字（固定占位，避免勾选时文字/宽度跳动），剩余空间留在右侧
        self._check_label = QLabel(self)
        self._check_label.setObjectName("checkLabel")
        self._check_label.setFixedWidth(max(14, int(round(14 * ui_scale()))))
        self._check_label.setAlignment(Qt.AlignCenter)
        check_font = QFont(self.font())
        check_font.setBold(True)
        check_font.setPointSize(10)
        self._check_label.setFont(check_font)
        self._check_label.setStyleSheet("color: #0078D7; background: transparent;")
        layout.addWidget(self._check_label)

        layout.addStretch()

        # hover 背景由外部（菜单事件过滤器）通过 hovered 属性驱动
        self.setStyleSheet("""
            QWidget#trayMenuItem {
                background-color: transparent;
                border-radius: 4px;
            }
            QWidget#trayMenuItem[hovered="true"] {
                background-color: #E5E5E5;
            }
            QWidget#trayMenuItem:disabled QLabel {
                color: #A5A5A5;
            }
        """)
        self._update_check()

    def isChecked(self):
        return self._checked

    def setChecked(self, checked):
        """仅更新显示；勾选状态的真实来源是关联的 QAction"""
        self._checked = bool(checked)
        self._update_check()

    def setHovered(self, hovered):
        if self.property("hovered") != hovered:
            self.setProperty("hovered", hovered)
            self.style().unpolish(self)
            self.style().polish(self)

    def _update_check(self):
        self._check_label.setText("\u2713" if self._checked else "")


class MainWindow(QWidget):
    """主窗口：无边框、自定义标题栏、工具栏、磁贴式分组"""

    def __init__(self, config_path):
        super().__init__()
        self.config = ConfigManager(config_path)

        # 无边框，保留最小化系统菜单（让任务栏图标能正常最小化）
        window_flags = (
            Qt.FramelessWindowHint | Qt.Window
            | Qt.WindowMinimizeButtonHint
        )
        # 开启"隐藏到托盘"时以工具窗口形态启动：任务栏/Alt+Tab 中不显示
        self._tray_available = QSystemTrayIcon.isSystemTrayAvailable()
        if self.config.close_to_tray and self._tray_available:
            window_flags |= Qt.Tool
        self.setWindowFlags(window_flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        # 窗口拖动
        self._drag_pos = None
        self._is_maximized = False

        # 窗口缩放
        self._resize_margin = 8  # 边缘可缩放区域宽度
        self._resize_edge = None  # 当前正在缩放的边
        self._resize_start_geom = None
        self._resize_start_pos = None

        # 窗口圆角半径
        self._corner_radius = 12

        # 标记：是否正在由程序主动设置窗口几何（避免 resizeEvent/moveEvent 误判为用户手动调整）
        self._setting_geometry = False
        self._suppress_auto_minimize = False  # 弹系统对话框时，禁止自动最小化
        self._refreshing = False  # 刷新中标志，防止连点崩溃
        self._first_shown = False  # 首次显示完成前，不保存窗口几何（避免初始 resize 覆盖配置）

        # 窗口外点击轮询（兜底，彻底绕开 Windows Shell 激活事件链问题）。
        # 思路比依赖激活事件更直接：只要鼠标按键在窗口范围外被按下
        # （左/右键），立即 dock_away。GetAsyncKeyState 做边沿检测
        # （只响应按下瞬间，按住不重复收），GetWindowRect 拿窗口边界
        # （比 Qt geometry 更准，含阴影边框）。正常场景下 changeEvent/
        # nativeEvent 仍然毫秒级触发 dock_away，轮询只兜底 Shell 场景。
        self._fg_poll_timer = QTimer(self)
        self._fg_poll_timer.setInterval(50)
        self._fg_poll_timer.timeout.connect(self._check_click_outside)
        self._mouse_down_edge = {"L": False, "R": False}  # 边沿缓存

        # 系统托盘
        self._tray_icon = None
        self._force_quit = False  # 托盘菜单"退出"时置 True，确保真正退出
        self._tray_notified = False  # 首次隐藏到托盘时提示一次

        # 目录完整路径（用于省略文本计算）
        self._dir_full_path = ""

        # 各边/角枚举
        self._EDGE_NONE = 0
        self._EDGE_LEFT = 1
        self._EDGE_RIGHT = 2
        self._EDGE_TOP = 4
        self._EDGE_BOTTOM = 8
        self._EDGE_TOPLEFT = self._EDGE_TOP | self._EDGE_LEFT
        self._EDGE_TOPRIGHT = self._EDGE_TOP | self._EDGE_RIGHT
        self._EDGE_BOTTOMLEFT = self._EDGE_BOTTOM | self._EDGE_LEFT
        self._EDGE_BOTTOMRIGHT = self._EDGE_BOTTOM | self._EDGE_RIGHT

        self._init_ui()
        self._connect_signals()
        self.setStyleSheet(GLOBAL_QSS)

        # 启动时立即加载分组和快捷方式内容（未设置目录时也要渲染已保存的分组）
        self.groups_container.refresh()

    def _init_ui(self):
        # 主布局
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        # 主widget
        self.main_widget = QWidget(self)
        self.main_widget.setObjectName("mainWidget")
        main_layout = QVBoxLayout(self.main_widget)
        # 底部留出圆角半径的空间，让底部圆角露出来
        main_layout.setContentsMargins(0, 0, 0, self._corner_radius)
        main_layout.setSpacing(0)

        # 标题栏
        self.title_bar = QWidget(self.main_widget)
        self.title_bar.setObjectName("titleBar")
        self.title_bar.setFixedHeight(36)
        title_layout = QHBoxLayout(self.title_bar)
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(0)

        self.title_label = QLabel("dokodemo", self.title_bar)
        self.title_label.setObjectName("titleLabel")
        title_layout.addWidget(self.title_label)

        # 目录显示（占满标题和按钮之间的所有空间）
        self.dir_label = QLabel("未设置目录", self.title_bar)
        self.dir_label.setObjectName("dirLabel")
        # 用 pt 让字号跟随系统缩放（px 是固定像素，不会随 DPI 变大）
        self.dir_label.setStyleSheet("color: #666; font-size: 9pt; padding-left: 8px;")
        self.dir_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        title_layout.addWidget(self.dir_label, 1)

        # 刷新按钮
        self.refresh_btn = QPushButton("", self.title_bar)
        self.refresh_btn.setObjectName("titleIconBtn")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setToolTip("刷新")
        self.refresh_btn.setIcon(QIcon(_refresh_icon()))
        self.refresh_btn.setIconSize(QSize(16, 16))
        title_layout.addWidget(self.refresh_btn)

        # 设置按钮（齿轮图标 + 下拉菜单）
        self.settings_btn = QPushButton("", self.title_bar)
        self.settings_btn.setObjectName("titleIconBtn")
        self.settings_btn.setCursor(Qt.PointingHandCursor)
        self.settings_btn.setToolTip("设置")
        self.settings_btn.setIcon(QIcon(_settings_icon()))
        self.settings_btn.setIconSize(QSize(16, 16))
        title_layout.addWidget(self.settings_btn)

        # 最小化按钮
        self.min_btn = QPushButton("—", self.title_bar)
        self.min_btn.setObjectName("titleBtn")
        self.min_btn.setCursor(Qt.PointingHandCursor)
        title_layout.addWidget(self.min_btn)

        # 关闭按钮
        self.close_btn = QPushButton("✕", self.title_bar)
        self.close_btn.setObjectName("titleBtn")
        self.close_btn.setProperty("class", "close")
        self.close_btn.setCursor(Qt.PointingHandCursor)
        # 关闭按钮 hover 颜色由全局 QSS 的 [class="close"] 控制
        title_layout.addWidget(self.close_btn)

        main_layout.addWidget(self.title_bar)

        # 分组容器
        self.groups_container = GroupsContainer(self.config, self.main_widget)
        main_layout.addWidget(self.groups_container)

        # 系统托盘（需在构建设置菜单前就绪，用于判断勾选项是否可用）
        self._init_tray()

        # 设置下拉菜单
        self.settings_menu = QMenu(self)
        self.settings_menu.addAction("设置目录…", self._choose_directory)
        self.settings_menu.addAction("添加分组", self._add_group)
        self.settings_menu.addSeparator()

        # 停靠方式子菜单
        self.dock_menu = QMenu("停靠方式", self)
        self._dock_action_group = None  # 后面在 _init_dock_menu 中创建
        self._build_dock_menu()
        self.settings_menu.addMenu(self.dock_menu)

        # 关闭时隐藏到托盘（对勾显示在文字右侧）
        # 交互主体是标准 checkable QAction（走 QMenu 原生点击路径，保证
        # 一点就生效）；TrayMenuItem 只是鼠标透明的显示组件。
        self.close_to_tray_item = TrayMenuItem(
            "关闭时隐藏到托盘", self.config.close_to_tray
        )
        self.close_to_tray_action = QWidgetAction(self)
        self.close_to_tray_action.setDefaultWidget(self.close_to_tray_item)
        self.close_to_tray_action.setCheckable(True)
        self.close_to_tray_action.setChecked(self.config.close_to_tray)
        # QAction 勾选变化 → 同步右侧对勾显示
        self.close_to_tray_action.toggled.connect(self.close_to_tray_item.setChecked)
        # QAction 被点击（QMenu 原生路径）→ 保存并重启
        self.close_to_tray_action.triggered.connect(self._on_close_to_tray_triggered)
        if self._tray_icon is None:
            self.close_to_tray_action.setEnabled(False)
            self.close_to_tray_action.setToolTip("当前系统不支持系统托盘")
        self.settings_menu.addAction(self.close_to_tray_action)

        # 开机自动启动（与托盘项同样式：文字靠左、对勾靠右；勾选状态以
        # 注册表真实内容为准）
        self.autostart_item = TrayMenuItem(
            "开机自动启动", autostart.is_enabled()
        )
        self.autostart_action = QWidgetAction(self)
        self.autostart_action.setDefaultWidget(self.autostart_item)
        self.autostart_action.setCheckable(True)
        self.autostart_action.setChecked(autostart.is_enabled())
        self.autostart_action.toggled.connect(self.autostart_item.setChecked)
        self.autostart_action.triggered.connect(self._on_autostart_triggered)
        if not autostart.is_supported():
            self.autostart_action.setEnabled(False)
            self.autostart_action.setToolTip("当前系统不支持开机自动启动")
        self.settings_menu.addAction(self.autostart_action)

        # hover 高亮：widget 鼠标透明收不到 hover，由菜单按鼠标位置同步
        self._menu_check_items = [
            (self.close_to_tray_action, self.close_to_tray_item),
            (self.autostart_action, self.autostart_item),
        ]
        self.settings_menu.installEventFilter(self)
        self.settings_menu.aboutToHide.connect(self._clear_menu_item_hover)

        self.settings_menu.addSeparator()
        self.settings_menu.addAction("使用说明", self._show_help)
        self.settings_btn.clicked.connect(self._show_settings_menu)

        outer_layout.addWidget(self.main_widget)

        # 更新目录显示
        self._update_dir_label()

    def _connect_signals(self):
        # 标题栏按钮
        self.min_btn.clicked.connect(self.showMinimized)
        self.close_btn.clicked.connect(self.close)

        # 标题栏功能按钮
        self.refresh_btn.clicked.connect(self._refresh_shortcuts)

        # 分组容器信号
        self.groups_container.shortcutMoved.connect(self._on_shortcut_moved)
        self.groups_container.groupMoved.connect(self._on_group_moved)
        self.groups_container.groupRenamed.connect(self._on_group_renamed)
        self.groups_container.groupColorChanged.connect(self._on_group_color_changed)
        self.groups_container.groupDeleted.connect(self._on_group_deleted)
        self.groups_container.groupWidthChanged.connect(self._on_group_width_changed)
        self.groups_container.groupIconSizeChanged.connect(self._on_group_icon_size_changed)
        self.groups_container.groupShowNameChanged.connect(self._on_group_show_name_changed)
        self.groups_container.shortcutRenamed.connect(self._on_shortcut_renamed)

    def changeEvent(self, event):
        """Qt 层激活变化监听：毫秒级响应正常场景下的窗口失活。

        这是三层失活监听中的 Qt 层，正常点外部（任务栏、其他程序等）时
        比 50ms 轮询快得多。但 Windows Shell 交互后 Qt 的激活追踪会坏，
        此时靠 nativeEvent 和 click-outside 轮询兜底。
        """
        if event.type() == QEvent.ActivationChange and not self.isActiveWindow():
            if (not self._suppress_auto_minimize
                    and QApplication.activeModalWidget() is None
                    and not self._app_menu_open()
                    and self.isVisible()):
                self.dock_away()
        super().changeEvent(event)

    def nativeEvent(self, eventType, message):
        """Win32 原生层激活变化监听：比 Qt changeEvent 更靠近操作系统。

        三层失活监听中的原生层，正常场景下和 changeEvent 并行触发，
        同样毫秒级响应。正常情况下它比 Qt 事件更早到达。"""
        # PyQt5 原生 Windows 消息的 eventType 是 b"windows_generic_MSG"
        if eventType == b"windows_generic_MSG":
            try:
                msg = ctypes.cast(int(message),
                                  ctypes.POINTER(wintypes.MSG)).contents
                if msg.message == 0x0006:  # WM_ACTIVATE
                    lo_word = msg.wParam & 0xFFFF  # 0=WA_INACTIVE
                    if lo_word == 0:
                        if (not self._suppress_auto_minimize
                                and QApplication.activeModalWidget() is None
                                and not self._app_menu_open()
                                and self.isVisible()):
                            self.dock_away()
            except Exception:
                pass
        return super().nativeEvent(eventType, message)

    def _app_menu_open(self):
        """应用自己的弹出菜单（含级联子菜单）是否正打开着。

        QMenu 是独立顶层窗口，经常弹出在主窗口矩形之外（"停靠方式"的
        级联子菜单就是典型的侧向弹出）。用户点击子菜单项时，三层失活
        监听会把这次点击误判成"点了主窗口外面"而收起窗口，导致菜单
        点击不生效。"""
        return QApplication.activePopupWidget() is not None

    # ---- 标题栏拖动 & 边缘缩放 ----
    def _hit_test_edge(self, pos):
        """判断鼠标位置落在窗口的哪条边/角上，返回边标志位组合"""
        if self._is_maximized:
            return self._EDGE_NONE
        w, h = self.width(), self.height()
        m = self._resize_margin
        x, y = pos.x(), pos.y()
        edge = self._EDGE_NONE
        if x <= m:
            edge |= self._EDGE_LEFT
        elif x >= w - m:
            edge |= self._EDGE_RIGHT
        if y <= m:
            edge |= self._EDGE_TOP
        elif y >= h - m:
            edge |= self._EDGE_BOTTOM
        return edge

    def _cursor_for_edge(self, edge):
        """根据边标志返回对应鼠标光标"""
        if edge == self._EDGE_NONE:
            return Qt.ArrowCursor
        if edge in (self._EDGE_LEFT, self._EDGE_RIGHT):
            return Qt.SizeHorCursor
        if edge in (self._EDGE_TOP, self._EDGE_BOTTOM):
            return Qt.SizeVerCursor
        if edge in (self._EDGE_TOPLEFT, self._EDGE_BOTTOMRIGHT):
            return Qt.SizeFDiagCursor
        if edge in (self._EDGE_TOPRIGHT, self._EDGE_BOTTOMLEFT):
            return Qt.SizeBDiagCursor
        return Qt.ArrowCursor

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            # 先检查是否在边缘缩放区
            edge = self._hit_test_edge(event.pos())
            if edge != self._EDGE_NONE:
                self._resize_edge = edge
                self._resize_start_geom = self.geometry()
                self._resize_start_pos = event.globalPos()
                event.accept()
                return
            # 检查是否在标题栏区域
            if self.title_bar.geometry().contains(event.pos()):
                self._drag_pos = event.globalPos() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        # 正在缩放
        if event.buttons() & Qt.LeftButton and self._resize_edge is not None:
            edge = self._resize_edge
            g = QRect(self._resize_start_geom)
            delta = event.globalPos() - self._resize_start_pos
            dx, dy = delta.x(), delta.y()
            min_w, min_h = 400, 300

            if edge & self._EDGE_LEFT:
                new_x = g.x() + dx
                new_w = g.width() - dx
                if new_w >= min_w:
                    g.setX(new_x)
                    g.setWidth(new_w)
                else:
                    g.setWidth(min_w)
            elif edge & self._EDGE_RIGHT:
                g.setWidth(max(min_w, g.width() + dx))

            if edge & self._EDGE_TOP:
                new_y = g.y() + dy
                new_h = g.height() - dy
                if new_h >= min_h:
                    g.setY(new_y)
                    g.setHeight(new_h)
                else:
                    g.setHeight(min_h)
            elif edge & self._EDGE_BOTTOM:
                g.setHeight(max(min_h, g.height() + dy))

            self.setGeometry(g)
            event.accept()
            return

        # 正在拖动（全屏/最大化状态下不允许拖动）
        if event.buttons() & Qt.LeftButton and self._drag_pos and not self._is_maximized:
            self.move(event.globalPos() - self._drag_pos)
            event.accept()
            return

        # 未按下时，根据鼠标位置更新光标形状
        if not (event.buttons() & Qt.LeftButton):
            edge = self._hit_test_edge(event.pos())
            self.setCursor(self._cursor_for_edge(edge))

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        was_resizing = self._resize_edge is not None
        was_dragging = self._drag_pos is not None
        self._drag_pos = None
        self._resize_edge = None
        self._resize_start_geom = None
        self._resize_start_pos = None
        self.setCursor(Qt.ArrowCursor)
        # 手动调整大小或位置后，切回浮动模式
        if was_resizing or was_dragging:
            if self.config.dock_mode != DOCK_MODE_FLOAT:
                self.config.dock_mode = DOCK_MODE_FLOAT
                # 更新菜单选中状态
                if self._dock_action_group:
                    for act in self._dock_action_group.actions():
                        if act.data() == DOCK_MODE_FLOAT:
                            act.setChecked(True)
                            break
            self._save_float_geometry()
        super().mouseReleaseEvent(event)

    # ---- Windows 原生消息处理：边缘缩放 + 标题栏拖动 ----
    def _is_in_title_bar_drag_area(self, pos):
        """判断点是否在标题栏可拖动区域（排除右侧按钮区）"""
        if not self.title_bar.geometry().contains(pos):
            return False
        # 标题栏右侧按钮区：刷新 + 设置 + 最小化 + 关闭（每个 46px）
        title_bar_rect = self.title_bar.geometry()
        btn_area_left = title_bar_rect.right() - 184
        return pos.x() < btn_area_left

    def nativeEvent(self, eventType, message):
        if not _IS_WINDOWS or self._is_maximized:
            return super().nativeEvent(eventType, message)

        msg = wintypes.MSG.from_address(int(message))
        if msg.message != _WM_NCHITTEST:
            return super().nativeEvent(eventType, message)

        # 把屏幕坐标转换为窗口客户区坐标
        x = ctypes.c_short(msg.lParam & 0xFFFF).value
        y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
        pos = self.mapFromGlobal(QPoint(x, y))

        w, h = self.width(), self.height()
        m = self._resize_margin
        px, py = pos.x(), pos.y()

        # 命中测试：先判断四个角，再判断四条边
        result = _HTCLIENT
        left = px <= m
        right = px >= w - m
        top = py <= m
        bottom = py >= h - m

        if top and left:
            result = _HTTOPLEFT
        elif top and right:
            result = _HTTOPRIGHT
        elif bottom and left:
            result = _HTBOTTOMLEFT
        elif bottom and right:
            result = _HTBOTTOMRIGHT
        elif top:
            result = _HTTOP
        elif bottom:
            result = _HTBOTTOM
        elif left:
            result = _HTLEFT
        elif right:
            result = _HTRIGHT

        if result != _HTCLIENT:
            return True, result

        return super().nativeEvent(eventType, message)

    def showEvent(self, event):
        super().showEvent(event)
        # 首次显示后重新计算目录省略文本（此时布局已完成）
        self._update_dir_elided_text()
        # 首次显示时应用停靠模式；任务栏热切换中的 hide/show 不算
        if not event.spontaneous() and not getattr(
                self, "_taskbar_switching", False):
            self._apply_dock_mode()
            self._first_shown = True
        # 窗口可见就启动窗口外点击轮询（50ms 查一次鼠标边沿），
        # 作为 Shell 交互后 changeEvent/nativeEvent 都失效时的兜底
        if not self._fg_poll_timer.isActive():
            self._fg_poll_timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        # 窗口隐藏/最小化后停止轮询
        if self._fg_poll_timer.isActive():
            self._fg_poll_timer.stop()

    def closeEvent(self, event):
        """关闭窗口：开启"隐藏到托盘"时仅隐藏窗口，否则保存几何后退出"""
        if (self.config.close_to_tray and self._tray_icon is not None
                and not self._force_quit):
            self._save_float_geometry()
            event.ignore()
            self.hide()
            if not self._tray_notified:
                self._tray_icon.showMessage(
                    "dokodemo",
                    "程序已隐藏到系统托盘，单击托盘图标可恢复，右键可退出。",
                    QSystemTrayIcon.Information,
                    3000
                )
                self._tray_notified = True
            return
        # 真正退出：保存几何后显式退出应用。
        # 注意不能只依赖 quitOnLastWindowClosed——若程序以托盘模式启动
        # （窗口带 Qt.Tool 标志），运行中取消勾选只改了 Win32 扩展样式，
        # Qt 内部标志仍是 Tool，关闭它不会触发“最后一个窗口关闭”，
        # 不显式 quit 会导致进程残留后台（无窗口、无托盘图标）。
        self._save_float_geometry()
        event.accept()
        QApplication.quit()

    # ---- 系统托盘 ----
    def _init_tray(self):
        """初始化系统托盘图标（系统不支持托盘时保持为 None）"""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self._tray_icon = None
            return
        self._tray_icon = QSystemTrayIcon(get_app_icon(), self)
        self._tray_icon.setToolTip("dokodemo")

        self._tray_menu = QMenu(self)
        self._tray_menu.addAction("显示主界面", self._restore_from_tray)
        self._tray_menu.addSeparator()
        self._tray_menu.addAction("退出", self._quit_from_tray)
        self._tray_icon.setContextMenu(self._tray_menu)
        self._tray_icon.activated.connect(self._on_tray_activated)

        # 仅在已开启"关闭隐藏到托盘"时常驻显示
        if self.config.close_to_tray:
            self._tray_icon.show()

    def _clear_menu_item_hover(self):
        """菜单隐藏时清除所有自定义勾选项的 hover 高亮"""
        for _, item in self._menu_check_items:
            item.setHovered(False)

    def eventFilter(self, obj, event):
        # 设置菜单中自定义勾选项的 hover 高亮（widget 鼠标透明，收不到 hover，
        # 由菜单按当前鼠标位置统一同步）
        if obj is self.settings_menu:
            if event.type() == QEvent.MouseMove:
                action = self.settings_menu.actionAt(event.pos())
                for act, item in self._menu_check_items:
                    item.setHovered(action is act and act.isEnabled())
            elif event.type() == QEvent.Leave:
                for _, item in self._menu_check_items:
                    item.setHovered(False)
        return super().eventFilter(obj, event)

    def _on_autostart_triggered(self, checked):
        """勾选/取消开机自动启动：写注册表，失败则回滚勾选"""
        ok = autostart.enable() if checked else autostart.disable()
        if ok:
            return
        # 写注册表失败：回滚 QAction 勾选与对勾显示
        self.autostart_action.blockSignals(True)
        self.autostart_action.setChecked(not checked)
        self.autostart_action.blockSignals(False)
        self.autostart_item.setChecked(not checked)
        self._suppress_auto_minimize = True
        try:
            QMessageBox.warning(
                self, "开机自动启动",
                "设置失败，无法写入系统启动项，请检查系统权限后重试。"
            )
        finally:
            self._suppress_auto_minimize = False

    def _on_close_to_tray_triggered(self):
        """QMenu 原生点击路径触发：保存设置并热切换任务栏条目（不重启）"""
        checked = self.close_to_tray_action.isChecked()
        self.settings_menu.close()
        # 延迟到菜单关闭后执行；Win32 样式切换不重建窗口，无闪烁/焦点问题
        QTimer.singleShot(0, lambda: self._commit_close_to_tray(checked))

    def _commit_close_to_tray(self, checked):
        """保存托盘模式：配置落盘、托盘图标显隐、任务栏条目热切换"""
        self.config.close_to_tray = checked  # setter 内部立即写盘
        if self._tray_icon is not None:
            if checked:
                self._tray_icon.show()
            else:
                self._tray_icon.hide()
        self._set_taskbar_hidden(checked and self._tray_icon is not None)

    def _set_taskbar_hidden(self, hidden):
        """运行时切换任务栏/Alt+Tab 条目，不销毁重建窗口

        Windows 上通过修改扩展窗口样式实现：
        WS_EX_TOOLWINDOW → 任务栏隐藏；WS_EX_APPWINDOW → 任务栏显示。

        必须严格按 Shell 要求的顺序操作：先隐藏窗口，再改扩展样式，
        最后重新显示。仅改样式 + SWP_FRAMECHANGED 不会让任务栏刷新
        ——特别是窗口以 Tool 样式启动（任务栏按钮从未被创建过）时，
        Shell 不会凭空补建按钮，表现为“取消勾选后回不到任务栏”。

        隐藏/显示必须走 Qt 自己的 hide()/show()（底层同样是
        SW_HIDE/SW_SHOW，满足 Shell 要求），不能直接调 Win32
        ShowWindow——后者绕过 Qt，会让 Qt 的鼠标悬停状态机与实际
        窗口状态脱节，之后标题栏按钮的 :hover 全部失效（需要最小化
        或重新激活窗口才恢复）。
        """
        if not _IS_WINDOWS:
            # 非 Windows 平台回退到 Qt 标志方式（会重建窗口）
            self._set_taskbar_hidden_qt(hidden)
            return
        hwnd = int(self.winId())
        user32 = ctypes.windll.user32
        # 64 位系统需要 GetWindowLongPtrW；32 位回退 GetWindowLongW
        if hasattr(user32, "GetWindowLongPtrW"):
            get_long = user32.GetWindowLongPtrW
            set_long = user32.SetWindowLongPtrW
            get_long.restype = ctypes.c_void_p
            set_long.restype = ctypes.c_void_p
        else:
            get_long = user32.GetWindowLongW
            set_long = user32.SetWindowLongW
            get_long.restype = ctypes.c_long
            set_long.restype = ctypes.c_long
        get_long.argtypes = [wintypes.HWND, ctypes.c_int]
        set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        user32.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_int, wintypes.UINT
        ]
        user32.SetWindowPos.restype = wintypes.BOOL

        style = get_long(hwnd, _GWL_EXSTYLE) or 0
        is_tool = bool(style & _WS_EX_TOOLWINDOW)
        if hidden == is_tool:
            return

        # 先确保设置菜单（exec_ 模态弹出）已完成关闭收尾，避免鼠标捕获
        # 残留在已关闭的菜单上
        for popup in QApplication.topLevelWidgets():
            try:
                if isinstance(popup, QMenu) and popup.isVisible():
                    popup.close()
            except RuntimeError:
                pass
        grabber = QWidget.mouseGrabber()
        if grabber is not None and not grabber.isVisible():
            grabber.releaseMouse()
        QApplication.processEvents()

        was_visible = self.isVisible()
        geom_before = self.saveGeometry()
        # 1) 用 Qt 接口隐藏（底层即 SW_HIDE）：Qt 会同步清理鼠标悬停/捕获
        #    等内部状态。临时关闭“最后窗口关闭即退出”，防止 hide 主窗口
        #    时进程意外退出。
        prev_quit_on_close = QApplication.quitOnLastWindowClosed()
        QApplication.setQuitOnLastWindowClosed(False)
        self._taskbar_switching = True
        try:
            if was_visible:
                self.hide()

            # 2) 在窗口隐藏期间修改扩展窗口样式
            if hidden:
                style |= _WS_EX_TOOLWINDOW
                style &= ~_WS_EX_APPWINDOW
            else:
                style &= ~_WS_EX_TOOLWINDOW
                style |= _WS_EX_APPWINDOW
            set_long(hwnd, _GWL_EXSTYLE, style)
            user32.SetWindowPos(
                hwnd, 0, 0, 0, 0, 0,
                _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOZORDER
                | _SWP_NOACTIVATE | _SWP_FRAMECHANGED
            )

            # 3) 用 Qt 接口重新显示（底层即 SW_SHOW）：Shell 据此移除/
            #    新建任务栏按钮，Qt 同时重建鼠标悬停状态；句柄不变。
            if was_visible:
                self.show()
                if bytes(self.saveGeometry()) != bytes(geom_before):
                    self.restoreGeometry(geom_before)
                self.raise_()
                self.activateWindow()
        finally:
            self._taskbar_switching = False
            QApplication.setQuitOnLastWindowClosed(prev_quit_on_close)

    def _set_taskbar_hidden_qt(self, hidden):
        """非 Windows 回退：setWindowFlags 切换 Qt.Tool（会重建窗口）"""
        has_tool = (self.windowFlags() & Qt.Tool) == Qt.Tool
        if hidden == has_tool:
            return
        was_visible = self.isVisible()
        flags = self.windowFlags()
        if hidden:
            flags |= Qt.Tool
        else:
            flags &= ~Qt.Tool
        self.setWindowFlags(flags)
        if was_visible:
            if self._is_maximized:
                self.showMaximized()
            else:
                self.showNormal()
            self.raise_()
            self.activateWindow()

    def dock_away(self):
        """收起窗口：托盘模式下隐藏到托盘，否则最小化到任务栏"""
        # 停止前台轮询（窗口即将 hide/minimize，无需再查）
        if self._fg_poll_timer.isActive():
            self._fg_poll_timer.stop()
        if self.config.close_to_tray and self._tray_icon is not None:
            self.hide()
        else:
            self.showMinimized()

    def _check_click_outside(self):
        """兜底轮询：窗口可见时每 50ms 查一次鼠标按键边沿。

        三层失活监听中的 click-outside 轮询（最可靠，完全绕开 Windows Shell
        激活事件链问题）：只在鼠标按键"从未按下→按下"的跳变瞬间触发。
        如果此时鼠标光标在我们窗口范围外，立即 dock_away。

        同时还承担一个辅助职责：从托盘恢复后 _force_foreground 可能被
        Windows 前台锁定拦了，窗口 show 了但没真正到前台。此时 suppress
        保持 True 防止被误收，本函数一旦检测到**我们终于成了前台**，立即
        清除 suppress——之后三层监听都正常工作。
        """
        if not self.isVisible():
            return
        # 有模态对话框（输入分组名、删除确认等）开着时，主窗口失活/用户
        # 点击对话框（在主窗口矩形外）都属正常交互，绝不能收起
        if QApplication.activeModalWidget() is not None:
            return
        # 弹出菜单（含级联子菜单）开着时同理——菜单本体常在主窗口矩形外，
        # 点菜单项不能被当成"点了窗口外面"
        if self._app_menu_open():
            return
        if self._suppress_auto_minimize:
            # 抑制期间顺便检查我们有没有终于拿到前台
            try:
                fg = ctypes.windll.user32.GetForegroundWindow()
                if fg and int(fg) == int(self.winId()):
                    self._suppress_auto_minimize = False
            except Exception:
                pass
            # 清空边沿缓存，避免抑制期间鼠标按下被记住、抑制清除后误触发
            self._mouse_down_edge = {"L": False, "R": False}
            return
        try:
            user32 = ctypes.windll.user32
            for vk, key in ((0x01, "L"), (0x02, "R")):  # VK_LBUTTON=1, VK_RBUTTON=2
                state = user32.GetAsyncKeyState(vk)
                is_down = bool(state & 0x8000)
                was_down = self._mouse_down_edge[key]
                self._mouse_down_edge[key] = is_down
                if is_down and not was_down:
                    if self._click_is_outside():
                        self.dock_away()
                        self._mouse_down_edge = {"L": False, "R": False}
                        return
        except Exception:
            pass

    def _click_is_outside(self):
        """判断当前鼠标光标是否在本窗口的 Win32 矩形范围外。

        用 Win32 GetWindowRect 而非 Qt geometry——Qt 的 geometry 只算客户区，
        且在无边框窗口下偶尔不准；GetWindowRect 返回的是带阴影边框的真实
        屏幕坐标，命中测试更准确。
        """
        try:
            user32 = ctypes.windll.user32
            hwnd = int(self.winId())
            # 拿窗口矩形
            rect = wintypes.RECT()
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return False
            # 拿鼠标位置
            point = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(point))
            return not (rect.left <= point.x < rect.right
                        and rect.top <= point.y < rect.bottom)
        except Exception:
            return False

    def _force_foreground(self):
        """把主窗口真正顶到前台（点托盘图标呼出时用）。

        左键点托盘图标后 Windows 不给我们进程"前台权限"——点击发生在
        Explorer 的托盘图标上，不算我们窗口收到的输入，所以直接调
        SetForegroundWindow 会被系统拒绝。这就是右键菜单"显示主界面"
        能到最前（菜单是我们进程的窗口，点它=权限到手）、左键却不行
        的根本原因。

        两个手段，全部同步执行，无任何延时：
        ① TOPMOST→立刻 NOTOPMOST：纯 z-order 操作，不需要权限，
           把窗口抬到所有普通窗口的最上面，且不会持续霸屏置顶。
        ② AttachThreadInput：把我们的输入队列临时挂到当前前台窗口
           的线程上，借到前台权限后 SetForegroundWindow 拿真正的
           激活和键盘焦点。
        """
        try:
            user32 = ctypes.windll.user32
            hwnd = int(self.winId())
            # 关键：HWND_TOPMOST/HWND_NOTOPMOST 必须用 c_void_p 包装！
            # 64 位 Python 下直接传 -1/-2 会被截成 32 位零扩展值，
            # SetWindowPos 拿到非法句柄后静默失败——之前所有"置顶"
            # 补丁全部不生效就是这个原因。
            HWND_TOPMOST = ctypes.c_void_p(-1)
            HWND_NOTOPMOST = ctypes.c_void_p(-2)
            SWP_NOSIZE = 0x0001
            SWP_NOMOVE = 0x0002
            SWP_NOACTIVATE = 0x0010
            # ① 抬 z-order（NOTOPMOST 会把窗口放在全部非置顶窗口的
            #    最上面，效果=抬到最前，但不会盖住后续新弹的窗口）
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                SWP_NOSIZE | SWP_NOMOVE)
            user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0,
                                SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
            # ② 借前台权限：临时把输入队列挂到当前前台窗口的线程上
            user32.GetForegroundWindow.restype = ctypes.c_void_p
            fg = user32.GetForegroundWindow()
            attached = False
            my_tid = fg_tid = 0
            if fg and int(fg) != hwnd:
                fg_tid = user32.GetWindowThreadProcessId(
                    ctypes.c_void_p(fg), None)
                my_tid = ctypes.windll.kernel32.GetCurrentThreadId()
                if fg_tid and fg_tid != my_tid:
                    attached = bool(user32.AttachThreadInput(
                        my_tid, fg_tid, True))
            try:
                user32.SetForegroundWindow(hwnd)
                user32.BringWindowToTop(hwnd)
            finally:
                if attached:
                    user32.AttachThreadInput(my_tid, fg_tid, False)
        except Exception:
            pass

    def _restore_from_tray(self):
        """从托盘恢复：show 出来 + 强制顶到最前（无任何延时/计时器）"""
        self.showNormal()
        if self._is_maximized:
            self.showMaximized()
        self.show()
        self.raise_()
        self.activateWindow()
        self._force_foreground()
        # 边沿缓存同步成鼠标"当前"真实状态：若用户点托盘图标的手
        # 还没松开，轮询不会把这次按住误判成新的"窗口外点击"
        try:
            user32 = ctypes.windll.user32
            self._mouse_down_edge = {
                "L": bool(user32.GetAsyncKeyState(0x01) & 0x8000),
                "R": bool(user32.GetAsyncKeyState(0x02) & 0x8000),
            }
        except Exception:
            self._mouse_down_edge = {"L": False, "R": False}

    def _on_tray_activated(self, reason):
        """左键/双击托盘图标：和右键菜单"显示主界面"完全同一条路径，
        无延时、无 popup 把戏。_force_foreground 负责解决前台权限。"""
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._restore_from_tray()

    def _quit_from_tray(self):
        """托盘菜单"退出"：真正退出程序"""
        self._force_quit = True
        self._save_float_geometry()
        QApplication.quit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # 窗口大小变化时重新计算目录文本的省略
        self._update_dir_elided_text()
        # 用户手动调整大小/位置 → 切回浮动模式
        self._check_user_manual_adjust()

    def moveEvent(self, event):
        super().moveEvent(event)
        # 用户手动调整大小/位置 → 切回浮动模式
        self._check_user_manual_adjust()

    def _check_user_manual_adjust(self):
        """检测是否为用户手动调整，是则切回浮动模式"""
        if self._setting_geometry:
            return
        if self._is_maximized:
            return
        if self.config.dock_mode == DOCK_MODE_FLOAT:
            # 自由模式下手动调整：保存新尺寸
            self._save_float_geometry()
            return
        # 切回浮动模式
        self.config.dock_mode = DOCK_MODE_FLOAT
        self._save_float_geometry()
        # 更新菜单选中状态
        if self._dock_action_group:
            for act in self._dock_action_group.actions():
                if act.data() == DOCK_MODE_FLOAT:
                    act.setChecked(True)
                    break

    def paintEvent(self, event):
        """绘制圆角背景（最大化时无圆角，填满整个窗口）"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        if self._is_maximized:
            # 最大化：填满窗口，无圆角
            painter.fillRect(self.rect(), QColor("#F3F3F3"))
            return

        # 普通状态：圆角矩形背景
        radius = self._corner_radius
        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        painter.fillPath(path, QColor("#F3F3F3"))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)

    # ---- 停靠模式 ----
    def _build_dock_menu(self):
        """构建停靠方式子菜单"""
        from PyQt5.QtWidgets import QActionGroup

        self._dock_action_group = QActionGroup(self.dock_menu)
        self._dock_action_group.setExclusive(True)

        modes = [
            ("自由", DOCK_MODE_FLOAT),
            ("全屏", DOCK_MODE_FULLSCREEN),
            ("居中", DOCK_MODE_CENTER),
            ("靠左", DOCK_MODE_LEFT),
            ("靠右", DOCK_MODE_RIGHT),
            ("靠上", DOCK_MODE_TOP),
            ("靠下", DOCK_MODE_BOTTOM),
            ("左下", DOCK_MODE_BOTTOM_LEFT),
            ("右下", DOCK_MODE_BOTTOM_RIGHT),
        ]
        current = self.config.dock_mode
        for text, mode in modes:
            act = QAction(text, self.dock_menu, checkable=True)
            act.setData(mode)
            act.triggered.connect(lambda checked, m=mode: self._set_dock_mode(m))
            if mode == current:
                act.setChecked(True)
            self._dock_action_group.addAction(act)
            self.dock_menu.addAction(act)

    def _set_dock_mode(self, mode):
        """设置停靠模式并应用"""
        self.config.dock_mode = mode
        # 选择"自由"时，初始化为居中大小（2/3 屏宽、2/3 屏高、居中）
        if mode == DOCK_MODE_FLOAT:
            screen = QApplication.primaryScreen().availableGeometry()
            w = screen.width() * 2 // 3
            h = screen.height() * 2 // 3
            x = screen.x() + (screen.width() - w) // 2
            y = screen.y() + (screen.height() - h) // 2
            self.config.window_geometry = [x, y, w, h]
        self._apply_dock_mode()

    def _apply_dock_mode(self):
        """根据当前 dock_mode 应用窗口位置和大小"""
        self._setting_geometry = True
        try:
            self._do_apply_dock_mode()
        finally:
            self._setting_geometry = False

    def _do_apply_dock_mode(self):
        mode = self.config.dock_mode
        screen = QApplication.primaryScreen().availableGeometry()

        if mode == DOCK_MODE_FULLSCREEN:
            self._is_maximized = True
            self._update_maximized_state()
            self.showMaximized()

        elif mode == DOCK_MODE_CENTER:
            self._is_maximized = False
            self._update_maximized_state()
            w = screen.width() * 2 // 3
            h = screen.height() * 2 // 3
            x = screen.x() + (screen.width() - w) // 2
            y = screen.y() + (screen.height() - h) // 2
            self.showNormal()
            self.setGeometry(x, y, w, h)

        elif mode == DOCK_MODE_LEFT:
            self._is_maximized = False
            self._update_maximized_state()
            w = screen.width() // 3
            h = screen.height()
            x = screen.x()
            y = screen.y()
            self.showNormal()
            self.setGeometry(x, y, w, h)

        elif mode == DOCK_MODE_RIGHT:
            self._is_maximized = False
            self._update_maximized_state()
            w = screen.width() // 3
            h = screen.height()
            x = screen.x() + screen.width() - w
            y = screen.y()
            self.showNormal()
            self.setGeometry(x, y, w, h)

        elif mode == DOCK_MODE_TOP:
            self._is_maximized = False
            self._update_maximized_state()
            w = screen.width()
            h = screen.height() // 3
            x = screen.x()
            y = screen.y()
            self.showNormal()
            self.setGeometry(x, y, w, h)

        elif mode == DOCK_MODE_BOTTOM:
            self._is_maximized = False
            self._update_maximized_state()
            w = screen.width()
            h = screen.height() // 3
            x = screen.x()
            y = screen.y() + screen.height() - h
            self.showNormal()
            self.setGeometry(x, y, w, h)

        elif mode == DOCK_MODE_BOTTOM_LEFT:
            self._is_maximized = False
            self._update_maximized_state()
            w = screen.width() // 3
            h = screen.height() * 2 // 3
            x = screen.x()
            y = screen.y() + screen.height() - h
            self.showNormal()
            self.setGeometry(x, y, w, h)

        elif mode == DOCK_MODE_BOTTOM_RIGHT:
            self._is_maximized = False
            self._update_maximized_state()
            w = screen.width() // 3
            h = screen.height() * 2 // 3
            x = screen.x() + screen.width() - w
            y = screen.y() + screen.height() - h
            self.showNormal()
            self.setGeometry(x, y, w, h)

        else:  # DOCK_MODE_FLOAT
            # 按上次保存的几何信息显示
            self._is_maximized = False
            self._update_maximized_state()
            self.showNormal()
            geom = self.config.window_geometry
            if geom and len(geom) == 4:
                x, y, w, h = geom
                # 确保不超屏幕
                screen = QApplication.primaryScreen().availableGeometry()
                w = max(400, min(w, screen.width()))
                h = max(300, min(h, screen.height()))
                x = max(screen.x(), min(x, screen.x() + screen.width() - w))
                y = max(screen.y(), min(y, screen.y() + screen.height() - h))
                self.setGeometry(x, y, w, h)
            else:
                # 默认：宽度 1/2 屏幕，高度 2/3 屏幕，居中
                w = screen.width() // 2
                h = screen.height() * 2 // 3
                x = screen.x() + (screen.width() - w) // 2
                y = screen.y() + (screen.height() - h) // 2
                self.setGeometry(x, y, w, h)

    def _save_float_geometry(self):
        """保存自由浮动时的窗口几何位置"""
        if not self._first_shown:
            return
        if self.config.dock_mode == DOCK_MODE_FLOAT and not self._is_maximized:
            g = self.geometry()
            self.config.window_geometry = [g.x(), g.y(), g.width(), g.height()]

    def _show_settings_menu(self):
        """显示设置下拉菜单"""
        # 菜单显示在设置按钮的下方
        pos = self.settings_btn.mapToGlobal(self.settings_btn.rect().bottomLeft())
        self.settings_menu.exec_(pos)

    def _update_maximized_state(self):
        """根据最大化状态更新标题栏圆角、内容边距等"""
        if self._is_maximized:
            self.title_bar.setStyleSheet(
                "QWidget#titleBar { background-color: #F3F3F3; border-top-left-radius: 0px; border-top-right-radius: 0px; }"
            )
            # 最大化时底部不留圆角边距
            self.main_widget.layout().setContentsMargins(0, 0, 0, 0)
        else:
            self.title_bar.setStyleSheet(
                "QWidget#titleBar { background-color: #F3F3F3; border-top-left-radius: 12px; border-top-right-radius: 12px; }"
            )
            # 普通状态底部留圆角半径的空间
            self.main_widget.layout().setContentsMargins(0, 0, 0, self._corner_radius)
        self.update()

    # ---- 使用说明 ----
    def _show_help(self):
        text = (
            "使用说明\n\n"
            "1. 在电脑上创建一个文件夹，把常用的快捷方式放进去\n"
            "2. 点右上角 ⚙ →「设置目录」，选择这个文件夹\n"
            "3. 图标会显示在顶部，拖拽可以调整顺序\n"
            "4. 可创建分组，把图标拖进分组分类管理\n"
            "5. 点击图标启动程序，窗口自动最小化"
        )
        # 抑制弹窗期间的自动收起（QMessageBox 模态会让主窗口失活）
        self._suppress_auto_minimize = True
        try:
            QMessageBox.information(self, "使用说明", text)
        finally:
            self._suppress_auto_minimize = False

    # ---- 目录管理 ----
    def _choose_directory(self):
        self._suppress_auto_minimize = True
        try:
            directory = QFileDialog.getExistingDirectory(
                self, "选择快捷方式目录",
                self.config.shortcut_dir or ""
            )
        finally:
            self._suppress_auto_minimize = False
        if directory:
            self.config.shortcut_dir = directory
            self._update_dir_label()
            self._refresh_shortcuts()

    def _update_dir_label(self):
        if self.config.shortcut_dir:
            self._dir_full_path = self.config.shortcut_dir
            self.dir_label.setToolTip(self.config.shortcut_dir)
            self._update_dir_elided_text()
        else:
            self._dir_full_path = ""
            self.dir_label.setText("")
            self.dir_label.setToolTip("")

    def _update_dir_elided_text(self):
        """根据当前可用宽度计算省略后的目录文本"""
        if not self._dir_full_path:
            return
        available_width = self.dir_label.width()
        if available_width <= 0:
            return
        font = self.dir_label.font()
        fm = QFontMetrics(font)
        elided = fm.elidedText(self._dir_full_path, Qt.ElideMiddle, available_width)
        self.dir_label.setText(elided)

    def _refresh_shortcuts(self):
        """刷新快捷方式列表"""
        if self._refreshing:
            return
        self._refreshing = True
        self._suppress_auto_minimize = True  # 刷新期间抑制自动最小化
        try:
            if not self.config.shortcut_dir:
                QMessageBox.information(self, "提示", "请先选择快捷方式目录")
                return

            shortcuts = scan_shortcuts(self.config.shortcut_dir)
            added, removed = self.config.sync_shortcuts(shortcuts)

            # 清空图标缓存
            clear_icon_cache()

            # 刷新界面
            self.groups_container.refresh()

            if added > 0 or removed > 0:
                QMessageBox.information(
                    self, "刷新完成",
                    f"新增 {added} 个快捷方式，移除 {removed} 个快捷方式"
                )
        finally:
            self._refreshing = False
            # 延迟一帧再恢复，确保 deleteLater 的 widget 清理完
            QTimer.singleShot(0, lambda: setattr(self, '_suppress_auto_minimize', False))

    # ---- 分组管理 ----
    def _add_group(self):
        name, ok = QInputDialog.getText(
            self, "添加分组", "请输入分组名称:"
        )
        if ok and name.strip():
            self.config.add_group(name.strip())
            self.groups_container.refresh()

    def _on_shortcut_moved(self, from_group, from_idx, to_group, to_idx):
        # 更新数据
        self.config.move_shortcut(from_group, from_idx, to_group, to_idx)
        # 延迟刷新，确保拖拽完全结束后再重建 widget，避免崩溃
        QTimer.singleShot(50, self.groups_container.refresh)

    def _on_shortcut_renamed(self, group_id, old_path, new_path, new_name):
        """快捷方式文件重命名后，更新配置中的 path 和 name"""
        renamed = False
        # 顶层快捷方式
        for sc in self.config.shortcuts:
            if sc["path"] == old_path:
                sc["path"] = new_path
                sc["name"] = new_name
                renamed = True
        # 分组内快捷方式
        if not renamed:
            for g in self.config.groups:
                for sc in g.get("shortcuts", []):
                    if sc["path"] == old_path:
                        sc["path"] = new_path
                        sc["name"] = new_name
                        renamed = True
        if renamed:
            self.config.save()

    def _on_group_moved(self, from_idx, to_idx):
        self.config.move_group(from_idx, to_idx)
        QTimer.singleShot(200, self.groups_container.refresh)

    def _on_group_renamed(self, group_id, new_name):
        self.config.rename_group(group_id, new_name)
        self.groups_container.refresh()

    def _on_group_color_changed(self, group_id, color_index):
        self.config.set_group_color(group_id, color_index)
        self.groups_container.refresh()

    def _on_group_width_changed(self, group_id, width):
        self.config.set_group_width(group_id, width)

    def _on_group_icon_size_changed(self, group_id, icon_size):
        self.config.set_group_icon_size(group_id, icon_size)

    def _on_group_show_name_changed(self, group_id, show_name):
        self.config.set_group_show_name(group_id, show_name)

    def _on_group_deleted(self, group_id):
        self.config.remove_group(group_id)
        self.groups_container.refresh()
