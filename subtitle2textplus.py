"""
Subtitle2TextPlus — Minimal Standalone Edition
Convert DaVinci Resolve subtitle tracks to Fusion TextPlus nodes.

Based on nakano000/Resolve_Script (MIT License)
Rewritten as a single-file standalone tool with zh-TW / en / ja support.
"""

import dataclasses
import json
import locale
import platform
import subprocess
import sys
import time
from enum import Enum
from pathlib import Path

from PySide6.QtCore import Qt, QStringListModel
from PySide6.QtGui import QPalette, QColor
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget,
    QVBoxLayout, QHBoxLayout, QFormLayout,
    QGroupBox, QLabel, QComboBox, QDoubleSpinBox,
    QCheckBox, QPushButton, QSpacerItem, QSizePolicy,
)

IS_WIN = platform.system() == 'Windows'
IS_MAC = platform.system() == 'Darwin'

APP_NAME = 'Subtitle2TextPlus'
CONFIG_DIR = Path.home() / '.subtitle2textplus'

# ─── i18n ────────────────────────────────────────────────────────────────

class Lang(str, Enum):
    EN = 'en'
    ZH = 'zh'
    JA = 'ja'

    @classmethod
    def detect(cls):
        loc = locale.getdefaultlocale()[0] or ''
        if loc.startswith('zh'):
            return cls.ZH
        elif loc.startswith('ja'):
            return cls.JA
        return cls.EN


STRINGS = {
    'setting':       {'en': 'Settings',         'zh': '設定',              'ja': '設定'},
    'wait_time':     {'en': 'Wait (sec)',        'zh': '等待時間（秒）',    'ja': '待ち時間(秒)'},
    'clip_color':    {'en': 'Clip Color',        'zh': '片段顏色',          'ja': 'クリップカラー'},
    'auto_lock':     {'en': 'Auto Lock',         'zh': '自動鎖定',          'ja': 'Auto Lock'},
    'track':         {'en': 'Track',             'zh': '軌道',              'ja': 'トラック'},
    'subtitle':      {'en': 'Subtitle',          'zh': '字幕',              'ja': 'Subtitle'},
    'video':         {'en': 'Video',             'zh': '影像',              'ja': 'Video'},
    'update':        {'en': 'Update',            'zh': '更新',              'ja': '更新'},
    'convert':       {'en': 'Convert',           'zh': '轉換',              'ja': '変換'},
    'close':         {'en': 'Close',             'zh': '關閉',              'ja': '閉じる'},
    'update_tip':    {'en': 'Refresh tracks',    'zh': '重新整理軌道',      'ja': 'トラック更新'},
    'convert_tip':   {'en': 'Convert subtitles', 'zh': '轉換字幕為TextPlus','ja': 'トラック更新'},
    'close_tip':     {'en': 'Close window',      'zh': '關閉視窗',          'ja': '閉じる'},
    # messages
    'no_project':    {'en': 'Project not found.',        'zh': '找不到專案。',          'ja': 'Projectが見付かりません。'},
    'no_timeline':   {'en': 'Timeline not found.',       'zh': '找不到時間軸。',        'ja': 'Timelineが見付かりません。'},
    'no_track':      {'en': 'Track not found.',          'zh': '找不到所選軌道。',      'ja': '選択したトラックが見付かりません。'},
    'no_video':      {'en': 'Video clip not found.',     'zh': '找不到影片片段。',      'ja': 'ビデオクリップが見付かりません。'},
    'no_comp':       {'en': 'FusionComp not found.',     'zh': '找不到 FusionComp。',   'ja': 'FusionCompが見付かりません。'},
    'no_textplus':   {'en': 'TextPlus node not found.',  'zh': '找不到 TextPlus 節點。','ja': 'TextPlus Nodeが見付かりません。'},
    'no_window':     {'en': 'DaVinci Resolve window not found.', 'zh': '找不到 DaVinci Resolve 視窗。', 'ja': 'DaVinci ResolveのWindowが見付かりません。'},
    'done':          {'en': 'Done!',                     'zh': '完成！',                'ja': '完了！'},
}


def t(key: str, lang: Lang) -> str:
    return STRINGS.get(key, {}).get(lang.value, key)


