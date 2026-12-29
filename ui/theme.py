"""Dark theme colours and stylesheet."""

ACCENT = "#6c8cff"
MUTED = "#8b91a3"
TEXT = "#e8eaf0"

STYLESHEET = f"""
QWidget {{ color: {TEXT}; }}
QMainWindow, #page {{ background: #111318; }}
QScrollArea {{ border: none; background: #111318; }}

#sidebar {{ background: #171a21; border-right: 1px solid #242833; }}
#brand {{ font-size: 16px; font-weight: 700; }}
#version, #muted {{ color: {MUTED}; }}

#nav {{
    background: transparent; border: none; border-radius: 10px;
    padding: 11px 14px; text-align: left; color: {MUTED}; font-weight: 600;
}}
#nav:hover {{ background: #1f232c; color: {TEXT}; }}
#nav:checked {{ background: #252b3d; color: {TEXT}; }}

#title {{ font-size: 24px; font-weight: 700; }}
#card {{ background: #191c24; border: 1px solid #262a36; border-radius: 14px; }}
#heading {{ font-size: 14px; font-weight: 600; }}

QLineEdit, QComboBox {{
    background: #12141a; border: 1px solid #2d3240; border-radius: 10px;
    padding: 9px 12px; min-height: 20px;
}}
QLineEdit:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox {{ combobox-popup: 0; padding-right: 36px; }}
QComboBox:hover {{ background: #1b1f29; border-color: #3d455c; }}
QComboBox:on {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 0; }}
QComboBox::down-arrow {{ image: none; width: 0; }}
QComboBox QAbstractItemView {{
    background: #1b1e27; border: 1px solid #343a4c; border-radius: 10px;
    padding: 5px; outline: 0;
}}
QComboBox QAbstractItemView::item {{
    min-height: 32px; padding: 0 9px; border-radius: 7px;
}}
QComboBox QAbstractItemView::item:selected {{ background: #2b3350; color: {TEXT}; }}

QProgressBar {{ background: #12141a; border: none; border-radius: 2px; max-height: 4px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 2px; }}
QListWidget {{ background: #12141a; border: 1px solid #2d3240; border-radius: 10px; padding: 6px; }}
QListWidget::item {{ padding: 6px; }}
QListWidget::indicator {{ width: 13px; height: 13px; border: 2px solid #4a5268; border-radius: 4px; }}
QListWidget::indicator:checked {{ background: {ACCENT}; border-color: #b7c5ff; }}
#thumbnail {{ background: #12141a; border-radius: 10px; color: {MUTED}; }}
#error {{ color: #ff8a8a; }}

#popup {{ background: #191c24; border: 2px solid {ACCENT}; border-radius: 14px; }}
QPushButton#close {{ background: transparent; border: none; color: {MUTED}; padding: 2px 6px; }}
QPushButton#close:hover {{ color: {TEXT}; }}
QMenu {{ background: #1b1e27; border: 1px solid #343a4c; padding: 5px; }}
QMenu::item {{ padding: 7px 22px; }}
QMenu::item:selected {{ background: #2b3350; }}
#toast {{
    background: #252b3d; border: 1px solid {ACCENT}; border-radius: 10px;
    padding: 12px 18px; font-weight: 600;
}}
QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{
    width: 14px; height: 14px; border: 2px solid #4a5268; border-radius: 5px; background: #12141a;
}}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: #b7c5ff; }}

QPushButton#primary, QPushButton#secondary {{
    border-radius: 10px; padding: 10px 20px; font-weight: 600;
}}
QPushButton#primary {{ background: {ACCENT}; color: #0d0f14; border: none; }}
QPushButton#primary:hover {{ background: #829dff; }}
QPushButton#primary:disabled {{ background: #2b3046; color: #666d83; }}
QPushButton#secondary {{ background: #232734; border: 1px solid #2d3240; }}
QPushButton#secondary:hover {{ background: #2b3040; }}
"""
