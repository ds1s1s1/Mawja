"""Main window of DS1 Router Lock."""

import io
import sys

# Windowed builds (pythonw, the PyInstaller exe) have no stdout/stderr, and a few
# libraries write to them anyway. Give them somewhere harmless to go.
if sys.stdout is None:
    sys.stdout = io.StringIO()
if sys.stderr is None:
    sys.stderr = io.StringIO()

import codecs
import ctypes
import os
import re
import socket
import subprocess
import threading
import time
import tkinter.messagebox as msgbox
import traceback
import webbrowser

import customtkinter as ctk
import requests
import speedtest
from huawei_lte_api.Client import Client
from huawei_lte_api.Connection import Connection

try:
    import winsound
except ImportError:
    winsound = None

from . import __version__
from .constants import (
    ANTENNA_MODES, APP_NAME, BAND_PRESETS, COLOR_ACCENT, COLOR_ACCENT_HOVER, COLOR_BG, COLOR_CARD,
    COLOR_CARD_ALT, COLOR_DANGER, COLOR_SUCCESS, COLOR_SUCCESS_HOVER, COLOR_TEXT_MAIN, COLOR_TEXT_MUTED,
    COLOR_WARN, DNS_PRESETS, INDIVIDUAL_4G_BANDS, INDIVIDUAL_5G_BANDS, ISSUES_URL, NETWORK_MODES,
    PING_SERVERS, RADAR_SCAN_BANDS, REPO_URL, ROUTER_MODELS,
)
from .i18n import LANGUAGES, get_language, set_language, system_language, tr, tr_noop
from .routers.tplink import TPLinkController
from .routers.zte import ZTEController
from .signal_utils import band_mask, describe_tower, local_ip_towards, parse_db_num
from .storage import load_profiles, load_settings, save_profiles, save_settings

# Huawei API errors that mean the session expired and we have to log in again
SESSION_ERRORS = ('100003', '125002', '125003')

# What Huawei/Brovi firmwares report when no band lock is set
HUAWEI_AUTO_MASKS = ('7A0080800D5', '7FFFFFFFFFFFFFFF')

# "time=23ms" in the ping output of the usual Windows display languages
PING_TIME_RE = re.compile(r'(?:time|tiempo|temps|zeit|tempo|tijd|czas|süre|время|الوقت)\s*[=<]\s*(\d+)',
                          re.IGNORECASE)


def _console_encoding():
    """ping.exe writes in the OEM code page, not UTF-8."""
    try:
        name = f'cp{ctypes.windll.kernel32.GetOEMCP()}'
        codecs.lookup(name)
        return name
    except (AttributeError, LookupError, OSError):
        return 'utf-8'


CONSOLE_ENCODING = _console_encoding()


def resource_path(*parts):
    """Path to a bundled file, both when running from source and from the exe."""
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, *parts)


def restart_app():
    if getattr(sys, 'frozen', False):
        subprocess.Popen([sys.executable] + sys.argv[1:])
    else:
        project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        subprocess.Popen([sys.executable, '-m', 'ds1_router_lock'], cwd=project_dir)