# ─── Resolve helpers ─────────────────────────────────────────────────────

COLOR_LIST = [
    'Orange', 'Apricot', 'Yellow', 'Lime', 'Olive', 'Green', 'Teal',
    'Navy', 'Blue', 'Purple', 'Violet', 'Pink', 'Tan', 'Beige', 'Brown', 'Chocolate',
]


def timecode2frame(tc: str, fps: int) -> int:
    int_fps = {23: 24, 29: 30, 47: 48, 59: 60, 95: 96, 119: 120}
    if fps in int_fps:
        fps = int_fps[fps]
    is_df = ';' in tc
    tc = tc.replace(';', ':')
    parts = tc.split(':')
    h, m, s, f = int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3])
    total_m = m + h * 60
    total_s = s + total_m * 60
    total_f = f + total_s * fps
    if is_df:
        drop = (fps / 15) * (total_m - (total_m // 10))
        total_f -= drop
    return int(total_f)


def get_currentframe(timeline):
    tc = timeline.GetCurrentTimecode()
    fps = int(timeline.GetSetting('timelineFrameRate'))
    return timecode2frame(tc, fps)


def get_track_names(timeline, track_type: str) -> list:
    return [
        timeline.GetTrackName(track_type, i)
        for i in range(1, timeline.GetTrackCount(track_type) + 1)
    ]


def track_name2index(timeline, track_type: str, name: str) -> int:
    for i in range(1, timeline.GetTrackCount(track_type) + 1):
        if timeline.GetTrackName(track_type, i) == name:
            return i
    return 0


def get_video_item(timeline, index: int):
    frame = get_currentframe(timeline)
    for item in timeline.GetItemListInTrack('video', index):
        if item.GetStart() <= frame < item.GetEnd():
            return item
    return None


# ─── Window helpers ──────────────────────────────────────────────────────

if IS_WIN:
    import pywinctl

    def get_resolve_window(pj_name):
        for title in pywinctl.getAllTitles():
            if (title.startswith('DaVinci Resolve') and title.endswith(pj_name)) \
                    or title.startswith('DaVinci Resolve by Blackmagic Design'):
                return pywinctl.getWindowsWithTitle(title)[0]
        return None

    def activate_window(w):
        if w is not None:
            w.activate()
else:
    def get_resolve_window(pj_name):
        return None

    def activate_window(w):
        if IS_MAC:
            subprocess.run([
                'osascript', '-e',
                'tell application "DaVinci Resolve" to activate',
            ])


# ─── Shortcut (keyboard automation) ─────────────────────────────────────

class Shortcut:
    def __init__(self):
        mod = 'command' if IS_MAC else 'ctrl'
        self.key_razor = (mod, 'b')
        self.key_deselect_all = (mod, 'shift', 'a')
        self.key_active_timeline = (mod, '4')

        config_file = CONFIG_DIR / 'shortcut.json'
        if config_file.is_file():
            data = json.loads(config_file.read_text(encoding='utf-8'))
            self.key_razor = tuple(data.get('key_razor', self.key_razor))
            self.key_deselect_all = tuple(data.get('key_deselect_all', self.key_deselect_all))
            self.key_active_timeline = tuple(data.get('key_active_timeline', self.key_active_timeline))

    def razor(self):
        import pyautogui
        pyautogui.hotkey(*self.key_razor)

    def deselect_all(self):
        import pyautogui
        pyautogui.hotkey(*self.key_deselect_all)

    def active_timeline_panel(self):
        import pyautogui
        pyautogui.hotkey(*self.key_active_timeline)


# ─── Track locking context manager ──────────────────────────────────────

class LockOtherTrack:
    TRACK_TYPES = ('video', 'audio', 'subtitle')

    def __init__(self, timeline, index, track_type='video', enable=True):
        self.timeline = timeline
        self.index = index
        self.track_type = track_type
        self.enable = enable
        self._saved = {tt: {} for tt in self.TRACK_TYPES}

    def __enter__(self):
        if self.enable:
            for tt in self.TRACK_TYPES:
                for i in range(1, self.timeline.GetTrackCount(tt) + 1):
                    self._saved[tt][i] = self.timeline.GetIsTrackLocked(tt, i)
                    should_unlock = (i == self.index and tt == self.track_type)
                    self.timeline.SetTrackLock(tt, i, not should_unlock)
        return self

    def __exit__(self, *args):
        if self.enable:
            for tt in self.TRACK_TYPES:
                for i, locked in self._saved[tt].items():
                    self.timeline.SetTrackLock(tt, i, locked)


# ─── Config ──────────────────────────────────────────────────────────────

@dataclasses.dataclass
class Config:
    wait_time: float = 0.01
    color: str = 'Blue'
    use_auto_lock: bool = True
    lang: str = ''

    def save(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(dataclasses.asdict(self), indent=2, ensure_ascii=False),
            encoding='utf-8',
        )

    def load(self, path: Path):
        if path.is_file():
            data = json.loads(path.read_text(encoding='utf-8'))
            for k, v in data.items():
                if hasattr(self, k):
                    setattr(self, k, v)


# ─── Dark theme ──────────────────────────────────────────────────────────

def dark_palette():
    text = QColor(210, 210, 210)
    base = QColor(40, 40, 46)
    p = QPalette()
    p.setColor(QPalette.Window, base)
    p.setColor(QPalette.WindowText, text)
    p.setColor(QPalette.Base, QColor(23, 24, 26))
    p.setColor(QPalette.AlternateBase, base)
    p.setColor(QPalette.ToolTipBase, QColor(0, 0, 0))
    p.setColor(QPalette.ToolTipText, text)
    p.setColor(QPalette.Text, text)
    p.setColor(QPalette.Button, base)
    p.setColor(QPalette.ButtonText, text)
    p.setColor(QPalette.BrightText, Qt.red)
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(140, 140, 140))
    p.setColor(QPalette.Disabled, QPalette.WindowText, QColor(140, 140, 140))
    p.setColor(QPalette.Disabled, QPalette.Text, QColor(190, 190, 190))
    p.setColor(QPalette.Highlight, QColor(10, 100, 180))
    p.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
    return p


STYLESHEET = """
* {font: 14px "Consolas";}
QMenu {font: 12px "Arial";}
QMenu {background-color: #2b2b2b;}
QMenu::item:disabled {color: #606060;}
QMenu::item:selected {background-color: #0a64b4;}
"""

BTN_CONVERT = 'background-color: #2f5d50; color: #fff;'
BTN_UPDATE = 'background-color: #274a78; color: #fff;'


# ─── Main Window ─────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self, fusion=None):
        super().__init__()
        self.fusion = fusion
        self.config_file = CONFIG_DIR / 'config.json'
        self.cfg = Config()
        self.cfg.load(self.config_file)

        # resolve language
        if self.cfg.lang:
            try:
                self.lang = Lang(self.cfg.lang)
            except ValueError:
                self.lang = Lang.detect()
        else:
            self.lang = Lang.detect()

        self.setWindowTitle(APP_NAME)
        self.setWindowFlags(Qt.Window | Qt.WindowCloseButtonHint | Qt.WindowStaysOnTopHint)
        self.resize(240, 320)

        self._build_ui()
        self._load_config_to_ui()
        self.update_track()

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        # --- Language selector ---
        lang_layout = QHBoxLayout()
        lang_label = QLabel('Language:')
        self.lang_combo = QComboBox()
        self.lang_combo.addItems(['English', '中文', '日本語'])
        lang_map = {Lang.EN: 0, Lang.ZH: 1, Lang.JA: 2}
        self.lang_combo.setCurrentIndex(lang_map.get(self.lang, 0))
        self.lang_combo.currentIndexChanged.connect(self._on_lang_changed)
        lang_layout.addWidget(lang_label)
        lang_layout.addWidget(self.lang_combo)
        layout.addLayout(lang_layout)

        # --- Settings group ---
        self.setting_group = QGroupBox(t('setting', self.lang))
        setting_layout = QVBoxLayout(self.setting_group)
        form = QFormLayout()

        self.wait_label = QLabel(t('wait_time', self.lang))
        self.wait_spin = QDoubleSpinBox()
        self.wait_spin.setMaximum(999.99)
        self.wait_spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        form.addRow(self.wait_label, self.wait_spin)

        self.color_label = QLabel(t('clip_color', self.lang))
        self.color_combo = QComboBox()
        self.color_combo.setModel(QStringListModel(COLOR_LIST))
        form.addRow(self.color_label, self.color_combo)

        setting_layout.addLayout(form)

        self.auto_lock_check = QCheckBox(t('auto_lock', self.lang))
        setting_layout.addWidget(self.auto_lock_check)

        layout.addWidget(self.setting_group)

        # --- Track group ---
        self.track_group = QGroupBox(t('track', self.lang))
        track_layout = QVBoxLayout(self.track_group)
        track_inner = QHBoxLayout()
        track_form = QFormLayout()

        self.subtitle_label = QLabel(t('subtitle', self.lang))
        self.subtitle_combo = QComboBox()
        self.subtitle_combo.setModel(QStringListModel())
        track_form.addRow(self.subtitle_label, self.subtitle_combo)

        self.video_label = QLabel(t('video', self.lang))
        self.video_combo = QComboBox()
        self.video_combo.setModel(QStringListModel())
        track_form.addRow(self.video_label, self.video_combo)

        track_inner.addLayout(track_form, 1)

        self.update_btn = QPushButton(t('update', self.lang))
        self.update_btn.setMinimumSize(50, 30)
        self.update_btn.setStyleSheet(BTN_UPDATE)
        self.update_btn.setToolTip(t('update_tip', self.lang))
        self.update_btn.clicked.connect(self.update_track)
        track_inner.addWidget(self.update_btn)

        track_layout.addLayout(track_inner)
        layout.addWidget(self.track_group)

        # --- Spacer ---
        layout.addItem(QSpacerItem(20, 0, QSizePolicy.Minimum, QSizePolicy.Expanding))

        # --- Buttons ---
        btn_layout = QHBoxLayout()

        self.convert_btn = QPushButton(t('convert', self.lang))
        self.convert_btn.setMinimumSize(50, 30)
        self.convert_btn.setStyleSheet(BTN_CONVERT)
        self.convert_btn.setToolTip(t('convert_tip', self.lang))
        self.convert_btn.clicked.connect(self.convert)
        btn_layout.addWidget(self.convert_btn)

        btn_layout.addItem(QSpacerItem(40, 20, QSizePolicy.Expanding, QSizePolicy.Minimum))

        self.close_btn = QPushButton(t('close', self.lang))
        self.close_btn.setMinimumSize(50, 30)
        self.close_btn.setToolTip(t('close_tip', self.lang))
        self.close_btn.clicked.connect(self.close)
        btn_layout.addWidget(self.close_btn)

        layout.addLayout(btn_layout)
        self.close_btn.setFocus()

    def _on_lang_changed(self, index):
        lang_map = {0: Lang.EN, 1: Lang.ZH, 2: Lang.JA}
        self.lang = lang_map.get(index, Lang.EN)
        self._retranslate()

    def _retranslate(self):
        self.setting_group.setTitle(t('setting', self.lang))
        self.wait_label.setText(t('wait_time', self.lang))
        self.color_label.setText(t('clip_color', self.lang))
        self.auto_lock_check.setText(t('auto_lock', self.lang))
        self.track_group.setTitle(t('track', self.lang))
        self.subtitle_label.setText(t('subtitle', self.lang))
        self.video_label.setText(t('video', self.lang))
        self.update_btn.setText(t('update', self.lang))
        self.update_btn.setToolTip(t('update_tip', self.lang))
        self.convert_btn.setText(t('convert', self.lang))
        self.convert_btn.setToolTip(t('convert_tip', self.lang))
        self.close_btn.setText(t('close', self.lang))
        self.close_btn.setToolTip(t('close_tip', self.lang))

    def _msg(self, key: str):
        print(t(key, self.lang))

    def _load_config_to_ui(self):
        self.wait_spin.setValue(self.cfg.wait_time)
        self.color_combo.setCurrentText(self.cfg.color)
        self.auto_lock_check.setChecked(self.cfg.use_auto_lock)

    def _save_config(self):
        self.cfg.wait_time = self.wait_spin.value()
        self.cfg.color = self.color_combo.currentText()
        self.cfg.use_auto_lock = self.auto_lock_check.isChecked()
        self.cfg.lang = self.lang.value
        self.cfg.save(self.config_file)

    def _get_resolve_context(self):
        """Returns (resolve, project, timeline) or prints error and returns None."""
        resolve = self.fusion.GetResolve()
        page = resolve.GetCurrentPage()
        if page not in ('edit', 'cut'):
            return None

        pm = resolve.GetProjectManager()
        project = pm.GetCurrentProject()
        if project is None:
            self._msg('no_project')
            return None

        timeline = project.GetCurrentTimeline()
        if timeline is None:
            self._msg('no_timeline')
            return None

        return resolve, project, timeline

    def get_text_plus(self, item):
        if item.GetFusionCompCount() == 0:
            self._msg('no_comp')
            return None
        comp = item.GetFusionCompByIndex(1)
        lst = comp.GetToolList(False, 'TextPlus')
        if not lst.get(1):
            self._msg('no_textplus')
            return None
        return lst[1]

    def update_track(self):
        ctx = self._get_resolve_context()
        if ctx is None:
            return
        _, _, timeline = ctx

        v_model: QStringListModel = self.video_combo.model()
        s_model: QStringListModel = self.subtitle_combo.model()
        v_model.setStringList(get_track_names(timeline, 'video'))
        s_model.setStringList(get_track_names(timeline, 'subtitle'))

    def convert(self):
        ctx = self._get_resolve_context()
        if ctx is None:
            return
        resolve, project, timeline = ctx

        v_index = track_name2index(timeline, 'video', self.video_combo.currentText())
        s_index = track_name2index(timeline, 'subtitle', self.subtitle_combo.currentText())

        if v_index == 0 or s_index == 0:
            self._msg('no_track')
            return

        v_item = get_video_item(timeline, v_index)
        if v_item is None:
            self._msg('no_video')
            return

        v_sf = v_item.GetStart()
        v_ef = v_item.GetEnd()

        subtitle_items = [
            item for item in timeline.GetItemListInTrack('subtitle', s_index)
            if item.GetStart() < v_ef and v_sf < item.GetEnd()
        ]

        w = get_resolve_window(project.GetName())
        if w is None and not IS_MAC:
            self._msg('no_window')
            return

        # clear existing text
        node = self.get_text_plus(v_item)
        if node is None:
            return
        node.StyledText = ''

        wait = self.wait_spin.value()
        color = self.color_combo.currentText()
        use_lock = self.auto_lock_check.isChecked()

        with LockOtherTrack(timeline, v_index, track_type='video', enable=use_lock):
            sc = Shortcut()

            for item in subtitle_items:
                sf = max(item.GetStart(), v_sf)
                ef = min(item.GetEnd(), v_ef)
                cf = int((sf + ef) / 2)
                text = item.GetName()

                # split at subtitle boundaries
                activate_window(w)
                sc.active_timeline_panel()
                sc.deselect_all()
                for n in [sf, ef]:
                    timeline.SetCurrentTimecode(str(n))
                    activate_window(w)
                    sc.razor()
                    time.sleep(wait)

                # set text
                timeline.SetCurrentTimecode(str(cf))
                time.sleep(wait / 2)
                for clip in timeline.GetItemListInTrack('video', v_index):
                    if clip.GetStart() < cf < clip.GetEnd():
                        tool = self.get_text_plus(clip)
                        if tool is None:
                            break
                        tool.StyledText = text
                        tool.Comments = ''
                        clip.SetClipColor(color)
                        break

        # delete empty clips
        del_list = []
        for clip in timeline.GetItemListInTrack('video', v_index):
            if clip.GetStart() < v_ef and v_sf < clip.GetEnd():
                tool = self.get_text_plus(clip)
                if tool is None:
                    continue
                if tool.GetInput('StyledText', 0) == '':
                    del_list.append(clip)
        if del_list:
            timeline.DeleteClips(del_list, False)

        self._msg('done')

    def closeEvent(self, event):
        self._save_config()
        super().closeEvent(event)


# ─── Entry point ─────────────────────────────────────────────────────────

def run(fusion=None):
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setPalette(dark_palette())
    app.setStyleSheet(STYLESHEET)
    window = MainWindow(fusion=fusion)
    window.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    print(f'{APP_NAME} — standalone mode (no Resolve connection)')
    print('To use: launch from Resolve via Workspace → Scripts → Edit')
    run()