class RouterLockApp(ctk.CTk):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('ds1.routerlock')
            self.iconbitmap(resource_path('assets', 'icon.ico'))
        except Exception:
            pass

        self.title(f'{APP_NAME} {__version__}')
        self.geometry('1150x860')
        self.minsize(1040, 740)
        self.configure(fg_color=COLOR_BG)
        self.bind_all('<Control-KeyPress>', self._handle_global_ctrl_shortcuts)

        # Huawei/Brovi session (huawei-lte-api); the other families have their own controller
        self.connection = None
        self.client = None
        self.zte_client = None
        self.tplink_client = None
        self.active_engine = None  # 'huawei', 'zte' or 'tplink' once connected
        self.active_model = None
        self.is_running_task = False
        self.api_lock = threading.Lock()

        self.saved_ip = '192.168.1.1'
        self.saved_pwd = ''
        self.profiles_db = load_profiles()

        self.auto_reattach_active = True
        self.force_ca_active = True
        self.band_guard_active = True
        self.ping_watchdog_active = False
        self.nr5g_guard_active = False
        self.alignment_active = False
        self.alignment_sound_on = True
        self.auto_pin_active = False
        self.saved_sim_pin = ''

        self.peak_rsrp = -140
        self.peak_sinr = -30
        self.advisor_action = None

        # Last band lock we applied, so the band guard can put it back
        self.locked_hex_target = 'AUTO'
        self.locked_mode_target = '00'
        self.locked_nr_list = []

        self.chk_4g_vars = {}
        self.chk_5g_vars = {}

        self.build_main_ui()

    def _handle_global_ctrl_shortcuts(self, event):
        # Ctrl+V and Ctrl+A do nothing in Tk entries while a non-Latin keyboard
        # layout (Arabic, for example) is active, so match them by key code.
        widget = event.widget
        if not isinstance(widget, (ctk.CTkEntry, ctk.CTkTextbox)) and not hasattr(widget, 'insert'):
            return None
        if event.keycode == 86 and getattr(event, 'keysym', '').lower() != 'v':
            try:
                clip = self.clipboard_get()
                try:
                    widget.delete('sel.first', 'sel.last')
                except Exception:
                    pass
                widget.insert('insert', clip)
                return 'break'
            except Exception:
                pass
        elif event.keycode == 65 and getattr(event, 'keysym', '').lower() != 'a':
            try:
                widget.select_range(0, 'end')
                return 'break'
            except Exception:
                pass
        return None

    def ui_call(self, func, *args, **kwargs):
        """Run func on the Tk thread."""
        try:
            self.after(0, lambda: func(*args, **kwargs))
        except Exception:
            pass

    def ui_get(self, getter, default=None, timeout=1.5):
        """Read a widget value from a worker thread by asking the Tk thread for it."""
        box = {}
        done = threading.Event()

        def _run():
            try:
                box['v'] = getter()
            except Exception:
                box['v'] = default
            finally:
                done.set()

        try:
            self.after(0, _run)
        except Exception:
            return default
        return box.get('v', default) if done.wait(timeout) else default

    def log(self, text):
        def _append():
            try:
                self.log_box.insert('end', f"[{time.strftime('%H:%M:%S')}] {text}\n")
                self.log_box.see('end')
            except Exception:
                pass
        try:
            self.after(0, _append)
        except Exception:
            pass

    # ------------------------------------------------------------------ profiles

    def on_profile_selected(self, profile_name):
        prof = self.profiles_db.get(profile_name)
        if not prof:
            return
        model = prof.get('model', 'TP-Link Archer NX600 (5G)')
        if model in ROUTER_MODELS:
            self.model_combo.set(model)
        self.ip_entry.delete(0, 'end')
        self.ip_entry.insert(0, prof.get('ip', '192.168.1.1'))
        self.pass_entry.delete(0, 'end')
        self.pass_entry.insert(0, prof.get('password', ''))
        # The SIM widgets don't exist yet when this runs during startup
        self.saved_sim_pin = prof.get('sim_pin', '') or ''
        self.auto_pin_active = bool(prof.get('auto_pin', False))
        if hasattr(self, 'pin_entry'):
            self.pin_entry.delete(0, 'end')
            if self.saved_sim_pin:
                self.pin_entry.insert(0, self.saved_sim_pin)
        if hasattr(self, 'auto_pin_switch'):
            if self.auto_pin_active:
                self.auto_pin_switch.select()
            else:
                self.auto_pin_switch.deselect()

    def _current_profile_fields(self):
        return {
            'model': self.model_combo.get(),
            'ip': self.ip_entry.get().strip(),
            'password': self.pass_entry.get().strip(),
            'sim_pin': self.saved_sim_pin,
            'auto_pin': self.auto_pin_active,
        }

    def save_current_profile_dialog(self):
        dialog = ctk.CTkInputDialog(text=tr('Name for this router profile:'), title=tr('Save router profile'))
        name = (dialog.get_input() or '').strip()
        if not name:
            return
        self.profiles_db[name] = self._current_profile_fields()
        save_profiles(self.profiles_db)
        self.profile_combo.configure(values=list(self.profiles_db.keys()))
        self.profile_combo.set(name)
        self.log(tr('Profile saved: {name}', name=name))

    def auto_save_active_profile(self):
        """Store the current fields in the selected profile. Safe to call from any thread."""
        self.ui_call(self._save_active_profile)

    def _save_active_profile(self):
        name = self.profile_combo.get() or 'TP-Link NX600'
        self.profiles_db[name] = self._current_profile_fields()
        save_profiles(self.profiles_db)
        self.profile_combo.configure(values=list(self.profiles_db.keys()))

    def delete_selected_profile(self):
        current = self.profile_combo.get()
        if current in self.profiles_db and len(self.profiles_db) > 1:
            del self.profiles_db[current]
            save_profiles(self.profiles_db)
            names = list(self.profiles_db.keys())
            self.profile_combo.configure(values=names)
            self.profile_combo.set(names[0])
            self.on_profile_selected(names[0])

    def on_model_selected(self, choice):
        default_ip = ROUTER_MODELS.get(choice, {}).get('default_ip')
        if default_ip:
            self.ip_entry.delete(0, 'end')
            self.ip_entry.insert(0, default_ip)

    def on_language_selected(self, name):
        code = next((c for c, n in LANGUAGES.items() if n == name), 'en')
        if code == get_language():
            return
        if not msgbox.askyesno(tr('Language'), tr('The app will restart to switch the language. Continue?')):
            self.lang_menu.set(LANGUAGES[get_language()])
            return
        self.settings['language'] = code
        save_settings(self.settings)
        restart_app()
        self.destroy()

    # ------------------------------------------------------------------ layout

    def build_main_ui(self):
        bold = ('Segoe UI', 12, 'bold')
        top_bar = ctk.CTkFrame(self, corner_radius=12, fg_color=COLOR_CARD)
        top_bar.pack(pady=(8, 4), padx=14, fill='x')

        # Row 1: saved profiles and language. Row 2: the connection itself.
        # Widgets on the right are packed first so a narrow window can't push them out.
        row1 = ctk.CTkFrame(top_bar, fg_color='transparent')
        row1.pack(fill='x', padx=12, pady=(6, 2))
        row2 = ctk.CTkFrame(top_bar, fg_color='transparent')
        row2.pack(fill='x', padx=12, pady=(2, 6))

        self.lang_menu = ctk.CTkOptionMenu(row1, values=list(LANGUAGES.values()), width=110, height=26,
                                           font=('Segoe UI', 11, 'bold'), fg_color=COLOR_CARD_ALT,
                                           button_color=COLOR_CARD_ALT, button_hover_color=COLOR_ACCENT,
                                           command=self.on_language_selected)
        self.lang_menu.set(LANGUAGES[get_language()])
        self.lang_menu.pack(side='right', padx=(4, 2))
        ctk.CTkLabel(row1, text=tr('Language') + ':', font=bold, text_color=COLOR_TEXT_MUTED).pack(side='right', padx=4)

        ctk.CTkLabel(row1, text=tr('Profile:'), font=bold, text_color=COLOR_TEXT_MUTED).pack(side='left', padx=(2, 4))
        self.profile_combo = ctk.CTkComboBox(row1, values=list(self.profiles_db.keys()), width=200,
                                             font=('Segoe UI', 12), command=self.on_profile_selected)
        self.profile_combo.pack(side='left', padx=2)
        ctk.CTkButton(row1, text=tr('Save'), width=50, height=28, font=bold, fg_color=COLOR_CARD_ALT,
                      hover_color=COLOR_ACCENT, command=self.save_current_profile_dialog).pack(side='left', padx=2)
        ctk.CTkButton(row1, text=tr('Delete'), width=45, height=28, font=bold, fg_color=COLOR_CARD_ALT,
                      hover_color=COLOR_DANGER, command=self.delete_selected_profile).pack(side='left', padx=2)

        self.status_lbl = ctk.CTkLabel(row2, text=tr('Not connected ●'), text_color=COLOR_DANGER, font=bold)
        self.status_lbl.pack(side='right', padx=4)

        ctk.CTkLabel(row2, text=tr('Model:'), font=bold, text_color=COLOR_TEXT_MUTED).pack(side='left', padx=(2, 3))
        self.model_combo = ctk.CTkComboBox(row2, values=list(ROUTER_MODELS.keys()), width=230,
                                           font=('Segoe UI', 12), command=self.on_model_selected)
        self.model_combo.pack(side='left', padx=2)

        ctk.CTkLabel(row2, text='IP:', font=bold, text_color=COLOR_TEXT_MUTED).pack(side='left', padx=(6, 2))
        self.ip_entry = ctk.CTkEntry(row2, width=105, font=('Consolas', 12, 'bold'), justify='center')
        self.ip_entry.insert(0, '192.168.1.1')
        self.ip_entry.pack(side='left', padx=2)

        ctk.CTkLabel(row2, text=tr('Password:'), font=bold, text_color=COLOR_TEXT_MUTED).pack(side='left', padx=(6, 2))
        self.pass_entry = ctk.CTkEntry(row2, width=130, font=('Consolas', 12, 'bold'), placeholder_text=tr('Password'))
        self.pass_entry.pack(side='left', padx=2)

        ctk.CTkButton(row2, text=tr('Paste'), width=45, height=28, fg_color=COLOR_CARD_ALT, hover_color=COLOR_ACCENT,
                      font=('Segoe UI', 11, 'bold'), command=self._paste_password_btn).pack(side='left', padx=2)
        ctk.CTkButton(row2, text=tr('Connect'), width=105, height=30, fg_color=COLOR_ACCENT,
                      hover_color=COLOR_ACCENT_HOVER, font=bold, command=self.connect_router).pack(side='left', padx=5)
        ctk.CTkButton(row2, text=tr('Reboot'), width=80, height=30, fg_color='#334155', hover_color=COLOR_WARN,
                      font=bold, command=self.reboot_router).pack(side='left', padx=2)

        self.on_profile_selected(list(self.profiles_db.keys())[0])

        cards_row = ctk.CTkFrame(self, fg_color='transparent')
        cards_row.pack(pady=4, padx=14, fill='x')
        for i in range(4):
            cards_row.grid_columnconfigure(i, weight=1, uniform='card')

        card_title = ('Segoe UI', 11, 'bold')
        c1 = ctk.CTkFrame(cards_row, corner_radius=10, fg_color=COLOR_CARD)
        c1.grid(row=0, column=0, padx=(0, 4), sticky='nsew')
        ctk.CTkLabel(c1, text=tr('Active bands and CA'), font=card_title, text_color=COLOR_TEXT_MUTED).pack(anchor='w', padx=12, pady=(6, 0))
        self.lbl_bands = ctk.CTkLabel(c1, text='--', font=('Consolas', 13, 'bold'), text_color=COLOR_SUCCESS)
        self.lbl_bands.pack(anchor='w', padx=12, pady=(2, 2))
        self.lbl_hex = ctk.CTkLabel(c1, text=tr('Current lock: all bands (auto)'), font=('Segoe UI', 11), text_color=COLOR_TEXT_MUTED)
        self.lbl_hex.pack(anchor='w', padx=12, pady=(0, 6))

        c2 = ctk.CTkFrame(cards_row, corner_radius=10, fg_color=COLOR_CARD)
        c2.grid(row=0, column=1, padx=4, sticky='nsew')
        ctk.CTkLabel(c2, text=tr('Signal strength and quality'), font=card_title, text_color=COLOR_TEXT_MUTED).pack(anchor='w', padx=12, pady=(6, 0))
        self.lbl_4g = ctk.CTkLabel(c2, text='4G RSRP: -- | SINR: -- | RSRQ: --', font=('Consolas', 12, 'bold'), text_color=COLOR_TEXT_MAIN)
        self.lbl_4g.pack(anchor='w', padx=12, pady=(2, 2))
        self.lbl_5g = ctk.CTkLabel(c2, text='5G NR: -- | SINR: --', font=('Consolas', 12, 'bold'), text_color='#38bdf8')
        self.lbl_5g.pack(anchor='w', padx=12, pady=(0, 6))

        c3 = ctk.CTkFrame(cards_row, corner_radius=10, fg_color=COLOR_CARD)
        c3.grid(row=0, column=2, padx=4, sticky='nsew')
        ctk.CTkLabel(c3, text=tr('Cell and congestion'), font=card_title, text_color=COLOR_TEXT_MUTED).pack(anchor='w', padx=12, pady=(6, 0))
        self.lbl_cell = ctk.CTkLabel(c3, text='Cell: -- | PCI: -- | EARFCN: --', font=('Consolas', 12, 'bold'), text_color=COLOR_TEXT_MAIN)
        self.lbl_cell.pack(anchor='w', padx=12, pady=(2, 2))
        self.lbl_congestion = ctk.CTkLabel(c3, text=tr('Waiting for tower data...'), font=card_title, text_color=COLOR_TEXT_MUTED)
        self.lbl_congestion.pack(anchor='w', padx=12, pady=(0, 6))

        c4 = ctk.CTkFrame(cards_row, corner_radius=10, fg_color=COLOR_CARD)
        c4.grid(row=0, column=3, padx=(4, 0), sticky='nsew')
        ctk.CTkLabel(c4, text=tr('Line quality'), font=card_title, text_color=COLOR_TEXT_MUTED).pack(anchor='w', padx=12, pady=(6, 0))
        self.lbl_quality = ctk.CTkLabel(c4, text=tr('Waiting for the router...'), font=bold, text_color=COLOR_TEXT_MUTED)
        self.lbl_quality.pack(anchor='w', padx=12, pady=(2, 4))
        q_btns = ctk.CTkFrame(c4, fg_color='transparent')
        q_btns.pack(fill='x', padx=8, pady=(0, 6))
        ctk.CTkButton(q_btns, text=tr('Refresh'), width=85, height=24, fg_color=COLOR_CARD_ALT, hover_color=COLOR_ACCENT,
                      font=card_title, command=self.refresh_signal).pack(side='left', expand=True, fill='x', padx=(0, 3))
        ctk.CTkButton(q_btns, text=tr('Reconnect'), width=85, height=24, fg_color='#0f766e', hover_color='#115e59',
                      font=card_title, command=self.manual_flush_and_reattach).pack(side='left', expand=True, fill='x', padx=(3, 0))

        self.tabs = ctk.CTkTabview(
            self, height=380, corner_radius=12, fg_color=COLOR_CARD,
            segmented_button_fg_color=COLOR_BG,
            segmented_button_selected_color=COLOR_ACCENT,
            segmented_button_selected_hover_color=COLOR_ACCENT_HOVER,
        )
        self.tabs.pack(pady=4, padx=14, fill='x')

        self.tab_bands = self.tabs.add(tr('Bands & CA'))
        self.tab_sector = self.tabs.add(tr('Tower scan & cell lock'))
        self.tab_speed = self.tabs.add(tr('Speed test'))
        self.tab_guards = self.tabs.add(tr('Guards & antenna'))
        self.tab_gaming = self.tabs.add(tr('Gaming, SIM & SMS'))
        self.tab_help = self.tabs.add(tr('Help'))
        try:
            self.tabs._segmented_button.configure(font=bold)
        except Exception:
            pass

        self._build_tab_bands()
        self._build_tab_sector()
        self._build_tab_speed()
        self._build_tab_guards()
        self._build_tab_gaming()
        self._build_tab_help()

        threading.Thread(target=self._ca_keepalive_worker, daemon=True).start()
        self.start_watchdogs_thread()

        log_frame = ctk.CTkFrame(self, corner_radius=12, fg_color=COLOR_CARD)
        log_frame.pack(pady=(4, 10), padx=14, fill='both', expand=True)

        log_header = ctk.CTkFrame(log_frame, fg_color='transparent')
        log_header.pack(fill='x', padx=12, pady=(6, 2))
        ctk.CTkLabel(log_header, text=tr('Activity log'), font=bold, text_color=COLOR_TEXT_MUTED).pack(side='left')
        ctk.CTkButton(log_header, text=tr('Clear log'), width=85, height=22, fg_color=COLOR_CARD_ALT, font=card_title,
                      command=lambda: self.log_box.delete('1.0', 'end')).pack(side='right')

        self.log_box = ctk.CTkTextbox(log_frame, font=('Consolas', 12), fg_color='#090d16', text_color='#e2e8f0',
                                      activate_scrollbars=True, wrap='word')
        self.log_box.pack(padx=12, pady=(2, 8), fill='both', expand=True)
        self.log(tr('Ready ({version}). Pick your router model, type its password and press Connect.', version=__version__))
        self.log(tr('Note: DS1 Router Lock has only been tested on Saudi networks. Band presets and results may differ with other carriers.'))

    def _paste_password_btn(self):
        try:
            clip = self.clipboard_get().strip()
            self.pass_entry.delete(0, 'end')
            self.pass_entry.insert(0, clip)
            self.log(tr('Password pasted.'))
        except Exception:
            pass

    # ------------------------------------------------------------------ tabs

    def _build_tab_bands(self):
        bold = ('Segoe UI', 12, 'bold')
        box1 = ctk.CTkFrame(self.tab_bands, corner_radius=10, fg_color=COLOR_CARD_ALT)
        box1.pack(fill='x', padx=8, pady=(6, 6))

        hdr = ctk.CTkFrame(box1, fg_color='transparent')
        hdr.pack(fill='x', padx=12, pady=(8, 4))
        ctk.CTkLabel(hdr, text=tr('Manual band lock: tick the bands you want to combine, then press Lock'),
                     font=('Segoe UI', 13, 'bold'), text_color=COLOR_TEXT_MAIN).pack(side='left')
        ctk.CTkButton(hdr, text=tr('Clear all'), width=110, height=24, font=('Segoe UI', 11, 'bold'), fg_color='#334155',
                      command=self.clear_checkboxes).pack(side='right')

        row_4g = ctk.CTkFrame(box1, fg_color='transparent')
        row_4g.pack(fill='x', padx=12, pady=4)
        ctk.CTkLabel(row_4g, text=tr('4G (LTE):'), font=bold, width=85, anchor='w', text_color=COLOR_SUCCESS).pack(side='left')
        for label, number in INDIVIDUAL_4G_BANDS.items():
            var = ctk.IntVar(value=0)
            self.chk_4g_vars[number] = var
            ctk.CTkCheckBox(row_4g, text=label, variable=var, width=82, checkbox_width=18, checkbox_height=18,
                            font=('Consolas', 11)).pack(side='left', padx=3)

        row_5g = ctk.CTkFrame(box1, fg_color='transparent')
        row_5g.pack(fill='x', padx=12, pady=(4, 10))
        ctk.CTkLabel(row_5g, text=tr('5G (NR):'), font=bold, width=85, anchor='w', text_color='#38bdf8').pack(side='left')
        for label, number in INDIVIDUAL_5G_BANDS.items():
            var = ctk.IntVar(value=0)
            self.chk_5g_vars[number] = var
            ctk.CTkCheckBox(row_5g, text=label, variable=var, width=62, checkbox_width=18, checkbox_height=18,
                            font=('Consolas', 11, 'bold')).pack(side='left', padx=3)
        ctk.CTkButton(row_5g, text=tr('Lock selected bands'), width=210, height=32, fg_color=COLOR_SUCCESS,
                      hover_color=COLOR_SUCCESS_HOVER, font=bold, command=self.lock_custom_checkboxes).pack(side='right', padx=6)

        box2 = ctk.CTkFrame(self.tab_bands, corner_radius=10, fg_color=COLOR_CARD_ALT)
        box2.pack(fill='x', padx=8, pady=6)

        p_row = ctk.CTkFrame(box2, fg_color='transparent')
        p_row.pack(fill='x', padx=12, pady=12)

        ctk.CTkLabel(p_row, text=tr('Preset:'), font=bold).pack(side='left', padx=4)
        self.preset_names = {f'{bands}  —  {tr(desc)}': (bands, mask) for bands, mask, desc in BAND_PRESETS}
        self.band_combo = ctk.CTkComboBox(p_row, values=list(self.preset_names), width=350, font=('Segoe UI', 12))
        self.band_combo.pack(side='left', padx=4)

        ctk.CTkLabel(p_row, text=tr('Network mode:'), font=bold).pack(side='left', padx=(10, 4))
        self.mode_names = {f'{code}  —  {tr(desc)}': code for code, desc in NETWORK_MODES}
        self.mode_combo = ctk.CTkComboBox(p_row, values=list(self.mode_names), width=210, font=('Segoe UI', 12))
        self.mode_combo.pack(side='left', padx=4)

        ctk.CTkButton(p_row, text=tr('Apply preset'), width=170, height=32, fg_color=COLOR_ACCENT,
                      hover_color=COLOR_ACCENT_HOVER, font=bold, command=self.manual_preset_lock).pack(side='left', padx=10)

        sw_row = ctk.CTkFrame(box2, fg_color='transparent')
        sw_row.pack(fill='x', padx=12, pady=(0, 10))

        self.reattach_switch = ctk.CTkSwitch(sw_row, text=tr('Reconnect to the tower after locking (stops speeds getting stuck)'),
                                             font=bold, command=self.toggle_auto_reattach)
        if self.auto_reattach_active:
            self.reattach_switch.select()
        self.reattach_switch.pack(side='left', padx=10)

        self.ca_force_switch = ctk.CTkSwitch(sw_row, text=tr('Keep CA carriers active'), font=bold, command=self.toggle_force_ca)
        if self.force_ca_active:
            self.ca_force_switch.select()
        self.ca_force_switch.pack(side='left', padx=20)

        ca_box = ctk.CTkFrame(self.tab_bands, corner_radius=10, fg_color=COLOR_CARD_ALT)
        ca_box.pack(fill='x', padx=8, pady=6)
        ca_row = ctk.CTkFrame(ca_box, fg_color='transparent')
        ca_row.pack(fill='x', padx=12, pady=10)
        ctk.CTkButton(ca_row, text=tr('Test real CA and pick the best 4G + 5G'), width=330, height=34,
                      fg_color='#7c3aed', hover_color='#6d28d9', font=bold, command=self.run_ca_test).pack(side='left', padx=6)
        self.lbl_ca_result = ctk.CTkLabel(ca_row, text=tr('Checks whether your line really gets CA and locks the best band of each generation'),
                                          font=('Segoe UI', 11, 'bold'), text_color=COLOR_TEXT_MUTED)
        self.lbl_ca_result.pack(side='left', padx=10)

    def run_ca_test(self):
        if self.active_engine != 'tplink':
            self.log(tr('The CA test only works with TP-Link routers for now.'))
            return
        if self.is_running_task:
            return

        def _dbm(value):
            try:
                return int(str(value).replace('dBm', '').replace('dB', '').strip())
            except ValueError:
                return -999

        def _task():
            self.is_running_task = True
            try:
                self.log('=' * 60)
                self.log(tr('Starting the CA test: reading the bands your carrier offers...'))
                with self.api_lock:
                    info = self.tplink_client.get_band_search_info()
                avail_4g = info['avail_4g'] or info['sel_4g']
                sel_5g = info['sel_5g'] or ['77']
                if not avail_4g:
                    self.log(tr('Could not find any available 4G bands. Try again.'))
                    return
                self.log(tr('Available 4G bands: {bands_4g} | 5G: {bands_5g}',
                            bands_4g=', '.join('B' + b for b in avail_4g), bands_5g=', '.join('n' + n for n in sel_5g)))

                # Lock each 4G band on its own and measure how strong it is
                scored = []
                nr_ints = [int(n) for n in sel_5g if str(n).isdigit()]
                for b in avail_4g:
                    if not str(b).isdigit():
                        continue
                    self.log(tr('   Testing B{band}...', band=b))
                    self.apply_band_raw(f'{band_mask([b]):X}', '00', nr_ints, silent=True, allow_reattach=True)
                    time.sleep(5)
                    best_r = -999
                    for _ in range(3):
                        with self.api_lock:
                            cells = self.tplink_client.get_connected_cells()
                        for c in cells:
                            if c['nt'] == 3 and _dbm(c['rsrp']) > best_r:
                                best_r = _dbm(c['rsrp'])
                        if best_r > -999:
                            break
                        time.sleep(1.5)
                    if best_r > -999:
                        scored.append((best_r, b))
                        self.log(f'      B{b} -> RSRP {best_r}dBm')

                if not scored:
                    self.log(tr('None of the 4G bands returned a signal.'))
                    return
                scored.sort(reverse=True)
                # The two strongest bands give 4G CA a chance
                best4 = [band for _, band in scored[:2]]

                combo_name = '+'.join('B' + b for b in best4) + ' + ' + '+'.join('n' + n for n in sel_5g)
                self.log(tr('Locking the best combination: {bands} and measuring CA...', bands=combo_name))
                self.apply_band_raw(f'{band_mask(best4):X}', '00', nr_ints, silent=False, allow_reattach=True)
                time.sleep(6)
                self._trigger_ca_burst()
                time.sleep(2)
                with self.api_lock:
                    cells = self.tplink_client.get_connected_cells()
                n4 = sum(1 for c in cells if c['nt'] == 3)
                n5 = sum(1 for c in cells if c['nt'] == 8)

                ca4 = tr('available ✓') if n4 >= 2 else tr('not available (the tower gives a single 4G carrier)')
                endc = tr('available ✓') if n5 >= 1 else tr('not available right now')
                summary = tr('4G dual CA: {ca4}  |  4G+5G: {endc}', ca4=ca4, endc=endc)
                self.log('-' * 60)
                self.log(tr('Result: active 4G cells={n4}, active 5G cells={n5}', n4=n4, n5=n5))
                self.log(summary)
                self.log(tr('Locked to: {bands}', bands=combo_name))
                self.log('=' * 60)
                color = COLOR_SUCCESS if (n4 >= 2 or n5 >= 1) else COLOR_WARN
                self.ui_call(self.lbl_ca_result.configure, text=summary, text_color=color)
                self.refresh_signal()
            finally:
                self.is_running_task = False

        threading.Thread(target=_task, daemon=True).start()

    def _build_tab_sector(self):
        container = ctk.CTkFrame(self.tab_sector, fg_color='transparent')
        container.pack(fill='both', expand=True, padx=6, pady=4)

        radar_box = ctk.CTkFrame(container, corner_radius=10, fg_color=COLOR_CARD_ALT)
        radar_box.pack(side='left', fill='both', expand=True, padx=(0, 5))

        ctk.CTkLabel(radar_box, text=tr('Tower scan: distance and congestion per band'), font=('Segoe UI', 14, 'bold'),
                     text_color=COLOR_TEXT_MAIN).pack(pady=(12, 4))
        ctk.CTkLabel(radar_box, text=tr('Tries each band available where you are, measures distance and congestion\n'
                                        'and ranks the free, fast bands from best to worst'),
                     font=('Segoe UI', 12), text_color=COLOR_TEXT_MUTED).pack(pady=4)
        ctk.CTkButton(radar_box, text=tr('Scan towers and find uncongested bands'), width=320, height=38,
                      fg_color=COLOR_ACCENT, hover_color=COLOR_ACCENT_HOVER, font=('Segoe UI', 13, 'bold'),
                      command=self.scan_towers).pack(pady=14)
        self.lbl_radar_best = ctk.CTkLabel(radar_box, text=tr('The result shows up here and in the log below'),
                                           font=('Segoe UI', 12, 'bold'), text_color=COLOR_SUCCESS)
        self.lbl_radar_best.pack(pady=6)

        sector_box = ctk.CTkFrame(container, corner_radius=10, fg_color=COLOR_CARD_ALT)
        sector_box.pack(side='right', fill='both', expand=True, padx=(5, 0))

        ctk.CTkLabel(sector_box, text=tr('Cell lock (stop the router hopping between cells)'), font=('Segoe UI', 14, 'bold'),
                     text_color='#38bdf8').pack(pady=(12, 4))
        ctk.CTkLabel(sector_box, text=tr("If the router keeps switching between a busy cell and a fast one,\n"
                                         "lock it to the fast cell's PCI and channel so it stays there"),
                     font=('Segoe UI', 12), text_color=COLOR_TEXT_MUTED).pack(pady=2)

        inp_row = ctk.CTkFrame(sector_box, fg_color='transparent')
        inp_row.pack(pady=10)
        ctk.CTkLabel(inp_row, text='PCI:', font=('Consolas', 12, 'bold')).pack(side='left', padx=4)
        self.pci_entry = ctk.CTkEntry(inp_row, width=90, font=('Consolas', 12), justify='center', placeholder_text='142')
        self.pci_entry.pack(side='left', padx=4)
        ctk.CTkLabel(inp_row, text='EARFCN:', font=('Consolas', 12, 'bold')).pack(side='left', padx=4)
        self.earfcn_entry = ctk.CTkEntry(inp_row, width=110, font=('Consolas', 12), justify='center', placeholder_text='1650')
        self.earfcn_entry.pack(side='left', padx=4)
        ctk.CTkButton(inp_row, text=tr('Use current cell'), width=135, height=28, fg_color='#334155', hover_color=COLOR_ACCENT,
                      font=('Segoe UI', 11, 'bold'), command=self.fill_current_sector_info).pack(side='left', padx=6)

        sec_btns = ctk.CTkFrame(sector_box, fg_color='transparent')
        sec_btns.pack(pady=8)
        ctk.CTkButton(sec_btns, text=tr('Lock to this cell'), width=210, height=34, fg_color=COLOR_SUCCESS,
                      hover_color=COLOR_SUCCESS_HOVER, font=('Segoe UI', 12, 'bold'),
                      command=lambda: self.apply_sector_lock(enable=True)).pack(side='left', padx=5)
        ctk.CTkButton(sec_btns, text=tr('Remove cell lock'), width=155, height=34, fg_color=COLOR_DANGER,
                      font=('Segoe UI', 12, 'bold'), command=lambda: self.apply_sector_lock(enable=False)).pack(side='left', padx=5)

    def _build_tab_speed(self):
        bold = ('Segoe UI', 12, 'bold')
        container = ctk.CTkFrame(self.tab_speed, fg_color='transparent')
        container.pack(fill='both', expand=True, padx=6, pady=4)

        spd_box = ctk.CTkFrame(container, corner_radius=10, fg_color=COLOR_CARD_ALT)
        spd_box.pack(side='left', fill='both', expand=True, padx=(0, 5))
        ctk.CTkLabel(spd_box, text=tr('Multi-stream speed test and ping under load'), font=('Segoe UI', 14, 'bold')).pack(pady=(10, 4))

        res_cards = ctk.CTkFrame(spd_box, fg_color=COLOR_BG, corner_radius=8)
        res_cards.pack(fill='x', padx=14, pady=6)
        self.lbl_live_speed = ctk.CTkLabel(res_cards, text='0.0 Mbps', font=('Consolas', 19, 'bold'), text_color=COLOR_SUCCESS)
        self.lbl_live_speed.pack(pady=(8, 2))
        self.lbl_live_ping_load = ctk.CTkLabel(res_cards, text=tr('Press a button below to measure real speed or ping under load'),
                                               font=bold, text_color=COLOR_TEXT_MUTED)
        self.lbl_live_ping_load.pack(pady=(0, 8))

        self.speed_progress = ctk.CTkProgressBar(spd_box, width=400, height=12, progress_color=COLOR_ACCENT)
        self.speed_progress.set(0)
        self.speed_progress.pack(pady=6)

        s_btns = ctk.CTkFrame(spd_box, fg_color='transparent')
        s_btns.pack(pady=8)
        ctk.CTkButton(s_btns, text=tr('Run full speed test'), width=225, height=36, fg_color=COLOR_ACCENT,
                      hover_color=COLOR_ACCENT_HOVER, font=bold, command=self.run_single_accurate_speedtest).pack(side='left', padx=5)
        ctk.CTkButton(s_btns, text=tr('Test ping under load (bufferbloat)'), width=235, height=36, fg_color='#0f766e',
                      hover_color='#115e59', font=bold, command=self.run_bufferbloat_test).pack(side='left', padx=5)

        auto_box = ctk.CTkFrame(container, corner_radius=10, fg_color=COLOR_CARD_ALT)
        auto_box.pack(side='right', fill='both', expand=True, padx=(5, 0))
        ctk.CTkLabel(auto_box, text=tr('Auto optimizer: find the best band for you'), font=('Segoe UI', 14, 'bold'),
                     text_color=COLOR_WARN).pack(pady=(12, 4))
        ctk.CTkLabel(auto_box, text=tr('Ping server for gaming tests:'), font=bold).pack(pady=(6, 2))
        self.ping_server_combo = ctk.CTkComboBox(auto_box, values=list(PING_SERVERS.keys()), width=320, font=('Segoe UI', 12))
        self.ping_server_combo.pack(pady=4)
        ctk.CTkButton(auto_box, text=tr('Find and lock the most stable band for gaming'), width=340, height=38,
                      fg_color='#7c3aed', hover_color='#6d28d9', font=bold, command=self.start_ping_benchmark).pack(pady=8)
        ctk.CTkButton(auto_box, text=tr('Find and lock the fastest band for downloads'), width=340, height=38,
                      fg_color=COLOR_SUCCESS, hover_color=COLOR_SUCCESS_HOVER, font=bold,
                      command=self.start_speed_benchmark).pack(pady=6)

    def _build_tab_guards(self):
        bold = ('Segoe UI', 12, 'bold')
        container = ctk.CTkFrame(self.tab_guards, fg_color='transparent')
        container.pack(fill='both', expand=True, padx=6, pady=4)

        g_box = ctk.CTkFrame(container, corner_radius=10, fg_color=COLOR_CARD_ALT)
        g_box.pack(side='left', fill='both', expand=True, padx=(0, 5))
        ctk.CTkLabel(g_box, text=tr('Guards and gateway hunter'), font=('Segoe UI', 14, 'bold'),
                     text_color=COLOR_TEXT_MAIN).pack(pady=(8, 4))

        w_row1 = ctk.CTkFrame(g_box, fg_color='transparent')
        w_row1.pack(fill='x', padx=12, pady=3)
        self.guard_switch = ctk.CTkSwitch(w_row1, text=tr('Band guard: put the lock back if the router changes it'),
                                          font=bold, command=self.toggle_band_guard)
        if self.band_guard_active:
            self.guard_switch.select()
        self.guard_switch.pack(side='left')

        w_row2 = ctk.CTkFrame(g_box, fg_color='transparent')
        w_row2.pack(fill='x', padx=12, pady=3)
        self.nr5g_guard_switch = ctk.CTkSwitch(w_row2, text=tr('5G guard: wake 5G back up if it drops while gaming'),
                                               font=bold, command=self.toggle_5g_guard)
        self.nr5g_guard_switch.pack(side='left')

        w_row3 = ctk.CTkFrame(g_box, fg_color='transparent')
        w_row3.pack(fill='x', padx=12, pady=3)
        self.ping_wd_switch = ctk.CTkSwitch(w_row3, text=tr('Ping guard: reconnect when ping goes above (ms):'),
                                            font=bold, command=self.toggle_ping_watchdog)
        self.ping_wd_switch.pack(side='left')
        self.ping_wd_limit = ctk.CTkEntry(w_row3, width=60, font=('Consolas', 12), justify='center')
        self.ping_wd_limit.insert(0, '130')
        self.ping_wd_limit.pack(side='left', padx=6)

        hunt_frame = ctk.CTkFrame(g_box, corner_radius=8, fg_color=COLOR_BG)
        hunt_frame.pack(fill='x', padx=12, pady=(8, 6))
        ctk.CTkLabel(hunt_frame, text=tr('Gateway hunter: reconnect until you get the ping you want'),
                     font=('Segoe UI', 11, 'bold'), text_color=COLOR_WARN).pack(pady=(6, 2))
        h_row = ctk.CTkFrame(hunt_frame, fg_color='transparent')
        h_row.pack(pady=(2, 8))
        ctk.CTkLabel(h_row, text=tr('Target ping below (ms):'), font=bold).pack(side='left', padx=4)
        self.target_ping_entry = ctk.CTkEntry(h_row, width=65, font=('Consolas', 12), justify='center')
        self.target_ping_entry.insert(0, '45')
        self.target_ping_entry.pack(side='left', padx=6)
        ctk.CTkButton(h_row, text=tr('Start hunting'), width=195, height=30, fg_color=COLOR_ACCENT,
                      hover_color=COLOR_ACCENT_HOVER, font=bold, command=self.start_auto_ping_ip_hunter).pack(side='left', padx=6)

        align_box = ctk.CTkFrame(container, corner_radius=10, fg_color=COLOR_CARD_ALT)
        align_box.pack(side='right', fill='both', expand=True, padx=(5, 0))
        ctk.CTkLabel(align_box, text=tr('Live antenna alignment with sound'), font=('Segoe UI', 14, 'bold'),
                     text_color=COLOR_SUCCESS).pack(pady=(8, 4))

        a_ctrl = ctk.CTkFrame(align_box, fg_color='transparent')
        a_ctrl.pack(pady=4)
        self.btn_align_toggle = ctk.CTkButton(a_ctrl, text=tr('Start live meter'), width=210, fg_color=COLOR_SUCCESS,
                                              hover_color=COLOR_SUCCESS_HOVER, font=bold, command=self.toggle_alignment_mode)
        self.btn_align_toggle.pack(side='left', padx=6)
        self.chk_align_beep = ctk.CTkCheckBox(a_ctrl, text=tr('Sound'), font=('Segoe UI', 11, 'bold'),
                                              command=lambda: setattr(self, 'alignment_sound_on', bool(self.chk_align_beep.get())))
        self.chk_align_beep.select()
        self.chk_align_beep.pack(side='left', padx=6)

        bars = ctk.CTkFrame(align_box, fg_color='transparent')
        bars.pack(fill='x', padx=14, pady=4)
        self.lbl_bar_rsrp = ctk.CTkLabel(bars, text='RSRP: -- dBm | Peak: -- dBm', font=('Consolas', 12, 'bold'))
        self.lbl_bar_rsrp.pack(anchor='w')
        self.bar_rsrp = ctk.CTkProgressBar(bars, height=12, progress_color=COLOR_SUCCESS)
        self.bar_rsrp.set(0)
        self.bar_rsrp.pack(fill='x', pady=(2, 6))
        self.lbl_bar_sinr = ctk.CTkLabel(bars, text='SINR: -- dB | Peak: -- dB', font=('Consolas', 12, 'bold'))
        self.lbl_bar_sinr.pack(anchor='w')
        self.bar_sinr = ctk.CTkProgressBar(bars, height=12, progress_color=COLOR_WARN)
        self.bar_sinr.set(0)
        self.bar_sinr.pack(fill='x', pady=(2, 6))

        ant_row = ctk.CTkFrame(align_box, fg_color='transparent')
        ant_row.pack(pady=4)
        self.antenna_names = {f'{name}  —  {tr(desc)}': code for name, code, desc in ANTENNA_MODES}
        self.ant_combo = ctk.CTkComboBox(ant_row, values=list(self.antenna_names), width=230, font=('Segoe UI', 12))
        self.ant_combo.pack(side='left', padx=4)
        ctk.CTkButton(ant_row, text=tr('Apply antenna'), width=140, font=bold, fg_color='#334155',
                      command=self.apply_antenna_mode).pack(side='left', padx=4)

    def _build_tab_gaming(self):
        bold = ('Segoe UI', 12, 'bold')
        container = ctk.CTkFrame(self.tab_gaming, fg_color='transparent')
        container.pack(fill='both', expand=True, padx=6, pady=4)

        left_g = ctk.CTkFrame(container, corner_radius=10, fg_color=COLOR_CARD_ALT)
        left_g.pack(side='left', fill='both', expand=True, padx=(0, 5))
        ctk.CTkLabel(left_g, text=tr('Open gaming ports and tune Windows networking'), font=('Segoe UI', 13, 'bold'),
                     text_color=COLOR_SUCCESS).pack(pady=(6, 2))

        dmz_r = ctk.CTkFrame(left_g, fg_color='transparent')
        dmz_r.pack(pady=2)
        ctk.CTkLabel(dmz_r, text=tr("Your PC's IP:"), font=bold).pack(side='left', padx=4)
        self.dmz_ip_entry = ctk.CTkEntry(dmz_r, width=130, font=('Consolas', 12), justify='center')
        self.dmz_ip_entry.insert(0, local_ip_towards())
        self.dmz_ip_entry.pack(side='left', padx=4)
        ctk.CTkButton(dmz_r, text=tr('Open ports (DMZ)'), width=135, font=bold, fg_color=COLOR_SUCCESS,
                      command=lambda: self.apply_gaming_nat(True)).pack(side='left', padx=4)
        ctk.CTkButton(dmz_r, text=tr('Turn off'), width=65, font=bold, fg_color=COLOR_DANGER,
                      command=lambda: self.apply_gaming_nat(False)).pack(side='left', padx=2)

        self.dns_names = {f'{dns1 or "DHCP"}  —  {tr(desc)}': (dns1, dns2) for dns1, dns2, desc in DNS_PRESETS}
        self.dns_preset_combo = ctk.CTkComboBox(left_g, values=list(self.dns_names), width=320, font=('Segoe UI', 12))
        self.dns_preset_combo.pack(pady=3)
        ctk.CTkButton(left_g, text=tr('Apply DNS and tune TCP for gaming'), width=320, height=32, font=bold,
                      fg_color=COLOR_ACCENT, command=self.apply_windows_dns_and_tcp).pack(pady=3)

        pin_frame = ctk.CTkFrame(left_g, corner_radius=8, fg_color=COLOR_BG)
        pin_frame.pack(fill='x', padx=8, pady=(6, 6))
        ctk.CTkLabel(pin_frame, text=tr('SIM PIN / PUK'), font=bold, text_color=COLOR_WARN).pack(pady=(6, 2))
        self.lbl_pin_status = ctk.CTkLabel(pin_frame, text=tr('SIM status: — (press Check)'), font=('Segoe UI', 11, 'bold'),
                                           text_color=COLOR_TEXT_MUTED)
        self.lbl_pin_status.pack(pady=2)

        pin_r = ctk.CTkFrame(pin_frame, fg_color='transparent')
        pin_r.pack(pady=3)
        ctk.CTkLabel(pin_r, text='PIN:', font=('Consolas', 12, 'bold')).pack(side='left', padx=3)
        self.pin_entry = ctk.CTkEntry(pin_r, width=90, font=('Consolas', 12), justify='center', placeholder_text='1234')
        if self.saved_sim_pin:
            self.pin_entry.insert(0, self.saved_sim_pin)
        self.pin_entry.pack(side='left', padx=3)
        ctk.CTkButton(pin_r, text=tr('Enter PIN'), width=90, font=bold, fg_color=COLOR_SUCCESS,
                      command=self.enter_sim_pin).pack(side='left', padx=3)
        ctk.CTkButton(pin_r, text=tr('Check'), width=85, font=('Segoe UI', 11, 'bold'), fg_color='#334155',
                      command=self.refresh_pin_status).pack(side='left', padx=3)

        puk_r = ctk.CTkFrame(pin_frame, fg_color='transparent')
        puk_r.pack(pady=3)
        ctk.CTkLabel(puk_r, text='PUK:', font=('Consolas', 12, 'bold')).pack(side='left', padx=3)
        self.puk_entry = ctk.CTkEntry(puk_r, width=120, font=('Consolas', 12), justify='center', placeholder_text=tr('PUK (8 digits)'))
        self.puk_entry.pack(side='left', padx=3)
        ctk.CTkLabel(puk_r, text=tr('New PIN:'), font=('Consolas', 11, 'bold')).pack(side='left', padx=3)
        self.newpin_entry = ctk.CTkEntry(puk_r, width=80, font=('Consolas', 12), justify='center', placeholder_text='1234')
        self.newpin_entry.pack(side='left', padx=3)
        ctk.CTkButton(puk_r, text=tr('Unlock with PUK'), width=95, font=bold, fg_color=COLOR_DANGER,
                      command=self.enter_sim_puk).pack(side='left', padx=3)

        self.auto_pin_switch = ctk.CTkSwitch(pin_frame, text=tr('Unlock the SIM on connect and save the PIN in the router'),
                                             font=('Segoe UI', 11, 'bold'), command=self.toggle_auto_pin)
        if self.auto_pin_active:
            self.auto_pin_switch.select()
        self.auto_pin_switch.pack(pady=(4, 8), padx=8, anchor='w')

        right_sms = ctk.CTkFrame(container, corner_radius=10, fg_color=COLOR_CARD_ALT)
        right_sms.pack(side='right', fill='both', expand=True, padx=(5, 0))

        s_top = ctk.CTkFrame(right_sms, fg_color='transparent')
        s_top.pack(fill='x', padx=8, pady=6)
        ctk.CTkButton(s_top, text=tr('Read SMS'), width=140, font=bold, fg_color=COLOR_ACCENT,
                      command=self.fetch_router_sms).pack(side='left', padx=3)
        self.sms_to_entry = ctk.CTkEntry(s_top, width=75, font=('Consolas', 12), placeholder_text='900')
        self.sms_to_entry.pack(side='left', padx=2)
        self.sms_body_entry = ctk.CTkEntry(s_top, width=140, font=('Segoe UI', 12), placeholder_text=tr('Message...'))
        self.sms_body_entry.pack(side='left', padx=2)
        ctk.CTkButton(s_top, text=tr('Send'), width=65, font=bold, fg_color=COLOR_SUCCESS,
                      command=self.send_router_sms).pack(side='left', padx=2)

        self.sms_box = ctk.CTkTextbox(right_sms, font=('Segoe UI', 12), height=145, fg_color=COLOR_BG, wrap='word')
        self.sms_box.pack(fill='both', expand=True, padx=8, pady=(0, 8))

    def _build_tab_help(self):
        container = ctk.CTkFrame(self.tab_help, fg_color='transparent')
        container.pack(fill='both', expand=True, padx=6, pady=4)

        ai_box = ctk.CTkFrame(container, corner_radius=10, fg_color=COLOR_CARD_ALT)
        ai_box.pack(side='left', fill='both', expand=True, padx=(0, 5))

        ai_hdr = ctk.CTkFrame(ai_box, fg_color='transparent')
        ai_hdr.pack(fill='x', padx=12, pady=(8, 4))
        ctk.CTkLabel(ai_hdr, text=tr('Assistant: checks your signal and tells you what to do'),
                     font=('Segoe UI', 13, 'bold'), text_color='#38bdf8').pack(side='left')

        q_row = ctk.CTkFrame(ai_box, fg_color='transparent')
        q_row.pack(fill='x', padx=10, pady=4)
        ctk.CTkButton(q_row, text=tr('Check my connection'), width=175, height=30, fg_color=COLOR_SUCCESS,
                      hover_color=COLOR_SUCCESS_HOVER, font=('Segoe UI', 12, 'bold'),
                      command=lambda: self.run_smart_assistant('auto_diagnose')).pack(side='left', padx=3)
        ctk.CTkButton(q_row, text=tr('Slow speed, strong signal'), width=155, height=30, fg_color='#334155',
                      hover_color=COLOR_ACCENT, font=('Segoe UI', 11, 'bold'),
                      command=lambda: self.run_smart_assistant('slow_speed')).pack(side='left', padx=3)
        ctk.CTkButton(q_row, text=tr('High ping in games'), width=145, height=30, fg_color='#334155',
                      hover_color=COLOR_ACCENT, font=('Segoe UI', 11, 'bold'),
                      command=lambda: self.run_smart_assistant('high_ping')).pack(side='left', padx=3)
        self.btn_ai_autofix = ctk.CTkButton(q_row, text=tr('Apply the suggested fix'), width=165, height=30,
                                            fg_color=COLOR_WARN, text_color='#000000', font=('Segoe UI', 11, 'bold'),
                                            command=self.execute_advisor_autofix)
        self.btn_ai_autofix.pack(side='right', padx=3)

        self.ai_text = ctk.CTkTextbox(ai_box, font=('Segoe UI', 13), height=150, fg_color=COLOR_BG,
                                      text_color=COLOR_TEXT_MAIN, wrap='word')
        self.ai_text.pack(fill='both', expand=True, padx=10, pady=(4, 8))
        self.ai_text.insert('end', tr(
            'Welcome to the assistant.\n'
            "If you're not sure which band to pick, or you get slow downloads or high ping in games, press "
            '"Check my connection" above. It reads the router\'s signal, checks the tower and suggests a fix '
            'you can apply with one click.'
        ))

        sup_box = ctk.CTkFrame(container, corner_radius=10, fg_color=COLOR_CARD_ALT)
        sup_box.pack(side='right', fill='y', padx=(5, 0))
        ctk.CTkLabel(sup_box, text=tr('Help and feedback'), font=('Segoe UI', 14, 'bold'),
                     text_color=COLOR_TEXT_MAIN).pack(pady=(14, 6), padx=20)
        ctk.CTkLabel(sup_box, text=f'{APP_NAME} {__version__}', font=('Consolas', 12, 'bold'),
                     text_color=COLOR_TEXT_MUTED).pack(pady=(0, 10), padx=16)
        ctk.CTkButton(sup_box, text=tr('Project page on GitHub'), width=230, height=32, font=('Segoe UI', 12, 'bold'),
                      fg_color='#1e293b', hover_color=COLOR_ACCENT,
                      command=lambda: webbrowser.open(REPO_URL)).pack(pady=4, padx=16)
        ctk.CTkButton(sup_box, text=tr('Copy diagnostics and report a problem'), width=230, height=36,
                      fg_color='#be123c', hover_color='#9f1239', font=('Segoe UI', 12, 'bold'),
                      command=self.copy_diagnostic_report).pack(pady=(12, 8), padx=16)
        ctk.CTkLabel(sup_box, text=tr('Only tested on Saudi networks. The band presets may not suit other carriers.'),
                     font=('Segoe UI', 11), text_color=COLOR_WARN, wraplength=230,
                     justify='center').pack(pady=(8, 12), padx=16)

    # ------------------------------------------------------------------ assistant

    def run_smart_assistant(self, mode_type='auto_diagnose'):
        def _show(msg):
            self.ai_text.delete('1.0', 'end')
            self.ai_text.insert('end', msg)

        if not self.active_engine:
            _show(tr("The router isn't connected yet.\n\n"
                     '1. Pick your router model from the list at the top\n'
                     "2. Type the router's admin password\n"
                     '3. Press Connect, then come back and press "Check my connection"'))
            return

        def _task():
            self.ui_call(_show, tr('Reading signal values, measuring ping and checking the cell...'))
            try:
                s = self._read_unified_signal()
                r4 = parse_db_num(s['rsrp_str'])
                rq4 = parse_db_num(s['rsrq_str'])
                sn4 = parse_db_num(s['sinr_str'])
                ping_ms, jitter_ms = self.measure_ping('1.1.1.1', count=4)
                distance, congestion, _, _ = describe_tower(r4, rq4, sn4, connected=True)

                lines = [
                    tr('Tower check: {distance} — {congestion}', distance=distance, congestion=congestion),
                    f"RSRP: {s['rsrp_str']} | SINR: {s['sinr_str']} | RSRQ: {s['rsrq_str']} | Ping: {ping_ms}ms",
                    '-' * 60,
                ]
                if mode_type == 'slow_speed' or (rq4 != -999 and rq4 <= -13) or (sn4 != -999 and sn4 <= 3):
                    lines.append(tr("Diagnosis: the cell you're on is crowded, which is why speed is low even though the signal is strong."))
                    lines.append(tr('Suggested fix: switch to the high-speed 3-band preset and reconnect to the tower.'))
                    self.advisor_action = ('lock_preset', '8000000005')
                elif mode_type == 'high_ping' or ping_ms > 75 or jitter_ms > 12:
                    lines.append(tr('Diagnosis: ping or jitter is high, either because of the current gateway route or because the router hops between bands while you play.'))
                    lines.append(tr('Suggested fix: lock the stable 2-band gaming preset, turn on the ping guard and get a new gateway.'))
                    self.advisor_action = ('gaming_stabilize', '5')
                elif r4 != -999 and r4 < -102:
                    lines.append(tr('Diagnosis: the signal is weak, because the tower is far away or something around the router is blocking it.'))
                    lines.append(tr('Suggested fix: use the long-range preset and the antenna meter to find the best spot for the router.'))
                    self.advisor_action = ('lock_preset', '8000005')
                else:
                    lines.append(tr('Diagnosis: your signal and line quality are excellent.'))
                    lines.append(tr('Suggested fix: use the all-round 3-band preset and refresh the session to get the most speed.'))
                    self.advisor_action = ('lock_preset', '8000005')

                lines.append('')
                lines.append(tr('Press "Apply the suggested fix" above to apply these settings now.'))
                self.ui_call(_show, '\n'.join(lines))
            except Exception as e:
                self.ui_call(_show, tr('The check could not finish: {error}', error=e))

        threading.Thread(target=_task, daemon=True).start()

    def execute_advisor_autofix(self):
        if not self.active_engine or self.is_running_task:
            self.log(tr('Connect to the router first and wait for any running task to finish.'))
            return
        if not self.advisor_action:
            self.run_smart_assistant('auto_diagnose')
            return

        action, hex_target = self.advisor_action

        def _task():
            self.is_running_task = True
            try:
                self.log(tr('Applying the suggested settings...'))
                self.apply_band_raw(hex_target, '00', silent=False, allow_reattach=True)
                if action == 'gaming_stabilize':
                    self.ping_watchdog_active = True
                    self.ui_call(self.ping_wd_switch.select)
                time.sleep(2.5)
                self._trigger_ca_burst()
                self.refresh_signal()
                self.log(tr('Suggested fix applied and the connection refreshed.'))
            finally:
                self.is_running_task = False

        threading.Thread(target=_task, daemon=True).start()

    # ------------------------------------------------------------------ speed tests

    def _measure_accurate_download_mbps(self, duration_sec=8.0, update_ui=True):
        """Download from Cloudflare on 12 streams and return Mbps, ignoring the first 1.5 s."""
        stop_evt = threading.Event()
        start_time = time.time()
        warmup_end = start_time + 1.5
        end_time = start_time + duration_sec

        bytes_after_warmup = [0]
        all_bytes = [0]
        lock = threading.Lock()
        url = 'https://speed.cloudflare.com/__down?bytes=100000000'

        def _stream_worker():
            sess = requests.Session()
            while not stop_evt.is_set() and time.time() < end_time:
                try:
                    with sess.get(url, stream=True, timeout=4) as r:
                        for chunk in r.iter_content(chunk_size=65536):
                            now = time.time()
                            if stop_evt.is_set() or now >= end_time:
                                break
                            if chunk:
                                with lock:
                                    all_bytes[0] += len(chunk)
                                    if now >= warmup_end:
                                        bytes_after_warmup[0] += len(chunk)
                except Exception:
                    break

        for _ in range(12):
            threading.Thread(target=_stream_worker, daemon=True).start()

        while time.time() < end_time:
            time.sleep(0.35)
            now = time.time()
            elapsed = max(0.1, now - start_time)
            if update_ui:
                self.ui_call(self.speed_progress.set, min(1.0, elapsed / duration_sec))
                if now > warmup_end:
                    live_mbps = round((bytes_after_warmup[0] * 8) / (max(0.2, now - warmup_end) * 1_000_000), 1)
                else:
                    live_mbps = round((all_bytes[0] * 8) / (elapsed * 1_000_000), 1)
                self.ui_call(self.lbl_live_speed.configure, text=f'{live_mbps} Mbps')

        stop_evt.set()
        final_mbps = round((bytes_after_warmup[0] * 8) / (max(1.0, time.time() - warmup_end) * 1_000_000), 2)

        # Cloudflare blocked or unreachable: fall back to speedtest.net
        if final_mbps < 0.5:
            try:
                st = speedtest.Speedtest(secure=True)
                st.get_best_server()
                final_mbps = round(st.download(threads=16) / 1_000_000, 2)
            except Exception:
                pass

        if update_ui:
            self.ui_call(self.speed_progress.set, 1.0)
            self.ui_call(self.lbl_live_speed.configure, text=f'{final_mbps} Mbps')
        return final_mbps

    def _selected_ping_target(self):
        return PING_SERVERS.get(self.ui_get(lambda: self.ping_server_combo.get(), None), '1.1.1.1')

    def run_single_accurate_speedtest(self):
        if self.is_running_task:
            return

        def _task():
            self.is_running_task = True
            try:
                self.log(tr('Running an 8-second multi-stream speed test...'))
                idle_p, idle_j = self.measure_ping(self._selected_ping_target(), count=4)
                self.ui_call(self.lbl_live_ping_load.configure, text=f'Idle Ping: {idle_p} ms  |  Jitter: {idle_j} ms')
                mbps = self._measure_accurate_download_mbps(duration_sec=8.0, update_ui=True)
                self.log(tr('Speed test result: {mbps} Mbps | Ping: {ping} ms', mbps=mbps, ping=idle_p))
            finally:
                self.is_running_task = False

        threading.Thread(target=_task, daemon=True).start()

    def run_bufferbloat_test(self):
        if self.is_running_task:
            return

        def _task():
            self.is_running_task = True
            try:
                target_ip = self._selected_ping_target()
                self.log(tr('Testing ping under load...'))
                idle_ping, _ = self.measure_ping(target_ip, count=4)

                load_pings = []
                stop_ping = threading.Event()

                def _ping_sampler():
                    while not stop_ping.is_set():
                        p, _ = self.measure_ping(target_ip, count=1)
                        if p < 900:
                            load_pings.append(p)

                threading.Thread(target=_ping_sampler, daemon=True).start()
                dl_mbps = self._measure_accurate_download_mbps(duration_sec=6.5, update_ui=True)
                stop_ping.set()

                loaded_ping = round(sum(load_pings) / len(load_pings), 1) if load_pings else idle_ping
                delta = round(loaded_ping - idle_ping, 1)
                if delta <= 25:
                    grade, color = tr('excellent, stays stable under load'), COLOR_SUCCESS
                elif delta <= 70:
                    grade, color = tr('average under load'), COLOR_WARN
                else:
                    grade, color = tr('poor, ping rises a lot under load'), COLOR_DANGER

                self.ui_call(self.lbl_live_ping_load.configure,
                             text=f'Idle: {idle_ping}ms | Load: {loaded_ping}ms (+{max(0.0, delta)}ms) — {grade}',
                             text_color=color)
                self.log(tr('Load test result: {mbps} Mbps | Idle: {idle}ms | Load: {loaded}ms — {grade}',
                            mbps=dl_mbps, idle=idle_ping, loaded=loaded_ping, grade=grade))
            finally:
                self.is_running_task = False

        threading.Thread(target=_task, daemon=True).start()

    # ------------------------------------------------------------------ cell lock

    def fill_current_sector_info(self):
        if not self.active_engine:
            return

        def _task():
            try:
                s = self._read_unified_signal()
                pci, earfcn = s.get('pci', ''), s.get('earfcn', '')
                if pci and pci != '--':
                    self.ui_call(self.pci_entry.delete, 0, 'end')
                    self.ui_call(self.pci_entry.insert, 0, str(pci))
                if earfcn and earfcn != '--':
                    self.ui_call(self.earfcn_entry.delete, 0, 'end')
                    self.ui_call(self.earfcn_entry.insert, 0, str(earfcn))
                self.log(tr('Current cell, PCI: {pci} | EARFCN: {earfcn}', pci=pci, earfcn=earfcn))
            except Exception as e:
                self.log(tr('Could not read the current cell: {error}', error=e))

        threading.Thread(target=_task, daemon=True).start()

    def apply_sector_lock(self, enable=True):
        if not self.active_engine:
            return
        pci = self.pci_entry.get().strip()
        earfcn = self.earfcn_entry.get().strip()
        if enable and (not pci or not earfcn):
            self.log(tr('Enter the PCI and EARFCN first, or press "Use current cell".'))
            return

        def _task():
            try:
                if self.active_engine == 'zte':
                    self.zte_client.lock_sector_pci(pci, earfcn, enable=enable)
                    self.log(tr('Cell lock settings sent to the ZTE router.'))
                elif self.active_engine == 'huawei':
                    flag = '1' if enable else '0'
                    pci_val = pci if enable else '0'
                    earfcn_val = earfcn if enable else '0'
                    # Endpoints taken from the H153-381 API map (restfulconfig)
                    attempts = [
                        ('net/lock-freq', {'FreqLock': flag, 'Earfcn': earfcn_val, 'Pci': pci_val}),
                        ('ntwk/celllock', {'enable': flag, 'pci': pci_val, 'earfcn': earfcn_val, 'cellRAT': '7'}),
                        ('net/cell-lock', {'pci': pci_val, 'earfcn': earfcn_val, 'enable': flag}),
                    ]
                    for endpoint, payload in attempts:
                        try:
                            self._safe_post_set(endpoint, payload)
                            self.log(tr('Cell lock command sent through {endpoint}.', endpoint=endpoint))
                            break
                        except Exception:
                            pass
                    else:
                        self.log(tr("Could not lock the cell. Your carrier's firmware may have this feature turned off (cell_lock_support_enable=0)."))
                time.sleep(2)
                self.refresh_signal()
            except Exception as e:
                self.log(tr('Cell lock error: {error}', error=e))

        threading.Thread(target=_task, daemon=True).start()

    # ------------------------------------------------------------------ guards

    def toggle_ping_watchdog(self):
        self.ping_watchdog_active = self.ping_wd_switch.get() == 1

    def toggle_5g_guard(self):
        self.nr5g_guard_active = self.nr5g_guard_switch.get() == 1

    def toggle_band_guard(self):
        self.band_guard_active = self.guard_switch.get() == 1

    def toggle_auto_reattach(self):
        self.auto_reattach_active = self.reattach_switch.get() == 1

    def toggle_force_ca(self):
        self.force_ca_active = self.ca_force_switch.get() == 1

    def start_watchdogs_thread(self):
        def _loop():
            high_ping_strikes = 0
            while True:
                time.sleep(15)
                if not self.active_engine or self.is_running_task or self.alignment_active:
                    continue
                try:
                    if self.ping_watchdog_active:
                        try:
                            limit_ms = float(self.ui_get(lambda: self.ping_wd_limit.get().strip(), '130') or '130')
                        except ValueError:
                            limit_ms = 130.0
                        p, _ = self.measure_ping(self._selected_ping_target(), count=2)
                        if p > limit_ms:
                            high_ping_strikes += 1
                            if high_ping_strikes >= 2:
                                self.log(tr('Ping guard: ping is high, reconnecting...'))
                                self.perform_wan_reattach(silent=True)
                                self.flush_windows_dns(silent=True)
                                high_ping_strikes = 0
                                time.sleep(4)
                                self.refresh_signal()
                        else:
                            high_ping_strikes = 0

                    if self.nr5g_guard_active:
                        s = self._read_unified_signal()
                        if parse_db_num(s['rsrp_5g']) <= -140:
                            self._trigger_ca_burst()
                            time.sleep(2)
                            self.refresh_signal()

                    # Some Huawei firmwares drop the band lock on their own after a while
                    if self.band_guard_active and self.locked_hex_target != 'AUTO' and self.active_engine == 'huawei':
                        net, _ = self._fetch_current_net_mode()
                        curr_hex = str(net.get('LTEBand', '')).upper()
                        target_hex = str(self.locked_hex_target).upper().replace('0X', '')
                        if curr_hex and curr_hex not in HUAWEI_AUTO_MASKS and curr_hex != target_hex:
                            self.apply_band_raw(self.locked_hex_target, self.locked_mode_target, self.locked_nr_list,
                                                silent=True, allow_reattach=True)
                except Exception:
                    pass

        threading.Thread(target=_loop, daemon=True).start()

    def start_auto_ping_ip_hunter(self):
        if not self.active_engine or self.is_running_task:
            return
        try:
            target_ms = float(self.target_ping_entry.get().strip() or '45')
        except ValueError:
            target_ms = 45.0

        def _task():
            self.is_running_task = True
            target = self._selected_ping_target()
            self.log(tr('Gateway hunter: looking for a route with the target ping...'))
            try:
                attempts = 6
                for attempt in range(1, attempts + 1):
                    avg_p, jitter = self.measure_ping(target, count=4)
                    self.log(tr('   Attempt {n}/{total}, ping: {ping}ms | jitter: {jitter}ms',
                                n=attempt, total=attempts, ping=avg_p, jitter=jitter))
                    if avg_p <= target_ms:
                        self.log(tr('Found a good gateway, ping: {ping}ms', ping=avg_p))
                        break
                    if attempt < attempts:
                        self.perform_wan_reattach(silent=True)
                        self.flush_windows_dns(silent=True)
                        time.sleep(4.5)
                self.refresh_signal()
            finally:
                self.is_running_task = False

        threading.Thread(target=_task, daemon=True).start()

    # ------------------------------------------------------------------ misc

    def clear_checkboxes(self):
        for var in list(self.chk_4g_vars.values()) + list(self.chk_5g_vars.values()):
            var.set(0)

    def get_selected_mode_code(self):
        return self.mode_names.get(self.mode_combo.get(), '00')

    def evaluate_link_quality(self, rsrp_4g_str, sinr_4g_str, rsrp_5g_str='--', is_connected=False):
        r4 = parse_db_num(rsrp_4g_str)
        s4 = parse_db_num(sinr_4g_str)
        best_rsrp = max(r4, parse_db_num(rsrp_5g_str))
        if best_rsrp <= -140:
            if is_connected:
                return tr('Connected to the modem'), COLOR_SUCCESS
            return tr('Not connected'), COLOR_TEXT_MUTED
        if best_rsrp >= -92 and (s4 >= 10 or s4 == -999):
            return tr('Excellent for gaming and downloads'), COLOR_SUCCESS
        if best_rsrp >= -105 and (s4 >= 3 or s4 == -999):
            return tr('Good for browsing and streaming'), COLOR_WARN
        return tr('Weak signal, high interference'), COLOR_DANGER

    def copy_diagnostic_report(self):
        try:
            lines = self.log_box.get('1.0', 'end').strip().splitlines()
            recent = '\n'.join(lines[-25:]) if lines else 'No logs.'
            # The cell ID is unique and can point to where the user lives, so leave it out
            cell_text = re.sub(r'Cell: \S+', 'Cell: (hidden)', self.lbl_cell.cget('text'))
            report = (
                f'=== {APP_NAME} {__version__} diagnostic report ===\n'
                f"Time       : {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                f'Model      : {self.model_combo.get()}\n'
                f'Language   : {get_language()}\n'
                f"Bands      : {self.lbl_bands.cget('text')}\n"
                f"4G Signal  : {self.lbl_4g.cget('text')}\n"
                f"5G Signal  : {self.lbl_5g.cget('text')}\n"
                f'Sector     : {cell_text}\n'
                f"Congestion : {self.lbl_congestion.cget('text')}\n"
                '-----------------------------------------------\n'
                f'{recent}\n'
            )
            self.clipboard_clear()
            self.clipboard_append(report)
            self.log(tr("Diagnostics copied. Paste them into the issue page that just opened, and remove anything you don't want to share."))
            webbrowser.open(ISSUES_URL)
        except Exception as e:
            self.log(tr('Could not copy the report: {error}', error=e))

    # ------------------------------------------------------------------ Huawei / Brovi session

    def _inject_sestok_cookie(self):
        """Copy the SesTokInfo session cookie and token into the huawei-lte-api session.
        Some Brovi firmwares only accept requests that carry both."""
        try:
            ses_tok = self.connection.get('webserver/SesTokInfo')
            if not isinstance(ses_tok, dict):
                return
            ses_info = ses_tok.get('SesInfo', '')
            tok_info = ses_tok.get('TokInfo', '')
            if ses_info:
                for part in ses_info.split(';'):
                    if '=' in part:
                        key, value = part.split('=', 1)
                        self.connection.requests_session.cookies.set(key.strip(), value.strip())
                    else:
                        self.connection.requests_session.cookies.set('SessionID', part.strip())
            if tok_info:
                if self.connection.request_verification_tokens:
                    self.connection.request_verification_tokens[0] = tok_info
                else:
                    self.connection.request_verification_tokens.append(tok_info)
        except Exception:
            pass

    def _reconnect_huawei_silent(self):
        try:
            if self.connection:
                try:
                    self.connection.close()
                except Exception:
                    pass
            self.connection = Connection(f'http://{self.saved_ip}/')
            self._inject_sestok_cookie()
            self.client = Client(self.connection)
            self.client.user.login('admin', self.saved_pwd, force_new_login=True)
            self._inject_sestok_cookie()
            return True
        except Exception:
            try:
                self.connection = Connection(f'http://{self.saved_ip}/', username='admin', password=self.saved_pwd)
                self.client = Client(self.connection)
                return True
            except Exception:
                return False

    @staticmethod
    def _is_session_error(error):
        text = str(error)
        return any(code in text for code in SESSION_ERRORS) or 'login' in text.lower()

    def _safe_post_set(self, endpoint, payload):
        with self.api_lock:
            try:
                if not self.connection:
                    self._reconnect_huawei_silent()
                if not self.connection.request_verification_tokens:
                    self._inject_sestok_cookie()
                return self.connection.post_set(endpoint, payload)
            except Exception as e:
                if self._is_session_error(e) and self._reconnect_huawei_silent():
                    return self.connection.post_set(endpoint, payload)
                raise

    def _fetch_current_net_mode(self):
        with self.api_lock:
            for _ in range(2):
                for endpoint in ('net/net-mode', 'net/m-net-mode', 'net/net-mode-ex'):
                    try:
                        res = self.connection.get(endpoint)
                        if isinstance(res, dict) and ('LTEBand' in res or 'NetworkMode' in res):
                            return res, endpoint
                    except Exception as e:
                        if '100003' in str(e) or '125002' in str(e):
                            self._reconnect_huawei_silent()
        return {}, 'net/net-mode'

    def _safe_get_signal(self):
        with self.api_lock:
            sig = {}
            try:
                if not self.client:
                    self._reconnect_huawei_silent()
                sig = self.client.device.signal() or {}
            except Exception as e:
                if not self._is_session_error(e):
                    raise
                if self._reconnect_huawei_silent():
                    sig = self.client.device.signal() or {}

            if str(sig.get('cell_id') or '') in ('None', '--', ''):
                try:
                    cell_info = self.connection.get('net/cell-info')
                    if isinstance(cell_info, dict) and cell_info.get('cellinfo'):
                        sig['cell_id'] = str(cell_info.get('cellinfo'))
                except Exception:
                    pass
            return sig

    # ------------------------------------------------------------------ connection

    def connect_router(self):
        self.saved_ip = self.ip_entry.get().strip().replace('http://', '').replace('https://', '').strip('/')
        self.saved_pwd = self.pass_entry.get().strip()
        model = self.model_combo.get()
        profile = ROUTER_MODELS.get(model)
        if not profile:
            self.log(tr('Unknown model. Pick one from the list.'))
            return
        if not self.saved_pwd:
            self.log(tr('The password field is empty. Type the password or press "Paste" first.'))
            return

        self.active_model = model
        self.log(tr('Connecting to {model} ({ip})...', model=model, ip=self.saved_ip))

        def _task():
            try:
                if profile['type'] == 'tplink':
                    self.tplink_client = TPLinkController(self.saved_ip, self.saved_pwd, log_callback=self.log)
                    with self.api_lock:
                        first = self.tplink_client.get_signal()
                    self.active_engine = 'tplink'
                    # The controller may have found the router on another address
                    if self.tplink_client.ip != self.saved_ip:
                        self.saved_ip = self.tplink_client.ip
                        self.ui_call(self.ip_entry.delete, 0, 'end')
                        self.ui_call(self.ip_entry.insert, 0, self.saved_ip)
                    self.auto_save_active_profile()
                    self.ui_call(self.status_lbl.configure, text=tr('Connected ●'), text_color=COLOR_SUCCESS)
                    self.log(tr('Connected to {model}.', model=model))
                    self._apply_signal_dict_to_ui(self._unify_signal(first, first.get('locked_hex')))
                    return

                if profile['type'] == 'zte':
                    self.zte_client = ZTEController(self.saved_ip, self.saved_pwd)
                    self.zte_client.login()
                    self.active_engine = 'zte'
                else:
                    with self.api_lock:
                        if not self._reconnect_huawei_silent():
                            raise Exception(tr('Login failed. Check the password and close the router page in your browser.'))
                        if not isinstance(self.client.device.signal(), dict):
                            raise Exception(tr('The router rejected the session.'))
                    self.active_engine = 'huawei'

                self.auto_save_active_profile()
                self.ui_call(self.status_lbl.configure, text=tr('Connected ●'), text_color=COLOR_SUCCESS)
                self.log(tr('Connected. Settings saved to the profile.'))
                self._auto_unlock_pin_if_needed()
                self.refresh_signal()
            except Exception as e:
                self.active_engine = None
                self.ui_call(self.status_lbl.configure, text=tr('Connection failed ●'), text_color=COLOR_DANGER)
                self.log(tr('Connection error: {error}', error=e))

        threading.Thread(target=_task, daemon=True).start()

    def flush_windows_dns(self, silent=False):
        try:
            subprocess.run(['ipconfig', '/flushdns'], capture_output=True, text=True, encoding=CONSOLE_ENCODING,
                           errors='ignore', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=5)
        except (OSError, subprocess.SubprocessError):
            pass

    def perform_wan_reattach(self, silent=False):
        """Drop and re-establish the mobile data session, which often lands on a better route."""
        if not self.active_engine:
            return
        if not silent:
            self.log(tr('Reconnecting to the tower to refresh the route...'))
        try:
            if self.active_engine == 'tplink':
                with self.api_lock:
                    self.tplink_client.reattach_wan()
            elif self.active_engine == 'zte':
                self.zte_client.reattach_wan()
            else:
                try:
                    self._safe_post_set('dialup/mobile-dataswitch', {'dataswitch': '0'})
                    time.sleep(1.2)
                    self._safe_post_set('dialup/mobile-dataswitch', {'dataswitch': '1'})
                except Exception:
                    try:
                        self._safe_post_set('dialup/dial', {'Action': '0'})
                        time.sleep(1.2)
                        self._safe_post_set('dialup/dial', {'Action': '1'})
                    except Exception:
                        pass
        except Exception:
            pass

    def manual_flush_and_reattach(self):
        if not self.active_engine or self.is_running_task:
            return

        def _task():
            self.is_running_task = True
            try:
                self.perform_wan_reattach(silent=False)
                self.flush_windows_dns(silent=False)
                time.sleep(2.5)
                self._trigger_ca_burst()
                self.refresh_signal()
                self.log(tr('Reconnected to the tower and flushed the DNS cache.'))
            finally:
                self.is_running_task = False

        threading.Thread(target=_task, daemon=True).start()

    # ------------------------------------------------------------------ band locking

    def apply_band_raw(self, lte_hex, mode='00', nr_bands_list=None, silent=False, allow_reattach=True):
        """Lock the router to an LTE band mask (hex) plus an optional list of NR bands."""
        profile = ROUTER_MODELS[self.active_model]

        self.locked_hex_target = lte_hex
        self.locked_mode_target = mode
        self.locked_nr_list = nr_bands_list or []

        if self.active_engine in ('tplink', 'zte'):
            if self.active_engine == 'tplink':
                with self.api_lock:
                    self.tplink_client.apply_band(lte_hex, mode, nr_bands_list)
            else:
                self.zte_client.apply_band(lte_hex, mode, nr_bands_list)
            if allow_reattach and self.auto_reattach_active:
                time.sleep(1.0)
                self.perform_wan_reattach(silent=silent)
                self.flush_windows_dns(silent=silent)
            return

        curr_net, _ = self._fetch_current_net_mode()
        net_band_orig = curr_net.get('NetworkBand') or '3fffffff'

        if lte_hex == 'AUTO':
            lte_upper = '7A0080800D5' if profile['type'] == 'brovi_new' else profile['auto_hex'].upper()
        else:
            lte_upper = str(lte_hex).replace('0x', '').replace('0X', '').strip().upper()

        nr_upper = None
        if nr_bands_list:
            mask = band_mask(nr_bands_list)
            if mask:
                nr_upper = f'{mask:X}'

        if profile['type'] == 'brovi_new':
            payload = {
                'NetworkMode': mode,
                'NetworkBand': net_band_orig,
                'LTEBand': lte_upper,
                'networkOption': '0' if mode == '00' else ('2' if mode == '03' else '1'),
                'LTEBandOption': '1' if lte_hex == 'AUTO' else '0',
            }
            if nr_upper:
                if 'NRBand' in curr_net:
                    payload['NRBand'] = nr_upper
                if 'NRBandOption' in curr_net:
                    payload['NRBandOption'] = '0'
            # Brovi firmwares differ in which endpoint they honour; stop once the lock reads back
            for endpoint in ('net/net-mode', 'net/m-net-mode'):
                try:
                    self._safe_post_set(endpoint, payload)
                    time.sleep(0.7)
                    check, _ = self._fetch_current_net_mode()
                    if str(check.get('LTEBand', '')).upper() == lte_upper:
                        break
                except Exception:
                    pass
        else:
            payload = {'NetworkMode': mode, 'NetworkBand': net_band_orig, 'LTEBand': lte_upper}
            if nr_upper and 'NRBand' in curr_net:
                payload['NRBand'] = nr_upper
            self._safe_post_set('net/net-mode', payload)

        if allow_reattach and self.auto_reattach_active:
            time.sleep(1.0)
            self.perform_wan_reattach(silent=silent)
            self.flush_windows_dns(silent=silent)

    def lock_custom_checkboxes(self):
        if not self.active_engine or self.is_running_task:
            return
        selected_4g = [b for b, var in self.chk_4g_vars.items() if var.get() == 1]
        selected_5g = [n for n, var in self.chk_5g_vars.items() if var.get() == 1]
        if not selected_4g and not selected_5g:
            self.log(tr('Tick at least one band first.'))
            return

        lte_hex = f'{band_mask(selected_4g):X}' if selected_4g else 'AUTO'
        mode = self.get_selected_mode_code()
        names_4g = '+'.join(f'B{b}' for b in selected_4g) if selected_4g else 'Auto'
        names_5g = '+'.join(f'n{n}' for n in selected_5g) if selected_5g else 'Auto'

        def _task():
            self.is_running_task = True
            try:
                self.log(tr('Locking bands: 4G [{bands_4g}] | 5G [{bands_5g}]...', bands_4g=names_4g, bands_5g=names_5g))
                self.apply_band_raw(lte_hex, mode, selected_5g, silent=False, allow_reattach=True)
                time.sleep(2.2)
                self._trigger_ca_burst()
                self.refresh_signal()
                self.log(tr('Bands locked and CA refreshed.'))
            finally:
                self.is_running_task = False

        threading.Thread(target=_task, daemon=True).start()

    def manual_preset_lock(self):
        if not self.active_engine or self.is_running_task:
            return
        preset = self.preset_names.get(self.band_combo.get())
        if preset is None:
            self.log(tr('Unknown preset. Pick one from the list.'))
            return
        lte_hex = preset[1]
        mode = self.get_selected_mode_code()

        def _task():
            self.is_running_task = True
            try:
                self.log(tr('Applying the preset...'))
                self.apply_band_raw(lte_hex, mode, silent=False, allow_reattach=True)
                time.sleep(2.2)
                self._trigger_ca_burst()
                self.refresh_signal()
                self.log(tr('Preset locked and CA refreshed.'))
            finally:
                self.is_running_task = False

        threading.Thread(target=_task, daemon=True).start()

    def _trigger_ca_burst(self):
        """A few quick requests make the modem bring up its secondary carriers."""
        try:
            for _ in range(3):
                requests.get('http://cp.cloudflare.com/generate_204', timeout=1.2)
        except requests.RequestException:
            pass

    def _ca_keepalive_worker(self):
        # Small UDP packets every 1.5 s stop the modem from dropping idle CA carriers
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        payload = b'\x00' * 64
        while True:
            if self.force_ca_active and self.active_engine:
                try:
                    for _ in range(3):
                        sock.sendto(payload, ('1.1.1.1', 53))
                except OSError:
                    pass
            time.sleep(1.5)

    # ------------------------------------------------------------------ antenna and ports

    def toggle_alignment_mode(self):
        if not self.active_engine:
            return
        if not self.alignment_active:
            self.alignment_active = True
            self.peak_rsrp = -140
            self.peak_sinr = -30
            self.btn_align_toggle.configure(text=tr('Stop meter'), fg_color=COLOR_DANGER)
            threading.Thread(target=self._alignment_worker, daemon=True).start()
        else:
            self.alignment_active = False
            self.btn_align_toggle.configure(text=tr('Start live meter'), fg_color=COLOR_SUCCESS)

    def _alignment_worker(self):
        while self.alignment_active and self.active_engine:
            try:
                s = self._read_unified_signal()
                r4 = parse_db_num(s['rsrp_str'])
                s4 = parse_db_num(s['sinr_str'])
                if -140 < r4 and r4 > self.peak_rsrp:
                    self.peak_rsrp = r4
                if -50 < s4 and s4 > self.peak_sinr:
                    self.peak_sinr = s4

                norm_r4 = max(0.0, min(1.0, (r4 + 125) / 60.0)) if r4 > -140 else 0.0
                norm_s4 = max(0.0, min(1.0, (s4 + 5) / 35.0)) if s4 > -50 else 0.0

                self.ui_call(self.bar_rsrp.set, norm_r4)
                self.ui_call(self.bar_sinr.set, norm_s4)
                self.ui_call(self.lbl_bar_rsrp.configure, text=f"RSRP: {s['rsrp_str']} | Peak: {self.peak_rsrp}dBm")
                self.ui_call(self.lbl_bar_sinr.configure, text=f"SINR: {s['sinr_str']} | Peak: {self.peak_sinr}dB")

                # Higher pitch means a better signal
                if self.alignment_sound_on and winsound and r4 > -135:
                    freq = max(300, min(2400, int(400 + norm_r4 * 700 + norm_s4 * 700)))
                    winsound.Beep(freq, 110)
            except Exception:
                pass
            time.sleep(1.0)

    def apply_antenna_mode(self):
        if not self.active_engine:
            return
        ant_code = self.antenna_names.get(self.ant_combo.get(), '2')

        def _task():
            try:
                if self.active_engine == 'zte':
                    self.zte_client.set_antenna_mode(ant_code)
                elif self.active_engine == 'huawei':
                    for endpoint, key in (('device/antenna_set_type', 'antennasettype'), ('device/antenna_type', 'antennatype')):
                        try:
                            self._safe_post_set(endpoint, {key: ant_code})
                        except Exception:
                            pass
                self.log(tr('Antenna setting sent to the router.'))
            except Exception as e:
                self.log(tr('Could not set the antenna: {error}', error=e))

        threading.Thread(target=_task, daemon=True).start()

    def apply_gaming_nat(self, enable=True):
        if not self.active_engine:
            return
        pc_ip = self.dmz_ip_entry.get().strip()
        status = 1 if enable else 0

        def _task():
            try:
                if self.active_engine == 'zte':
                    self.zte_client.set_dmz_upnp(pc_ip, enable=enable)
                elif self.active_engine == 'huawei':
                    for endpoint, payload in (('security/dmz', {'DmzStatus': status, 'DmzIPAddress': pc_ip}),
                                              ('security/upnp', {'UpnpStatus': status})):
                        try:
                            self._safe_post_set(endpoint, payload)
                        except Exception:
                            pass
                self.log(tr('Gaming port settings updated on the router.'))
            except Exception as e:
                self.log(tr('Error: {error}', error=e))

        threading.Thread(target=_task, daemon=True).start()

    def apply_windows_dns_and_tcp(self):
        dns1, dns2 = self.dns_names.get(self.dns_preset_combo.get(), (None, None))

        def _task():
            flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
            applied = False
            # Default adapter names on English/Spanish and Arabic Windows
            for adapter in ('Wi-Fi', 'Ethernet', 'إيثرنت', 'واي فاي'):
                try:
                    if dns1:
                        res = subprocess.run(['netsh', 'interface', 'ip', 'set', 'dns', f'name={adapter}', 'static', dns1],
                                             capture_output=True, creationflags=flags, timeout=3)
                        subprocess.run(['netsh', 'interface', 'ip', 'add', 'dns', f'name={adapter}', dns2, 'index=2'],
                                       capture_output=True, creationflags=flags, timeout=3)
                    else:
                        res = subprocess.run(['netsh', 'interface', 'ip', 'set', 'dns', f'name={adapter}', 'dhcp'],
                                             capture_output=True, creationflags=flags, timeout=3)
                    applied = applied or res.returncode == 0
                except (OSError, subprocess.SubprocessError):
                    pass
            for cmd in (['ipconfig', '/flushdns'],
                        ['netsh', 'int', 'tcp', 'set', 'global', 'autotuninglevel=normal'],
                        ['netsh', 'int', 'tcp', 'set', 'global', 'timestamps=disabled']):
                try:
                    subprocess.run(cmd, capture_output=True, creationflags=flags, timeout=3)
                except (OSError, subprocess.SubprocessError):
                    pass
            if applied:
                self.log(tr('DNS and network settings applied.'))
            else:
                self.log(tr("Windows didn't accept the DNS change. Run the app as administrator, or set the DNS in your network adapter settings."))

        threading.Thread(target=_task, daemon=True).start()

    # ------------------------------------------------------------------ SMS

    def fetch_router_sms(self):
        if not self.active_engine:
            return

        def _task():
            msgs = []
            try:
                if self.active_engine == 'tplink':
                    with self.api_lock:
                        msgs = self.tplink_client.get_sms_list()
                elif self.active_engine == 'zte':
                    msgs = self.zte_client.get_sms_list()
                else:
                    with self.api_lock:
                        data = self.client.sms.get_sms_list(1, box_type=1, read_count=15)
                    raw = data.get('Messages', {}).get('Message', [])
                    if isinstance(raw, dict):
                        raw = [raw]
                    msgs = [{'phone': m.get('Phone', ''), 'date': m.get('Date', ''), 'content': m.get('Content', '')} for m in raw]
            except Exception as e:
                self.log(tr('Could not read messages: {error}', error=e))

            def _show():
                self.sms_box.delete('1.0', 'end')
                if not msgs:
                    self.sms_box.insert('end', tr('No messages in the inbox.') + '\n')
                for idx, m in enumerate(msgs, 1):
                    self.sms_box.insert('end', f"[{idx}] {m['phone']} ({m['date']})\n{m['content']}\n" + '-' * 55 + '\n')
            self.ui_call(_show)

        threading.Thread(target=_task, daemon=True).start()

    def send_router_sms(self):
        if not self.active_engine:
            return
        phone = self.sms_to_entry.get().strip()
        body = self.sms_body_entry.get().strip()
        if not phone or not body:
            return

        def _task():
            try:
                if self.active_engine == 'tplink':
                    with self.api_lock:
                        self.tplink_client.send_sms(phone, body)
                elif self.active_engine == 'huawei':
                    with self.api_lock:
                        self.client.sms.send_sms([phone], body)
                self.log(tr('Message sent.'))
                time.sleep(2)
                self.fetch_router_sms()
            except Exception as e:
                self.log(tr('Could not send the message: {error}', error=e))

        threading.Thread(target=_task, daemon=True).start()

    # ------------------------------------------------------------------ SIM PIN

    def _interpret_sim_state(self, raw):
        """Turn a Huawei SimState code or a ZTE pin_status into (state, label, color).

        state is 'ready', 'pin', 'puk', 'missing', 'checking' or 'unknown'.
        """
        s = str(raw).strip()
        huawei = {
            '255': ('missing', tr('No SIM card'), COLOR_DANGER),
            '256': ('checking', tr('Checking...'), COLOR_WARN),
            '257': ('ready', tr('SIM ready ✓'), COLOR_SUCCESS),
            '258': ('ready', tr('PIN disabled (ready)'), COLOR_SUCCESS),
            '259': ('pin', tr('PIN required'), COLOR_WARN),
            '260': ('puk', tr('PUK required'), COLOR_DANGER),
            '261': ('pin', tr('PIN2 required'), COLOR_WARN),
            '262': ('puk', tr('PUK2 required'), COLOR_DANGER),
        }
        if s in huawei:
            return huawei[s]
        # ZTE: ready / pin_verification_passed / pin_disabled / pin_needed / puk_needed
        low = s.lower()
        if 'puk' in low:
            return 'puk', tr('PUK required'), COLOR_DANGER
        if 'ready' in low or 'pass' in low or 'normal' in low:
            return 'ready', tr('SIM ready ✓'), COLOR_SUCCESS
        if 'disabled' in low:
            return 'ready', tr('PIN disabled (ready)'), COLOR_SUCCESS
        if 'pin' in low:
            return 'pin', tr('PIN required'), COLOR_WARN
        return 'unknown', tr('SIM status: {state}', state=s), COLOR_TEXT_MUTED

    def _read_sim_state(self):
        """(state, PIN tries left, PUK tries left) for the connected router, or None."""
        try:
            if self.active_engine == 'huawei':
                with self.api_lock:
                    st = self.client.pin.status() or {}
                return str(st.get('SimState', '')), st.get('SimPinTimes', '?'), st.get('SimPukTimes', '?')
            if self.active_engine == 'zte':
                st = self.zte_client.get_pin_status() or {}
                return str(st.get('pin_status', '')), st.get('pinnumber', '?'), st.get('puknumber', '?')
            if self.active_engine == 'tplink':
                with self.api_lock:
                    s = self.tplink_client.get_signal()
                return str(s.get('sim_status', '')), '?', '?'
        except Exception as e:
            self.log(tr('Could not read the SIM status: {error}', error=e))
        return None

    def refresh_pin_status(self):
        if not self.active_engine:
            self.log(tr('Connect to the router first.'))
            return

        def _task():
            info = self._read_sim_state()
            if info:
                state_raw, pin_tries, puk_tries = info
                _, label, color = self._interpret_sim_state(state_raw)
                full = tr('{status}  |  PIN tries left: {pin}, PUK: {puk}', status=label, pin=pin_tries, puk=puk_tries)
                self.ui_call(self.lbl_pin_status.configure, text=full, text_color=color)
                self.log(tr('SIM status: {state}', state=full))
            # Huawei/Brovi also tell us whether the modem is locked to a carrier
            if self.active_engine == 'huawei':
                try:
                    with self.api_lock:
                        sl = self.client.pin.simlock() or {}
                    lock_raw = str(sl.get('simlockenable', sl.get('Simlockenable', '?')))
                    tries = sl.get('timesremain', sl.get('Timesremain', '?'))
                    locked = lock_raw in ('1', 'true', 'True')
                    status = (tr('Network lock: on (the modem is locked to one carrier) ✗') if locked
                              else tr('Network lock: off (the modem works with any carrier) ✓'))
                    self.log(tr('{status} | Unlock attempts left: {tries}', status=status, tries=tries))
                    if locked:
                        self.log(tr("Removing the network lock needs an unlock (NCK) code from your carrier. The app can't do it."))
                except Exception as e:
                    self.log(tr('Could not read the network lock: {error}', error=e))

        threading.Thread(target=_task, daemon=True).start()

    def enter_sim_pin(self):
        if not self.active_engine:
            self.log(tr('Connect to the router first.'))
            return
        pin = self.pin_entry.get().strip()
        if not pin.isdigit() or not 4 <= len(pin) <= 8:
            self.log(tr('Enter a valid PIN (4 to 8 digits).'))
            return

        def _task():
            try:
                if self.active_engine == 'huawei':
                    with self.api_lock:
                        self.client.pin.operate('0', current_pin=pin)
                    ok = True
                elif self.active_engine == 'zte':
                    ok = self.zte_client.enter_pin(pin)
                else:
                    self.log(tr("Entering the PIN isn't supported for this model yet."))
                    return
                if ok:
                    self.saved_sim_pin = pin
                    self.log(tr('PIN accepted. Updating the status...'))
                    if self.auto_pin_active:
                        self._save_pin_to_router(pin)
                        self.auto_save_active_profile()
                else:
                    self.log(tr('PIN rejected. Check the code and how many tries are left.'))
                time.sleep(2)
                self.refresh_pin_status()
                self.refresh_signal()
            except Exception as e:
                self.log(tr('PIN error: {error}', error=e))
                self.refresh_pin_status()

        threading.Thread(target=_task, daemon=True).start()

    def enter_sim_puk(self):
        if not self.active_engine:
            self.log(tr('Connect to the router first.'))
            return
        puk = self.puk_entry.get().strip()
        new_pin = self.newpin_entry.get().strip()
        if not puk.isdigit() or len(puk) != 8:
            self.log(tr('The PUK must be 8 digits.'))
            return
        if not new_pin.isdigit() or not 4 <= len(new_pin) <= 8:
            self.log(tr('Enter a valid new PIN (4 to 8 digits).'))
            return

        def _task():
            try:
                if self.active_engine == 'huawei':
                    with self.api_lock:
                        self.client.pin.operate('4', new_pin=new_pin, puk_code=puk)
                    ok = True
                elif self.active_engine == 'zte':
                    ok = self.zte_client.enter_puk(puk, new_pin)
                else:
                    self.log(tr("Unlocking with the PUK isn't supported for this model yet."))
                    return
                if ok:
                    self.saved_sim_pin = new_pin
                    self.log(tr('SIM unlocked with the PUK and the new PIN is set.'))
                else:
                    self.log(tr('PUK rejected. Careful: tries are limited and the SIM can be blocked for good.'))
                time.sleep(2)
                self.refresh_pin_status()
                self.refresh_signal()
            except Exception as e:
                self.log(tr('PUK error: {error}', error=e))
                self.refresh_pin_status()

        threading.Thread(target=_task, daemon=True).start()

    def _save_pin_to_router(self, pin):
        """Ask the router to store the PIN and enter it by itself on boot."""
        try:
            if self.active_engine == 'huawei':
                with self.api_lock:
                    try:
                        self.client.pin.save_pin()
                    except Exception:
                        pass
            elif self.active_engine == 'zte':
                self.zte_client.set_pin_autosave(pin, enable=True)
            self.log(tr('PIN saved in the router so it unlocks the SIM on boot.'))
        except Exception as e:
            self.log(tr('Could not save the PIN in the router: {error}', error=e))

    def toggle_auto_pin(self):
        self.auto_pin_active = self.auto_pin_switch.get() == 1
        if self.auto_pin_active:
            pin = self.pin_entry.get().strip()
            if pin.isdigit():
                self.saved_sim_pin = pin
            self.log(tr('Auto unlock on. The saved PIN will be entered every time you connect.'))
            self.auto_save_active_profile()
        else:
            self.log(tr('Auto unlock off.'))

    def _auto_unlock_pin_if_needed(self):
        """After connecting: if the SIM wants its PIN and we have one saved, enter it."""
        if not self.auto_pin_active or not self.saved_sim_pin:
            return
        info = self._read_sim_state()
        if not info:
            return
        state, _, _ = self._interpret_sim_state(info[0])
        if state != 'pin':
            return
        self.log(tr('The SIM is locked. Unlocking it with the saved PIN...'))
        try:
            if self.active_engine == 'huawei':
                with self.api_lock:
                    self.client.pin.operate('0', current_pin=self.saved_sim_pin)
            elif self.active_engine == 'zte':
                self.zte_client.enter_pin(self.saved_sim_pin)
            time.sleep(2)
            self.refresh_pin_status()
        except Exception as e:
            self.log(tr('Auto unlock failed: {error}', error=e))

    def reboot_router(self):
        if not self.active_engine:
            return
        if not msgbox.askyesno(tr('Confirm'), tr('Restart the router now?')):
            return

        def _task():
            try:
                if self.active_engine == 'tplink':
                    self.tplink_client.reboot()
                elif self.active_engine == 'zte':
                    self.zte_client.reboot()
                else:
                    self._safe_post_set('device/control', {'Control': 1})
                self.log(tr('Reboot command sent.'))
            except Exception as e:
                self.log(tr('Error: {error}', error=e))

        threading.Thread(target=_task, daemon=True).start()

    # ------------------------------------------------------------------ signal

    def _decode_locked_hex_to_bands(self, hex_str):
        try:
            clean = str(hex_str).strip().upper().replace('0X', '')
            if clean in ('7FFFFFFFFFFFFFFF', '7A0080800D5', 'AUTO', ''):
                if self.locked_nr_list:
                    return 'Auto 4G + ' + '+'.join(f'n{n}' for n in self.locked_nr_list)
                return 'Auto All Bands'
            value = int(clean, 16)
            active = [f'B{b}' for b in range(1, 65) if value & (1 << (b - 1))]
            active.extend(f'n{n}' for n in self.locked_nr_list)
            return ' + '.join(active) if active else clean
        except ValueError:
            return str(hex_str)

    @staticmethod
    def _unify_signal(s, locked_summary):
        """Controller signal dict -> the keys the UI uses."""
        return {
            'primary_b': str(s.get('primary_b') or '').replace('B', '').strip(),
            'band_disp': s.get('band', '--'),
            'rsrp_str': str(s.get('rsrp_4g') or '--'),
            'rsrq_str': str(s.get('rsrq_4g') or '--'),
            'sinr_str': str(s.get('sinr_4g') or '--'),
            'rsrp_5g': str(s.get('rsrp_5g') or '--'),
            'sinr_5g': str(s.get('sinr_5g') or '--'),
            'cell_id': str(s.get('cell_id') or '--'),
            'pci': str(s.get('pci') or '--'),
            'earfcn': str(s.get('earfcn') or '--'),
            'locked_summary': str(locked_summary or 'Auto All Bands'),
        }

    def _read_unified_signal(self):
        if self.active_engine == 'tplink':
            with self.api_lock:
                s = self.tplink_client.get_signal()
            return self._unify_signal(s, s.get('locked_hex'))
        if self.active_engine == 'zte':
            s = self.zte_client.get_signal()
            return self._unify_signal(s, self._decode_locked_hex_to_bands(self.locked_hex_target))

        sig = self._safe_get_signal()
        band = str(sig.get('band') or '').replace('B', '').replace('b', '').strip()
        if band in ('None', '--'):
            band = ''
        return {
            'primary_b': band,
            'band_disp': f'B{band}' if band else 'Auto',
            'rsrp_str': str(sig.get('rsrp') or '--'),
            'rsrq_str': str(sig.get('rsrq') or '--'),
            'sinr_str': str(sig.get('sinr') or '--'),
            'rsrp_5g': str(sig.get('nrrsrp') or '--'),
            'sinr_5g': str(sig.get('nrsinr') or '--'),
            'cell_id': str(sig.get('cell_id') or '--'),
            'pci': str(sig.get('pci') or '--'),
            'earfcn': str(sig.get('earfcn') or sig.get('dlfrequency') or '--'),
            'locked_summary': self._decode_locked_hex_to_bands(self.locked_hex_target),
        }

    def _apply_signal_dict_to_ui(self, s):
        r4 = parse_db_num(s['rsrp_str'])
        rq4 = parse_db_num(s['rsrq_str'])
        sn4 = parse_db_num(s['sinr_str'])
        r5 = parse_db_num(s['rsrp_5g'])

        distance, congestion, cong_color, _ = describe_tower(r4 if r4 > -140 else r5, rq4, sn4, connected=True)
        quality, quality_color = self.evaluate_link_quality(s['rsrp_str'], s['sinr_str'], s['rsrp_5g'], is_connected=True)

        locked = s.get('locked_summary') or self._decode_locked_hex_to_bands(self.locked_hex_target)
        nr_active = r5 > -140

        # When the router reports only "Auto", show the lock we applied instead
        if '+' in locked and 'Auto' not in locked and s['band_disp'] == 'Auto':
            bands_template, bands = tr_noop('Locked: {bands}'), f'[{locked}]'
        else:
            bands_template, bands = tr_noop('Active: {bands}'), s['band_disp']
        if nr_active and '5G' not in bands and 'n' not in bands:
            bands += ' + 5G NR'

        self.ui_call(self.lbl_bands.configure, text=tr(bands_template, bands=bands))
        self.ui_call(self.lbl_hex.configure, text=tr('Locked: {bands}', bands=locked))
        self.ui_call(self.lbl_4g.configure, text=f"4G RSRP: {s['rsrp_str']} | SINR: {s['sinr_str']} | RSRQ: {s['rsrq_str']}")
        self.ui_call(self.lbl_5g.configure, text=f"5G NR: {s['rsrp_5g'] if nr_active else tr('Off')} | SINR: {s['sinr_5g']}")
        self.ui_call(self.lbl_cell.configure, text=f"Cell: {s['cell_id']} | PCI: {s['pci']} | EARFCN: {s['earfcn']}")
        self.ui_call(self.lbl_congestion.configure, text=f'{distance} — {congestion}', text_color=cong_color)
        self.ui_call(self.lbl_quality.configure, text=quality, text_color=quality_color)

    def refresh_signal(self):
        if not self.active_engine:
            return

        def _task():
            try:
                self._apply_signal_dict_to_ui(self._read_unified_signal())
            except Exception as e:
                self.log(tr('Could not read the signal: {error}', error=e))

        threading.Thread(target=_task, daemon=True).start()

    # ------------------------------------------------------------------ scans and benchmarks

    def scan_towers(self):
        if not self.active_engine or self.is_running_task:
            return

        def _task():
            self.is_running_task = True
            saved_hex = self.locked_hex_target
            saved_mode = self.locked_mode_target
            saved_nr = list(self.locked_nr_list)
            try:
                self.log('=' * 75)
                self.log(tr('Starting the tower scan (distance and congestion per band)...'))
                found = []

                for band_label, band_number, band_hex in RADAR_SCAN_BANDS:
                    try:
                        self.log(tr('Testing {band}...', band=band_label))
                        self.apply_band_raw(band_hex, '00', silent=True, allow_reattach=False)

                        best = None
                        for _ in range(4):
                            time.sleep(1.5)
                            try:
                                s = self._read_unified_signal()
                                if parse_db_num(s['rsrp_str']) > -140 or parse_db_num(s['rsrp_5g']) > -140:
                                    best = s
                                    break
                            except Exception:
                                pass

                        ping_ms, _ = self.measure_ping('1.1.1.1', count=2)
                        if not best:
                            self.log(tr('   [--] No signal on {band}', band=band_label))
                            continue

                        r4 = parse_db_num(best['rsrp_str'])
                        rq4 = parse_db_num(best['rsrq_str'])
                        sn4 = parse_db_num(best['sinr_str'])
                        r5 = parse_db_num(best['rsrp_5g'])
                        rsrp = r4 if r4 > -140 else (r5 if r5 > -140 else -999)
                        if rsrp <= -140:
                            continue

                        distance, congestion, _, level = describe_tower(rsrp, rq4, sn4, connected=True)
                        penalty = {'high': 15, 'medium': 5}.get(level, 0)
                        score = rsrp + (sn4 if sn4 > -90 else 0) * 1.2 - penalty
                        found.append({
                            'band': band_label,
                            'b_num': band_number,
                            'score': score,
                            'rsrp_str': best['rsrp_str'],
                            'sinr_str': best['sinr_str'],
                            'pci': best['pci'],
                            'earfcn': best['earfcn'],
                            'dist': distance,
                            'cong': congestion,
                        })
                        self.log(f"   [OK] {band_label} | RSRP:{best['rsrp_str']} | RSRQ:{best['rsrq_str']} | "
                                 f"PCI:{best['pci']} | Ping:{ping_ms if ping_ms < 900 else '--'}ms — {distance}, {congestion}")
                    except Exception:
                        pass

                found.sort(key=lambda x: x['score'], reverse=True)
                self.log('-' * 75)
                if found:
                    self.log(tr('Scan results, least congested and closest first:'))
                    for idx, t in enumerate(found, 1):
                        self.log(f"{idx}. {t['band']:<14} | RSRP:{t['rsrp_str']:<8} | SINR:{t['sinr_str']:<6} | "
                                 f"PCI:{t['pci']:<4} | EARFCN:{t['earfcn']:<6} — {t['dist']} ({t['cong']})")
                    best_names = ' + '.join(f"B{t['b_num']}" for t in found[:3])
                    summary = tr('Best bands: {bands} (best PCI: {pci})', bands=best_names, pci=found[0]['pci'])
                    self.ui_call(self.lbl_radar_best.configure, text=summary)
                    self.log(tr('Result: {summary}', summary=summary))
                else:
                    self.log(tr('No band responded.'))
                self.log('=' * 75)

                # Put back whatever was locked before the scan
                self.apply_band_raw(saved_hex, saved_mode, saved_nr, silent=True, allow_reattach=True)
                time.sleep(2.5)
                self.refresh_signal()
            finally:
                self.is_running_task = False

        threading.Thread(target=_task, daemon=True).start()

    def measure_ping(self, host, count=5):
        """Average ping and jitter in ms using Windows ping.exe. 999 means no reply."""
        pings = []
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        for _ in range(count):
            try:
                res = subprocess.run(['ping', '-n', '1', '-w', '1000', host], startupinfo=startupinfo,
                                     capture_output=True, text=True, encoding=CONSOLE_ENCODING,
                                     errors='ignore', timeout=2)
                match = PING_TIME_RE.search((res.stdout or '') + '\n' + (res.stderr or ''))
                if match:
                    pings.append(int(match.group(1)))
            except (OSError, subprocess.SubprocessError):
                pass
            time.sleep(0.12)

        if not pings:
            return 999.0, 999.0
        avg = round(sum(pings) / len(pings), 1)
        if len(pings) < 2:
            return avg, 0.0
        jitter = round(sum(abs(pings[i] - pings[i - 1]) for i in range(1, len(pings))) / (len(pings) - 1), 1)
        return avg, jitter

    def _benchmark_presets(self):
        return [(bands, mask) for bands, mask, _ in BAND_PRESETS if mask != 'AUTO']

    def start_ping_benchmark(self):
        if not self.active_engine or self.is_running_task:
            return
        target_ip = PING_SERVERS.get(self.ping_server_combo.get(), '1.1.1.1')

        def _task():
            self.is_running_task = True
            try:
                self.log(tr('Searching for the most stable band for gaming...'))
                results = []
                for bands, mask in self._benchmark_presets():
                    self.log(tr('Testing {band}...', band=bands))
                    try:
                        self.apply_band_raw(mask, '00', silent=True, allow_reattach=True)
                        time.sleep(4.5)
                        avg_p, jitter = self.measure_ping(target_ip, count=5)
                        self.log(f'   --> Ping: {avg_p} ms | Jitter: {jitter} ms')
                        results.append((round(avg_p + jitter * 1.5, 1), avg_p, bands, mask))
                    except Exception:
                        pass

                if results:
                    results.sort(key=lambda r: r[0])
                    _, best_ping, best_bands, best_mask = results[0]
                    self.log(tr('Locked the best gaming band: {band} (ping {ping}ms)', band=best_bands, ping=best_ping))
                    self.apply_band_raw(best_mask, '00', silent=False, allow_reattach=True)
                    time.sleep(3)
                    self.refresh_signal()
            finally:
                self.is_running_task = False

        threading.Thread(target=_task, daemon=True).start()

    def start_speed_benchmark(self):
        if not self.active_engine or self.is_running_task:
            return

        def _task():
            self.is_running_task = True
            try:
                self.log(tr('Searching for the fastest band for downloads...'))
                results = []
                for bands, mask in self._benchmark_presets():
                    self.log(tr('Testing speed on {band}...', band=bands))
                    try:
                        self.apply_band_raw(mask, '00', silent=True, allow_reattach=True)
                        time.sleep(4.5)
                        mbps = self._measure_accurate_download_mbps(duration_sec=6.5, update_ui=True)
                        self.log(f'   --> Speed: {mbps} Mbps')
                        results.append((mbps, bands, mask))
                    except Exception:
                        pass

                if results:
                    results.sort(key=lambda r: r[0], reverse=True)
                    best_mbps, best_bands, best_mask = results[0]
                    self.log(tr('Locked the fastest band: {band} ({mbps} Mbps)', band=best_bands, mbps=best_mbps))
                    self.apply_band_raw(best_mask, '00', silent=False, allow_reattach=True)
                    time.sleep(3)
                    self.refresh_signal()
            finally:
                self.is_running_task = False

        threading.Thread(target=_task, daemon=True).start()


def main():
    settings = load_settings()
    set_language((os.environ.get('DS1_LANG') or settings.get('language') or system_language()).lower())

    ctk.set_appearance_mode('Dark')
    ctk.set_default_color_theme('blue')
    try:
        ctk.ThemeManager.theme['CTkFont']['family'] = 'Segoe UI'
    except (KeyError, TypeError):
        pass

    try:
        RouterLockApp(settings).mainloop()
    except Exception:
        details = traceback.format_exc()
        print(details, file=sys.stderr)
        msgbox.showerror(APP_NAME, tr('The app could not start:') + '\n\n' + details)


if __name__ == '__main__':
    main()
