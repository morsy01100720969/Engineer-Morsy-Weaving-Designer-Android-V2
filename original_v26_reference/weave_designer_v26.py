import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk
import json
import math
import os
import sys
import subprocess
import tempfile
from datetime import datetime
from tieup_library import TieUpWeaveLibrary


class YarnAndGsmCalculator:
    """وحدة حسابات النمر وتحويلاتها وحساب GSM للقماش المنسوج."""

    @staticmethod
    def to_tex(value, system):
        if value <= 0:
            raise ValueError("قيمة النمرة يجب أن تكون أكبر من الصفر.")
        system = system.upper()
        if system == "TEX":
            return float(value)
        if system == "DENIER":
            return float(value) / 9.0
        if system == "NM":
            return 1000.0 / float(value)
        if system == "NE":
            return 590.54117 / float(value)
        if system == "LEA":
            return 1653.5245 / float(value)
        raise ValueError(f"نظام نمرة غير مدعوم: {system}")

    @staticmethod
    def from_tex(tex_val, target_system):
        target = target_system.upper()
        if target == "TEX":
            return tex_val
        if target == "DENIER":
            return tex_val * 9.0
        if target == "NM":
            return 1000.0 / tex_val
        if target == "NE":
            return 590.54117 / tex_val
        if target == "LEA":
            return 1653.5245 / tex_val
        raise ValueError(f"نظام نمرة غير مدعوم: {target}")

    @classmethod
    def convert_count(cls, value, from_sys):
        tex = cls.to_tex(value, from_sys)
        return {
            "Tex": round(tex, 3),
            "Denier": round(cls.from_tex(tex, "DENIER"), 2),
            "Nm": round(cls.from_tex(tex, "NM"), 2),
            "Ne": round(cls.from_tex(tex, "NE"), 2),
            "Lea": round(cls.from_tex(tex, "LEA"), 2),
        }

    @classmethod
    def calculate_fabric_gsm(cls, warp_ends_per_cm, weft_picks_per_cm,
                             warp_count, warp_sys, warp_crimp_pct,
                             weft_count, weft_sys, weft_crimp_pct):
        warp_tex = cls.to_tex(warp_count, warp_sys)
        weft_tex = cls.to_tex(weft_count, weft_sys)

        warp_len_m = (warp_ends_per_cm * 100.0) * 1.0 * (1.0 + warp_crimp_pct / 100.0)
        weft_len_m = (weft_picks_per_cm * 100.0) * 1.0 * (1.0 + weft_crimp_pct / 100.0)

        warp_gsm = (warp_len_m * warp_tex) / 1000.0
        weft_gsm = (weft_len_m * weft_tex) / 1000.0
        total_gsm = warp_gsm + weft_gsm

        return {
            "warp_tex": round(warp_tex, 3),
            "weft_tex": round(weft_tex, 3),
            "warp_gsm": round(warp_gsm, 2),
            "weft_gsm": round(weft_gsm, 2),
            "total_gsm": round(total_gsm, 2),
        }


class WeavingDesignerApp:
    MAX_WARP_ENDS = 50000
    MAX_WEFT_PICKS = 50000
    MAX_DRAW_WARP_CELLS = 600
    MAX_DRAW_WEFT_CELLS = 600

    def __init__(self, root):
        self.root = root
        self.root.title("Eng. Morsy — Modern Textile Weave & Production Studio")
        self.root.geometry("1460x840")
        self.root.configure(bg="#FFFFFF")

        self.shafts = 4
        self.treadles = 4
        self.warp_ends = 68
        self.weft_picks = 52
        self.cell_size = 14
        # نظام التحريك الافتراضي: رباط الدوس (Tie-up / Treadles)
        self.mode = "tieup"

        # الأداة النشطة: "pen" (القلم)، "eraser" (الممحاة)، "warp" (تحديد السدى)، "weft" (تحديد اللحمة)
        self.active_tool = "pen"
        self.active_sel_tool = None

        # سجل التراجع (Undo) والإعادة (Redo)
        self.undo_stack = []
        self.redo_stack = []
        self.max_history = 60
        self._stroke_snapshot_taken = False
        self.line_mode = False
        self.line_start_target = None
        self.line_end_target = None
        self.selections = {
            "warp": {
                "start_cell": (0, 0),
                "end_cell": (min(7, self.warp_ends - 1), self.shafts - 1),
                "start_px": None,
                "end_px": None,
            },
            "weft": {
                "start_cell": (0, 0),
                "end_cell": (min(self.treadles - 1, 3), min(7, self.weft_picks - 1)),
                "start_px": None,
                "end_px": None,
            },
        }
        self.dragging_sel_kind = None  # "warp" أو "weft" أثناء السحب
        self._moving_selection = None  # بيانات تحريك المنطقة المحددة بالسحب
        self.clipboard_warp = None
        self.clipboard_weft = None
        # مناطق تحديد Peg Plan المميزة مع عدد التكرارات المطلوب بجوار كل منطقة
        self.pegplan_zones = []  # [{"start_row": int, "end_row": int, "start_col": int, "end_col": int, "repeats": int, "color": str}]
        self.dragging_peg_zone = None
        self.peg_zone_palette = ["#8B5CF6", "#EC4899", "#06B6D4", "#10B981", "#F59E0B", "#EF4444"]

        self.default_warp_color = "#E91E63"
        self.default_weft_color = "#FFFFFF"
        self.active_palette_color = "#E91E63"
        self.color_slot_labels = ["a", "b", "c", "d", "e", "f", "g", "h"]
        self.max_colorway_rows = 5
        self.active_colorway_idx = 0
        self.colorways = [
            {
                "name": "ميرياج 1",
                "warp_slots": {
                    "a": "#E2E8F0", "b": "#0EA5E9", "c": "#CBD5E1", "d": "#22C55E",
                    "e": "#E11D48", "f": "#2563EB", "g": "#F97316", "h": "#FB7185",
                },
                "weft_slots": {
                    "a": "#E2E8F0", "b": "#22D3EE", "c": "#E11D48", "d": "#16A34A",
                    "e": "#2563EB", "f": "#0284C7", "g": "#F97316", "h": "#15803D",
                },
            },
            {
                "name": "ميرياج 2",
                "warp_slots": {
                    "a": "#FEF08A", "b": "#1E3A8A", "c": "#F97316", "d": "#0D9488",
                    "e": "#DC2626", "f": "#4F46E5", "g": "#EAB308", "h": "#111827",
                },
                "weft_slots": {
                    "a": "#FFFFFF", "b": "#1E3A8A", "c": "#F97316", "d": "#0D9488",
                    "e": "#DC2626", "f": "#4F46E5", "g": "#EAB308", "h": "#111827",
                },
            },
        ]
        self.warp_palette_slots = dict(self.colorways[0]["warp_slots"])
        self.weft_palette_slots = dict(self.colorways[0]["weft_slots"])
        self.warp_repeat_pattern_str = "a,b"
        self.weft_repeat_pattern_str = "a,b"
        self.color_palette_win = None
        self.tools_win = None
        self.mini_sample_win = None
        self.random_draw_active = False
        self.warp_repeat_mode = "طردي"
        self.weft_repeat_mode = "طردي"

        # إعدادات القماش المزدوج: 0 = فتل الوجه، 1 = فتل الظهر
        self.double_cloth_enabled = False
        self.active_warp_layer = "face"
        self.warp_layer_assignments = [0 for _ in range(self.warp_ends)]
        # خلايا مستقلة لكل طبقة؛ None تعني استخدام التعاشق الأساسي حتى يتم رسم الخلية
        self.double_layer_lifts = {
            "face": [[None for _ in range(self.warp_ends)] for _ in range(self.weft_picks)],
            "back": [[None for _ in range(self.warp_ends)] for _ in range(self.weft_picks)],
        }
        self._double_preview_window = None
        self._double_preview_canvas = None
        self._double_preview_photo = None
        self._double_preview_side = "face"

        # مناطق كثافة السدى واللحمة: كل منطقة تحفظ مجالها وقيمة الكثافة الفعلية
        self.density_zones = []

        self.last_drag_cell = None
        if self._stroke_snapshot_taken:
            self._push_history_snapshot(clear_redo=True)
            self._stroke_snapshot_taken = False
        self.drag_target_val = 1
        self.prod_db_path = "morsy_production_data.json"

        self.init_data()
        self.logo_img = None
        self._load_brand_logo()
        if self.logo_img is not None:
            try:
                self.root.iconphoto(False, self.logo_img)
            except Exception:
                pass
        self.build_toolbar()
        self.build_subbar()
        self.build_canvas_area()
        self.sync_count_boxes()
        self.refresh_selection_buttons()
        self.draw_all()
        self.refresh_followup_bar()
        self._push_history_snapshot(clear_redo=True)
        self.refresh_followup_bar()
        self.root.bind("<Control-z>", lambda _e: self.undo())
        self.root.bind("<Control-Z>", lambda _e: self.undo())
        self.root.bind("<Control-y>", lambda _e: self.redo())
        self.root.bind("<Control-Y>", lambda _e: self.redo())

    def init_data(self):
        self.tieup = [[0 for _ in range(self.treadles)] for _ in range(self.shafts)]
        self.pegplan = [[0 for _ in range(self.weft_picks)] for _ in range(self.shafts)]

        for i in range(min(self.shafts, self.treadles)):
            self.tieup[i][i] = 1
            if self.shafts >= 4 and self.treadles >= 4:
                self.tieup[(i + 1) % self.shafts][i] = 1

        self.threading = [[0 for _ in range(self.warp_ends)] for _ in range(self.shafts)]
        pattern = [0, 1, 2, 3, 2, 1]
        for x in range(self.warp_ends):
            s = pattern[x % len(pattern)] % self.shafts
            self.threading[s][x] = 1

        self.treadling = [[0 for _ in range(self.treadles)] for _ in range(self.weft_picks)]
        for y in range(self.weft_picks):
            t = pattern[y % len(pattern)] % self.treadles
            self.treadling[y][t] = 1

        self.sync_pegplan_from_tieup()
        self.warp_colors = [self.default_warp_color for _ in range(self.warp_ends)]
        self.weft_colors = [self.default_weft_color for _ in range(self.weft_picks)]

    def sync_pegplan_from_tieup(self):
        self.pegplan = [[0 for _ in range(self.weft_picks)] for _ in range(self.shafts)]
        for y in range(self.weft_picks):
            active_treadles = [t for t in range(self.treadles) if self.treadling[y][t] == 1]
            for s in range(self.shafts):
                if any(self.tieup[s][t] == 1 for t in active_treadles):
                    self.pegplan[s][y] = 1

    def _tile_list_to_length(self, seq, target_len, fallback_val):
        if target_len <= 0:
            return []
        if not seq:
            return [fallback_val for _ in range(target_len)]
        if len(seq) >= target_len:
            return seq[:target_len]
        out = []
        n = len(seq)
        for i in range(target_len):
            out.append(seq[i % n])
        return out

    def apply_total_dimensions(self, new_warp, new_weft, show_large_notice=True):
        new_warp = max(1, min(self.MAX_WARP_ENDS, int(new_warp)))
        new_weft = max(1, min(self.MAX_WEFT_PICKS, int(new_weft)))

        self.warp_ends = new_warp
        self.weft_picks = new_weft

        for s in range(self.shafts):
            row_t = self.threading[s]
            if new_warp > len(row_t):
                extra = [row_t[i % len(row_t)] if row_t else 0 for i in range(new_warp - len(row_t))]
                self.threading[s] = row_t + extra
            else:
                self.threading[s] = row_t[:new_warp]

            row_p = self.pegplan[s]
            if new_weft > len(row_p):
                extra_p = [row_p[i % len(row_p)] if row_p else 0 for i in range(new_weft - len(row_p))]
                self.pegplan[s] = row_p + extra_p
            else:
                self.pegplan[s] = row_p[:new_weft]

        if new_weft > len(self.treadling):
            base_trd = self.treadling if self.treadling else [[0] * self.treadles]
            for i in range(len(self.treadling), new_weft):
                self.treadling.append(base_trd[i % len(base_trd)][:])
        else:
            self.treadling = self.treadling[:new_weft]

        self.warp_colors = self._tile_list_to_length(self.warp_colors, new_warp, self.default_warp_color)
        self.weft_colors = self._tile_list_to_length(self.weft_colors, new_weft, self.default_weft_color)
        self.warp_layer_assignments = self._tile_list_to_length(getattr(self, "warp_layer_assignments", []), new_warp, 0)
        old_layer_lifts = getattr(self, "double_layer_lifts", {})
        resized_layer_lifts = {}
        for layer_name in ("face", "back"):
            old_rows = old_layer_lifts.get(layer_name, [])
            resized_layer_lifts[layer_name] = [self._tile_list_to_length(row, new_warp, None) for row in old_rows[:new_weft]]
            while len(resized_layer_lifts[layer_name]) < new_weft:
                resized_layer_lifts[layer_name].append([None for _ in range(new_warp)])
        self.double_layer_lifts = resized_layer_lifts

        self._clamp_selection_bounds("warp")
        self._clamp_selection_bounds("weft")

        self.sync_count_boxes()
        self.draw_all()

        if show_large_notice and (new_warp > self.MAX_DRAW_WARP_CELLS or new_weft > self.MAX_DRAW_WEFT_CELLS):
            messagebox.showinfo(
                "عدد كبير للفتل/الحدفات",
                f"تم ضبط العدد الكلي إلى: {new_warp:,} فتلة سدى × {new_weft:,} حدفة لحمة.\n"
                f"للحفاظ على سرعة واجهة الرسم، يتم رسم أول {min(new_warp, self.MAX_DRAW_WARP_CELLS)} فتلة × "
                f"{min(new_weft, self.MAX_DRAW_WEFT_CELLS)} حدفة على الشبكة، مع الاحتفاظ بالعدد الكلي كاملاً في الحسابات والتصدير."
            )

    def sync_count_boxes(self):
        if hasattr(self, "warp_count_var"):
            self.warp_count_var.set(str(self.warp_ends))
        if hasattr(self, "weft_count_var"):
            self.weft_count_var.set(str(self.weft_picks))

    def step_warp_count(self, step):
        try:
            cur = int(float(self.warp_count_var.get()))
        except Exception:
            cur = self.warp_ends
        self.apply_total_dimensions(cur + step, self.weft_picks, show_large_notice=False)

    def step_weft_count(self, step):
        try:
            cur = int(float(self.weft_count_var.get()))
        except Exception:
            cur = self.weft_picks
        self.apply_total_dimensions(self.warp_ends, cur + step, show_large_notice=False)

    def commit_counts_from_entries(self, event=None):
        try:
            w_val = int(float(self.warp_count_var.get().replace(",", "").strip()))
            h_val = int(float(self.weft_count_var.get().replace(",", "").strip()))
            if w_val < 1 or h_val < 1:
                raise ValueError("يجب أن يكون العدد 1 أو أكثر.")
            self.apply_total_dimensions(w_val, h_val, show_large_notice=True)
        except Exception as exc:
            self.sync_count_boxes()
            messagebox.showerror("قيمة غير صحيحة", f"أدخل عدداً صحيحاً موجباً (الحد الأقصى {self.MAX_WARP_ENDS:,}):\n{exc}")

    def _load_brand_logo(self):
        try:
            this_dir = os.path.dirname(os.path.abspath(__file__))
        except Exception:
            this_dir = os.getcwd()
        base_dir = getattr(sys, "_MEIPASS", this_dir)
        names = ["1000137448_2.png", "morsy_logo.png", "1000137448.png", "input_file_4.png", "input_file_3.png", "input_file_2.png", "input_file_1.png", "input_file_0.png", "morsy_logo.ico", "morsy_logo.jpg"]
        roots = [base_dir, this_dir, os.getcwd(), "."]
        candidates = [os.path.join(r, n) for r in roots for n in names]
        for p in candidates:
            if os.path.exists(p):
                try:
                    raw = tk.PhotoImage(file=p)
                    h_px = raw.height()
                    w_px = raw.width()
                    target_h = 42
                    if h_px > target_h and h_px > 0:
                        scale = max(1, round(h_px / target_h))
                        self.logo_img = raw.subsample(scale, scale)
                    elif w_px > 140 and w_px > 0:
                        scale = max(1, round(w_px / 140))
                        self.logo_img = raw.subsample(scale, scale)
                    else:
                        self.logo_img = raw
                    return
                except Exception:
                    pass
        self.logo_img = None

    def build_toolbar(self):
        try:
            ttk.Style(self.root).theme_use("clam")
        except Exception:
            pass

        # شريط علوي باللون الأزرق الميتاليك
        toolbar = tk.Frame(
            self.root, bg="#0F3D75", height=62, bd=0,
            highlightthickness=2, highlightbackground="#38BDF8"
        )
        toolbar.pack(side=tk.TOP, fill=tk.X)
        toolbar.pack_propagate(False)

        # اللوجو على اليمين من أعلى
        right_brand_box = tk.Frame(
            toolbar, bg="#09274C", padx=8, pady=3,
            highlightthickness=1, highlightbackground="#7DD3FC"
        )
        right_brand_box.pack(side=tk.RIGHT, padx=(6, 10), pady=5)
        b_txt = tk.Frame(right_brand_box, bg="#09274C")
        b_txt.pack(side=tk.LEFT, padx=(0, 6))
        tk.Label(
            b_txt, text="ENGINEER / MORSY", bg="#09274C", fg="#7DD3FC",
            font=("Segoe UI", 9, "bold")
        ).pack(anchor="e")
        tk.Label(
            b_txt, text="FACTORY FOLLOW-UP", bg="#09274C", fg="#FFFFFF",
            font=("Segoe UI", 7, "bold")
        ).pack(anchor="e")
        if self.logo_img is not None:
            tk.Label(right_brand_box, image=self.logo_img, bg="#FFFFFF", bd=1, relief=tk.SOLID).pack(side=tk.RIGHT)

        # عناصر التحكم في الإطارات والدواسات يميناً بجانب اللوجو
        treadle_frame = tk.Frame(toolbar, bg="#155299", padx=7, pady=3, highlightthickness=1, highlightbackground="#60A5FA")
        treadle_frame.pack(side=tk.RIGHT, padx=4, pady=8)
        self.treadle_title_lbl = tk.Label(
            treadle_frame, text="TREADLES", bg="#155299", fg="#DBEAFE", font=("Segoe UI", 7, "bold")
        )
        self.treadle_title_lbl.pack()
        t_ctrl = tk.Frame(treadle_frame, bg="#155299")
        t_ctrl.pack()
        tk.Button(t_ctrl, text="<", command=lambda: self.change_treadles(-1),
                  bg="#0A2E5A", fg="#FFFFFF", font=("Segoe UI", 8, "bold"), width=2, bd=0, cursor="hand2").pack(side=tk.LEFT)
        self.treadle_lbl = tk.Label(
            t_ctrl, text=str(self.treadles), bg="#155299", fg="#FFFFFF", font=("Segoe UI", 10, "bold"), width=3
        )
        self.treadle_lbl.pack(side=tk.LEFT)
        tk.Button(t_ctrl, text=">", command=lambda: self.change_treadles(1),
                  bg="#0A2E5A", fg="#FFFFFF", font=("Segoe UI", 8, "bold"), width=2, bd=0, cursor="hand2").pack(side=tk.LEFT)

        shaft_frame = tk.Frame(toolbar, bg="#155299", padx=7, pady=3, highlightthickness=1, highlightbackground="#60A5FA")
        shaft_frame.pack(side=tk.RIGHT, padx=4, pady=8)
        tk.Label(shaft_frame, text="SHAFTS", bg="#155299", fg="#DBEAFE", font=("Segoe UI", 7, "bold")).pack()
        s_ctrl = tk.Frame(shaft_frame, bg="#155299")
        s_ctrl.pack()
        tk.Button(s_ctrl, text="<", command=lambda: self.change_shafts(-1),
                  bg="#0A2E5A", fg="#FFFFFF", font=("Segoe UI", 8, "bold"), width=2, bd=0, cursor="hand2").pack(side=tk.LEFT)
        self.shaft_lbl = tk.Label(
            s_ctrl, text=str(self.shafts), bg="#155299", fg="#FFFFFF", font=("Segoe UI", 10, "bold"), width=3
        )
        self.shaft_lbl.pack(side=tk.LEFT)
        tk.Button(s_ctrl, text=">", command=lambda: self.change_shafts(1),
                  bg="#0A2E5A", fg="#FFFFFF", font=("Segoe UI", 8, "bold"), width=2, bd=0, cursor="hand2").pack(side=tk.LEFT)

        # أزرار الملفات واللون والتكبير والأبعاد يساراً على الشريط الأزرق الميتاليك
        file_group = tk.Frame(toolbar, bg="#0F3D75")
        file_group.pack(side=tk.LEFT, padx=(8, 4))
        file_btn = {
            "bg": "#195CA8", "fg": "#FFFFFF", "font": ("Segoe UI", 9, "bold"),
            "bd": 0, "relief": tk.FLAT, "activebackground": "#2574CC", "activeforeground": "#FFFFFF",
            "cursor": "hand2", "padx": 8, "pady": 5
        }
        tk.Button(file_group, text="NEW", command=self.new_design, **file_btn).pack(side=tk.LEFT, padx=2)
        tk.Button(file_group, text="LOAD", command=self.load_design, **file_btn).pack(side=tk.LEFT, padx=2)
        tk.Button(file_group, text="SAVE", command=self.save_design, **file_btn).pack(side=tk.LEFT, padx=2)
        tk.Button(file_group, text="WIF", command=self.export_wif, **file_btn).pack(side=tk.LEFT, padx=2)
        tk.Button(file_group, text="BMP", command=self.export_bmp, **file_btn).pack(side=tk.LEFT, padx=2)
        tk.Button(file_group, text="تحليل العينة", command=self.open_sample_analysis, bg="#0F766E", fg="#FFFFFF", font=("Arial", 9, "bold"), bd=0, padx=9, pady=5, cursor="hand2").pack(side=tk.LEFT, padx=3)

        tk.Frame(toolbar, bg="#60A5FA", width=1, height=30).pack(side=tk.LEFT, padx=6)

        self.color_btn = tk.Button(
            toolbar, text="COLOR (a-h)", bg=self.active_palette_color, fg="#FFFFFF",
            font=("Segoe UI", 8, "bold"), relief=tk.FLAT, bd=0,
            command=self.open_color_palette_window, cursor="hand2", padx=10, pady=5
        )
        self.color_btn.pack(side=tk.LEFT, padx=4)
        tk.Button(toolbar, text="مناطق الكثافة", command=self.open_density_zones_manager,
                  bg="#0F766E", fg="#FFFFFF", font=("Arial", 8, "bold"), bd=0, padx=9, pady=5,
                  cursor="hand2").pack(side=tk.LEFT, padx=3)

        zoom_frame = tk.Frame(toolbar, bg="#155299", padx=8, pady=3, highlightthickness=1, highlightbackground="#60A5FA")
        zoom_frame.pack(side=tk.LEFT, padx=4, pady=8)
        tk.Label(zoom_frame, text="ZOOM", bg="#155299", fg="#DBEAFE", font=("Segoe UI", 7, "bold")).pack(side=tk.LEFT, padx=(0, 4))
        self.zoom_slider = tk.Scale(
            zoom_frame, from_=8, to=26, orient=tk.HORIZONTAL,
            bg="#155299", fg="#FFFFFF", troughcolor="#09274C",
            highlightthickness=0, showvalue=0, length=80,
            command=self.on_zoom
        )
        self.zoom_slider.set(self.cell_size)
        self.zoom_slider.pack(side=tk.LEFT)

        totals_frame = tk.Frame(toolbar, bg="#155299", padx=8, pady=4, highlightthickness=1, highlightbackground="#60A5FA")
        totals_frame.pack(side=tk.LEFT, padx=6, pady=7)

        w_box = tk.Frame(totals_frame, bg="#155299")
        w_box.pack(side=tk.LEFT, padx=4)
        tk.Label(w_box, text="سدى (Warp)", bg="#155299", fg="#FDE68A", font=("Arial", 8, "bold")).pack(side=tk.LEFT, padx=(0, 3))
        tk.Button(w_box, text="-", command=lambda: self.step_warp_count(-10),
                  bg="#0A2E5A", fg="#FFFFFF", font=("Segoe UI", 8, "bold"), width=2, bd=0, cursor="hand2").pack(side=tk.LEFT)
        self.warp_count_var = tk.StringVar(value=str(self.warp_ends))
        self.warp_count_entry = tk.Entry(w_box, textvariable=self.warp_count_var, width=6,
                                         font=("Segoe UI", 9, "bold"), justify="center", bg="#FFFFFF", fg="#09274C",
                                         relief=tk.FLAT, highlightthickness=1, highlightbackground="#93C5FD")
        self.warp_count_entry.pack(side=tk.LEFT, padx=2)
        self.warp_count_entry.bind("<Return>", self.commit_counts_from_entries)
        tk.Button(w_box, text="+", command=lambda: self.step_warp_count(10),
                  bg="#0A2E5A", fg="#FFFFFF", font=("Segoe UI", 8, "bold"), width=2, bd=0, cursor="hand2").pack(side=tk.LEFT)

        f_box = tk.Frame(totals_frame, bg="#155299")
        f_box.pack(side=tk.LEFT, padx=6)
        tk.Label(f_box, text="لحمة (Weft)", bg="#155299", fg="#A7F3D0", font=("Arial", 8, "bold")).pack(side=tk.LEFT, padx=(0, 3))
        tk.Button(f_box, text="-", command=lambda: self.step_weft_count(-10),
                  bg="#0A2E5A", fg="#FFFFFF", font=("Segoe UI", 8, "bold"), width=2, bd=0, cursor="hand2").pack(side=tk.LEFT)
        self.weft_count_var = tk.StringVar(value=str(self.weft_picks))
        self.weft_count_entry = tk.Entry(f_box, textvariable=self.weft_count_var, width=6,
                                         font=("Segoe UI", 9, "bold"), justify="center", bg="#FFFFFF", fg="#09274C",
                                         relief=tk.FLAT, highlightthickness=1, highlightbackground="#93C5FD")
        self.weft_count_entry.pack(side=tk.LEFT, padx=2)
        self.weft_count_entry.bind("<Return>", self.commit_counts_from_entries)
        tk.Button(f_box, text="+", command=lambda: self.step_weft_count(10),
                  bg="#0A2E5A", fg="#FFFFFF", font=("Segoe UI", 8, "bold"), width=2, bd=0, cursor="hand2").pack(side=tk.LEFT)

        tk.Button(totals_frame, text="تطبيق", command=self.commit_counts_from_entries,
                  bg="#0284C7", fg="#FFFFFF", font=("Arial", 8, "bold"), bd=0, padx=8, pady=2, cursor="hand2").pack(side=tk.LEFT, padx=(4, 0))

        # شريط القماش المزدوج أعلى شريط أدوات التصميم/الألوان
        dual_bar = tk.Frame(self.root, bg="#E8EEF6", height=36, bd=0, highlightthickness=1, highlightbackground="#93A9C4")
        dual_bar.pack(side=tk.TOP, fill=tk.X, before=toolbar)
        dual_bar.pack_propagate(False)
        self.dual_enable_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            dual_bar, text="تفعيل رسم القماش المزدوج (طبقتان)", variable=self.dual_enable_var,
            command=self.toggle_double_cloth, bg="#E8EEF6", fg="#12345A",
            activebackground="#E8EEF6", font=("Arial", 9, "bold"), selectcolor="#FFFFFF"
        ).pack(side=tk.LEFT, padx=(10, 12), pady=4)
        tk.Label(dual_bar, text="تحديد الفتل النشط:", bg="#E8EEF6", fg="#334155", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=3)
        self.face_layer_btn = tk.Button(dual_bar, text="● فتل الوجه", command=lambda: self.set_active_warp_layer("face"),
            bg="#0F766E", fg="#FFFFFF", font=("Arial", 9, "bold"), bd=0, padx=10, pady=3, cursor="hand2")
        self.face_layer_btn.pack(side=tk.LEFT, padx=3)
        self.back_layer_btn = tk.Button(dual_bar, text="○ فتل الظهر", command=lambda: self.set_active_warp_layer("back"),
            bg="#64748B", fg="#FFFFFF", font=("Arial", 9, "bold"), bd=0, padx=10, pady=3, cursor="hand2")
        self.back_layer_btn.pack(side=tk.LEFT, padx=3)
        tk.Button(dual_bar, text="تعيين التحديد الحالي", command=self.assign_selected_warp_layer,
            bg="#1D4ED8", fg="#FFFFFF", font=("Arial", 9, "bold"), bd=0, padx=10, pady=3, cursor="hand2").pack(side=tk.LEFT, padx=8)
        tk.Button(dual_bar, text="معاينة الوجه / الظهر", command=self.open_double_cloth_preview,
            bg="#7C3AED", fg="#FFFFFF", font=("Arial", 9, "bold"), bd=0, padx=10, pady=3, cursor="hand2").pack(side=tk.LEFT, padx=3)
        self.update_double_cloth_controls()

    def toggle_double_cloth(self):
        self.double_cloth_enabled = bool(self.dual_enable_var.get())
        if self.double_cloth_enabled and len(self.warp_layer_assignments) != self.warp_ends:
            self.warp_layer_assignments = self._tile_list_to_length(self.warp_layer_assignments, self.warp_ends, 0)
        self.update_double_cloth_controls()
        self.refresh_double_cloth_preview()

    def set_active_warp_layer(self, layer):
        self.active_warp_layer = "back" if layer == "back" else "face"
        self.update_double_cloth_controls()

    def update_double_cloth_controls(self):
        if not hasattr(self, "face_layer_btn"):
            return
        face_active = self.active_warp_layer == "face"
        self.face_layer_btn.config(text=("● " if face_active else "○ ") + "فتل الوجه",
                                   bg="#0F766E" if face_active else "#64748B")
        self.back_layer_btn.config(text=("● " if not face_active else "○ ") + "فتل الظهر",
                                   bg="#9A3412" if not face_active else "#64748B")

    def assign_selected_warp_layer(self):
        if not self.double_cloth_enabled:
            messagebox.showwarning("القماش المزدوج", "فعّل وضع القماش المزدوج أولاً.")
            return
        sel = self.selections.get("warp", {})
        start = sel.get("start_cell", (0, 0))[0]
        end = sel.get("end_cell", (self.warp_ends - 1, 0))[0]
        left, right = sorted((max(0, min(self.warp_ends - 1, int(start))), max(0, min(self.warp_ends - 1, int(end)))))
        layer_value = 1 if self.active_warp_layer == "back" else 0
        if len(self.warp_layer_assignments) != self.warp_ends:
            self.warp_layer_assignments = self._tile_list_to_length(self.warp_layer_assignments, self.warp_ends, 0)
        self._push_history_snapshot(clear_redo=True)
        for idx in range(left, right + 1):
            self.warp_layer_assignments[idx] = layer_value
        self.refresh_double_cloth_preview()
        messagebox.showinfo("تم تعيين الفتل", "تم تعيين %d فتلة إلى %s." % (right - left + 1, "الظهر" if layer_value else "الوجه"))

    def open_double_cloth_preview(self):
        if not self.double_cloth_enabled:
            messagebox.showwarning("القماش المزدوج", "فعّل وضع القماش المزدوج أولاً.")
            return
        win = getattr(self, "_double_preview_window", None)
        if win is not None:
            try:
                if win.winfo_exists():
                    win.deiconify()
                    win.lift()
                    self.refresh_double_cloth_preview()
                    return
            except Exception:
                pass
        win = tk.Toplevel(self.root)
        win.title("معاينة القماش المزدوج - الوجه والظهر")
        win.geometry("1100x720")
        win.configure(bg="#17212B")
        self._double_preview_window = win
        head = tk.Frame(win, bg="#0F3D75", padx=10, pady=8)
        head.pack(side=tk.TOP, fill=tk.X)
        self._double_preview_title = tk.Label(head, text="معاينة وجه القماش", bg="#0F3D75", fg="#FFFFFF", font=("Arial", 12, "bold"))
        self._double_preview_title.pack(side=tk.LEFT, padx=8)
        tk.Button(head, text="تبديل الوجه / الظهر", command=self.toggle_double_preview_side,
                  bg="#7C3AED", fg="#FFFFFF", font=("Arial", 10, "bold"), bd=0, padx=14, pady=6).pack(side=tk.RIGHT, padx=6)
        tk.Button(head, text="إغلاق", command=win.destroy, bg="#475569", fg="#FFFFFF", bd=0, padx=12, pady=6).pack(side=tk.RIGHT, padx=6)
        wrap = tk.Frame(win, bg="#17212B")
        wrap.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        canvas = tk.Canvas(wrap, bg="#F8FAFC", highlightthickness=0)
        hbar = tk.Scrollbar(wrap, orient=tk.HORIZONTAL, command=canvas.xview)
        vbar = tk.Scrollbar(wrap, orient=tk.VERTICAL, command=canvas.yview)
        canvas.configure(xscrollcommand=hbar.set, yscrollcommand=vbar.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        vbar.grid(row=0, column=1, sticky="ns")
        hbar.grid(row=1, column=0, sticky="ew")
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)
        self._double_preview_canvas = canvas
        self._double_preview_side = "face"
        win.protocol("WM_DELETE_WINDOW", lambda: self._close_double_preview())
        self.refresh_double_cloth_preview()

    def _close_double_preview(self):
        win = getattr(self, "_double_preview_window", None)
        self._double_preview_window = None
        self._double_preview_canvas = None
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass

    def toggle_double_preview_side(self):
        self._double_preview_side = "back" if self._double_preview_side == "face" else "face"
        self.refresh_double_cloth_preview()

    def refresh_double_cloth_preview(self):
        canvas = getattr(self, "_double_preview_canvas", None)
        win = getattr(self, "_double_preview_window", None)
        if canvas is None or win is None or not self.double_cloth_enabled:
            return
        try:
            if not win.winfo_exists():
                return
        except Exception:
            return
        side = getattr(self, "_double_preview_side", "face")
        wanted = 1 if side == "back" else 0
        assignments = self._tile_list_to_length(getattr(self, "warp_layer_assignments", []), self.warp_ends, 0)
        selected = [x for x in range(self.warp_ends) if assignments[x] == wanted]
        if not selected:
            canvas.delete("all")
            canvas.create_text(30, 30, anchor="nw", text="لا توجد فتل معينة لهذه الطبقة. حدد مجموعة السدى ثم اضغط (تعيين التحديد الحالي).",
                               fill="#9F1239", font=("Arial", 14, "bold"))
            canvas.config(scrollregion=(0, 0, 900, 500))
            self._double_preview_title.config(text="معاينة ظهر القماش" if side == "back" else "معاينة وجه القماش")
            return
        draw_w = min(self.warp_ends, self.MAX_DRAW_WARP_CELLS)
        draw_h = min(self.weft_picks, self.MAX_DRAW_WEFT_CELLS)
        selected = [x for x in selected if x < draw_w]
        if not selected:
            return
        grid_up, _ = self._build_lift_lookup(draw_w, draw_h, layer=side)
        cell = 12
        canvas.delete("all")
        # ضغط فتل الطبقة المختارة جنباً إلى جنب مع الحفاظ على ترتيبها الأصلي
        for yy in range(draw_h):
            for out_x, source_x in enumerate(selected):
                x1, y1 = out_x * cell, yy * cell
                is_warp_up = bool(grid_up[yy][source_x])
                color = self.warp_colors[source_x] if is_warp_up else self.weft_colors[yy]
                canvas.create_rectangle(x1, y1, x1 + cell, y1 + cell, fill=color, outline="#64748B", width=1)
                if is_warp_up:
                    canvas.create_line(x1 + 2, y1 + 1, x1 + 2, y1 + cell - 1, fill="#FFFFFF", width=1)
                    canvas.create_line(x1 + cell - 2, y1 + 1, x1 + cell - 2, y1 + cell - 1, fill="#263238", width=1)
                else:
                    canvas.create_line(x1 + 1, y1 + 2, x1 + cell - 1, y1 + 2, fill="#FFFFFF", width=1)
                    canvas.create_line(x1 + 1, y1 + cell - 2, x1 + cell - 1, y1 + cell - 2, fill="#263238", width=1)
        canvas.config(scrollregion=(0, 0, len(selected) * cell + 2, draw_h * cell + 2))
        self._double_preview_title.config(text=("معاينة ظهر القماش" if side == "back" else "معاينة وجه القماش") + " - %d فتلة" % len(selected))

    def build_subbar(self):
        subbar = tk.Frame(self.root, bg="#161B22", height=42, bd=0, highlightthickness=1, highlightbackground="#262E3D")
        subbar.pack(side=tk.TOP, fill=tk.X)
        subbar.pack_propagate(False)

        sub_btn = {
            "bg": "#212936", "fg": "#E2E8F0", "font": ("Arial", 9, "bold"),
            "bd": 0, "relief": tk.FLAT, "activebackground": "#334155", "activeforeground": "#FFFFFF",
            "cursor": "hand2", "padx": 8, "pady": 4
        }

        self.mode_btn = tk.Button(
            subbar, text="MODE: TIE-UP / TREADLES", command=self.toggle_mode,
            bg="#0D9488", fg="#FFFFFF", font=("Segoe UI", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#0F766E", activeforeground="#FFFFFF",
            cursor="hand2", padx=9, pady=4
        )
        self.mode_btn.pack(side=tk.LEFT, padx=(8, 4), pady=6)

        tk.Button(
            subbar, text="TIE-UP LIBRARY", command=self.open_tieup_library_window,
            bg="#1E3A5F", fg="#BAE6FD", font=("Segoe UI", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#254E80", activeforeground="#FFFFFF",
            cursor="hand2", padx=8, pady=4
        ).pack(side=tk.LEFT, padx=2, pady=6)

        self.pen_btn = tk.Button(
            subbar, text="القلم (Pen): نشط", command=self.activate_pen_tool,
            bg="#10B981", fg="#052E16", font=("Arial", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#059669", activeforeground="#FFFFFF",
            cursor="hand2", padx=8, pady=4
        )
        self.pen_btn.pack(side=tk.LEFT, padx=2, pady=6)

        self.eraser_btn = tk.Button(
            subbar, text="الممحاة", command=self.activate_eraser_tool,
            bg="#2A3241", fg="#FCA5A5", font=("Arial", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#DC2626", activeforeground="#FFFFFF",
            cursor="hand2", padx=8, pady=4
        )
        self.eraser_btn.pack(side=tk.LEFT, padx=2, pady=6)

        self.line_btn = tk.Button(
            subbar, text="خط مستقيم: متوقف", command=self.toggle_line_mode,
            bg="#2A3241", fg="#BFDBFE", font=("Arial", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#2563EB", activeforeground="#FFFFFF",
            cursor="hand2", padx=8, pady=4
        )
        self.line_btn.pack(side=tk.LEFT, padx=2, pady=6)

        self.undo_btn = tk.Button(
            subbar, text="تراجع (Undo)", command=self.undo,
            bg="#262E3D", fg="#94A3B8", font=("Arial", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#334155", activeforeground="#FFFFFF",
            cursor="hand2", padx=7, pady=4
        )
        self.undo_btn.pack(side=tk.LEFT, padx=2, pady=6)

        self.redo_btn = tk.Button(
            subbar, text="إعادة (Redo)", command=self.redo,
            bg="#262E3D", fg="#94A3B8", font=("Arial", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#334155", activeforeground="#FFFFFF",
            cursor="hand2", padx=7, pady=4
        )
        self.redo_btn.pack(side=tk.LEFT, padx=2, pady=6)

        self.sel_warp_btn = tk.Button(
            subbar, text="تحديد السدى (حر)", command=lambda: self.select_tool("warp"),
            bg="#0284C7", fg="#FFFFFF", font=("Arial", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#0369A1", activeforeground="#FFFFFF",
            cursor="hand2", padx=8, pady=4
        )
        self.sel_warp_btn.pack(side=tk.LEFT, padx=2, pady=6)

        self.sel_weft_btn = tk.Button(
            subbar, text="تحديد اللحمة (حر)", command=lambda: self.select_tool("weft"),
            bg="#D97706", fg="#FFFFFF", font=("Arial", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#B45309", activeforeground="#FFFFFF",
            cursor="hand2", padx=8, pady=4
        )
        self.sel_weft_btn.pack(side=tk.LEFT, padx=2, pady=6)

        self.sel_peg_zone_btn = tk.Button(
            subbar, text="منطقة Peg Plan + تكرار", command=self.activate_pegplan_zone_tool,
            bg="#6D28D9", fg="#EDE9FE", font=("Arial", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#5B21B6", activeforeground="#FFFFFF",
            cursor="hand2", padx=8, pady=4
        )
        self.sel_peg_zone_btn.pack(side=tk.LEFT, padx=2, pady=6)

        tk.Button(
            subbar, text="نسخ", command=self.copy_selection,
            bg="#212936", fg="#7DD3FC", font=("Arial", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#334155", activeforeground="#FFFFFF",
            cursor="hand2", padx=7, pady=4
        ).pack(side=tk.LEFT, padx=2, pady=6)

        tk.Button(
            subbar, text="لصق", command=self.paste_selection,
            bg="#212936", fg="#6EE7B7", font=("Arial", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#334155", activeforeground="#FFFFFF",
            cursor="hand2", padx=7, pady=4
        ).pack(side=tk.LEFT, padx=2, pady=6)

        tk.Button(subbar, text="MIRROR", command=self.mirror_warp, **sub_btn).pack(side=tk.LEFT, padx=2, pady=6)
        tk.Button(subbar, text="INVERT", command=self.invert_lift, **sub_btn).pack(side=tk.LEFT, padx=2, pady=6)
        tk.Button(subbar, text="GRID", command=self.set_grid_size, **sub_btn).pack(side=tk.LEFT, padx=2, pady=6)

        tk.Button(
            subbar, text="عينة فورية", command=self.open_mini_sample_window,
            bg="#059669", fg="#FFFFFF", font=("Arial", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#047857", activeforeground="#FFFFFF",
            cursor="hand2", padx=8, pady=4
        ).pack(side=tk.RIGHT, padx=2, pady=6)
        tk.Button(
            subbar, text="مانيكان / كسوة", command=self.open_garment_and_upholstery_window,
            bg="#DB2777", fg="#FFFFFF", font=("Arial", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#BE185D", activeforeground="#FFFFFF",
            cursor="hand2", padx=8, pady=4
        ).pack(side=tk.RIGHT, padx=2, pady=6)
        tk.Button(
            subbar, text="محاكاة النسيج الواقعية", command=self.open_sample_preview_window,
            bg="#7C3AED", fg="#FFFFFF", font=("Arial", 9, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#6D28D9", activeforeground="#FFFFFF",
            cursor="hand2", padx=9, pady=4
        ).pack(side=tk.RIGHT, padx=(2, 8), pady=6)

        tk.Button(
            subbar, text="YARN & GSM", command=self.open_yarn_gsm_window,
            bg="#EA580C", fg="#FFFFFF", font=("Segoe UI", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#C2410C", activeforeground="#FFFFFF",
            cursor="hand2", padx=8, pady=4
        ).pack(side=tk.RIGHT, padx=2, pady=6)

        tk.Button(
            subbar, text="الأدوات (TOOLS)", command=self.open_tools_window,
            bg="#0F766E", fg="#FFFFFF", font=("Arial", 8, "bold"), bd=0, relief=tk.FLAT,
            activebackground="#115E59", activeforeground="#FFFFFF",
            cursor="hand2", padx=8, pady=4
        ).pack(side=tk.RIGHT, padx=2, pady=6)
        tk.Button(subbar, text="SPEC", command=self.show_spec_sheet, **sub_btn).pack(side=tk.RIGHT, padx=2, pady=6)

    def _region_bounds(self, kind):
        if kind == "warp":
            return (self.warp_ends, self.shafts)
        if kind == "weft":
            if self.mode == "pegplan":
                return (self.shafts, self.weft_picks)
            return (self.treadles, self.weft_picks)
        return (self.warp_ends, self.shafts)

    def _clamp_selection_bounds(self, kind):
        max_c, max_r = self._region_bounds(kind)
        sel = self.selections[kind]
        c0, r0 = sel["start_cell"]
        c1, r1 = sel["end_cell"]
        sel["start_cell"] = (max(0, min(max_c - 1, c0)), max(0, min(max_r - 1, r0)))
        sel["end_cell"] = (max(0, min(max_c - 1, c1)), max(0, min(max_r - 1, r1)))

    def _capture_state(self):
        return {
            "mode": self.mode,
            "shafts": self.shafts,
            "treadles": self.treadles,
            "warp_ends": self.warp_ends,
            "weft_picks": self.weft_picks,
            "tieup": [r[:] for r in self.tieup],
            "threading": [r[:] for r in self.threading],
            "treadling": [r[:] for r in self.treadling],
            "pegplan": [r[:] for r in self.pegplan],
            "warp_colors": self.warp_colors[:],
            "weft_colors": self.weft_colors[:],
            "pegplan_zones": [dict(z) for z in self.pegplan_zones],
            "double_cloth_enabled": self.double_cloth_enabled,
            "active_warp_layer": self.active_warp_layer,
            "warp_layer_assignments": self.warp_layer_assignments[:],
            "double_layer_lifts": {k: [r[:] for r in v] for k, v in self.double_layer_lifts.items()},
            "density_zones": [dict(z) for z in self.density_zones],
        }

    def _restore_state(self, snap):
        self.mode = snap["mode"]
        self.shafts = snap["shafts"]
        self.treadles = snap["treadles"]
        self.warp_ends = snap["warp_ends"]
        self.weft_picks = snap["weft_picks"]
        self.tieup = [r[:] for r in snap["tieup"]]
        self.threading = [r[:] for r in snap["threading"]]
        self.treadling = [r[:] for r in snap["treadling"]]
        self.pegplan = [r[:] for r in snap["pegplan"]]
        self.warp_colors = snap["warp_colors"][:]
        self.weft_colors = snap["weft_colors"][:]
        self.pegplan_zones = [dict(z) for z in snap.get("pegplan_zones", [])]
        self.double_cloth_enabled = bool(snap.get("double_cloth_enabled", self.double_cloth_enabled))
        self.active_warp_layer = snap.get("active_warp_layer", self.active_warp_layer)
        self.warp_layer_assignments = self._tile_list_to_length(snap.get("warp_layer_assignments", []), self.warp_ends, 0)
        self.density_zones = [dict(z) for z in snap.get("density_zones", [])]
        saved_layers = snap.get("double_layer_lifts", {})
        self.double_layer_lifts = {}
        for layer in ("face", "back"):
            rows = saved_layers.get(layer, [])
            self.double_layer_lifts[layer] = [self._tile_list_to_length(row, self.warp_ends, None) for row in rows[:self.weft_picks]]
            while len(self.double_layer_lifts[layer]) < self.weft_picks:
                self.double_layer_lifts[layer].append([None for _ in range(self.warp_ends)])
        if hasattr(self, "dual_enable_var"):
            self.dual_enable_var.set(self.double_cloth_enabled)
            self.update_double_cloth_controls()

        self.shaft_lbl.config(text=str(self.shafts))
        if self.mode == "pegplan":
            self.mode_btn.config(text="MODE: PEG PLAN (DOBBY)", bg="#EA580C")
            self.treadle_title_lbl.config(text="PEG COLS")
            self.treadle_lbl.config(text=str(self.shafts))
        else:
            self.mode_btn.config(text="MODE: TIE-UP / TREADLES", bg="#0D9488")
            self.treadle_title_lbl.config(text="TREADLES")
            self.treadle_lbl.config(text=str(self.treadles))
        self._clamp_selection_bounds("warp")
        self._clamp_selection_bounds("weft")
        self.sync_count_boxes()
        self.draw_all()

    def _push_history_snapshot(self, clear_redo=True):
        snap = self._capture_state()
        if self.undo_stack and self.undo_stack[-1] == snap:
            self._update_undo_redo_buttons()
            self.refresh_followup_bar()
            return
        self.undo_stack.append(snap)
        if len(self.undo_stack) > self.max_history:
            self.undo_stack.pop(0)
        if clear_redo:
            self.redo_stack.clear()
        self._update_undo_redo_buttons()
        self.refresh_followup_bar()

    def _update_undo_redo_buttons(self):
        if hasattr(self, "undo_btn"):
            can_undo = len(self.undo_stack) > 1
            self.undo_btn.config(
                state=tk.NORMAL if can_undo else tk.DISABLED,
                bg="#2563EB" if can_undo else "#262E3D",
                fg="#FFFFFF" if can_undo else "#64748B",
            )
        if hasattr(self, "redo_btn"):
            can_redo = len(self.redo_stack) > 0
            self.redo_btn.config(
                state=tk.NORMAL if can_redo else tk.DISABLED,
                bg="#0D9488" if can_redo else "#262E3D",
                fg="#FFFFFF" if can_redo else "#64748B",
            )

    def undo(self):
        if len(self.undo_stack) <= 1:
            return
        current = self.undo_stack.pop()
        self.redo_stack.append(current)
        prev = self.undo_stack[-1]
        self._restore_state(prev)
        self._update_undo_redo_buttons()
        self.refresh_followup_bar()

    def redo(self):
        if not self.redo_stack:
            return
        nxt = self.redo_stack.pop()
        self.undo_stack.append(nxt)
        self._restore_state(nxt)
        self._update_undo_redo_buttons()
        self.refresh_followup_bar()

    def activate_pen_tool(self):
        """تفعيل أداة القلم (Pen) للرسم المباشر بالماوس."""
        self.active_tool = "pen"
        self.active_sel_tool = None
        self.dragging_sel_kind = None
        for _k in ("warp", "weft"):
            self.selections[_k]["start_px"] = None
            self.selections[_k]["end_px"] = None
        self.refresh_selection_buttons()
        self.draw_all()
        self.refresh_followup_bar()

    def activate_eraser_tool(self):
        """تفعيل أداة الممحاة لمسح الخلايا أو إعادة لون الخيط للون الافتراضي."""
        self.active_tool = "eraser"
        self.active_sel_tool = None
        self.dragging_sel_kind = None
        for _k in ("warp", "weft"):
            self.selections[_k]["start_px"] = None
            self.selections[_k]["end_px"] = None
        self.refresh_selection_buttons()
        self.draw_all()
        self.refresh_followup_bar()

    def activate_pegplan_zone_tool(self):
        """تفعيل أداة تحديد منطقة في Peg Plan فقط بلون مميز وكتابة عدد التكرارات بجوارها."""
        if self.active_tool == "pegplan_zone":
            self.active_tool = "pen"
            self.active_sel_tool = None
            self.dragging_peg_zone = None
        else:
            if self.mode != "pegplan":
                self.sync_pegplan_from_tieup()
                self.mode = "pegplan"
                self.mode_btn.config(text="MODE: PEG PLAN (DOBBY)", bg="#EA580C")
                self.treadle_title_lbl.config(text="PEG COLS")
                self.treadle_lbl.config(text=str(self.shafts))
                self._clamp_selection_bounds("warp")
                self._clamp_selection_bounds("weft")
            self.active_tool = "pegplan_zone"
            self.active_sel_tool = None
            self.dragging_sel_kind = None
        self.refresh_selection_buttons()
        self.draw_all()
        self.refresh_followup_bar()

    def toggle_line_mode(self):
        """تبديل وضع رسم/مسح الخط المستقيم بالسحب بين خليتين."""
        self.line_mode = not self.line_mode
        if hasattr(self, "line_btn"):
            self.line_btn.config(
                text="خط مستقيم: نشط" if self.line_mode else "خط مستقيم: متوقف",
                bg="#2563EB" if self.line_mode else "#2A3241",
                fg="#FFFFFF" if self.line_mode else "#BFDBFE"
            )
        self.line_start_target = None
        self.line_end_target = None
        self._clear_line_preview()

    @staticmethod
    def _line_cells(x0, y0, x1, y1):
        """خوارزمية Bresenham لإرجاع خلايا الخط دون فجوات."""
        points = []
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            points.append((x0, y0))
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy
        return points

    def _clear_line_preview(self):
        try:
            self.canvas.delete("line_preview")
        except Exception:
            pass

    def _draw_line_preview(self, start, end):
        """معاينة مرئية للخلايا التي سيغطيها الخط قبل تثبيته."""
        self._clear_line_preview()
        if not start or not end or start[0] != end[0] or start[0] != "fabric":
            return
        (x0, y0), (x1, y1) = start[1], end[1]
        c = self.get_layout_coords()
        cs = c["cs"]
        for x, y in self._line_cells(x0, y0, x1, y1):
            left = c["main_x"] + x * cs + 1
            top = c["main_y"] + y * cs + 1
            self.canvas.create_rectangle(
                left, top, left + cs - 2, top + cs - 2,
                outline="#F59E0B", width=2, dash=(3, 2),
                tags=("line_preview",)
            )

    def _apply_straight_line(self, start, end):
        self._clear_line_preview()
        if not start or not end or start[0] != end[0]:
            return
        kind = start[0]
        a, b = start[1], end[1]
        if kind in ("warp_color", "weft_color"):
            cells = self._line_cells(int(a), 0, int(b), 0)
            for x, _ in cells:
                if kind == "warp_color":
                    self.warp_colors[x] = self.default_warp_color if self.active_tool == "eraser" else self.active_palette_color
                else:
                    self.weft_colors[x] = self.default_weft_color if self.active_tool == "eraser" else self.active_palette_color
        else:
            if kind == "fabric":
                # fabric indices are stored as (warp_column, pick_row)
                x0, y0 = a[0], a[1]
                x1, y1 = b[0], b[1]
                self._prepare_fabric_edit()
            else:
                x0, y0 = a[1], a[0]
                x1, y1 = b[1], b[0]
            for x, y in self._line_cells(x0, y0, x1, y1):
                if kind == "fabric":
                    self._apply_fabric_cell(x, y, 0 if self.active_tool == "eraser" else self.drag_target_val)
                elif kind == "tieup":
                    self.tieup[y][x] = 0 if self.active_tool == "eraser" else self.drag_target_val
                elif kind == "pegplan":
                    self.pegplan[y][x] = 0 if self.active_tool == "eraser" else self.drag_target_val
                elif kind == "treadling":
                    self.treadling[y][x] = 0 if self.active_tool == "eraser" else self.drag_target_val
                elif kind == "threading":
                    for shaft in range(self.shafts):
                        self.threading[shaft][x] = 0
                    if self.active_tool != "eraser":
                        self.threading[y][x] = self.drag_target_val
        self.draw_all()
        self._refresh_tools_window_if_open()
        self._push_history_snapshot(clear_redo=True)

    def refresh_selection_buttons(self):
        if not hasattr(self, "sel_warp_btn") or not hasattr(self, "sel_weft_btn"):
            return
        pen_active = self.active_tool == "pen"
        eraser_active = self.active_tool == "eraser"
        peg_zone_active = self.active_tool == "pegplan_zone"
        if hasattr(self, "pen_btn"):
            if pen_active:
                self.pen_btn.config(text="القلم (Pen): نشط", bg="#10B981", fg="#052E16", relief=tk.FLAT)
            else:
                self.pen_btn.config(text="القلم (Pen)", bg="#212936", fg="#6EE7B7", relief=tk.FLAT)
        if hasattr(self, "eraser_btn"):
            if eraser_active:
                self.eraser_btn.config(text="الممحاة: نشطة", bg="#EF4444", fg="#FFFFFF", relief=tk.FLAT)
            else:
                self.eraser_btn.config(text="الممحاة", bg="#212936", fg="#FCA5A5", relief=tk.FLAT)
        if hasattr(self, "sel_peg_zone_btn"):
            if peg_zone_active:
                self.sel_peg_zone_btn.config(text="منطقة Peg Plan: نشط", bg="#A855F7", fg="#FFFFFF", relief=tk.FLAT)
            else:
                self.sel_peg_zone_btn.config(text="منطقة Peg Plan + تكرار", bg="#212936", fg="#DDD6FE", relief=tk.FLAT)
        if self.active_tool == "warp":
            self.sel_warp_btn.config(text="تحديد السدى: نشط", bg="#38BDF8", fg="#082F49", relief=tk.FLAT)
            self.sel_weft_btn.config(text="تحديد اللحمة", bg="#212936", fg="#FCD34D", relief=tk.FLAT)
        elif self.active_tool == "weft":
            self.sel_warp_btn.config(text="تحديد السدى", bg="#212936", fg="#7DD3FC", relief=tk.FLAT)
            self.sel_weft_btn.config(text="تحديد اللحمة: نشط", bg="#F59E0B", fg="#1E1B18", relief=tk.FLAT)
        else:
            self.sel_warp_btn.config(text="تحديد السدى", bg="#212936", fg="#7DD3FC", relief=tk.FLAT)
            self.sel_weft_btn.config(text="تحديد اللحمة", bg="#212936", fg="#FCD34D", relief=tk.FLAT)

    def select_tool(self, kind):
        # النقر على الزر النشط يعيد لأداة القلم، أو يفعّل تحديد السدى / تحديد اللحمة مباشرة
        if self.active_tool == kind:
            self.active_tool = "pen"
            self.active_sel_tool = None
            self.dragging_sel_kind = None
            for _k in ("warp", "weft"):
                self.selections[_k]["start_px"] = None
                self.selections[_k]["end_px"] = None
        else:
            self.active_tool = kind
            self.active_sel_tool = kind
            self._clamp_selection_bounds(kind)
        self.refresh_selection_buttons()
        self.draw_all()
        self.refresh_followup_bar()

    def _get_normalized_selection(self, kind):
        self._clamp_selection_bounds(kind)
        sel = self.selections[kind]
        c0, r0 = sel["start_cell"]
        c1, r1 = sel["end_cell"]
        left = min(c0, c1)
        right = max(c0, c1)
        low = min(r0, r1)
        high = max(r0, r1)
        return (left, low, right, high)

    def _show_selection_context_menu(self, kind, x_root, y_root):
        """قائمة أوامر تظهر بعد إنهاء تحديد منطقة السدى أو اللحمة."""
        menu = tk.Menu(self.root, tearoff=0, font=("Arial", 10))
        menu.add_command(label="خصائص كثافة المنطقة...", command=lambda k=kind: self.open_density_zone_properties(k))
        menu.add_separator()
        menu.add_command(label="نسخ", command=lambda k=kind: self.copy_selection_for(k))
        menu.add_separator()
        menu.add_command(label="تكرار طردي", command=lambda k=kind: self.repeat_selection(k, reverse=False))
        menu.add_command(label="تكرار عكسي", command=lambda k=kind: self.repeat_selection(k, reverse=True))
        try:
            menu.tk_popup(x_root, y_root)
        finally:
            menu.grab_release()

    def _begin_selection_move(self, kind, hit):
        """ابدأ تحريك كتلة محددة إذا بدأ السحب من داخلها."""
        left, low, right, high = self._get_normalized_selection(kind)
        col, row = hit
        if not (left <= col <= right and low <= row <= high):
            return False
        snap = self._capture_state()
        self._moving_selection = {
            "kind": kind, "left": left, "low": low, "right": right, "high": high,
            "grab_dx": col - left, "grab_dy": row - low,
            "target_left": left, "target_low": low, "snapshot": snap,
        }
        self._push_history_snapshot(clear_redo=True)
        return True

    def _finish_selection_move(self):
        move = self._moving_selection
        self._moving_selection = None
        if not move:
            return
        kind = move["kind"]
        left, low, right, high = move["left"], move["low"], move["right"], move["high"]
        new_left, new_low = move["target_left"], move["target_low"]
        snap = move["snapshot"]
        if (left, low) == (new_left, new_low):
            return
        width, height = right - left + 1, high - low + 1
        if kind == "warp":
            block = [[snap["threading"][r][c] for c in range(left, right + 1)] for r in range(low, high + 1)]
            colors = snap["warp_colors"][left:right + 1]
            for c in range(left, right + 1):
                for r in range(self.shafts):
                    self.threading[r][c] = 0
            for dc in range(width):
                dst = new_left + dc
                self.warp_colors[dst] = colors[dc]
                for dr in range(height):
                    self.threading[new_low + dr][dst] = block[dr][dc]
        elif self.mode == "pegplan":
            block = [[snap["pegplan"][c][r] for c in range(left, right + 1)] for r in range(low, high + 1)]
            colors = snap["weft_colors"][low:high + 1]
            for c in range(left, right + 1):
                for r in range(low, high + 1):
                    self.pegplan[c][r] = 0
            for dr in range(height):
                dst = new_low + dr
                self.weft_colors[dst] = colors[dr]
                for dc in range(width):
                    self.pegplan[new_left + dc][dst] = block[dr][dc]
        else:
            block = [snap["treadling"][r][:] for r in range(low, high + 1)]
            colors = snap["weft_colors"][low:high + 1]
            for r in range(low, high + 1):
                self.treadling[r] = [0] * self.treadles
            for dr in range(height):
                dst = new_low + dr
                self.treadling[dst] = block[dr][:]
                self.weft_colors[dst] = colors[dr]
        self.selections[kind]["start_cell"] = (new_left, new_low)
        self.selections[kind]["end_cell"] = (new_left + width - 1, new_low + height - 1)
        self._clamp_selection_bounds(kind)
        self.draw_all()
        self._refresh_tools_window_if_open()

    def copy_selection_for(self, kind):
        self.active_sel_tool = kind
        self.copy_selection()

    def repeat_selection(self, kind, reverse=False):
        """كرر الكتلة المحددة حتى نهاية مجال السدى أو اللحمة؛ العكسي يعكس ترتيب التكرار."""
        self.active_sel_tool = kind
        left, low, right, high = self._get_normalized_selection(kind)
        self._push_history_snapshot(clear_redo=True)

        if kind == "warp":
            width = right - left + 1
            height = high - low + 1
            block = [[self.threading[r][c] for c in range(left, right + 1)] for r in range(low, high + 1)]
            colors = self.warp_colors[left:right + 1]
            dest = right + 1
            while dest < self.warp_ends:
                for dc in range(min(width, self.warp_ends - dest)):
                    src_dc = (width - 1 - dc) if reverse else dc
                    target_x = dest + dc
                    for dr in range(height):
                        shaft = low + dr
                        if shaft < self.shafts:
                            val = block[dr][src_dc]
                            if val:
                                for sh in range(self.shafts):
                                    self.threading[sh][target_x] = 0
                            self.threading[shaft][target_x] = val
                    self.warp_colors[target_x] = colors[src_dc]
                dest += width
        else:
            height = high - low + 1
            if self.mode == "pegplan":
                width = right - left + 1
                block = [[self.pegplan[c][r] for c in range(left, right + 1)] for r in range(low, high + 1)]
            else:
                width = self.treadles
                block = [self.treadling[r][:] for r in range(low, high + 1)]
            colors = self.weft_colors[low:high + 1]
            dest = high + 1
            while dest < self.weft_picks:
                for dr in range(min(height, self.weft_picks - dest)):
                    src_dr = (height - 1 - dr) if reverse else dr
                    target_y = dest + dr
                    if self.mode == "pegplan":
                        for dc in range(width):
                            shaft = left + dc
                            if shaft < self.shafts:
                                self.pegplan[shaft][target_y] = block[src_dr][dc]
                    else:
                        self.treadling[target_y] = block[src_dr][:]
                    self.weft_colors[target_y] = colors[src_dr]
                dest += height

        self.draw_all()
        self._push_history_snapshot(clear_redo=True)

    def copy_selection(self):
        target_kind = self.active_sel_tool if self.active_sel_tool in ("warp", "weft") else "warp"
        left, low, right, high = self._get_normalized_selection(target_kind)
        w_cnt = right - left + 1
        h_cnt = high - low + 1

        self._last_clipboard_kind = target_kind
        if target_kind == "warp":
            block = []
            for s in range(low, high + 1):
                block.append([self.threading[s][x] for x in range(left, right + 1)])
            self.clipboard_warp = {
                "source_kind": "warp",
                "cols_cnt": w_cnt,
                "rows_cnt": h_cnt,
                "block": block,
                "warp_colors": self.warp_colors[left:right + 1],
            }

        else:
            if self.mode == "pegplan":
                block = []
                for y in range(low, high + 1):
                    block.append([self.pegplan[s][y] for s in range(left, right + 1)])
                self.clipboard_weft = {
                    "source_kind": "weft",
                    "submode": "pegplan",
                    "cols_cnt": w_cnt,
                    "rows_cnt": h_cnt,
                    "block": block,
                    "weft_colors": self.weft_colors[low:high + 1],
                }

            else:
                trd_block = [self.treadling[y][:] for y in range(low, high + 1)]
                self.clipboard_weft = {
                    "source_kind": "weft",
                    "submode": "tieup",
                    "cols_cnt": self.treadles,
                    "rows_cnt": h_cnt,
                    "treadling_block": trd_block,
                    "weft_colors": self.weft_colors[low:high + 1],
                }


    def paste_selection(self):
        """الصق التحديد، مع تدوير تلقائي 90 درجة عند النقل بين السدى واللحمة."""
        target_kind = self.active_sel_tool if self.active_sel_tool in ("warp", "weft") else (
            "warp" if self.clipboard_warp else "weft"
        )
        source_kind = None
        blk = None
        if self.clipboard_warp and self.clipboard_warp.get("source_kind") == "warp":
            source_kind, blk = "warp", self.clipboard_warp
        if self.clipboard_weft and self.clipboard_weft.get("source_kind") == "weft":
            # الأحدث نسخاً هو مصدر اللصق؛ نحتفظ بنوع المصدر صراحةً في الحافظة.
            if getattr(self, "_last_clipboard_kind", None) == "weft":
                source_kind, blk = "weft", self.clipboard_weft
        if blk is None:
            if self.clipboard_warp:
                source_kind, blk = "warp", self.clipboard_warp
            elif self.clipboard_weft:
                source_kind, blk = "weft", self.clipboard_weft
        if blk is None:
            return

        left, low, _, _ = self._get_normalized_selection(target_kind)
        cross_axis = source_kind != target_kind
        self._push_history_snapshot(clear_redo=True)

        if cross_axis:
            if source_kind == "warp":
                src = blk.get("block", [])  # الصفوف = أشرطة/أعمدة السدى، الأعمدة = النهايات
                src_colors = blk.get("warp_colors", [])
            elif blk.get("submode") == "pegplan":
                src = blk.get("block", [])  # الصفوف = اللحمات، الأعمدة = أرقام السداء
                src_colors = blk.get("weft_colors", [])
            else:
                src = blk.get("treadling_block", [])
                src_colors = blk.get("weft_colors", [])
            if not src:
                return
            # تدوير 90 درجة: تحويل الصفوف إلى أعمدة والعكس مع الحفاظ على ترتيب الخلايا.
            rotated = [list(row) for row in zip(*src)]
            if target_kind == "weft":
                if self.mode == "pegplan":
                    dst_rows = min(len(rotated), max(0, self.weft_picks - low))
                    dst_cols = min((len(rotated[0]) if rotated else 0), max(0, self.shafts - left))
                    for r in range(dst_rows):
                        ty = low + r
                        for c in range(dst_cols):
                            self.pegplan[left + c][ty] = rotated[r][c]
                        if r < len(src_colors):
                            self.weft_colors[ty] = src_colors[r]
                    if dst_rows and dst_cols:
                        self.selections["weft"]["start_cell"] = (left, low)
                        self.selections["weft"]["end_cell"] = (left + dst_cols - 1, low + dst_rows - 1)
                else:
                    dst_rows = min(len(rotated), max(0, self.weft_picks - low))
                    dst_cols = min((len(rotated[0]) if rotated else 0), self.treadles)
                    for r in range(dst_rows):
                        ty = low + r
                        for c in range(dst_cols):
                            self.treadling[ty][c] = rotated[r][c]
                        if r < len(src_colors):
                            self.weft_colors[ty] = src_colors[r]
                    if dst_rows:
                        self.selections["weft"]["start_cell"] = (0, low)
                        self.selections["weft"]["end_cell"] = (self.treadles - 1, low + dst_rows - 1)
            else:  # source weft -> target warp
                dst_rows = min(len(rotated), self.shafts - low)
                dst_cols = min((len(rotated[0]) if rotated else 0), self.warp_ends - left)
                for r in range(dst_rows):
                    shaft = low + r
                    for c in range(dst_cols):
                        end = left + c
                        val = rotated[r][c]
                        if val:
                            for sh in range(self.shafts):
                                self.threading[sh][end] = 0
                        self.threading[shaft][end] = val
                for c in range(min(dst_cols, len(src_colors))):
                    self.warp_colors[left + c] = src_colors[c]
                if dst_rows and dst_cols:
                    self.selections["warp"]["start_cell"] = (left, low)
                    self.selections["warp"]["end_cell"] = (left + dst_cols - 1, low + dst_rows - 1)
            self.draw_all()
            self._push_history_snapshot(clear_redo=True)
            return

        # لصق في الاتجاه نفسه دون تدوير.
        if target_kind == "warp":
            bc, br, grid_blk = blk["cols_cnt"], blk["rows_cnt"], blk["block"]
            for dr in range(br):
                ts = low + dr
                if ts >= self.shafts:
                    break
                for dc in range(bc):
                    tx = left + dc
                    if tx >= self.warp_ends:
                        break
                    val = grid_blk[dr][dc]
                    if val == 1:
                        for i in range(self.shafts):
                            self.threading[i][tx] = 0
                        self.threading[ts][tx] = 1
                    else:
                        self.threading[ts][tx] = 0
            for dc in range(min(bc, len(blk.get("warp_colors", [])))):
                if left + dc < self.warp_ends:
                    self.warp_colors[left + dc] = blk["warp_colors"][dc]
            self.selections["warp"]["start_cell"] = (left, low)
            self.selections["warp"]["end_cell"] = (min(self.warp_ends - 1, left + bc - 1), min(self.shafts - 1, low + br - 1))
        elif self.mode == "pegplan" and "block" in blk:
            bc, br, grid_blk = blk["cols_cnt"], blk["rows_cnt"], blk["block"]
            for dr in range(br):
                ty = low + dr
                if ty >= self.weft_picks:
                    break
                if dr < len(blk.get("weft_colors", [])):
                    self.weft_colors[ty] = blk["weft_colors"][dr]
                for dc in range(bc):
                    ts = left + dc
                    if ts >= self.shafts:
                        break
                    self.pegplan[ts][ty] = grid_blk[dr][dc]
            self.selections["weft"]["start_cell"] = (left, low)
            self.selections["weft"]["end_cell"] = (min(self.shafts - 1, left + bc - 1), min(self.weft_picks - 1, low + br - 1))
        else:
            br = blk["rows_cnt"]
            trd_blk = blk.get("treadling_block", [])
            for dr in range(br):
                ty = low + dr
                if ty >= self.weft_picks:
                    break
                if dr < len(blk.get("weft_colors", [])):
                    self.weft_colors[ty] = blk["weft_colors"][dr]
                if dr < len(trd_blk):
                    src_trd = trd_blk[dr]
                    for t in range(self.treadles):
                        self.treadling[ty][t] = src_trd[t] if t < len(src_trd) else 0
            self.selections["weft"]["start_cell"] = (0, low)
            self.selections["weft"]["end_cell"] = (self.treadles - 1, min(self.weft_picks - 1, low + br - 1))

        self.draw_all()
        self._push_history_snapshot(clear_redo=True)


    def _selectable_cell_at(self, cx, cy, kind):
        """إرجاع (col_idx, row_idx) المخصص لتحديد السدى ('warp') أو تحديد اللحمة ('weft')."""
        c = self.get_layout_coords()
        cs = c["cs"]
        side_cols = c["side_cols"]
        draw_w = min(self.warp_ends, self.MAX_DRAW_WARP_CELLS)
        draw_h = min(self.weft_picks, self.MAX_DRAW_WEFT_CELLS)

        if kind == "warp":
            if (
                c["main_x"] <= cx < c["main_x"] + draw_w * cs and
                c["top_grid_y"] <= cy < c["top_grid_y"] + self.shafts * cs
            ):
                x = int((cx - c["main_x"]) // cs)
                row_idx = int((cy - c["top_grid_y"]) // cs)
                s = self.shafts - 1 - row_idx
                if 0 <= x < draw_w and 0 <= s < self.shafts:
                    return (x, s)
            if c["warp_color_y"] <= cy < c["warp_color_y"] + cs and c["main_x"] <= cx < c["main_x"] + draw_w * cs:
                x = int((cx - c["main_x"]) // cs)
                if 0 <= x < draw_w:
                    return (x, self.shafts - 1)
            return None

        if kind == "weft":
            if (
                c["side_grid_x"] <= cx < c["side_grid_x"] + side_cols * cs and
                c["main_y"] <= cy < c["main_y"] + draw_h * cs
            ):
                col = int((cx - c["side_grid_x"]) // cs)
                y = int((cy - c["main_y"]) // cs)
                if 0 <= y < draw_h:
                    if self.mode == "pegplan":
                        shaft_idx = side_cols - 1 - col
                        if 0 <= shaft_idx < self.shafts:
                            return (shaft_idx, y)
                    else:
                        if 0 <= col < self.treadles:
                            return (col, y)
            if c["weft_color_x"] <= cx < c["weft_color_x"] + cs and c["main_y"] <= cy < c["main_y"] + draw_h * cs:
                y = int((cy - c["main_y"]) // cs)
                if 0 <= y < draw_h:
                    return (0, y)
            return None

        return None

    def _draw_single_selection_overlay(self, kind):
        if self.active_sel_tool != kind and self.dragging_sel_kind != kind:
            return
        left, low, right, high = self._get_normalized_selection(kind)
        c = self.get_layout_coords()
        cs = c["cs"]
        side_cols = c["side_cols"]
        draw_w = min(self.warp_ends, self.MAX_DRAW_WARP_CELLS)
        draw_h = min(self.weft_picks, self.MAX_DRAW_WEFT_CELLS)

        if kind == "warp":
            if left >= draw_w:
                return
            right = min(right, draw_w - 1)
            top_row = self.shafts - 1 - high
            bot_row = self.shafts - 1 - low
            rx1 = c["main_x"] + left * cs
            ry1 = c["top_grid_y"] + top_row * cs
            rx2 = c["main_x"] + (right + 1) * cs
            ry2 = c["top_grid_y"] + (bot_row + 1) * cs
            outline_c = "#00E5FF"
            arrow_c = "#00E5FF"
            w_cnt = right - left + 1
            h_cnt = high - low + 1
            txt = f"WARP [{w_cnt} ends x {h_cnt} shafts]"
            label_y = ry1 - 10 if ry1 - 10 >= 6 else ry2 + 10
        else:
            if low >= draw_h:
                return
            high = min(high, draw_h - 1)
            if self.mode == "pegplan":
                left_col = side_cols - 1 - right
                right_col = side_cols - 1 - left
            else:
                left_col = left
                right_col = right
            rx1 = c["side_grid_x"] + left_col * cs
            ry1 = c["main_y"] + low * cs
            rx2 = c["side_grid_x"] + (right_col + 1) * cs
            ry2 = c["main_y"] + (high + 1) * cs
            outline_c = "#FF9100"
            arrow_c = "#FFAB00"
            h_cnt = high - low + 1
            txt = f"WEFT [{h_cnt} picks]"
            label_y = ry2 + 10

        dash_pat = (6, 3) if self.active_sel_tool == kind else (3, 3)
        width_val = 2 if self.active_sel_tool == kind else 1
        self.canvas.create_rectangle(rx1, ry1, rx2, ry2, outline=outline_c, width=width_val, dash=dash_pat)

        sel = self.selections[kind]
        if sel["start_px"] and sel["end_px"]:
            fx0, fy0 = sel["start_px"]
            fx1, fy1 = sel["end_px"]
            dx = fx1 - fx0
            dy = fy1 - fy0
            dist = math.hypot(dx, dy)
            angle_deg = math.degrees(math.atan2(dy, dx))
            if dist >= 4:
                self.canvas.create_line(
                    fx0, fy0, fx1, fy1,
                    fill=arrow_c, width=2, arrow=tk.LAST, dash=(4, 2)
                )
            txt = f"{txt} | Dir: {angle_deg:.1f}° ({dist:.0f}px)"

        self.canvas.create_text(
            rx1 + 2, label_y, anchor="w",
            text=txt, fill=outline_c, font=("Arial", 8, "bold")
        )

    def _pegplan_cell_at(self, cx, cy):
        """إرجاع (col_vis, y) داخل شبكة Peg Plan فقط عندما يكون الوضع pegplan."""
        if self.mode != "pegplan":
            return None
        c = self.get_layout_coords()
        cs = c["cs"]
        side_cols = c["side_cols"]
        draw_h = min(self.weft_picks, self.MAX_DRAW_WEFT_CELLS)
        if (
            c["side_grid_x"] <= cx < c["side_grid_x"] + side_cols * cs and
            c["main_y"] <= cy < c["main_y"] + draw_h * cs
        ):
            col = int((cx - c["side_grid_x"]) // cs)
            y = int((cy - c["main_y"]) // cs)
            if 0 <= col < side_cols and 0 <= y < draw_h:
                return (col, y)
        return None

    def _pegplan_zone_at_point(self, cx, cy):
        """التحقق من النقر على منطقة Peg Plan محددة أو شارة التكرار المكتوبة بجوارها."""
        if self.mode != "pegplan" or not self.pegplan_zones:
            return None
        c = self.get_layout_coords()
        cs = c["cs"]
        side_cols = c["side_cols"]
        draw_h = min(self.weft_picks, self.MAX_DRAW_WEFT_CELLS)
        for idx in range(len(self.pegplan_zones) - 1, -1, -1):
            z = self.pegplan_zones[idx]
            r0 = max(0, min(z["start_row"], z["end_row"]))
            r1 = min(draw_h - 1, max(z["start_row"], z["end_row"]))
            c0 = max(0, min(z["start_col"], z["end_col"]))
            c1 = min(side_cols - 1, max(z["start_col"], z["end_col"]))
            if r0 > r1 or c0 > c1:
                continue
            rx1 = c["side_grid_x"] + c0 * cs
            ry1 = c["main_y"] + r0 * cs
            rx2 = c["side_grid_x"] + (c1 + 1) * cs
            ry2 = c["main_y"] + (r1 + 1) * cs
            # شارة التكرار المكتوبة بجوار المنطقة (يمين الشبكة أو يسارها)
            badge_x1 = rx2 + 4
            badge_x2 = badge_x1 + 96
            mid_y = (ry1 + ry2) / 2.0
            if (rx1 <= cx <= rx2 and ry1 <= cy <= ry2) or (badge_x1 <= cx <= badge_x2 and mid_y - 13 <= cy <= mid_y + 13):
                return idx
        return None

    def _prompt_pegplan_zone_repeat(self, zone_dict, is_new=True):
        """طلب عدد التكرارات المطلوب للمنطقة المحددة في Peg Plan مع خيار تطبيقه فعلياً على الحدفات."""
        r0 = min(zone_dict["start_row"], zone_dict["end_row"])
        r1 = max(zone_dict["start_row"], zone_dict["end_row"])
        c0 = min(zone_dict["start_col"], zone_dict["end_col"])
        c1 = max(zone_dict["start_col"], zone_dict["end_col"])
        picks_cnt = r1 - r0 + 1
        cols_cnt = c1 - c0 + 1

        dlg = tk.Toplevel(self.root)
        dlg.title("تحديد منطقة Peg Plan وعدد التكرارات")
        dlg.geometry("390x255")
        dlg.resizable(False, False)
        dlg.configure(bg="#F8FAFC")
        dlg.transient(self.root)
        dlg.grab_set()

        hdr = tk.Frame(dlg, bg=zone_dict["color"], padx=12, pady=8)
        hdr.pack(fill=tk.X)
        tk.Label(
            hdr,
            text=f"منطقة Peg Plan (حدفات {r0 + 1} إلى {r1 + 1} | {picks_cnt} حدفة × {cols_cnt} عمود)",
            bg=zone_dict["color"], fg="#FFFFFF", font=("Arial", 9, "bold")
        ).pack(anchor="e")

        body = tk.Frame(dlg, bg="#F8FAFC", padx=14, pady=12)
        body.pack(fill=tk.BOTH, expand=True)

        row1 = tk.Frame(body, bg="#F8FAFC")
        row1.pack(fill=tk.X, pady=5)
        tk.Label(row1, text="عدد التكرارات المطلوب:", bg="#F8FAFC", fg="#0F172A", font=("Arial", 10, "bold")).pack(side=tk.RIGHT)
        rep_var = tk.IntVar(value=int(zone_dict.get("repeats", 2)))
        rep_spin = tk.Spinbox(
            row1, from_=1, to=500, textvariable=rep_var, width=7,
            font=("Segoe UI", 11, "bold"), justify="center"
        )
        rep_spin.pack(side=tk.RIGHT, padx=8)
        rep_spin.focus_set()

        apply_now_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            body, text="توسيع وتكرار هذه الحدفات فعلياً في Peg Plan الآن",
            variable=apply_now_var, bg="#F8FAFC", fg="#0F3D75", font=("Arial", 9, "bold")
        ).pack(anchor="e", pady=6)

        result = {"action": "cancel"}

        def on_confirm(_e=None):
            try:
                val = max(1, min(500, int(rep_var.get())))
            except Exception:
                val = 1
            zone_dict["repeats"] = val
            result["action"] = "ok"
            result["expand"] = apply_now_var.get()
            dlg.destroy()

        def on_delete():
            result["action"] = "delete"
            dlg.destroy()

        dlg.bind("<Return>", on_confirm)

        btns = tk.Frame(dlg, bg="#E2E8F0", padx=12, pady=8)
        btns.pack(side=tk.BOTTOM, fill=tk.X)
        tk.Button(
            btns, text="حفظ وتثبيت التحديد", command=on_confirm,
            bg="#0D9488", fg="#FFFFFF", font=("Arial", 9, "bold"), bd=0, padx=12, pady=5, cursor="hand2"
        ).pack(side=tk.RIGHT, padx=4)
        if not is_new:
            tk.Button(
                btns, text="حذف المنطقة", command=on_delete,
                bg="#DC2626", fg="#FFFFFF", font=("Arial", 9, "bold"), bd=0, padx=10, pady=5, cursor="hand2"
            ).pack(side=tk.LEFT, padx=4)
        tk.Button(
            btns, text="إلغاء", command=dlg.destroy,
            bg="#64748B", fg="#FFFFFF", font=("Arial", 9, "bold"), bd=0, padx=10, pady=5, cursor="hand2"
        ).pack(side=tk.LEFT, padx=4)

        self.root.wait_window(dlg)
        return result

    def _expand_pegplan_zone_repeats(self, zone_dict):
        """تكرار صفوف Peg Plan داخل المنطقة المحددة بعدد التكرارات المطلوب وإزاحة ما بعدها."""
        r0 = min(zone_dict["start_row"], zone_dict["end_row"])
        r1 = max(zone_dict["start_row"], zone_dict["end_row"])
        c0 = min(zone_dict["start_col"], zone_dict["end_col"])
        c1 = max(zone_dict["start_col"], zone_dict["end_col"])
        reps = max(1, int(zone_dict.get("repeats", 1)))
        if reps <= 1:
            return

        side_cols = self.get_side_grid_cols()
        block_len = r1 - r0 + 1
        extra_rows = block_len * (reps - 1)
        new_weft = min(self.MAX_WEFT_PICKS, self.weft_picks + extra_rows)
        actual_extra = new_weft - self.weft_picks
        if actual_extra <= 0:
            return

        # بناء مصفوفة Peg Plan الجديدة وألوان اللحمة
        new_peg = [[0 for _ in range(new_weft)] for _ in range(self.shafts)]
        new_colors = []

        # 1) الصفوف قبل المنطقة
        for y in range(r0):
            new_colors.append(self.weft_colors[y])
            for s in range(self.shafts):
                new_peg[s][y] = self.pegplan[s][y]

        # 2) صفوف المنطقة مكررة (الأعمدة المحددة تتكرر، وبقية الأعمدة تحافظ على نمطها الدوري)
        cur_y = r0
        for rep_idx in range(reps):
            for offset in range(block_len):
                if cur_y >= new_weft:
                    break
                src_y = r0 + offset
                new_colors.append(self.weft_colors[src_y])
                for col in range(side_cols):
                    s = side_cols - 1 - col
                    if c0 <= col <= c1:
                        new_peg[s][cur_y] = self.pegplan[s][src_y]
                    else:
                        new_peg[s][cur_y] = self.pegplan[s][src_y]
                cur_y += 1

        # 3) الصفوف بعد المنطقة
        for y in range(r1 + 1, self.weft_picks):
            if cur_y >= new_weft:
                break
            new_colors.append(self.weft_colors[y])
            for s in range(self.shafts):
                new_peg[s][cur_y] = self.pegplan[s][y]
            cur_y += 1

        self.weft_picks = new_weft
        self.pegplan = new_peg
        self.weft_colors = new_colors
        if len(self.treadling) < new_weft:
            for i in range(len(self.treadling), new_weft):
                self.treadling.append([0] * self.treadles)
        else:
            self.treadling = self.treadling[:new_weft]

        # تحديث حدود المنطقة لتشمل التكرارات أو إبقاء التسمية محدثة
        zone_dict["end_row"] = min(new_weft - 1, r0 + block_len * reps - 1)
        self.sync_count_boxes()

    def _draw_pegplan_zones(self):
        """رسم مناطق Peg Plan المحددة بألوان مميزة وكتابة عدد التكرارات المطلوب بجوار كل منطقة."""
        if self.mode != "pegplan":
            return
        c = self.get_layout_coords()
        cs = c["cs"]
        side_cols = c["side_cols"]
        draw_h = min(self.weft_picks, self.MAX_DRAW_WEFT_CELLS)

        zones_to_render = list(self.pegplan_zones)
        if self.dragging_peg_zone is not None:
            zones_to_render.append(self.dragging_peg_zone)

        for idx, z in enumerate(zones_to_render):
            r0 = max(0, min(z["start_row"], z["end_row"]))
            r1 = min(draw_h - 1, max(z["start_row"], z["end_row"]))
            c0 = max(0, min(z["start_col"], z["end_col"]))
            c1 = min(side_cols - 1, max(z["start_col"], z["end_col"]))
            if r0 > r1 or c0 > c1:
                continue

            z_color = z.get("color", "#8B5CF6")
            reps = int(z.get("repeats", 1))
            rx1 = c["side_grid_x"] + c0 * cs
            ry1 = c["main_y"] + r0 * cs
            rx2 = c["side_grid_x"] + (c1 + 1) * cs
            ry2 = c["main_y"] + (r1 + 1) * cs

            # تظليل لوني مميز فوق المنطقة داخل Peg Plan فقط
            self.canvas.create_rectangle(
                rx1, ry1, rx2, ry2,
                fill=z_color, stipple="gray25", outline=z_color, width=2
            )
            # إطار داخلي أبيض رفيع لزيادة وضوح التحديد
            self.canvas.create_rectangle(
                rx1 + 1, ry1 + 1, rx2 - 1, ry2 - 1,
                outline="#FFFFFF", width=1, dash=(3, 2)
            )

            # كتابة عدد التكرارات المطلوب بجوار المنطقة مباشرة مع خط ربط وشارة ملونة
            mid_y = (ry1 + ry2) / 2.0
            badge_x1 = rx2 + 5
            badge_y1 = mid_y - 11
            badge_x2 = badge_x1 + 92
            badge_y2 = mid_y + 11

            self.canvas.create_line(rx2, mid_y, badge_x1, mid_y, fill=z_color, width=2)
            self.canvas.create_rectangle(
                badge_x1, badge_y1, badge_x2, badge_y2,
                fill=z_color, outline="#FFFFFF", width=1
            )
            picks_cnt = r1 - r0 + 1
            self.canvas.create_text(
                (badge_x1 + badge_x2) / 2.0, mid_y,
                text=f"تكرار: ×{reps} ({picks_cnt}ح)",
                fill="#FFFFFF", font=("Arial", 8, "bold")
            )

    def _draw_selection_overlay(self):
        self._draw_pegplan_zones()
        self._draw_single_selection_overlay("warp")
        self._draw_single_selection_overlay("weft")

    @staticmethod
    def _adjust_hex(hex_color, factor):
        hex_c = hex_color.lstrip("#")
        if len(hex_c) != 6:
            return hex_color
        r = max(0, min(255, int(int(hex_c[0:2], 16) * factor)))
        g = max(0, min(255, int(int(hex_c[2:4], 16) * factor)))
        b = max(0, min(255, int(int(hex_c[4:6], 16) * factor)))
        return f"#{r:02X}{g:02X}{b:02X}"

    @staticmethod
    def _blend_hex(hex_a, hex_b, t):
        a = hex_a.lstrip("#")
        b = hex_b.lstrip("#")
        if len(a) != 6 or len(b) != 6:
            return hex_a
        t = max(0.0, min(1.0, t))
        r = int(int(a[0:2], 16) * (1.0 - t) + int(b[0:2], 16) * t)
        g = int(int(a[2:4], 16) * (1.0 - t) + int(b[2:4], 16) * t)
        b_ch = int(int(a[4:6], 16) * (1.0 - t) + int(b[4:6], 16) * t)
        return f"#{r:02X}{g:02X}{b_ch:02X}"

    def _run_length_warp(self, x, y):
        up = self.is_warp_up(x, y)
        run = 1
        yy = (y - 1) % self.weft_picks
        steps = 0
        while steps < self.weft_picks and self.is_warp_up(x, yy) == up:
            run += 1
            yy = (yy - 1) % self.weft_picks
            steps += 1
        yy = (y + 1) % self.weft_picks
        steps = 0
        while steps < self.weft_picks and self.is_warp_up(x, yy) == up:
            run += 1
            yy = (yy + 1) % self.weft_picks
            steps += 1
        return run

    def _run_length_weft(self, x, y):
        up = self.is_warp_up(x, y)
        run = 1
        xx = (x - 1) % self.warp_ends
        steps = 0
        while steps < self.warp_ends and self.is_warp_up(xx, y) == up:
            run += 1
            xx = (xx - 1) % self.warp_ends
            steps += 1
        xx = (x + 1) % self.warp_ends
        steps = 0
        while steps < self.warp_ends and self.is_warp_up(xx, y) == up:
            run += 1
            xx = (xx + 1) % self.warp_ends
            steps += 1
        return run

    def apply_color_preset(self, preset_name):
        palette_map = {
            "مقلم كلاسيكي": (["#1A237E", "#1A237E", "#FFFFFF", "#C62828", "#1A237E", "#FFFFFF"],
                             ["#FFFFFF", "#FFFFFF", "#E3F2FD", "#FFFFFF"]),
            "تارتان إسكتلندي": (["#B71C1C", "#B71C1C", "#1B5E20", "#1B5E20", "#F9A825", "#000000"],
                                ["#B71C1C", "#1B5E20", "#B71C1C", "#000000", "#F9A825", "#1B5E20"]),
            "شطرنج عصري": (["#263238", "#263238", "#ECEFF1", "#ECEFF1"],
                           ["#ECEFF1", "#ECEFF1", "#263238", "#263238"]),
            "افتراضي (وردي/أبيض)": ([self.default_warp_color], [self.default_weft_color]),
        }
        if preset_name not in palette_map:
            return
        w_pat, f_pat = palette_map[preset_name]
        self.warp_colors = [w_pat[x % len(w_pat)] for x in range(self.warp_ends)]
        self.weft_colors = [f_pat[y % len(f_pat)] for y in range(self.weft_picks)]
        self.draw_all()
        self._push_history_snapshot(clear_redo=True)

    def open_sample_preview_window(self):
        existing = getattr(self, "_fabric_preview_window", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.deiconify()
                    existing.lift()
                    self._schedule_fabric_preview_refresh()
                    return
            except Exception:
                pass
        win = tk.Toplevel(self.root)
        win.title("Eng. Morsy - معاينة واقعية عالية الدقة لعينة القماش (True-Density Fabric Sample)")
        win.geometry("1160x760")
        win.configure(bg="#1E2428")
        win.transient(self.root)
        self._fabric_preview_window = win
        self._fabric_preview_render_after = None

        # شريط التحكم العلوي 1: الكثافة الحقيقية بالسم ومقياس الرؤية
        ctrl1 = tk.Frame(win, bg="#0F3D75", padx=10, pady=7)
        ctrl1.pack(side=tk.TOP, fill=tk.X)

        tk.Label(ctrl1, text="فتل السدى / سم:", bg="#0F3D75", fg="#FDE68A", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(2, 3))
        epc_var = tk.DoubleVar(value=28.0)
        epc_spin = tk.Spinbox(ctrl1, from_=4.0, to=120.0, increment=1.0, textvariable=epc_var, width=5, font=("Segoe UI", 9, "bold"), justify="center")
        epc_spin.pack(side=tk.LEFT, padx=2)

        tk.Label(ctrl1, text="حدفات اللحمة / سم:", bg="#0F3D75", fg="#A7F3D0", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(8, 3))
        ppc_var = tk.DoubleVar(value=24.0)
        ppc_spin = tk.Spinbox(ctrl1, from_=4.0, to=120.0, increment=1.0, textvariable=ppc_var, width=5, font=("Segoe UI", 9, "bold"), justify="center")
        ppc_spin.pack(side=tk.LEFT, padx=2)

        tk.Label(ctrl1, text="دقة الرؤية / الزوم:", bg="#0F3D75", fg="#FFFFFF", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(10, 3))
        view_mode_var = tk.StringVar(value="تكبير فحص (3x)")
        view_menu = tk.OptionMenu(
            ctrl1, view_mode_var,
            "مقاس طبيعي 1:1 (حقيقي)",
            "تكبير عدسة 2x",
            "تكبير فحص (3x)",
            "تكبير ماكرو 5x",
            "تكبير فائق 8x",
            "مخصص (شريط الدقة)"
        )
        view_menu.config(bg="#195CA8", fg="#FFFFFF", font=("Arial", 8, "bold"), highlightthickness=0)
        view_menu.pack(side=tk.LEFT, padx=2)

        tk.Label(ctrl1, text="مقياس الدقة:", bg="#0F3D75", fg="#BAE6FD", font=("Arial", 8, "bold")).pack(side=tk.LEFT, padx=(8, 2))
        zoom_pct_var = tk.IntVar(value=300)
        zoom_scale = tk.Scale(
            ctrl1, from_=100, to=900, resolution=25, orient=tk.HORIZONTAL, variable=zoom_pct_var,
            bg="#0F3D75", fg="#FFFFFF", troughcolor="#09274C", highlightthickness=0, length=100, showvalue=0
        )
        zoom_scale.pack(side=tk.LEFT, padx=2)
        zoom_lbl = tk.Label(ctrl1, text="300%", bg="#0F3D75", fg="#7DD3FC", font=("Segoe UI", 8, "bold"), width=5)
        zoom_lbl.pack(side=tk.LEFT)

        tk.Label(ctrl1, text="سُمك الخيط:", bg="#0F3D75", fg="#FFFFFF", font=("Arial", 8, "bold")).pack(side=tk.LEFT, padx=(8, 2))
        yarn_cover_var = tk.DoubleVar(value=0.92)
        tk.Scale(
            ctrl1, from_=0.65, to=1.10, resolution=0.03, orient=tk.HORIZONTAL, variable=yarn_cover_var,
            bg="#0F3D75", fg="#FFFFFF", troughcolor="#09274C", highlightthickness=0, length=70, showvalue=0
        ).pack(side=tk.LEFT, padx=2)

        # شريط التحكم العلوي 2: التكرار والمؤثرات الواقعية والألوان
        ctrl2 = tk.Frame(win, bg="#2C353D", padx=10, pady=6)
        ctrl2.pack(side=tk.TOP, fill=tk.X)

        tk.Label(ctrl2, text="تكرار X:", bg="#2C353D", fg="#ECEFF1", font=("Arial", 8, "bold")).pack(side=tk.LEFT, padx=(2, 2))
        rep_x_var = tk.IntVar(value=3)
        tk.Spinbox(ctrl2, from_=1, to=12, textvariable=rep_x_var, width=3, font=("Arial", 9)).pack(side=tk.LEFT, padx=2)

        tk.Label(ctrl2, text="تكرار Y:", bg="#2C353D", fg="#ECEFF1", font=("Arial", 8, "bold")).pack(side=tk.LEFT, padx=(6, 2))
        rep_y_var = tk.IntVar(value=3)
        tk.Spinbox(ctrl2, from_=1, to=12, textvariable=rep_y_var, width=3, font=("Arial", 9)).pack(side=tk.LEFT, padx=2)

        ruler_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            ctrl2, text="مسطرة السنتيمتر (سم)", variable=ruler_var,
            bg="#2C353D", fg="#7DD3FC", selectcolor="#1E2428",
            activebackground="#2C353D", activeforeground="#7DD3FC",
            font=("Arial", 8, "bold")
        ).pack(side=tk.LEFT, padx=6)

        crimp_shadow_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            ctrl2, text="ظل التقاطع والانحناء", variable=crimp_shadow_var,
            bg="#2C353D", fg="#FDE68A", selectcolor="#1E2428",
            activebackground="#2C353D", activeforeground="#FDE68A",
            font=("Arial", 8, "bold")
        ).pack(side=tk.LEFT, padx=5)

        twist_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            ctrl2, text="برم الألياف", variable=twist_var,
            bg="#2C353D", fg="#FFE082", selectcolor="#1E2428",
            activebackground="#2C353D", activeforeground="#FFE082",
            font=("Arial", 8, "bold")
        ).pack(side=tk.LEFT, padx=5)

        drape_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            ctrl2, text="تموج القماش", variable=drape_var,
            bg="#2C353D", fg="#80CBC4", selectcolor="#1E2428",
            activebackground="#2C353D", activeforeground="#80CBC4",
            font=("Arial", 8, "bold")
        ).pack(side=tk.LEFT, padx=5)

        bg_mode_var = tk.StringVar(value="طاولة فحص")
        tk.OptionMenu(ctrl2, bg_mode_var, "طاولة فحص", "إضاءة داكنة", "إضاءة نهارية").pack(side=tk.LEFT, padx=4)

        preset_var = tk.StringVar(value="نمط ألوان...")
        tk.OptionMenu(
            ctrl2, preset_var, "مقلم كلاسيكي", "تارتان إسكتلندي", "شطرنج عصري", "افتراضي (وردي/أبيض)"
        ).pack(side=tk.LEFT, padx=4)

        canvas_wrap = tk.Frame(win, bg="#1E2428")
        canvas_wrap.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

        v_sb = tk.Scrollbar(canvas_wrap, orient=tk.VERTICAL)
        h_sb = tk.Scrollbar(canvas_wrap, orient=tk.HORIZONTAL)
        s_canvas = tk.Canvas(
            canvas_wrap, bg="#2B3036", highlightthickness=0,
            yscrollcommand=v_sb.set, xscrollcommand=h_sb.set
        )
        v_sb.config(command=s_canvas.yview)
        h_sb.config(command=s_canvas.xview)
        v_sb.pack(side=tk.RIGHT, fill=tk.Y)
        h_sb.pack(side=tk.BOTTOM, fill=tk.X)
        s_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        info_bar = tk.Label(win, text="", bg="#121619", fg="#ECEFF1", font=("Arial", 9, "bold"), pady=6)
        info_bar.pack(side=tk.BOTTOM, fill=tk.X)

        # حساب عدد البكسل الفعلي لكل 1 سم على شاشة المستخدم
        try:
            px_per_cm_screen = float(win.winfo_fpixels("1c"))
            if px_per_cm_screen <= 10:
                px_per_cm_screen = 37.795
        except Exception:
            px_per_cm_screen = 37.795

        _syncing_zoom = {"flag": False}

        def on_view_preset_change(*_):
            if _syncing_zoom["flag"]:
                return
            mode_txt = view_mode_var.get()
            preset_scales = {
                "مقاس طبيعي 1:1 (حقيقي)": 100,
                "تكبير عدسة 2x": 200,
                "تكبير فحص (3x)": 300,
                "تكبير ماكرو 5x": 500,
                "تكبير فائق 8x": 800,
            }
            if mode_txt in preset_scales:
                _syncing_zoom["flag"] = True
                zoom_pct_var.set(preset_scales[mode_txt])
                _syncing_zoom["flag"] = False
                render_sample()

        def on_zoom_slider_change(*_):
            val = int(zoom_pct_var.get() or 300)
            zoom_lbl.config(text=f"{val}%")
            if not _syncing_zoom["flag"]:
                _syncing_zoom["flag"] = True
                rev_map = {100: "مقاس طبيعي 1:1 (حقيقي)", 200: "تكبير عدسة 2x", 300: "تكبير فحص (3x)", 500: "تكبير ماكرو 5x", 800: "تكبير فائق 8x"}
                view_mode_var.set(rev_map.get(val, "مخصص (شريط الدقة)"))
                _syncing_zoom["flag"] = False
            render_sample()

        def render_sample(*_):
            s_canvas.delete("all")
            try:
                epc = max(2.0, min(200.0, float(epc_var.get() or 28.0)))
            except Exception:
                epc = 28.0
            try:
                ppc = max(2.0, min(200.0, float(ppc_var.get() or 24.0)))
            except Exception:
                ppc = 24.0

            rx = max(1, min(12, int(rep_x_var.get() or 1)))
            ry = max(1, min(12, int(rep_y_var.get() or 1)))
            zoom_factor = max(0.5, min(12.0, float(zoom_pct_var.get() or 300) / 100.0))
            cover_factor = max(0.60, min(1.15, float(yarn_cover_var.get() or 0.92)))

            use_ruler = ruler_var.get()
            use_crimp = crimp_shadow_var.get()
            use_twist = twist_var.get()
            use_drape = drape_var.get()
            bg_choice = bg_mode_var.get()

            if bg_choice == "إضاءة داكنة":
                table_bg, shadow_c, frame_c, ruler_c = "#14181B", "#090B0D", "#90A4AE", "#7DD3FC"
            elif bg_choice == "إضاءة نهارية":
                table_bg, shadow_c, frame_c, ruler_c = "#ECEFF1", "#B0BEC5", "#334155", "#0F3D75"
            else:
                table_bg, shadow_c, frame_c, ruler_c = "#263238", "#101619", "#FFE082", "#38BDF8"

            s_canvas.config(bg=table_bg)

            # حساب أبعاد الخيوط محليًا؛ مناطق الكثافة تغيّر المسافات الفعلية في المعاينة.
            effective_px_per_cm = px_per_cm_screen * zoom_factor
            draw_w_base = min(self.warp_ends, 140)
            draw_h_base = min(self.weft_picks, 140)
            total_w_cells = draw_w_base * rx
            total_h_cells = draw_h_base * ry
            x_cell_sizes = []
            y_cell_sizes = []
            for tx_density in range(total_w_cells):
                source_x_density = tx_density % draw_w_base
                local_density = self._density_value_at("warp", source_x_density, epc)
                x_cell_sizes.append(max(2.0, effective_px_per_cm / max(0.1, local_density)))
            for ty_density in range(total_h_cells):
                source_y_density = ty_density % draw_h_base
                local_density = self._density_value_at("weft", source_y_density, ppc)
                y_cell_sizes.append(max(2.0, effective_px_per_cm / max(0.1, local_density)))
            x_offsets = [0.0]
            y_offsets = [0.0]
            for size in x_cell_sizes:
                x_offsets.append(x_offsets[-1] + size)
            for size in y_cell_sizes:
                y_offsets.append(y_offsets[-1] + size)
            cell_w = max(2.0, effective_px_per_cm / epc)
            cell_h = max(2.0, effective_px_per_cm / ppc)

            pad_left = 46 if use_ruler else 28
            pad_top = 46 if use_ruler else 28
            x0 = float(pad_left)
            y0 = float(pad_top)

            grid_w = x_offsets[-1]
            grid_h = y_offsets[-1]

            # ظل العينة على طاولة الفحص
            s_canvas.create_rectangle(
                x0 + 6, y0 + 6, x0 + grid_w + 6, y0 + grid_h + 6,
                fill=shadow_c, outline=""
            )

            # أرضية نسيجية داكنة خفيفة تظهر في المسام الدقيقة بين الخيوط
            pore_bg = "#111518" if bg_choice != "إضاءة نهارية" else "#CBD5E1"
            s_canvas.create_rectangle(x0, y0, x0 + grid_w, y0 + grid_h, fill=pore_bg, outline="")

            warp_lifts = 0
            detail_level = min(cell_w, cell_h)

            for ty in range(total_h_cells):
                src_y = ty % draw_h_base
                weft_c = self.weft_colors[src_y]
                cell_h = y_cell_sizes[ty]
                for tx in range(total_w_cells):
                    src_x = tx % draw_w_base
                    warp_c = self.warp_colors[src_x]
                    cell_w = x_cell_sizes[tx]

                    drape_dx = 0.0
                    drape_dy = 0.0
                    drape_light = 1.0
                    if use_drape:
                        wave1 = math.sin(tx * 0.09 + ty * 0.04)
                        wave2 = math.cos(tx * 0.04 - ty * 0.08)
                        drape_dx = wave1 * min(1.5, cell_w * 0.14)
                        drape_dy = wave2 * min(1.5, cell_h * 0.14)
                        drape_light = 1.0 + 0.08 * math.sin(tx * 0.07 + ty * 0.07)

                    px = x0 + x_offsets[tx] + drape_dx
                    py = y0 + y_offsets[ty] + drape_dy

                    up = self.is_warp_up(src_x, src_y)
                    if up:
                        warp_lifts += 1
                        run_len = self._run_length_warp(src_x, src_y)
                    else:
                        run_len = self._run_length_weft(src_x, src_y)

                    roundness = min(1.0, 0.58 + 0.12 * min(run_len, 4))
                    base_raw = warp_c if up else weft_c
                    base_c = self._adjust_hex(base_raw, drape_light)

                    # الخيط السفلي يظهر في الفراغات الجانبية الدقيقة
                    if detail_level >= 4.0:
                        under_c = self._adjust_hex(weft_c if up else warp_c, 0.42 * drape_light)
                        s_canvas.create_rectangle(px, py, px + cell_w, py + cell_h, fill=under_c, outline="")

                    if up:
                        yarn_w = max(1.5, cell_w * min(0.98, cover_factor * (0.82 + 0.14 * roundness)))
                        margin_x = (cell_w - yarn_w) * 0.5
                        yx1 = px + margin_x
                        yx2 = yx1 + yarn_w
                        yy1 = py
                        yy2 = py + cell_h

                        # تقوّس وتظليل حواف الخيط
                        if detail_level >= 5.0:
                            s_canvas.create_rectangle(
                                yx1 - 0.6, yy1, yx2 + 0.6, yy2,
                                fill=self._adjust_hex(base_c, 0.62), outline=""
                            )
                        s_canvas.create_rectangle(yx1, yy1, yx2, yy2, fill=base_c, outline="")

                        if detail_level >= 4.5:
                            hi_c = self._blend_hex(base_c, "#FFFFFF", 0.34 * roundness)
                            lo_c = self._adjust_hex(base_c, 0.60)
                            s_canvas.create_line(
                                yx1 + yarn_w * 0.32, yy1, yx1 + yarn_w * 0.32, yy2,
                                fill=hi_c, width=max(1, int(yarn_w * 0.22))
                            )
                            s_canvas.create_line(yx2 - 0.5, yy1, yx2 - 0.5, yy2, fill=lo_c, width=1)

                        # ظل الانحناء (Crimp Shadow) عند نقطة دخول/خروج الخيط تحت اللحمة
                        if use_crimp and detail_level >= 4.5:
                            prev_up = self.is_warp_up(src_x, (src_y - 1) % draw_h_base)
                            next_up = self.is_warp_up(src_x, (src_y + 1) % draw_h_base)
                            sh_h = max(1.0, min(2.6, cell_h * 0.22))
                            sh_col = self._adjust_hex(base_c, 0.55)
                            if not prev_up:
                                s_canvas.create_rectangle(yx1, yy1, yx2, yy1 + sh_h, fill=sh_col, outline="")
                            if not next_up:
                                s_canvas.create_rectangle(yx1, yy2 - sh_h, yx2, yy2, fill=sh_col, outline="")

                        # ألياف البرم الدقيقة
                        if use_twist and cell_h >= 6.0 and yarn_w >= 4.0:
                            step_y = max(3.0, cell_h / 2.0)
                            yy_cur = yy1 + 1.0
                            while yy_cur < yy2 - 0.5:
                                twist_c = self._blend_hex(base_c, "#000000" if (tx % 2 == 0) else "#FFFFFF", 0.20)
                                s_canvas.create_line(
                                    yx1 + 0.5, yy_cur, yx2 - 0.5, min(yy2, yy_cur + step_y * 0.65),
                                    fill=twist_c, width=1
                                )
                                yy_cur += step_y
                    else:
                        yarn_h = max(1.5, cell_h * min(0.98, cover_factor * (0.82 + 0.14 * roundness)))
                        margin_y = (cell_h - yarn_h) * 0.5
                        hx1 = px
                        hx2 = px + cell_w
                        hy1 = py + margin_y
                        hy2 = hy1 + yarn_h

                        if detail_level >= 5.0:
                            s_canvas.create_rectangle(
                                hx1, hy1 - 0.6, hx2, hy2 + 0.6,
                                fill=self._adjust_hex(base_c, 0.62), outline=""
                            )
                        s_canvas.create_rectangle(hx1, hy1, hx2, hy2, fill=base_c, outline="")

                        if detail_level >= 4.5:
                            hi_c = self._blend_hex(base_c, "#FFFFFF", 0.34 * roundness)
                            lo_c = self._adjust_hex(base_c, 0.60)
                            s_canvas.create_line(
                                hx1, hy1 + yarn_h * 0.32, hx2, hy1 + yarn_h * 0.32,
                                fill=hi_c, width=max(1, int(yarn_h * 0.22))
                            )
                            s_canvas.create_line(hx1, hy2 - 0.5, hx2, hy2 - 0.5, fill=lo_c, width=1)

                        # ظل الانحناء (Crimp Shadow) عند نقطة تقاطع اللحمة مع السدى
                        if use_crimp and detail_level >= 4.5:
                            prev_down = not self.is_warp_up((src_x - 1) % draw_w_base, src_y)
                            next_down = not self.is_warp_up((src_x + 1) % draw_w_base, src_y)
                            sh_w = max(1.0, min(2.6, cell_w * 0.22))
                            sh_col = self._adjust_hex(base_c, 0.55)
                            if not prev_down:
                                s_canvas.create_rectangle(hx1, hy1, hx1 + sh_w, hy2, fill=sh_col, outline="")
                            if not next_down:
                                s_canvas.create_rectangle(hx2 - sh_w, hy1, hx2, hy2, fill=sh_col, outline="")

                        if use_twist and cell_w >= 6.0 and yarn_h >= 4.0:
                            step_x = max(3.0, cell_w / 2.0)
                            hx_cur = hx1 + 1.0
                            while hx_cur < hx2 - 0.5:
                                twist_c = self._blend_hex(base_c, "#000000" if (ty % 2 == 0) else "#FFFFFF", 0.20)
                                s_canvas.create_line(
                                    hx_cur, hy1 + 0.5, min(hx2, hx_cur + step_x * 0.65), hy2 - 0.5,
                                    fill=twist_c, width=1
                                )
                                hx_cur += step_x

            # إطار العينة الخارجي
            s_canvas.create_rectangle(x0, y0, x0 + grid_w, y0 + grid_h, outline=frame_c, width=2)

            # مسطرة السنتيمتر والمليمتر الحقيقية حول العينة
            real_width_cm = sum(x_cell_sizes) / effective_px_per_cm
            real_height_cm = sum(y_cell_sizes) / effective_px_per_cm
            if use_ruler and effective_px_per_cm >= 12.0:
                # مسطرة أفقية (أعلى)
                s_canvas.create_line(x0, y0 - 8, x0 + grid_w, y0 - 8, fill=ruler_c, width=1.5)
                max_mm_x = int(real_width_cm * 10)
                for mm in range(max_mm_x + 1):
                    rx_pos = x0 + (mm / 10.0) * effective_px_per_cm
                    if rx_pos > x0 + grid_w + 1:
                        break
                    if mm % 10 == 0:
                        tick_h = 11
                        s_canvas.create_text(
                            rx_pos, y0 - 24, text=f"{mm // 10} cm",
                            fill=ruler_c, font=("Segoe UI", 8, "bold")
                        )
                    elif mm % 5 == 0:
                        tick_h = 7
                    else:
                        tick_h = 4 if effective_px_per_cm >= 35 else 0
                    if tick_h > 0:
                        s_canvas.create_line(rx_pos, y0 - 8 - tick_h, rx_pos, y0 - 8, fill=ruler_c, width=1)

                # مسطرة رأسية (يسار)
                s_canvas.create_line(x0 - 8, y0, x0 - 8, y0 + grid_h, fill=ruler_c, width=1.5)
                max_mm_y = int(real_height_cm * 10)
                for mm in range(max_mm_y + 1):
                    ry_pos = y0 + (mm / 10.0) * effective_px_per_cm
                    if ry_pos > y0 + grid_h + 1:
                        break
                    if mm % 10 == 0:
                        tick_w = 11
                        s_canvas.create_text(
                            x0 - 25, ry_pos, text=f"{mm // 10}",
                            fill=ruler_c, font=("Segoe UI", 8, "bold")
                        )
                    elif mm % 5 == 0:
                        tick_w = 7
                    else:
                        tick_w = 4 if effective_px_per_cm >= 35 else 0
                    if tick_w > 0:
                        s_canvas.create_line(x0 - 8 - tick_w, ry_pos, x0 - 8, ry_pos, fill=ruler_c, width=1)

            s_canvas.create_text(
                x0 + grid_w / 2, y0 + grid_h + 16,
                text=(
                    f"Eng. Morsy True-Density Fabric Swatch | {epc:.1f} Ends/cm × {ppc:.1f} Picks/cm | "
                    f"Real Size: {real_width_cm:.2f} × {real_height_cm:.2f} cm | Zoom: {int(zoom_factor * 100)}%"
                ),
                fill=frame_c, font=("Arial", 8, "bold")
            )

            total_cells = total_w_cells * total_h_cells
            warp_pct = (warp_lifts / total_cells * 100.0) if total_cells else 0.0
            weft_pct = 100.0 - warp_pct
            info_bar.config(
                text=(
                    f"الكثافة الفعلية: {epc:.1f} فتلة/سم × {ppc:.1f} حدفة/سم   |   "
                    f"المقاس الحقيقي للعينة المعروضة: {real_width_cm:.2f} سم × {real_height_cm:.2f} سم   |   "
                    f"دقة الرؤية: {int(zoom_factor * 100)}%   |   "
                    f"عوم السدى: {warp_pct:.1f}%  |  عوم اللحمة: {weft_pct:.1f}%"
                )
            )
            s_canvas.config(scrollregion=(0, 0, x0 + grid_w + 36, y0 + grid_h + 38))

        def export_sample_ps():
            path = filedialog.asksaveasfilename(
                defaultextension=".eps",
                filetypes=[("Encapsulated PostScript", "*.eps"), ("All Files", "*.*")],
                parent=win
            )
            if not path:
                return
            try:
                s_canvas.postscript(file=path, colormode="color")
                messagebox.showinfo("حفظ العينة", f"تم حفظ معاينة العينة بنجاح:\n{os.path.basename(path)}", parent=win)
            except Exception as exc:
                messagebox.showerror("خطأ أثناء الحفظ", str(exc), parent=win)

        def on_preset_selected(*_):
            chosen = preset_var.get()
            if chosen and chosen != "نمط ألوان...":
                self.apply_color_preset(chosen)
                render_sample()

        tk.Button(ctrl2, text="حفظ EPS", command=export_sample_ps,
                  bg="#1565C0", fg="white", font=("Arial", 8, "bold"), bd=0, padx=8, pady=3, cursor="hand2").pack(side=tk.RIGHT, padx=3)
        tk.Button(ctrl2, text="تحديث", command=render_sample,
                  bg="#0D9488", fg="white", font=("Arial", 8, "bold"), bd=0, padx=8, pady=3, cursor="hand2").pack(side=tk.RIGHT, padx=3)

        preset_var.trace_add("write", on_preset_selected)
        view_mode_var.trace_add("write", on_view_preset_change)
        zoom_pct_var.trace_add("write", on_zoom_slider_change)
        for var in (epc_var, ppc_var, yarn_cover_var, rep_x_var, rep_y_var, ruler_var, crimp_shadow_var, twist_var, drape_var, bg_mode_var):
            var.trace_add("write", render_sample)

        self._fabric_preview_render = render_sample

        def close_fabric_preview():
            try:
                if self._fabric_preview_render_after is not None:
                    win.after_cancel(self._fabric_preview_render_after)
            except Exception:
                pass
            self._fabric_preview_render_after = None
            self._fabric_preview_render = None
            self._fabric_preview_window = None
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", close_fabric_preview)
        render_sample()




    def _density_zone_range_from_selection(self, kind):
        left, low, right, high = self._get_normalized_selection(kind)
        if kind == "warp":
            return left, right
        return low, high

    def open_density_zone_properties(self, kind, zone_index=None):
        """إدخال كثافة منطقة سبق تحديدها من مصفوفة السدى أو اللحمة."""
        if kind not in ("warp", "weft"):
            return
        if zone_index is None:
            if self.active_tool not in ("warp", "weft") and self.active_sel_tool not in ("warp", "weft"):
                messagebox.showinfo("تحديد المنطقة", "اختر أداة تحديد السدى أو تحديد اللحمة، ثم حدد المنطقة واسحب بالماوس.")
                return
            start, end = self._density_zone_range_from_selection(kind)
            zone = None
        else:
            zone = self.density_zones[zone_index]
            start, end = zone["start"], zone["end"]
        axis_name = "السدى" if kind == "warp" else "اللحمة"
        unit = "فتلة/سم" if kind == "warp" else "حدفة/سم"
        win = tk.Toplevel(self.root)
        win.title("خصائص كثافة منطقة " + axis_name)
        win.geometry("410x300")
        win.configure(bg="#F4F7FB")
        win.transient(self.root)
        win.grab_set()
        tk.Label(win, text="خصائص منطقة " + axis_name, bg="#123B68", fg="white",
                 font=("Arial", 12, "bold"), pady=10).pack(fill=tk.X)
        body = tk.Frame(win, bg="#F4F7FB", padx=18, pady=12)
        body.pack(fill=tk.BOTH, expand=True)
        tk.Label(body, text="نطاق التحديد على المصفوفة:", bg="#F4F7FB", font=("Arial", 10, "bold")).grid(row=0, column=0, sticky="e", pady=7)
        tk.Label(body, text="%s إلى %s" % (start + 1, end + 1), bg="#E2E8F0", fg="#123B68",
                 font=("Arial", 10, "bold"), padx=10, pady=4).grid(row=0, column=1, sticky="w")
        tk.Label(body, text="اسم المنطقة:", bg="#F4F7FB").grid(row=1, column=0, sticky="e", pady=7)
        name_entry = tk.Entry(body, width=20, justify="center")
        name_entry.insert(0, zone.get("name", "منطقة %d" % (len(self.density_zones) + 1)) if zone else "منطقة %d" % (len(self.density_zones) + 1))
        name_entry.grid(row=1, column=1, sticky="w")
        tk.Label(body, text="الكثافة (" + unit + "):", bg="#F4F7FB").grid(row=2, column=0, sticky="e", pady=7)
        density_entry = tk.Entry(body, width=20, justify="center")
        density_entry.insert(0, str(zone.get("density", 24 if kind == "warp" else 20) if zone else (24 if kind == "warp" else 20)))
        density_entry.grid(row=2, column=1, sticky="w")
        tk.Label(body, text="القيمة المدخلة تحل محل الكثافة الأساسية داخل هذا النطاق فقط.",
                 bg="#F4F7FB", fg="#475569", wraplength=360, justify="right").grid(row=3, column=0, columnspan=2, sticky="e", pady=12)
        def save_zone():
            try:
                density = float(density_entry.get())
                if density <= 0:
                    raise ValueError("يجب أن تكون الكثافة أكبر من صفر.")
                item = {"axis": kind, "start": int(start), "end": int(end),
                        "name": name_entry.get().strip() or "منطقة " + axis_name,
                        "density": density}
                if zone_index is None:
                    self.density_zones.append(item)
                else:
                    self.density_zones[zone_index] = item
                self._push_history_snapshot(clear_redo=True)
                self.draw_all()
                win.destroy()
                self.open_density_zones_manager()
            except Exception as exc:
                messagebox.showerror("قيمة غير صحيحة", str(exc), parent=win)
        buttons = tk.Frame(body, bg="#F4F7FB")
        buttons.grid(row=4, column=0, columnspan=2, pady=10)
        tk.Button(buttons, text="حفظ الخصائص", command=save_zone, bg="#0F766E", fg="white",
                  font=("Arial", 9, "bold"), padx=12, pady=5).pack(side=tk.LEFT, padx=5)
        tk.Button(buttons, text="إلغاء", command=win.destroy, bg="#64748B", fg="white",
                  font=("Arial", 9), padx=12, pady=5).pack(side=tk.LEFT, padx=5)

    def _density_value_at(self, axis, index, base_density):
        value = float(base_density)
        for zone in self.density_zones:
            if zone.get("axis") == axis and int(zone.get("start", 0)) <= index <= int(zone.get("end", -1)):
                value = float(zone.get("density", value))
        return value

    def _effective_density(self, axis, base_density, count):
        values = [float(base_density)] * int(count)
        # آخر منطقة محفوظة لها الأولوية عند تداخل التحديدات.
        for zone in self.density_zones:
            if zone.get("axis") != axis:
                continue
            lo = max(0, int(zone.get("start", 0)))
            hi = min(int(count) - 1, int(zone.get("end", -1)))
            density = float(zone.get("density", base_density))
            for idx in range(lo, hi + 1):
                values[idx] = density
        # المتوسط الفيزيائي الصحيح: إجمالي الخيوط / إجمالي الطول.
        # كل خيط يستهلك طولًا يتناسب مع 1/الكثافة، لذلك نستخدم المتوسط التوافقي.
        if not values:
            return float(base_density)
        total_length_cm = sum(1.0 / max(0.1, value) for value in values)
        return float(len(values)) / total_length_cm if total_length_cm else float(base_density)

    def open_density_zones_manager(self):
        win = tk.Toplevel(self.root)
        win.title("إدارة مناطق كثافة القماش")
        win.geometry("570x390")
        win.configure(bg="#F5F7FA")
        win.transient(self.root)
        tk.Label(win, text="مناطق اختلاف التطريح والحدفات", bg="#123B68", fg="white",
                 font=("Arial", 12, "bold"), pady=9).pack(fill=tk.X)
        tk.Label(win, text="حدد نطاق السدى أو اللحمة من المصفوفة، ثم استخدم القائمة السياقية: خصائص كثافة المنطقة.",
                 bg="#F5F7FA", fg="#334155", wraplength=530, justify="right").pack(fill=tk.X, padx=12, pady=8)
        cols = ("axis", "range", "name", "density")
        tree = ttk.Treeview(win, columns=cols, show="headings", height=10)
        tree.heading("axis", text="الاتجاه")
        tree.heading("range", text="النطاق")
        tree.heading("name", text="اسم المنطقة")
        tree.heading("density", text="الكثافة")
        tree.column("axis", width=85, anchor="center")
        tree.column("range", width=90, anchor="center")
        tree.column("name", width=190, anchor="center")
        tree.column("density", width=100, anchor="center")
        tree.pack(fill=tk.BOTH, expand=True, padx=12, pady=5)
        def refresh():
            for iid in tree.get_children():
                tree.delete(iid)
            for i, z in enumerate(self.density_zones):
                axis = "السدى" if z.get("axis") == "warp" else "اللحمة"
                unit = "فتلة/سم" if z.get("axis") == "warp" else "حدفة/سم"
                tree.insert("", "end", iid=str(i), values=(axis, "%d - %d" % (z.get("start", 0)+1, z.get("end", 0)+1),
                                                              z.get("name", ""), "%s %s" % (z.get("density", 0), unit)))
        refresh()
        def edit():
            sel = tree.selection()
            if not sel: return
            idx = int(sel[0])
            self.open_density_zone_properties(self.density_zones[idx].get("axis", "warp"), idx)
            win.destroy()
        def delete():
            sel = tree.selection()
            if not sel: return
            idx = int(sel[0])
            del self.density_zones[idx]
            self._push_history_snapshot(clear_redo=True)
            self.draw_all()
            refresh()
        foot = tk.Frame(win, bg="#F5F7FA")
        foot.pack(fill=tk.X, padx=10, pady=8)
        tk.Button(foot, text="تعديل المحدد", command=edit, bg="#1D4ED8", fg="white", padx=10).pack(side=tk.LEFT, padx=4)
        tk.Button(foot, text="حذف المحدد", command=delete, bg="#B91C1C", fg="white", padx=10).pack(side=tk.LEFT, padx=4)
        tk.Button(foot, text="إغلاق", command=win.destroy, bg="#64748B", fg="white", padx=10).pack(side=tk.RIGHT, padx=4)

    def open_yarn_gsm_window(self):
        win = tk.Toplevel(self.root)
        win.title("Eng. Morsy - حاسبة نمر الخيوط ووزن القماش (GSM)")
        win.geometry("620x520")
        win.configure(bg="#F5F5F5")
        win.transient(self.root)

        conv_frame = tk.LabelFrame(
            win, text=" تحويل نمر الخيوط (Ne / Nm / Tex / Denier / Lea) ",
            bg="#FFFFFF", fg="#4A148C", font=("Arial", 10, "bold"), padx=12, pady=10
        )
        conv_frame.pack(fill=tk.X, padx=14, pady=10)

        tk.Label(conv_frame, text="قيمة النمرة:", bg="#FFFFFF", font=("Arial", 9, "bold")).grid(row=0, column=0, padx=4, pady=4)
        val_entry = tk.Entry(conv_frame, width=12, font=("Arial", 10))
        val_entry.insert(0, "30")
        val_entry.grid(row=0, column=1, padx=4, pady=4)

        tk.Label(conv_frame, text="النظام:", bg="#FFFFFF", font=("Arial", 9, "bold")).grid(row=0, column=2, padx=4, pady=4)
        sys_var = tk.StringVar(value="Ne")
        tk.OptionMenu(conv_frame, sys_var, "Ne", "Nm", "Tex", "Denier", "Lea").grid(row=0, column=3, padx=4, pady=4)

        res_lbl = tk.Label(
            conv_frame, text="", bg="#EDE7F6", fg="#1A237E", font=("Arial", 9, "bold"),
            justify=tk.LEFT, padx=8, pady=6
        )
        res_lbl.grid(row=1, column=0, columnspan=5, sticky="ew", pady=6)

        def do_convert():
            try:
                v = float(val_entry.get())
                out = YarnAndGsmCalculator.convert_count(v, sys_var.get())
                res_lbl.config(
                    text=f"Tex: {out['Tex']}   |   Denier: {out['Denier']}   |   Nm: {out['Nm']}   |   Ne: {out['Ne']}   |   Lea: {out['Lea']}"
                )
            except Exception as exc:
                messagebox.showerror("خطأ في الإدخال", str(exc), parent=win)

        tk.Button(
            conv_frame, text="تحويل النمرة", command=do_convert,
            bg="#7B1FA2", fg="white", font=("Arial", 9, "bold"), padx=10
        ).grid(row=0, column=4, padx=6)
        do_convert()

        gsm_frame = tk.LabelFrame(
            win, text=" حساب وزن المتر المربع للقماش (GSM) ",
            bg="#FFFFFF", fg="#00695C", font=("Arial", 10, "bold"), padx=12, pady=10
        )
        gsm_frame.pack(fill=tk.BOTH, expand=True, padx=14, pady=6)

        fields = [
            ("كثافة السدى (فتلة / سم):", "24", 0, 0),
            ("كثافة اللحمة (حدفة / سم):", "20", 0, 2),
            ("نمرة السدى:", "30", 1, 0),
            ("نمرة اللحمة:", "30", 1, 2),
            ("انكماش السدى (%):", "6", 2, 0),
            ("انكماش اللحمة (%):", "5", 2, 2),
        ]
        entries = {}
        for label_txt, default_val, r, c in fields:
            tk.Label(gsm_frame, text=label_txt, bg="#FFFFFF", font=("Arial", 9)).grid(row=r, column=c, sticky="e", padx=4, pady=4)
            ent = tk.Entry(gsm_frame, width=10, font=("Arial", 9))
            ent.insert(0, default_val)
            ent.grid(row=r, column=c + 1, sticky="w", padx=4, pady=4)
            entries[label_txt] = ent

        warp_sys_var = tk.StringVar(value="Ne")
        weft_sys_var = tk.StringVar(value="Ne")
        tk.Label(gsm_frame, text="نظام نمرة السدى:", bg="#FFFFFF", font=("Arial", 9)).grid(row=3, column=0, sticky="e", padx=4)
        tk.OptionMenu(gsm_frame, warp_sys_var, "Ne", "Nm", "Tex", "Denier", "Lea").grid(row=3, column=1, sticky="w")
        tk.Label(gsm_frame, text="نظام نمرة اللحمة:", bg="#FFFFFF", font=("Arial", 9)).grid(row=3, column=2, sticky="e", padx=4)
        tk.OptionMenu(gsm_frame, weft_sys_var, "Ne", "Nm", "Tex", "Denier", "Lea").grid(row=3, column=3, sticky="w")

        gsm_res = tk.Label(
            gsm_frame, text="", bg="#E0F2F1", fg="#004D40", font=("Arial", 10, "bold"),
            justify=tk.LEFT, padx=10, pady=8
        )
        gsm_res.grid(row=5, column=0, columnspan=4, sticky="ew", pady=8)

        def do_gsm():
            try:
                base_warp_density = float(entries["كثافة السدى (فتلة / سم):"].get())
                base_weft_density = float(entries["كثافة اللحمة (حدفة / سم):"].get())
                effective_warp_density = self._effective_density("warp", base_warp_density, self.warp_ends)
                effective_weft_density = self._effective_density("weft", base_weft_density, self.weft_picks)
                res = YarnAndGsmCalculator.calculate_fabric_gsm(
                    effective_warp_density,
                    effective_weft_density,
                    float(entries["نمرة السدى:"].get()),
                    warp_sys_var.get(),
                    float(entries["انكماش السدى (%):"].get()),
                    float(entries["نمرة اللحمة:"].get()),
                    weft_sys_var.get(),
                    float(entries["انكماش اللحمة (%):"].get()),
                )
                gsm_res.config(
                    text=(
                        f"وزن السدى: {res['warp_gsm']} g/m² (Tex: {res['warp_tex']})\n"
                        f"وزن اللحمة: {res['weft_gsm']} g/m² (Tex: {res['weft_tex']})\n"
                        f"الوزن الكلي للقماش (GSM): {res['total_gsm']} g/m²\n"
                        f"متوسط كثافة السدى المستخدمة: {effective_warp_density:.2f} فتلة/سم\n"
                        f"متوسط كثافة اللحمة المستخدمة: {effective_weft_density:.2f} حدفة/سم\n"
                        f"عدد مناطق الكثافة المعرفة: {len(self.density_zones)}"
                    )
                )
            except Exception as exc:
                messagebox.showerror("خطأ في الحساب", str(exc), parent=win)

        tk.Button(
            gsm_frame, text="احسب GSM الآن", command=do_gsm,
            bg="#00897B", fg="white", font=("Arial", 9, "bold"), padx=14, pady=4
        ).grid(row=4, column=0, columnspan=4, pady=6)
        do_gsm()

    def build_followup_bar(self):
        return

    def refresh_followup_bar(self):
        return

    def open_sample_analysis(self):
        """نافذة مستقلة لرسم عينة التعاشق واستخراج اللقى وخطة الرفع."""
        if getattr(self, "sample_analysis_win", None) is not None:
            try:
                if self.sample_analysis_win.winfo_exists():
                    self.sample_analysis_win.lift()
                    return
            except Exception:
                pass

        win = tk.Toplevel(self.root)
        self.sample_analysis_win = win
        win.title("Engineer Morsy — Sample Analysis")
        win.geometry("1180x760")
        win.configure(bg="#F1F5F9")
        win.transient(self.root)

        top = tk.Frame(win, bg="#0F3D75", padx=12, pady=9)
        top.pack(fill=tk.X)
        tk.Label(top, text="تحليل العينة واستخراج اللقى وخطة الرفع", bg="#0F3D75", fg="white",
                 font=("Arial", 15, "bold")).pack(side=tk.RIGHT)

        controls = tk.Frame(win, bg="#E2E8F0", padx=10, pady=8)
        controls.pack(fill=tk.X)
        warp_var = tk.IntVar(value=min(max(self.warp_ends, 1), 120))
        weft_var = tk.IntVar(value=min(max(self.weft_picks, 1), 100))
        shafts_var = tk.IntVar(value=max(1, self.shafts))
        for label, var, lo, hi in [("عدد خيوط السدى", warp_var, 1, 500),
                                   ("عدد حدفات اللحمة", weft_var, 1, 400),
                                   ("عدد النيرات", shafts_var, 1, 64)]:
            tk.Label(controls, text=label, bg="#E2E8F0", fg="#0F172A", font=("Arial", 10, "bold")).pack(side=tk.RIGHT, padx=(12, 3))
            tk.Spinbox(controls, from_=lo, to=hi, textvariable=var, width=6, justify="center").pack(side=tk.RIGHT, padx=3)

        body = tk.Frame(win, bg="#F1F5F9", padx=8, pady=8)
        body.pack(fill=tk.BOTH, expand=True)
        left = tk.LabelFrame(body, text="ارسم التعاشق — اضغط على الخانة للتبديل", bg="#F8FAFC", padx=6, pady=6)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))
        right = tk.LabelFrame(body, text="نتائج التحليل والمعاينة", bg="#F8FAFC", padx=8, pady=8, width=410)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, padx=(8, 0))
        right.pack_propagate(False)

        grid_frame = tk.Frame(left, bg="#F8FAFC")
        grid_frame.pack(fill=tk.BOTH, expand=True)
        cv = tk.Canvas(grid_frame, bg="white", highlightthickness=1, highlightbackground="#94A3B8")
        vs = tk.Scrollbar(grid_frame, orient=tk.VERTICAL, command=cv.yview)
        hs = tk.Scrollbar(grid_frame, orient=tk.HORIZONTAL, command=cv.xview)
        cv.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        vs.pack(side=tk.RIGHT, fill=tk.Y); hs.pack(side=tk.BOTTOM, fill=tk.X); cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        cell = 18
        sample = []
        result = {"threading": None, "pegplan": None, "groups": None}
        status = tk.StringVar(value="ارسم العينة ثم اضغط تحليل العينة. الأبيض = السدى لأعلى، والأسود = السدى لأسفل.")
        tk.Label(right, textvariable=status, bg="#F8FAFC", fg="#0F766E", wraplength=380, justify=tk.RIGHT,
                 font=("Arial", 10, "bold")).pack(fill=tk.X, pady=(0, 8))
        preview = tk.Text(right, height=25, width=48, font=("Consolas", 9), wrap=tk.NONE, bg="#FFFFFF", fg="#0F172A")
        preview.pack(fill=tk.BOTH, expand=True)

        def redraw_grid():
            w, h = int(warp_var.get()), int(weft_var.get())
            if w*h > 100000:
                messagebox.showwarning("حجم العينة", "الحد الأقصى للرسم 100,000 خانة.", parent=win)
                return
            old = sample[:]
            sample[:] = [[0 for _ in range(w)] for _ in range(h)]
            for y in range(min(h, len(old))):
                for x in range(min(w, len(old[y]))): sample[y][x] = old[y][x]
            cv.delete("all")
            for y in range(h):
                for x in range(w):
                    x1, y1 = x*cell, y*cell
                    fill = "#FFFFFF" if sample[y][x] else "#111827"
                    cv.create_rectangle(x1, y1, x1+cell, y1+cell, fill=fill, outline="#CBD5E1", tags=("cell", "c_%d_%d"%(x,y)))
            cv.configure(scrollregion=(0, 0, w*cell+1, h*cell+1))
            result["threading"] = None
            status.set("تم تجهيز شبكة العينة: %d سدى × %d حدفة." % (w, h))

        def toggle_cell(event):
            x = int(cv.canvasx(event.x)//cell); y = int(cv.canvasy(event.y)//cell)
            if 0 <= y < len(sample) and 0 <= x < len(sample[y]):
                sample[y][x] = 1-sample[y][x]
                x1, y1 = x*cell, y*cell
                cv.itemconfigure("c_%d_%d"%(x,y), fill="#FFFFFF" if sample[y][x] else "#111827")
                result["threading"] = None
        cv.bind("<Button-1>", toggle_cell)
        warp_var.trace("w", lambda *_: redraw_grid())
        weft_var.trace("w", lambda *_: redraw_grid())

        def analyze():
            h, w = len(sample), (len(sample[0]) if sample else 0)
            if not w or not h: return
            signatures = []
            groups = []
            lookup = {}
            for x in range(w):
                sig = tuple(sample[y][x] for y in range(h))
                if sig not in lookup:
                    lookup[sig] = len(groups)
                    groups.append(sig)
                signatures.append(lookup[sig])
            needed = len(groups)
            available = int(shafts_var.get())
            if needed > available:
                result["threading"] = None
                status.set("العينة تحتاج %d نير، والمتاح %d. زد عدد النيرات قبل التطبيق." % (needed, available))
                preview.delete("1.0", tk.END)
                preview.insert(tk.END, "عدد الأنماط المختلفة في السدى: %d\nعدد النيرات المطلوب كحد أدنى: %d\nعدد النيرات المحدد: %d\n\nلا يمكن تطبيق العينة كاملة بهذا العدد." % (needed, needed, available))
                return
            threading = [[0 for _ in range(w)] for _ in range(available)]
            pegplan = [[0 for _ in range(h)] for _ in range(available)]
            for x, g in enumerate(signatures): threading[g][x] = 1
            for g, sig in enumerate(groups):
                for y, val in enumerate(sig): pegplan[g][y] = val
            result.update({"threading": threading, "pegplan": pegplan, "groups": groups})
            status.set("نجح التحليل: %d نمط سدى مميز، ويمكن تمثيل العينة على %d نير." % (needed, available))
            preview.delete("1.0", tk.END)
            preview.insert(tk.END, "SAMPLE ANALYSIS\n==============================\nWarp ends: %d\nWeft picks: %d\nUnique warp patterns: %d\nShafts selected: %d\n\nTHREADING / اللقى\n" % (w,h,needed,available))
            preview.insert(tk.END, "نير\\سدى | " + " ".join("%d"%(x+1) for x in range(w)) + "\n")
            for sh, row in enumerate(threading): preview.insert(tk.END, "%4d     | "%(sh+1) + " ".join("X" if v else "." for v in row) + "\n")
            preview.insert(tk.END, "\nLIFTING PLAN = PEG PLAN\nالنير\\الحدفة | " + " ".join("%d"%(y+1) for y in range(h)) + "\n")
            for sh, row in enumerate(pegplan): preview.insert(tk.END, "%4d         | "%(sh+1) + " ".join("1" if v else "0" for v in row) + "\n")
            preview.insert(tk.END, "\nملاحظة: خطة الرفع والـ Peg Plan هنا تمثلان نفس مصفوفة رفع النيرات لكل حدفة. لم يتم توليد Tie-up/Treadling لأنهما يحتاجان اختيار آلية دوس مستقلة.")

        def apply_result():
            if result["threading"] is None:
                messagebox.showwarning("لا توجد نتائج", "حلّل العينة أولاً وتأكد أن عدد النيرات كافٍ.", parent=win); return
            w, h, sh = int(warp_var.get()), int(weft_var.get()), int(shafts_var.get())
            self._push_history_snapshot(clear_redo=True)
            self.shafts = sh
            self.warp_ends = w
            self.weft_picks = h
            self.threading = [row[:] for row in result["threading"]]
            self.pegplan = [row[:] for row in result["pegplan"]]
            self.tieup = [[0 for _ in range(self.treadles)] for _ in range(sh)]
            for i in range(min(sh, self.treadles)):
                self.tieup[i][i] = 1
            self.treadling = [[0 for _ in range(self.treadles)] for _ in range(h)]
            self.warp_colors = self._tile_list_to_length(getattr(self, "warp_colors", []), w, self.default_warp_color)
            self.weft_colors = self._tile_list_to_length(getattr(self, "weft_colors", []), h, self.default_weft_color)
            self.mode = "pegplan"
            self.shaft_lbl.config(text=str(self.shafts))
            self.mode_btn.config(text="MODE: PEG PLAN (DOBBY)", bg="#EA580C")
            self.treadle_title_lbl.config(text="PEG COLS")
            self.treadle_lbl.config(text=str(self.shafts))
            self._clamp_selection_bounds("warp")
            self._clamp_selection_bounds("weft")
            self.sync_count_boxes()
            self.refresh_selection_buttons()
            self.draw_all()
            self.refresh_followup_bar()
            self._push_history_snapshot(clear_redo=True)
            messagebox.showinfo("تم التطبيق", "تم تطبيق اللقى وخطة الرفع على التصميم الحالي. يمكنك التراجع باستخدام Ctrl+Z.", parent=win)
            win.destroy()

        buttons = tk.Frame(right, bg="#F8FAFC")
        buttons.pack(fill=tk.X, pady=(8, 0))
        tk.Button(buttons, text="تحليل العينة", command=analyze, bg="#0F766E", fg="white", font=("Arial", 10, "bold"), bd=0, padx=10, pady=7).pack(side=tk.RIGHT, padx=3)
        tk.Button(buttons, text="تطبيق على التصميم", command=apply_result, bg="#1D4ED8", fg="white", font=("Arial", 10, "bold"), bd=0, padx=10, pady=7).pack(side=tk.RIGHT, padx=3)
        def clear_sample():
            for row in sample:
                for x in range(len(row)):
                    row[x] = 0
            redraw_grid()

        tk.Button(buttons, text="مسح العينة", command=clear_sample, bg="#64748B", fg="white", font=("Arial", 9, "bold"), bd=0, padx=8, pady=7).pack(side=tk.LEFT, padx=3)
        redraw_grid()

    def build_canvas_area(self):
        frame = tk.Frame(self.root, bg="#FFFFFF", padx=6, pady=6)
        frame.pack(fill=tk.BOTH, expand=True)

        self.v_scroll = tk.Scrollbar(frame, orient=tk.VERTICAL)
        self.h_scroll = tk.Scrollbar(frame, orient=tk.HORIZONTAL)

        self.canvas = tk.Canvas(
            frame, bg="#FFFFFF", highlightthickness=1, highlightbackground="#93C5FD",
            yscrollcommand=self.v_scroll.set, xscrollcommand=self.h_scroll.set
        )

        self.v_scroll.config(command=self.canvas.yview)
        self.h_scroll.config(command=self.canvas.xview)

        self.v_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.h_scroll.pack(side=tk.BOTTOM, fill=tk.X)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.canvas.bind("<Button-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)

    def get_side_grid_cols(self):
        return self.shafts if self.mode == "pegplan" else self.treadles

    def get_layout_coords(self):
        cs = self.cell_size
        margin = 24
        gap = 8
        side_cols = self.get_side_grid_cols()

        weft_color_x = margin
        side_grid_x = weft_color_x + cs + gap
        main_x = side_grid_x + (side_cols * cs) + gap

        warp_color_y = margin
        top_grid_y = warp_color_y + cs + gap
        main_y = top_grid_y + (self.shafts * cs) + gap

        return {
            "cs": cs,
            "side_cols": side_cols,
            "weft_color_x": weft_color_x,
            "side_grid_x": side_grid_x,
            "main_x": main_x,
            "warp_color_y": warp_color_y,
            "top_grid_y": top_grid_y,
            "main_y": main_y
        }

    def is_warp_up(self, x, y):
        if self.mode == "pegplan":
            for s in range(self.shafts):
                if self.threading[s][x] == 1 and self.pegplan[s][y] == 1:
                    return True
            return False
        active_treadles = [t for t in range(self.treadles) if self.treadling[y][t] == 1]
        for s in range(self.shafts):
            if self.threading[s][x] == 1:
                for t in active_treadles:
                    if self.tieup[s][t] == 1:
                        return True
        return False

    def draw_yarn_cell(self, x1, y1, cs, color, is_warp):
        self.canvas.create_rectangle(x1, y1, x1 + cs, y1 + cs, fill=color, outline="#4A4A4A")
        if cs < 8:
            return
        if is_warp:
            self.canvas.create_line(x1 + 2, y1 + 1, x1 + 2, y1 + cs - 1, fill="#FFFFFF", stipple="gray25")
            self.canvas.create_line(x1 + cs - 2, y1 + 1, x1 + cs - 2, y1 + cs - 1, fill="#000000", stipple="gray50")
        else:
            self.canvas.create_line(x1 + 1, y1 + 2, x1 + cs - 1, y1 + 2, fill="#FFFFFF", stipple="gray25")
            self.canvas.create_line(x1 + 1, y1 + cs - 2, x1 + cs - 1, y1 + cs - 2, fill="#000000", stipple="gray50")

    def _build_lift_lookup(self, draw_w, draw_h, layer=None):
        """بناء مصفوفة رفع سريعة (0/1) لتجنب إعادة الحسابات المتكررة أثناء الرسم والعاينات."""
        shafts = self.shafts
        threading = self.threading
        if self.mode == "pegplan":
            pegplan = self.pegplan
            active_s_per_y = [
                [s for s in range(shafts) if pegplan[s][y] == 1]
                for y in range(draw_h)
            ]
        else:
            treadles = self.treadles
            tieup = self.tieup
            treadling = self.treadling
            active_s_per_y = []
            for y in range(draw_h):
                trd_row = treadling[y]
                act_t = [t for t in range(treadles) if trd_row[t] == 1]
                if not act_t:
                    active_s_per_y.append([])
                else:
                    active_s_per_y.append([
                        s for s in range(shafts)
                        if any(tieup[s][t] == 1 for t in act_t)
                    ])

        warp_shaft_per_x = [0] * draw_w
        for x in range(draw_w):
            for s in range(shafts):
                if threading[s][x] == 1:
                    warp_shaft_per_x[x] = s + 1
                    break

        grid_up = [[0] * draw_w for _ in range(draw_h)]
        lifts_count = 0
        for y in range(draw_h):
            act_s = active_s_per_y[y]
            if not act_s:
                continue
            row_out = grid_up[y]
            for x in range(draw_w):
                ws = warp_shaft_per_x[x]
                if ws and (ws - 1) in act_s:
                    row_out[x] = 1
                    lifts_count += 1
        if getattr(self, "double_cloth_enabled", False):
            selected_layer = layer or getattr(self, "active_warp_layer", "face")
            overrides = getattr(self, "double_layer_lifts", {}).get(selected_layer, [])
            for y in range(min(draw_h, len(overrides))):
                row = overrides[y]
                for x in range(min(draw_w, len(row))):
                    if row[x] is not None:
                        grid_up[y][x] = 1 if row[x] else 0
        return grid_up, lifts_count

    def _render_fast_fabric_photo(self, tot_w, tot_h, cs, base_w, base_h, grid_up, add_shading=True):
        """توليد صورة PhotoImage فائقة السرعة عبر تجميع صفوف الألوان وتمريرها مرة واحدة لـ PhotoImage.put."""
        img = tk.PhotoImage(width=tot_w * cs, height=tot_h * cs)
        warp_cols = self.warp_colors
        weft_cols = self.weft_colors

        # تجميع سلاسل الصفوف المتجاورة ذات نفس اللون في كل صف لتقليل استدعاءات put
        for y in range(tot_h):
            sy = y % base_h
            up_row = grid_up[sy]
            weft_c = weft_cols[sy]
            py0 = y * cs
            py1 = py0 + cs

            # بناء لون كل خلية في الصف
            row_cell_cols = []
            for x in range(tot_w):
                sx = x % base_w
                up = up_row[sx]
                base_c = warp_cols[sx] if up else weft_c
                row_cell_cols.append((up, base_c))

            # رسم طبقة الخيط الأساسية كشرائط أفقية متصلة
            x = 0
            while x < tot_w:
                _, cur_c = row_cell_cols[x]
                x_end = x + 1
                while x_end < tot_w and row_cell_cols[x_end][1] == cur_c:
                    x_end += 1
                img.put(cur_c, to=(x * cs, py0, x_end * cs, py1))
                x = x_end

            if add_shading and cs >= 6:
                for x in range(tot_w):
                    up, base_c = row_cell_cols[x]
                    px0 = x * cs
                    px1 = px0 + cs
                    hi_c = self._blend_hex(base_c, "#FFFFFF", 0.24)
                    lo_c = self._adjust_hex(base_c, 0.72)
                    if up:
                        img.put(hi_c, to=(px0 + 1, py0, px0 + 2, py1))
                        img.put(lo_c, to=(px1 - 1, py0, px1, py1))
                    else:
                        img.put(hi_c, to=(px0, py0 + 1, px1, py0 + 2))
                        img.put(lo_c, to=(px0, py1 - 1, px1, py1))

        return img

    def _schedule_draw(self, delay_ms=10):
        """جدولة إعادة الرسم بحيث تتجمع السحوبات السريعة وتنفذ بأقصى سلاسة."""
        if getattr(self, "_draw_after_id", None) is not None:
            try:
                self.root.after_cancel(self._draw_after_id)
            except Exception:
                pass
            self._draw_after_id = None

        def _run():
            self._draw_after_id = None
            self.draw_all()

        self._draw_after_id = self.root.after(delay_ms, _run)

    def draw_all(self):
        self.canvas.delete("all")
        c = self.get_layout_coords()
        cs = c["cs"]
        side_cols = c["side_cols"]

        draw_w = min(self.warp_ends, self.MAX_DRAW_WARP_CELLS)
        draw_h = min(self.weft_picks, self.MAX_DRAW_WEFT_CELLS)

        for x in range(draw_w):
            x1 = c["main_x"] + x * cs
            y1 = c["warp_color_y"]
            self.canvas.create_rectangle(x1, y1, x1 + cs, y1 + cs, fill=self.warp_colors[x], outline="#616161")

        for y in range(draw_h):
            x1 = c["weft_color_x"]
            y1 = c["main_y"] + y * cs
            self.canvas.create_rectangle(x1, y1, x1 + cs, y1 + cs, fill=self.weft_colors[y], outline="#616161")

        if self.mode == "tieup":
            for s in range(self.shafts):
                row_idx = self.shafts - 1 - s
                for t in range(self.treadles):
                    x1 = c["side_grid_x"] + t * cs
                    y1 = c["top_grid_y"] + row_idx * cs
                    fill = "#000000" if self.tieup[s][t] else "#FFFFFF"
                    self.canvas.create_rectangle(x1, y1, x1 + cs, y1 + cs, fill=fill, outline="#424242")
        else:
            self.canvas.create_rectangle(
                c["side_grid_x"], c["top_grid_y"],
                c["side_grid_x"] + side_cols * cs, c["top_grid_y"] + self.shafts * cs,
                fill="#757575", outline="#555555"
            )
            self.canvas.create_text(
                c["side_grid_x"] + (side_cols * cs) / 2,
                c["top_grid_y"] + (self.shafts * cs) / 2,
                text="PEG\nPLAN", fill="#EEEEEE", font=("Arial", max(7, cs // 2), "bold")
            )

        for s in range(self.shafts):
            row_idx = self.shafts - 1 - s
            for x in range(draw_w):
                x1 = c["main_x"] + x * cs
                y1 = c["top_grid_y"] + row_idx * cs
                fill = "#000000" if self.threading[s][x] else "#FFFFFF"
                self.canvas.create_rectangle(x1, y1, x1 + cs, y1 + cs, fill=fill, outline="#424242")

        for y in range(draw_h):
            for col in range(side_cols):
                x1 = c["side_grid_x"] + col * cs
                y1 = c["main_y"] + y * cs
                if self.mode == "pegplan":
                    shaft_idx = side_cols - 1 - col
                    active = self.pegplan[shaft_idx][y]
                else:
                    active = self.treadling[y][col]
                fill = "#000000" if active else "#FFFFFF"
                self.canvas.create_rectangle(x1, y1, x1 + cs, y1 + cs, fill=fill, outline="#424242")

        grid_up, lifts_count = self._build_lift_lookup(draw_w, draw_h)
        self._last_grid_up = grid_up
        self._last_lifts_count = lifts_count

        # استخدام الصورة المجمعة فائقة السرعة عند وجود عدد كبير من الخلايا أو تصغير الخلية، وإلا الرسم التفصيلي
        if draw_w * draw_h >= 2500 or cs < 8:
            self._fabric_photo = self._render_fast_fabric_photo(
                draw_w, draw_h, cs, draw_w, draw_h, grid_up, add_shading=(cs >= 6)
            )
            self.canvas.create_image(c["main_x"], c["main_y"], anchor="nw", image=self._fabric_photo)
            self.canvas.create_rectangle(
                c["main_x"], c["main_y"],
                c["main_x"] + draw_w * cs, c["main_y"] + draw_h * cs,
                outline="#4A4A4A", width=1
            )
        else:
            for y in range(draw_h):
                up_row = grid_up[y]
                weft_c = self.weft_colors[y]
                y1 = c["main_y"] + y * cs
                for x in range(draw_w):
                    x1 = c["main_x"] + x * cs
                    up = bool(up_row[x])
                    color = self.warp_colors[x] if up else weft_c
                    self.draw_yarn_cell(x1, y1, cs, color, up)

        self._draw_selection_overlay()

        total_w = c["main_x"] + draw_w * cs + 30
        total_h = c["main_y"] + draw_h * cs + 30
        self.canvas.config(scrollregion=(0, 0, total_w, total_h))
        self._refresh_mini_sample_window_if_open()
        self._schedule_fabric_preview_refresh()
        self.refresh_double_cloth_preview()

    def _schedule_fabric_preview_refresh(self):
        """تحديث محاكاة القماش المفتوحة بعد تغييرات التصميم مع تجميع عمليات الرسم السريعة."""
        preview = getattr(self, "_fabric_preview_window", None)
        render = getattr(self, "_fabric_preview_render", None)
        if preview is None or render is None:
            return
        try:
            if not preview.winfo_exists():
                return
            pending = getattr(self, "_fabric_preview_render_after", None)
            if pending is not None:
                preview.after_cancel(pending)
            self._fabric_preview_render_after = preview.after(300, render)
        except Exception:
            self._fabric_preview_render_after = None

    def identify_cell(self, cx, cy):
        c = self.get_layout_coords()
        cs = c["cs"]
        side_cols = c["side_cols"]
        draw_w = min(self.warp_ends, self.MAX_DRAW_WARP_CELLS)
        draw_h = min(self.weft_picks, self.MAX_DRAW_WEFT_CELLS)

        if c["warp_color_y"] <= cy < c["warp_color_y"] + cs:
            col = int((cx - c["main_x"]) // cs)
            if 0 <= col < draw_w:
                return ("warp_color", col)

        if c["weft_color_x"] <= cx < c["weft_color_x"] + cs:
            row = int((cy - c["main_y"]) // cs)
            if 0 <= row < draw_h:
                return ("weft_color", row)

        if self.mode == "tieup" and (
            c["side_grid_x"] <= cx < c["side_grid_x"] + side_cols * cs and
            c["top_grid_y"] <= cy < c["top_grid_y"] + self.shafts * cs
        ):
            t = int((cx - c["side_grid_x"]) // cs)
            row_idx = int((cy - c["top_grid_y"]) // cs)
            s = self.shafts - 1 - row_idx
            return ("tieup", (s, t))

        if (
            c["main_x"] <= cx < c["main_x"] + draw_w * cs and
            c["top_grid_y"] <= cy < c["top_grid_y"] + self.shafts * cs
        ):
            x = int((cx - c["main_x"]) // cs)
            row_idx = int((cy - c["top_grid_y"]) // cs)
            s = self.shafts - 1 - row_idx
            return ("threading", (s, x))

        if (
            c["side_grid_x"] <= cx < c["side_grid_x"] + side_cols * cs and
            c["main_y"] <= cy < c["main_y"] + draw_h * cs
        ):
            col = int((cx - c["side_grid_x"]) // cs)
            y = int((cy - c["main_y"]) // cs)
            if self.mode == "pegplan":
                shaft_idx = side_cols - 1 - col
                return ("pegplan", (shaft_idx, y))
            return ("treadling", (y, col))

        # السماح بالرسم مباشرة على خلايا القماش؛ كل خلية ترتبط بعمود السدى
        # والحدفة، ثم يتم تعديل Peg Plan على عمود الدرفيل الذي يمر به هذا السدى.
        if (
            c["main_x"] <= cx < c["main_x"] + draw_w * cs and
            c["main_y"] <= cy < c["main_y"] + draw_h * cs
        ):
            x = int((cx - c["main_x"]) // cs)
            y = int((cy - c["main_y"]) // cs)
            return ("fabric", (x, y))

        return None

    def _apply_random_draw_on_cell(self, kind, idx):
        import random
        if kind == "warp_color":
            palette_vals = list(self.warp_palette_slots.values()) or [self.active_palette_color]
            self.warp_colors[idx] = random.choice(palette_vals)
        elif kind == "weft_color":
            palette_vals = list(self.weft_palette_slots.values()) or [self.active_palette_color]
            self.weft_colors[idx] = random.choice(palette_vals)
        elif kind == "tieup":
            s, t = idx
            self.tieup[s][t] = random.choice([0, 1])
        elif kind == "pegplan":
            s, y = idx
            self.pegplan[s][y] = random.choice([0, 1])
        elif kind == "threading":
            s, x = idx
            for i in range(self.shafts):
                self.threading[i][x] = 0
            if random.choice([0, 1]) == 1:
                self.threading[random.randrange(self.shafts)][x] = 1
        elif kind == "treadling":
            y, t = idx
            self.treadling[y][t] = random.choice([0, 1])
        self.draw_all()
        self._refresh_tools_window_if_open()

    def _prepare_fabric_edit(self):
        """حوّل التحرير المباشر على القماش إلى تحرير Peg Plan مع تحديث فوري."""
        if self.mode != "pegplan":
            self.sync_pegplan_from_tieup()
            self.mode = "pegplan"
            self.mode_btn.config(text="MODE: PEG PLAN (DOBBY)", bg="#EA580C")
            self.treadle_title_lbl.config(text="PEG COLS")
            self.treadle_lbl.config(text=str(self.shafts))
            self._clamp_selection_bounds("warp")
            self._clamp_selection_bounds("weft")

    def _fabric_cell_shaft(self, warp_x):
        for shaft in range(self.shafts):
            if self.threading[shaft][warp_x] == 1:
                return shaft
        return None

    def _apply_fabric_cell(self, warp_x, pick_y, value):
        if getattr(self, "double_cloth_enabled", False):
            layer = getattr(self, "active_warp_layer", "face")
            if layer not in self.double_layer_lifts:
                self.double_layer_lifts[layer] = [[None for _ in range(self.warp_ends)] for _ in range(self.weft_picks)]
            self.double_layer_lifts[layer][pick_y][warp_x] = 1 if value else 0
            return
        shaft = self._fabric_cell_shaft(warp_x)
        if shaft is None:
            return
        self.pegplan[shaft][pick_y] = value

    def _fabric_cell_current_value(self, warp_x, pick_y):
        if getattr(self, "double_cloth_enabled", False):
            layer = getattr(self, "active_warp_layer", "face")
            try:
                override = self.double_layer_lifts[layer][pick_y][warp_x]
                if override is not None:
                    return int(override)
            except Exception:
                pass
            grid, _ = self._build_lift_lookup(self.warp_ends, self.weft_picks, layer=layer)
            return int(grid[pick_y][warp_x])
        shaft = self._fabric_cell_shaft(warp_x)
        return self.pegplan[shaft][pick_y] if shaft is not None else 0

    def apply_cell_action(self, target, is_initial_click=True):
        if not target:
            return
        kind, idx = target
        if getattr(self, "random_draw_active", False) and self.active_tool == "pen":
            self._apply_random_draw_on_cell(kind, idx)
            return
        erasing = (self.active_tool == "eraser")

        if kind == "fabric":
            self._prepare_fabric_edit()
            warp_x, pick_y = idx
            if is_initial_click and not erasing:
                current = self._fabric_cell_current_value(warp_x, pick_y)
                self.drag_target_val = 0 if current else 1
            self._apply_fabric_cell(warp_x, pick_y, 0 if erasing else self.drag_target_val)
            self.draw_all()
            self._refresh_tools_window_if_open()
            return

        if kind == "warp_color":
            self.warp_colors[idx] = self.default_warp_color if erasing else self.active_palette_color
            self.draw_all()
            return

        if kind == "weft_color":
            self.weft_colors[idx] = self.default_weft_color if erasing else self.active_palette_color
            self.draw_all()
            return

        if kind == "tieup":
            s, t = idx
            if erasing:
                self.tieup[s][t] = 0
            else:
                if is_initial_click:
                    self.drag_target_val = 0 if self.tieup[s][t] == 1 else 1
                self.tieup[s][t] = self.drag_target_val
            self.draw_all()

        elif kind == "pegplan":
            s, y = idx
            if erasing:
                self.pegplan[s][y] = 0
            else:
                if is_initial_click:
                    self.drag_target_val = 0 if self.pegplan[s][y] == 1 else 1
                self.pegplan[s][y] = self.drag_target_val
            self.draw_all()

        elif kind == "threading":
            s, x = idx
            if erasing:
                self.threading[s][x] = 0
            else:
                if is_initial_click:
                    self.drag_target_val = 0 if self.threading[s][x] == 1 else 1
                for i in range(self.shafts):
                    self.threading[i][x] = 0
                self.threading[s][x] = self.drag_target_val
            self.draw_all()

        elif kind == "treadling":
            y, t = idx
            if erasing:
                self.treadling[y][t] = 0
            else:
                if is_initial_click:
                    self.drag_target_val = 0 if self.treadling[y][t] == 1 else 1
                self.treadling[y][t] = self.drag_target_val
            self.draw_all()

    def on_mouse_down(self, event):
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)

        if self.active_tool == "pegplan_zone":
            # إذا نقر المستخدم على منطقة Peg Plan موجودة أو شارة التكرار بجوارها، افتح تعديل التكرار
            existing_idx = self._pegplan_zone_at_point(cx, cy)
            if existing_idx is not None:
                z = self.pegplan_zones[existing_idx]
                res = self._prompt_pegplan_zone_repeat(z, is_new=False)
                if res["action"] == "delete":
                    self.pegplan_zones.pop(existing_idx)
                    self.draw_all()
                    self._push_history_snapshot(clear_redo=True)
                elif res["action"] == "ok":
                    if res.get("expand"):
                        self._expand_pegplan_zone_repeats(z)
                    self.draw_all()
                    self._push_history_snapshot(clear_redo=True)
                return

            hit_peg = self._pegplan_cell_at(cx, cy)
            if hit_peg is None:
                messagebox.showinfo(
                    "تحديد داخل Peg Plan فقط",
                    "اسحب بالماوس داخل شبكة Peg Plan (اليسرى) لتحديد المنطقة المطلوب تكرارها."
                )
                return
            col, y = hit_peg
            color = self.peg_zone_palette[len(self.pegplan_zones) % len(self.peg_zone_palette)]
            self.dragging_peg_zone = {
                "start_col": col, "end_col": col,
                "start_row": y, "end_row": y,
                "repeats": 2, "color": color
            }
            self.draw_all()
            return

        # السماح بتعديل أي شارة تكرار في وضع Peg Plan حتى أثناء استخدام أداة القلم
        if self.mode == "pegplan" and self.active_tool == "pen":
            existing_idx = self._pegplan_zone_at_point(cx, cy)
            if existing_idx is not None:
                # فقط إذا كان النقر على شارة التكرار المكتوبة بجوار المنطقة
                c = self.get_layout_coords()
                if cx >= c["side_grid_x"] + c["side_cols"] * c["cs"]:
                    z = self.pegplan_zones[existing_idx]
                    res = self._prompt_pegplan_zone_repeat(z, is_new=False)
                    if res["action"] == "delete":
                        self.pegplan_zones.pop(existing_idx)
                        self.draw_all()
                        self._push_history_snapshot(clear_redo=True)
                    elif res["action"] == "ok":
                        if res.get("expand"):
                            self._expand_pegplan_zone_repeats(z)
                        self.draw_all()
                        self._push_history_snapshot(clear_redo=True)
                    return

        if self.active_sel_tool in ("warp", "weft"):
            kind = self.active_sel_tool
            hit = self._selectable_cell_at(cx, cy, kind)
            if not hit:
                other = "weft" if kind == "warp" else "warp"
                hit_other = self._selectable_cell_at(cx, cy, other)
                if hit_other:
                    kind = other
                    hit = hit_other
                    self.active_sel_tool = kind
                    self.refresh_selection_buttons()

            if hit and self._begin_selection_move(kind, hit):
                self.dragging_sel_kind = kind
                self.selections[kind]["start_px"] = (cx, cy)
                self.selections[kind]["end_px"] = (cx, cy)
                return
            self.dragging_sel_kind = kind
            sel = self.selections[kind]
            sel["start_px"] = (cx, cy)
            sel["end_px"] = (cx, cy)
            if hit:
                sel["start_cell"] = hit
                sel["end_cell"] = hit
            self.draw_all()
            return

        target = self.identify_cell(cx, cy)
        if self.line_mode and target is not None and self.active_tool in ("pen", "eraser"):
            self._push_history_snapshot(clear_redo=True)
            if target[0] == "fabric":
                self._prepare_fabric_edit()
                warp_x, pick_y = target[1]
                shaft = self._fabric_cell_shaft(warp_x)
                current = self.pegplan[shaft][pick_y] if shaft is not None else 0
                self.drag_target_val = 0 if current else 1
            self.line_start_target = target
            self.line_end_target = target
            if target[0] in ("tieup", "pegplan"):
                y, x = target[1]
                grid = self.tieup if target[0] == "tieup" else self.pegplan
                self.drag_target_val = 0 if grid[y][x] == 1 else 1
            elif target[0] == "treadling":
                y, x = target[1]
                self.drag_target_val = 0 if self.treadling[y][x] == 1 else 1
            elif target[0] == "threading":
                shaft, x = target[1]
                self.drag_target_val = 0 if self.threading[shaft][x] == 1 else 1
            self._stroke_snapshot_taken = True
            return
        self.last_drag_cell = target
        self._stroke_snapshot_taken = False
        if target is not None:
            self._push_history_snapshot(clear_redo=True)
            self._stroke_snapshot_taken = True
        self.apply_cell_action(target, is_initial_click=True)

    def on_mouse_drag(self, event):
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)

        if self.line_mode and self.line_start_target is not None:
            target = self.identify_cell(cx, cy)
            if target is not None and target[0] == self.line_start_target[0]:
                self.line_end_target = target
                self._draw_line_preview(self.line_start_target, self.line_end_target)
            return

        if self.dragging_peg_zone is not None:
            hit_peg = self._pegplan_cell_at(cx, cy)
            if hit_peg is not None:
                col, y = hit_peg
                self.dragging_peg_zone["end_col"] = col
                self.dragging_peg_zone["end_row"] = y
                self.draw_all()
            return

        if self.dragging_sel_kind in ("warp", "weft"):
            kind = self.dragging_sel_kind
            sel = self.selections[kind]
            sel["end_px"] = (cx, cy)
            hit = self._selectable_cell_at(cx, cy, kind)
            if self._moving_selection is not None and hit:
                m = self._moving_selection
                max_c, max_r = self._region_bounds(kind)
                width = m["right"] - m["left"] + 1
                height = m["high"] - m["low"] + 1
                m["target_left"] = max(0, min(max_c - width, hit[0] - m["grab_dx"]))
                m["target_low"] = max(0, min(max_r - height, hit[1] - m["grab_dy"]))
                sel["start_cell"] = (m["target_left"], m["target_low"])
                sel["end_cell"] = (m["target_left"] + width - 1, m["target_low"] + height - 1)
            elif hit:
                sel["end_cell"] = hit
            self.draw_all()
            return

        target = self.identify_cell(cx, cy)
        if target and target != self.last_drag_cell:
            previous = self.last_drag_cell
            self.last_drag_cell = target
            kind, idx = target
            # ارسم كل الخلايا بين موضعين متتاليين حتى لا تظهر فجوات عند السحب السريع.
            path = [idx]
            if previous and previous[0] == kind:
                pa = previous[1]
                if kind == "fabric":
                    path = self._line_cells(pa[0], pa[1], idx[0], idx[1])
                elif kind in ("tieup", "pegplan"):
                    path = self._line_cells(pa[1], pa[0], idx[1], idx[0])
                    path = [(y, x) for x, y in path]
                elif kind == "treadling":
                    path = self._line_cells(pa[1], pa[0], idx[1], idx[0])
                    path = [(y, x) for x, y in path]
                elif kind == "threading":
                    path = [(idx[0], x) for x, _ in self._line_cells(pa[1], 0, idx[1], 0)]
                elif kind in ("warp_color", "weft_color"):
                    path = [p[0] for p in self._line_cells(pa, 0, idx, 0)]
            erasing = (self.active_tool == "eraser")
            for cell_idx in path:
                if getattr(self, "random_draw_active", False) and self.active_tool == "pen":
                    self._apply_random_draw_on_cell(kind, cell_idx)
                    continue
                if kind == "warp_color":
                    self.warp_colors[cell_idx] = self.default_warp_color if erasing else self.active_palette_color
                elif kind == "weft_color":
                    self.weft_colors[cell_idx] = self.default_weft_color if erasing else self.active_palette_color
                elif kind == "tieup":
                    shaft, treadle = cell_idx
                    self.tieup[shaft][treadle] = 0 if erasing else self.drag_target_val
                elif kind == "pegplan":
                    shaft, pick = cell_idx
                    self.pegplan[shaft][pick] = 0 if erasing else self.drag_target_val
                elif kind == "threading":
                    shaft, warp_x = cell_idx
                    for i in range(self.shafts):
                        self.threading[i][warp_x] = 0
                    if not erasing:
                        self.threading[shaft][warp_x] = self.drag_target_val
                elif kind == "treadling":
                    pick, treadle = cell_idx
                    self.treadling[pick][treadle] = 0 if erasing else self.drag_target_val
                elif kind == "fabric":
                    self._prepare_fabric_edit()
                    warp_x, pick_y = cell_idx
                    self._apply_fabric_cell(warp_x, pick_y, 0 if erasing else self.drag_target_val)
            self._schedule_draw(delay_ms=8)

    def on_mouse_up(self, event):
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)

        if self.line_mode and self.line_start_target is not None:
            target = self.identify_cell(cx, cy)
            if target is not None and target[0] == self.line_start_target[0]:
                self.line_end_target = target
            self._apply_straight_line(self.line_start_target, self.line_end_target)
            self._clear_line_preview()
            self.line_start_target = None
            self.line_end_target = None
            return

        if self.dragging_peg_zone is not None:
            hit_peg = self._pegplan_cell_at(cx, cy)
            if hit_peg is not None:
                col, y = hit_peg
                self.dragging_peg_zone["end_col"] = col
                self.dragging_peg_zone["end_row"] = y
            zone = self.dragging_peg_zone
            self.dragging_peg_zone = None
            self.draw_all()
            res = self._prompt_pegplan_zone_repeat(zone, is_new=True)
            if res["action"] == "ok":
                self.pegplan_zones.append(zone)
                if res.get("expand"):
                    self._expand_pegplan_zone_repeats(zone)
                self.draw_all()
                self._push_history_snapshot(clear_redo=True)
            else:
                self.draw_all()
            return

        if self.dragging_sel_kind in ("warp", "weft"):
            kind = self.dragging_sel_kind
            sel = self.selections[kind]
            sel["end_px"] = (cx, cy)
            hit = self._selectable_cell_at(cx, cy, kind)
            if self._moving_selection is not None:
                self._finish_selection_move()
                self.dragging_sel_kind = None
                return
            if hit:
                sel["end_cell"] = hit
            self.dragging_sel_kind = None
            self.draw_all()
            self._refresh_tools_window_if_open()
            if hit:
                self._show_selection_context_menu(kind, event.x_root, event.y_root)
            return

        self.last_drag_cell = None

    def toggle_mode(self):
        if self.mode == "tieup":
            self.sync_pegplan_from_tieup()
            self.mode = "pegplan"
            self.mode_btn.config(text="MODE: PEG PLAN (DOBBY)", bg="#EA580C")
            self.treadle_title_lbl.config(text="PEG COLS")
            self.treadle_lbl.config(text=str(self.shafts))
        else:
            self.mode = "tieup"
            self.mode_btn.config(text="MODE: TIE-UP / TREADLES", bg="#0D9488")
            self.treadle_title_lbl.config(text="TREADLES")
            self.treadle_lbl.config(text=str(self.treadles))
        self._clamp_selection_bounds("warp")
        self._clamp_selection_bounds("weft")
        self.draw_all()



    def mirror_warp(self):
        for s in range(self.shafts):
            self.threading[s].reverse()
        self.warp_colors.reverse()
        self.draw_all()
        self._push_history_snapshot(clear_redo=True)

    def invert_lift(self):
        if self.mode == "pegplan":
            for s in range(self.shafts):
                for y in range(self.weft_picks):
                    self.pegplan[s][y] ^= 1
        else:
            for s in range(self.shafts):
                for t in range(self.treadles):
                    self.tieup[s][t] ^= 1
        self.draw_all()
        self._push_history_snapshot(clear_redo=True)

    def set_grid_size(self):
        w = simpledialog.askinteger(
            "أبعاد الشبكة الكلية", f"إجمالي فتلات السدى (1 حتى {self.MAX_WARP_ENDS:,}):",
            initialvalue=self.warp_ends, minvalue=1, maxvalue=self.MAX_WARP_ENDS
        )
        if not w:
            return
        h = simpledialog.askinteger(
            "أبعاد الشبكة الكلية", f"إجمالي حدفات اللحمة (1 حتى {self.MAX_WEFT_PICKS:,}):",
            initialvalue=self.weft_picks, minvalue=1, maxvalue=self.MAX_WEFT_PICKS
        )
        if not h:
            return
        self.apply_total_dimensions(w, h, show_large_notice=True)

    def on_zoom(self, val):
        self.cell_size = int(val)
        self.draw_all()


    @staticmethod
    def _parse_color_repeat_sequence(seq_text):
        """Parse color repeats, e.g. 10a2b20(a2b)10(4a4b), with nested groups."""
        cleaned = (seq_text or "").strip().lower()
        # Ignore visual separators while preserving parentheses.
        cleaned = "".join(ch for ch in cleaned if ch not in ", ;\t\r\n-")
        if not cleaned:
            return []

        valid = set("abcdefgh")
        max_repeat = 50000
        max_output = 1000000
        pos = 0

        def parse_group(expect_close=False):
            nonlocal pos
            result = []
            while pos < len(cleaned):
                ch = cleaned[pos]
                if ch == ')':
                    if not expect_close:
                        raise ValueError("يوجد قوس إغلاق بدون قوس فتح.")
                    pos += 1
                    return result

                count = 1
                if ch.isdigit():
                    num_start = pos
                    while pos < len(cleaned) and cleaned[pos].isdigit():
                        pos += 1
                    count = int(cleaned[num_start:pos])
                    if count < 1 or count > max_repeat:
                        raise ValueError(f"عدد التكرار '{count}' غير صالح (يجب أن يكون بين 1 و {max_repeat}).")
                    if pos >= len(cleaned):
                        raise ValueError("يجب أن يلي عدد التكرار لون أو مجموعة بين قوسين.")
                    ch = cleaned[pos]

                if ch == '(':
                    pos += 1
                    group = parse_group(expect_close=True)
                    if not group:
                        raise ValueError("لا يمكن تكرار مجموعة فارغة بين الأقواس.")
                    if len(result) + len(group) * count > max_output:
                        raise ValueError("تسلسل الألوان كبير جداً؛ الحد الأقصى مليون خانة.")
                    result.extend(group * count)
                elif ch in valid:
                    pos += 1
                    if len(result) + count > max_output:
                        raise ValueError("تسلسل الألوان كبير جداً؛ الحد الأقصى مليون خانة.")
                    result.extend([ch] * count)
                else:
                    raise ValueError(f"الرمز '{ch}' غير صالح. استخدم الألوان a إلى h أو مجموعة بين قوسين.")

            if expect_close:
                raise ValueError("هناك قوس فتح بدون قوس إغلاق.")
            return result

        parsed = parse_group()
        if pos != len(cleaned):
            raise ValueError("تعذر قراءة تسلسل الألوان بالكامل.")
        return parsed

    def apply_color_repeat_from_slots(self, warp_seq_str=None, weft_seq_str=None, parent_win=None):
        """تلوين السداء واللحمة والتركيب النسجي بالكامل حسب التكرار اللوني المحدد من خانات a-h."""
        w_str = self.warp_repeat_pattern_str if warp_seq_str is None else warp_seq_str
        f_str = self.weft_repeat_pattern_str if weft_seq_str is None else weft_seq_str
        try:
            w_seq = self._parse_color_repeat_sequence(w_str)
            f_seq = self._parse_color_repeat_sequence(f_str)
            if not w_seq or not f_seq:
                raise ValueError("يرجى إدخال تكرار لوني واحد على الأقل لكل من السداء واللحمة (مثل a,b).")
        except ValueError as exc:
            messagebox.showerror("خطأ في التكرار اللوني", str(exc), parent=parent_win or self.root)
            return False

        self.warp_repeat_pattern_str = ",".join(w_seq)
        self.weft_repeat_pattern_str = ",".join(f_seq)

        self.warp_colors = [
            self.warp_palette_slots[w_seq[x % len(w_seq)]]
            for x in range(self.warp_ends)
        ]
        self.weft_colors = [
            self.weft_palette_slots[f_seq[y % len(f_seq)]]
            for y in range(self.weft_picks)
        ]

        self.draw_all()
        self._push_history_snapshot(clear_redo=True)
        return True

    def _sync_active_colorway_slots(self, apply_to_fabric=False):
        if not self.colorways:
            self.colorways = [{
                "name": "ميرياج 1",
                "warp_slots": dict(self.warp_palette_slots),
                "weft_slots": dict(self.weft_palette_slots),
            }]
        self.active_colorway_idx = max(0, min(len(self.colorways) - 1, self.active_colorway_idx))
        cw = self.colorways[self.active_colorway_idx]
        self.warp_palette_slots = dict(cw["warp_slots"])
        self.weft_palette_slots = dict(cw["weft_slots"])
        if apply_to_fabric:
            self.apply_color_repeat_from_slots(self.warp_repeat_pattern_str, self.weft_repeat_pattern_str)

    def open_color_palette_window(self):
        """نافذة الألوان (Colorway): صف أفقي لكل ميرياج (ألوان السدى A-H وألوان اللحمة a-h) مع إمكانية فتح حتى 5 صفوف مرقمة من 1 إلى 5."""
        if self.color_palette_win is not None and self.color_palette_win.winfo_exists():
            self.color_palette_win.deiconify()
            self.color_palette_win.lift()
            self.color_palette_win.focus_force()
            return

        win = tk.Toplevel(self.root)
        self.color_palette_win = win
        win.title("Colorway (1-5)")
        win.geometry("465x310")
        win.minsize(420, 250)
        win.resizable(True, True)
        win.configure(bg="#E2E8F0")
        win.transient(self.root)

        # شريط علوي أزرق ميتاليك مدمج وأنيق
        top_hdr = tk.Frame(win, bg="#0F3D75", padx=6, pady=4)
        top_hdr.pack(side=tk.TOP, fill=tk.X)

        tk.Label(
            top_hdr, text="Colorway",
            bg="#0F3D75", fg="#FFFFFF", font=("Segoe UI", 8, "bold")
        ).pack(side=tk.LEFT)

        status_lbl = tk.Label(
            top_hdr, text="", bg="#09274C", fg="#7DD3FC",
            font=("Arial", 7, "bold"), padx=6, pady=1
        )
        status_lbl.pack(side=tk.RIGHT)

        # شريط التحكم بالصفوف وأزرار مصفوفة التكرار بحجم أنيق مدمج
        ctrl_bar = tk.Frame(win, bg="#F1F5F9", padx=6, pady=3, highlightthickness=1, highlightbackground="#CBD5E1")
        ctrl_bar.pack(side=tk.TOP, fill=tk.X)

        open_row_btn = tk.Button(
            ctrl_bar, text="+ صف",
            bg="#0D9488", fg="#FFFFFF", font=("Arial", 7, "bold"),
            bd=0, padx=6, pady=2, cursor="hand2"
        )
        open_row_btn.pack(side=tk.RIGHT, padx=2)

        del_row_btn = tk.Button(
            ctrl_bar, text="حذف",
            bg="#DC2626", fg="#FFFFFF", font=("Arial", 7, "bold"),
            bd=0, padx=6, pady=2, cursor="hand2"
        )
        del_row_btn.pack(side=tk.RIGHT, padx=2)

        apply_row_btn = tk.Button(
            ctrl_bar, text="تطبيق",
            bg="#1D4ED8", fg="#FFFFFF", font=("Arial", 7, "bold"),
            bd=0, padx=7, pady=2, cursor="hand2"
        )
        apply_row_btn.pack(side=tk.RIGHT, padx=2)

        warp_rep_var = tk.StringVar(value=self.warp_repeat_pattern_str)
        weft_rep_var = tk.StringVar(value=self.weft_repeat_pattern_str)

        def open_repeat_matrix_dialog(target_kind):
            is_warp = (target_kind == "warp")
            title_ar = "مصفوفة تكرار ألوان السدى" if is_warp else "مصفوفة تكرار ألوان اللحمة"
            cur_var = warp_rep_var if is_warp else weft_rep_var
            cw_now = self.colorways[self.active_colorway_idx]
            slots_now = cw_now["warp_slots"] if is_warp else cw_now["weft_slots"]

            dlg = tk.Toplevel(win)
            dlg.title(title_ar)
            dlg.geometry("560x310")
            dlg.resizable(False, False)
            dlg.configure(bg="#F8FAFC")
            dlg.transient(win)
            dlg.grab_set()

            hdr = tk.Frame(dlg, bg="#0F3D75", padx=12, pady=8)
            hdr.pack(fill=tk.X)
            tk.Label(
                hdr, text=title_ar, bg="#0F3D75", fg="#FFFFFF",
                font=("Arial", 10, "bold")
            ).pack(side=tk.RIGHT)

            body = tk.Frame(dlg, bg="#F8FAFC", padx=12, pady=10)
            body.pack(fill=tk.BOTH, expand=True)

            matrix_box = tk.LabelFrame(
                body, text="مصفوفة ألوان الميرياج النشط (انقر على أي حرف لإضافته)",
                bg="#FFFFFF", fg="#0F3D75", font=("Arial", 9, "bold"), padx=8, pady=6
            )
            matrix_box.pack(fill=tk.X, pady=(0, 8))

            seq_entry_var = tk.StringVar(value=cur_var.get())

            def append_token(tok_str):
                seq_entry_var.set((seq_entry_var.get() or "") + tok_str)

            for ch in self.color_slot_labels:
                c_frame = tk.Frame(matrix_box, bg="#FFFFFF", padx=3)
                c_frame.pack(side=tk.LEFT, expand=True, fill=tk.X)
                disp_lbl = ch.upper() if is_warp else ch
                tk.Button(
                    c_frame, text=disp_lbl, bg=slots_now[ch], activebackground=slots_now[ch],
                    fg="#FFFFFF", font=("Segoe UI", 8, "bold"), width=4, height=1,
                    bd=1, relief=tk.SOLID, cursor="hand2",
                    command=lambda letter=ch: append_token(letter)
                ).pack(fill=tk.X, ipady=3)
                tk.Label(c_frame, text=ch, bg="#FFFFFF", fg="#334155", font=("Segoe UI", 7, "bold")).pack()

            tk.Label(
                body, text="اكتب ترتيب الألوان المطلوب (مثال: 10a2b20(a2b)10(4a4b)):",
                bg="#F8FAFC", fg="#0F172A", font=("Arial", 9, "bold")
            ).pack(anchor="e", pady=(2, 3))

            seq_entry = tk.Entry(
                body, textvariable=seq_entry_var, font=("Segoe UI", 11, "bold"),
                justify="left", bg="#FFFFFF", fg="#09274C",
                relief=tk.SOLID, bd=1
            )
            seq_entry.pack(fill=tk.X, ipady=5)
            seq_entry.focus_set()

            preview_lbl = tk.Label(
                body, text="", bg="#EFF6FF", fg="#1D4ED8",
                font=("Arial", 8, "bold"), padx=8, pady=4, anchor="e"
            )
            preview_lbl.pack(fill=tk.X, pady=(6, 0))

            def update_preview(*_):
                txt = (seq_entry_var.get() or "").strip()
                if not txt:
                    preview_lbl.config(text="أدخل ترتيب الألوان مثل: 10a2b20(a2b)10(4a4b)")
                    return
                try:
                    parsed = self._parse_color_repeat_sequence(txt)
                    preview_lbl.config(text=f"إجمالي الخيوط في وحدة التكرار: {len(parsed)} خيط", fg="#0F766E")
                except ValueError as exc:
                    preview_lbl.config(text=str(exc), fg="#DC2626")

            seq_entry_var.trace_add("write", update_preview)
            update_preview()

            def confirm_matrix(_e=None):
                txt = (seq_entry_var.get() or "").strip()
                try:
                    parsed = self._parse_color_repeat_sequence(txt)
                    if not parsed:
                        raise ValueError("يرجى إدخال ترتيب ألوان صالح مثل: 10a2b20(a2b)10(4a4b)")
                except ValueError as exc:
                    messagebox.showerror("خطأ في ترتيب الألوان", str(exc), parent=dlg)
                    return
                cur_var.set(txt)
                if is_warp:
                    self.warp_repeat_pattern_str = txt
                else:
                    self.weft_repeat_pattern_str = txt
                warp_rep_btn.config(text=f"تكرار السدى ({warp_rep_var.get() or 'مصفوفة'})")
                weft_rep_btn.config(text=f"تكرار اللحمة ({weft_rep_var.get() or 'مصفوفة'})")
                self.apply_color_repeat_from_slots(warp_rep_var.get(), weft_rep_var.get(), parent_win=win)
                dlg.destroy()

            seq_entry.bind("<Return>", confirm_matrix)

            foot_d = tk.Frame(dlg, bg="#E2E8F0", padx=12, pady=7)
            foot_d.pack(side=tk.BOTTOM, fill=tk.X)
            tk.Button(
                foot_d, text="تطبيق المصفوفة", command=confirm_matrix,
                bg="#1D4ED8", fg="#FFFFFF", font=("Arial", 9, "bold"), bd=0, padx=14, pady=4, cursor="hand2"
            ).pack(side=tk.RIGHT, padx=4)
            tk.Button(
                foot_d, text="إلغاء", command=dlg.destroy,
                bg="#64748B", fg="#FFFFFF", font=("Arial", 9, "bold"), bd=0, padx=12, pady=4, cursor="hand2"
            ).pack(side=tk.LEFT, padx=4)

        weft_rep_btn = tk.Button(
            ctrl_bar, text=f"لحمة ({weft_rep_var.get() or 'مصفوفة'})",
            command=lambda: open_repeat_matrix_dialog("weft"),
            bg="#0284C7", fg="#FFFFFF", font=("Arial", 7, "bold"),
            bd=0, padx=6, pady=2, cursor="hand2"
        )
        weft_rep_btn.pack(side=tk.LEFT, padx=2)

        warp_rep_btn = tk.Button(
            ctrl_bar, text=f"سدى ({warp_rep_var.get() or 'مصفوفة'})",
            command=lambda: open_repeat_matrix_dialog("warp"),
            bg="#0369A1", fg="#FFFFFF", font=("Arial", 7, "bold"),
            bd=0, padx=6, pady=2, cursor="hand2"
        )
        warp_rep_btn.pack(side=tk.LEFT, padx=2)

        # حاوية الصفوف الأفقية (الحد الأقصى 5 صفوف مرقمة من 1 إلى 5)
        rows_container = tk.Frame(win, bg="#E2E8F0", padx=4, pady=4)
        rows_container.pack(fill=tk.BOTH, expand=True)

        # ترويسة الأعمدة الأفقية: Warp Colors (A-H) يساراً و Weft Colors (a-h) يميناً في صف واحد
        col_head = tk.Frame(rows_container, bg="#CBD5E1", padx=3, pady=2)
        col_head.pack(fill=tk.X, pady=(0, 2))

        tk.Label(
            col_head, text="رقم", width=5, bg="#0F3D75", fg="#FFFFFF",
            font=("Arial", 7, "bold"), pady=1
        ).pack(side=tk.LEFT, padx=(0, 3))

        warp_hdr_box = tk.Frame(col_head, bg="#DBEAFE", padx=2, pady=1)
        warp_hdr_box.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))
        tk.Label(warp_hdr_box, text="Warp (A-H)", bg="#DBEAFE", fg="#0F3D75", font=("Segoe UI", 7, "bold")).pack()

        weft_hdr_box = tk.Frame(col_head, bg="#FEF3C7", padx=2, pady=1)
        weft_hdr_box.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 0))
        tk.Label(weft_hdr_box, text="Weft (a-h)", bg="#FEF3C7", fg="#92400E", font=("Segoe UI", 7, "bold")).pack()

        rows_scroll_wrap = tk.Frame(rows_container, bg="#E2E8F0")
        rows_scroll_wrap.pack(fill=tk.BOTH, expand=True)
        rows_canvas = tk.Canvas(rows_scroll_wrap, bg="#E2E8F0", highlightthickness=0)
        rows_sb = tk.Scrollbar(rows_scroll_wrap, orient=tk.VERTICAL, command=rows_canvas.yview)
        rows_canvas.configure(yscrollcommand=rows_sb.set)
        rows_sb.pack(side=tk.RIGHT, fill=tk.Y)
        rows_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        rows_list_frame = tk.Frame(rows_canvas, bg="#E2E8F0")
        rows_win_id = rows_canvas.create_window((0, 0), window=rows_list_frame, anchor="nw")

        def _on_rows_cfg(_e=None):
            rows_canvas.configure(scrollregion=rows_canvas.bbox("all"))
        def _on_canvas_cfg(e):
            rows_canvas.itemconfigure(rows_win_id, width=e.width)

        rows_list_frame.bind("<Configure>", _on_rows_cfg)
        rows_canvas.bind("<Configure>", _on_canvas_cfg)

        def select_and_apply_row(idx, apply_now=True):
            self.active_colorway_idx = max(0, min(len(self.colorways) - 1, idx))
            cw = self.colorways[self.active_colorway_idx]
            self.warp_palette_slots = dict(cw["warp_slots"])
            self.weft_palette_slots = dict(cw["weft_slots"])
            first_ch = self.color_slot_labels[0]
            self.active_palette_color = self.warp_palette_slots[first_ch]
            self.color_btn.config(bg=self.active_palette_color)
            if apply_now:
                self.apply_color_repeat_from_slots(warp_rep_var.get(), weft_rep_var.get(), parent_win=win)
            rebuild_rows_ui()

        def pick_chip(row_idx, side_kind, ch):
            cw = self.colorways[row_idx]
            slots = cw["warp_slots"] if side_kind == "warp" else cw["weft_slots"]
            cur_c = slots[ch]
            title_txt = f"ميرياج {row_idx + 1} — {'سدى' if side_kind == 'warp' else 'لحمة'} ({ch.upper() if side_kind == 'warp' else ch})"
            chosen = colorchooser.askcolor(color=cur_c, title=title_txt, parent=win)[1]
            if not chosen:
                return
            slots[ch] = chosen
            self.active_colorway_idx = row_idx
            self.warp_palette_slots = dict(cw["warp_slots"])
            self.weft_palette_slots = dict(cw["weft_slots"])
            self.active_palette_color = chosen
            self.color_btn.config(bg=chosen)
            rebuild_rows_ui()

        def open_new_colorway_row():
            if len(self.colorways) >= self.max_colorway_rows:
                messagebox.showinfo(
                    "الحد الأقصى للصفوف",
                    "يمكن فتح 5 صفوف فقط لتمثيل 5 ميرياج (مرقمة من 1 إلى 5).",
                    parent=win
                )
                return
            next_num = len(self.colorways) + 1
            base_cw = self.colorways[-1] if self.colorways else None
            new_warp = dict(base_cw["warp_slots"]) if base_cw else {
                "a": "#E91E63", "b": "#1E3A8A", "c": "#FFFFFF", "d": "#10B981",
                "e": "#F59E0B", "f": "#0EA5E9", "g": "#7C3AED", "h": "#111827",
            }
            new_weft = dict(base_cw["weft_slots"]) if base_cw else {
                "a": "#FFFFFF", "b": "#1E3A8A", "c": "#E91E63", "d": "#F59E0B",
                "e": "#10B981", "f": "#0EA5E9", "g": "#7C3AED", "h": "#111827",
            }
            self.colorways.append({
                "name": f"ميرياج {next_num}",
                "warp_slots": new_warp,
                "weft_slots": new_weft,
            })
            self.active_colorway_idx = len(self.colorways) - 1
            self._sync_active_colorway_slots(apply_to_fabric=False)
            rebuild_rows_ui()

        def delete_active_row():
            if len(self.colorways) <= 1:
                messagebox.showwarning("تنبيه", "يجب الإبقاء على صف ميرياج واحد على الأقل (رقم 1).", parent=win)
                return
            self.colorways.pop(self.active_colorway_idx)
            self.active_colorway_idx = min(self.active_colorway_idx, len(self.colorways) - 1)
            self._sync_active_colorway_slots(apply_to_fabric=False)
            rebuild_rows_ui()

        def rebuild_rows_ui():
            for child in rows_list_frame.winfo_children():
                child.destroy()

            # إعادة ترقيم الصفوف من 1 إلى عدد الصفوف المفتوحة (بحد أقصى 5)
            for idx, cw in enumerate(self.colorways[:self.max_colorway_rows]):
                row_num = idx + 1
                is_active = (idx == self.active_colorway_idx)
                row_bg = "#EFF6FF" if is_active else "#FFFFFF"
                border_c = "#1D4ED8" if is_active else "#94A3B8"

                row_card = tk.Frame(
                    rows_list_frame, bg=row_bg, padx=3, pady=2,
                    highlightthickness=2 if is_active else 1,
                    highlightbackground=border_c
                )
                row_card.pack(fill=tk.X, pady=1)

                # شارة رقم الصف (1 إلى 5)
                badge_bg = "#1D4ED8" if is_active else "#334155"
                num_btn = tk.Button(
                    row_card, text=f"#{row_num}", width=4,
                    bg=badge_bg, fg="#FFFFFF", font=("Arial", 7, "bold"),
                    bd=0, pady=2, cursor="hand2",
                    command=lambda r_i=idx: select_and_apply_row(r_i, apply_now=True)
                )
                num_btn.pack(side=tk.LEFT, padx=(0, 3))

                # صف ألوان السدى (A-H) أفقياً
                w_strip = tk.Frame(row_card, bg=row_bg)
                w_strip.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))
                for ch in self.color_slot_labels:
                    cell_box = tk.Frame(w_strip, bg=row_bg, padx=0)
                    cell_box.pack(side=tk.LEFT, fill=tk.X, expand=True)
                    tk.Label(
                        cell_box, text=ch.upper(), bg=row_bg, fg="#1E3A8A",
                        font=("Segoe UI", 6, "bold")
                    ).pack()
                    c_val = cw["warp_slots"][ch]
                    tk.Button(
                        cell_box, bg=c_val, activebackground=c_val,
                        width=2, height=1, bd=1, relief=tk.SOLID, cursor="hand2",
                        command=lambda r_i=idx, c_key=ch: pick_chip(r_i, "warp", c_key)
                    ).pack(fill=tk.X, padx=1, ipady=0)

                tk.Frame(row_card, bg="#CBD5E1", width=1).pack(side=tk.LEFT, fill=tk.Y, padx=2)

                # صف ألوان اللحمة (a-h) أفقياً
                f_strip = tk.Frame(row_card, bg=row_bg)
                f_strip.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 0))
                for ch in self.color_slot_labels:
                    cell_box = tk.Frame(f_strip, bg=row_bg, padx=0)
                    cell_box.pack(side=tk.LEFT, fill=tk.X, expand=True)
                    tk.Label(
                        cell_box, text=ch, bg=row_bg, fg="#78350F",
                        font=("Segoe UI", 6, "bold")
                    ).pack()
                    c_val = cw["weft_slots"][ch]
                    tk.Button(
                        cell_box, bg=c_val, activebackground=c_val,
                        width=2, height=1, bd=1, relief=tk.SOLID, cursor="hand2",
                        command=lambda r_i=idx, c_key=ch: pick_chip(r_i, "weft", c_key)
                    ).pack(fill=tk.X, padx=1, ipady=0)

            open_cnt = len(self.colorways)
            status_lbl.config(text=f"{open_cnt}/5 | #{self.active_colorway_idx + 1}")
            open_row_btn.config(
                state=tk.NORMAL if open_cnt < self.max_colorway_rows else tk.DISABLED,
                bg="#0D9488" if open_cnt < self.max_colorway_rows else "#94A3B8"
            )

        open_row_btn.config(command=open_new_colorway_row)
        del_row_btn.config(command=delete_active_row)
        apply_row_btn.config(command=lambda: select_and_apply_row(self.active_colorway_idx, apply_now=True))

        foot = tk.Frame(win, bg="#CBD5E1", padx=6, pady=3)
        foot.pack(side=tk.BOTTOM, fill=tk.X)
        tk.Label(
            foot, text="انقر على #1-#5 للتطبيق أو على اللون لتعديله",
            bg="#CBD5E1", fg="#0F172A", font=("Arial", 7, "bold")
        ).pack(side=tk.RIGHT)
        tk.Button(
            foot, text="إغلاق", command=win.destroy,
            bg="#475569", fg="#FFFFFF", font=("Arial", 7, "bold"), bd=0, padx=8, pady=2, cursor="hand2"
        ).pack(side=tk.LEFT)

        rebuild_rows_ui()

    def change_shafts(self, delta):
        new_s = max(2, min(32, self.shafts + delta))
        if new_s == self.shafts:
            return
        if new_s > self.shafts:
            for _ in range(new_s - self.shafts):
                self.tieup.append([0] * self.treadles)
                self.threading.append([0] * self.warp_ends)
                self.pegplan.append([0] * self.weft_picks)
        else:
            self.tieup = self.tieup[:new_s]
            self.threading = self.threading[:new_s]
            self.pegplan = self.pegplan[:new_s]
        self.shafts = new_s
        self.shaft_lbl.config(text=str(self.shafts))
        if self.mode == "pegplan":
            self.treadle_lbl.config(text=str(self.shafts))
        self._clamp_selection_bounds("warp")
        self._clamp_selection_bounds("weft")
        self.draw_all()

    def change_treadles(self, delta):
        if self.mode == "pegplan":
            self.change_shafts(delta)
            return
        new_t = max(2, min(32, self.treadles + delta))
        if new_t == self.treadles:
            return
        if new_t > self.treadles:
            for s in range(self.shafts):
                self.tieup[s].extend([0] * (new_t - self.treadles))
            for y in range(self.weft_picks):
                self.treadling[y].extend([0] * (new_t - self.treadles))
        else:
            for s in range(self.shafts):
                self.tieup[s] = self.tieup[s][:new_t]
            for y in range(self.weft_picks):
                self.treadling[y] = self.treadling[y][:new_t]
        self.treadles = new_t
        self.treadle_lbl.config(text=str(self.treadles))
        self._clamp_selection_bounds("weft")
        self.draw_all()

    def new_design(self):
        if messagebox.askyesno("تصميم جديد", "هل تريد مسح التراكيب والبدء من جديد؟"):
            self.tieup = [[0] * self.treadles for _ in range(self.shafts)]
            self.threading = [[0] * self.warp_ends for _ in range(self.shafts)]
            self.treadling = [[0] * self.treadles for _ in range(self.weft_picks)]
            self.pegplan = [[0] * self.weft_picks for _ in range(self.shafts)]
            self.pegplan_zones = []
            self.density_zones = []
            self.draw_all()

    def save_design(self):
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Weave Design", "*.json")])
        if not path:
            return
        data = {
            "mode": self.mode,
            "shafts": self.shafts,
            "treadles": self.treadles,
            "warp_ends": self.warp_ends,
            "weft_picks": self.weft_picks,
            "tieup": self.tieup,
            "threading": self.threading,
            "treadling": self.treadling,
            "pegplan": self.pegplan,
            "warp_colors": self.warp_colors,
            "weft_colors": self.weft_colors,
            "warp_palette_slots": self.warp_palette_slots,
            "weft_palette_slots": self.weft_palette_slots,
            "colorways": self.colorways,
            "active_colorway_idx": self.active_colorway_idx,
            "warp_repeat_pattern_str": self.warp_repeat_pattern_str,
            "weft_repeat_pattern_str": self.weft_repeat_pattern_str,
            "pegplan_zones": self.pegplan_zones,
            "double_cloth_enabled": self.double_cloth_enabled,
            "active_warp_layer": self.active_warp_layer,
            "warp_layer_assignments": self.warp_layer_assignments[:],
            "double_layer_lifts": self.double_layer_lifts,
            "density_zones": self.density_zones,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        messagebox.showinfo("تم الحفظ", "تم حفظ ملف التصميم بنجاح.")

    def load_design(self):
        path = filedialog.askopenfilename(filetypes=[("Weave Design", "*.json")])
        if not path:
            return
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.mode = data.get("mode", "tieup")
        self.shafts = data["shafts"]
        self.treadles = data["treadles"]
        self.warp_ends = data["warp_ends"]
        self.weft_picks = data["weft_picks"]
        self.tieup = data["tieup"]
        self.threading = data["threading"]
        self.treadling = data["treadling"]
        self.pegplan = data.get("pegplan", [[0] * self.weft_picks for _ in range(self.shafts)])
        self.warp_colors = data["warp_colors"]
        self.weft_colors = data["weft_colors"]
        if "colorways" in data and isinstance(data["colorways"], list) and data["colorways"]:
            self.colorways = data["colorways"][:self.max_colorway_rows]
            self.active_colorway_idx = max(0, min(len(self.colorways) - 1, int(data.get("active_colorway_idx", 0))))
            self.warp_palette_slots = dict(self.colorways[self.active_colorway_idx]["warp_slots"])
            self.weft_palette_slots = dict(self.colorways[self.active_colorway_idx]["weft_slots"])
        else:
            if "warp_palette_slots" in data:
                self.warp_palette_slots.update(data["warp_palette_slots"])
            if "weft_palette_slots" in data:
                self.weft_palette_slots.update(data["weft_palette_slots"])
        self.warp_repeat_pattern_str = data.get("warp_repeat_pattern_str", self.warp_repeat_pattern_str)
        self.weft_repeat_pattern_str = data.get("weft_repeat_pattern_str", self.weft_repeat_pattern_str)
        self.pegplan_zones = data.get("pegplan_zones", [])
        self.double_cloth_enabled = bool(data.get("double_cloth_enabled", False))
        self.active_warp_layer = data.get("active_warp_layer", "face")
        self.warp_layer_assignments = self._tile_list_to_length(data.get("warp_layer_assignments", []), self.warp_ends, 0)
        self.density_zones = [dict(z) for z in data.get("density_zones", []) if isinstance(z, dict)]
        loaded_layers = data.get("double_layer_lifts", {})
        self.double_layer_lifts = {}
        for layer in ("face", "back"):
            rows = loaded_layers.get(layer, []) if isinstance(loaded_layers, dict) else []
            self.double_layer_lifts[layer] = [self._tile_list_to_length(row, self.warp_ends, None) for row in rows[:self.weft_picks]]
            while len(self.double_layer_lifts[layer]) < self.weft_picks:
                self.double_layer_lifts[layer].append([None for _ in range(self.warp_ends)])
        if hasattr(self, "dual_enable_var"):
            self.dual_enable_var.set(self.double_cloth_enabled)
            self.update_double_cloth_controls()

        self.shaft_lbl.config(text=str(self.shafts))
        if self.mode == "pegplan":
            self.mode_btn.config(text="MODE: PEG PLAN (DOBBY)", bg="#EA580C")
            self.treadle_title_lbl.config(text="PEG COLS")
            self.treadle_lbl.config(text=str(self.shafts))
        else:
            self.mode_btn.config(text="MODE: TIE-UP / TREADLES", bg="#0D9488")
            self.treadle_title_lbl.config(text="TREADLES")
            self.treadle_lbl.config(text=str(self.treadles))
        self._clamp_selection_bounds("warp")
        self._clamp_selection_bounds("weft")
        self.sync_count_boxes()
        self.draw_all()

    def export_wif(self):
        path = filedialog.asksaveasfilename(defaultextension=".wif", filetypes=[("WIF Weave File", "*.wif")])
        if not path:
            return
        lines = [
            "[WIF]",
            "Version=1.1",
            "Source Program=Eng. Morsy Weave Designer",
            "",
            "[CONTENTS]",
            "THREADING=yes",
            "LIFTPLAN=yes",
            "",
            "[WARP]",
            f"Threads={self.warp_ends}",
            "Units=centimeters",
            "",
            "[WEFT]",
            f"Threads={self.weft_picks}",
            "Units=centimeters",
            "",
            "[THREADING]"
        ]
        for x in range(self.warp_ends):
            active_shafts = [s + 1 for s in range(self.shafts) if self.threading[s][x] == 1]
            val = active_shafts[0] if active_shafts else 1
            lines.append(f"{x + 1}={val}")

        lines.append("")
        lines.append("[LIFTPLAN]")
        for y in range(self.weft_picks):
            lifted = [
                str(s + 1) for s in range(self.shafts)
                if any(self.is_warp_up(x, y) for x in range(self.warp_ends) if self.threading[s][x] == 1)
            ]
            lines.append(f"{y + 1}={','.join(lifted)}")

        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        messagebox.showinfo("تصدير WIF", f"تم تصدير الملف:\n{os.path.basename(path)}")

    def export_bmp(self):
        path = filedialog.asksaveasfilename(defaultextension=".bmp", filetypes=[("Bitmap Image", "*.bmp")])
        if not path:
            return
        w = self.warp_ends
        h = self.weft_picks
        row_padded = (w * 3 + 3) & ~3
        pixel_data = bytearray(row_padded * h)

        for y in range(h):
            bmp_y = h - 1 - y
            for x in range(w):
                hex_c = (self.warp_colors[x] if self.is_warp_up(x, y) else self.weft_colors[y]).lstrip("#")
                r = int(hex_c[0:2], 16)
                g = int(hex_c[2:4], 16)
                b = int(hex_c[4:6], 16)
                idx = bmp_y * row_padded + x * 3
                pixel_data[idx] = b
                pixel_data[idx + 1] = g
                pixel_data[idx + 2] = r

        file_size = 54 + len(pixel_data)
        header = bytearray(54)
        header[0:2] = b"BM"
        header[2:6] = file_size.to_bytes(4, "little")
        header[10:14] = (54).to_bytes(4, "little")
        header[14:18] = (40).to_bytes(4, "little")
        header[18:22] = w.to_bytes(4, "little", signed=True)
        header[22:26] = h.to_bytes(4, "little", signed=True)
        header[26:28] = (1).to_bytes(2, "little")
        header[28:30] = (24).to_bytes(2, "little")
        header[34:38] = len(pixel_data).to_bytes(4, "little")

        with open(path, "wb") as f:
            f.write(header)
            f.write(pixel_data)

        messagebox.showinfo("تصدير BMP", f"تم حفظ صورة التركيب ({w}x{h}) بنجاح.")

    def apply_tieup_pattern(self, pattern_key, sync_treadling=False):
        """تطبيق تركيب من مكتبة التراكيب على مصفوفة tieup الحالية وتحديث الرسم."""
        if self.mode != "tieup":
            self.mode = "tieup"
            self.mode_btn.config(text="MODE: TIE-UP / TREADLES", bg="#0D9488")
            self.treadle_title_lbl.config(text="TREADLES")
            self.treadle_lbl.config(text=str(self.treadles))

        self.tieup = TieUpWeaveLibrary.build_tieup(pattern_key, self.shafts, self.treadles)
        if sync_treadling:
            for y in range(self.weft_picks):
                t_idx = y % self.treadles
                self.treadling[y] = [0] * self.treadles
                self.treadling[y][t_idx] = 1
        self.sync_pegplan_from_tieup()
        self.draw_all()
        self._push_history_snapshot(clear_redo=True)

    def _open_pattern_editor_dialog(self, parent_win, mode_title, initial_meta=None, initial_matrix=None, on_saved=None):
        """محرر تفاعلي لإنشاء أو تعديل تركيب نسجي ومصفوفة Tie-Up الخاصة به."""
        dlg = tk.Toplevel(parent_win)
        dlg.title(mode_title)
        dlg.geometry("640x480")
        dlg.configure(bg="#FAFAFA")
        dlg.transient(parent_win)
        dlg.grab_set()

        meta = initial_meta or {}
        edit_mat = [row[:] for row in (initial_matrix or TieUpWeaveLibrary.build_tieup("twill_2_2_z", self.shafts, self.treadles))]

        form = tk.Frame(dlg, bg="#FFFFFF", padx=12, pady=10, bd=1, relief=tk.SOLID)
        form.pack(fill=tk.X, padx=12, pady=10)

        tk.Label(form, text="الاسم العربي:", bg="#FFFFFF", font=("Arial", 9, "bold")).grid(row=0, column=0, sticky="e", padx=4, pady=4)
        ar_var = tk.StringVar(value=meta.get("name_ar", ""))
        tk.Entry(form, textvariable=ar_var, width=26, font=("Arial", 9)).grid(row=0, column=1, sticky="w", padx=4, pady=4)

        tk.Label(form, text="الاسم الإنجليزي:", bg="#FFFFFF", font=("Arial", 9, "bold")).grid(row=0, column=2, sticky="e", padx=4, pady=4)
        en_var = tk.StringVar(value=meta.get("name_en", ""))
        tk.Entry(form, textvariable=en_var, width=24, font=("Arial", 9)).grid(row=0, column=3, sticky="w", padx=4, pady=4)

        tk.Label(form, text="التصنيف:", bg="#FFFFFF", font=("Arial", 9, "bold")).grid(row=1, column=0, sticky="e", padx=4, pady=4)
        editable_cats = [c for c in TieUpWeaveLibrary.CATEGORIES if c != "الكل"]
        cat_default = meta.get("category", "مخصص / معدّل (Custom / Edited)")
        if cat_default not in editable_cats:
            editable_cats.insert(0, cat_default)
        cat_var = tk.StringVar(value=cat_default)
        ttk.Combobox(form, textvariable=cat_var, values=editable_cats, state="readonly", width=24, font=("Arial", 9)).grid(
            row=1, column=1, sticky="w", padx=4, pady=4
        )

        tk.Label(form, text="الوصف:", bg="#FFFFFF", font=("Arial", 9, "bold")).grid(row=1, column=2, sticky="e", padx=4, pady=4)
        desc_var = tk.StringVar(value=meta.get("desc", ""))
        tk.Entry(form, textvariable=desc_var, width=24, font=("Arial", 9)).grid(row=1, column=3, sticky="w", padx=4, pady=4)

        mid = tk.Frame(dlg, bg="#FAFAFA", padx=12)
        mid.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            mid,
            text=f"شبكة Tie-Up ({self.shafts} إطارات × {self.treadles} دواسات) — انقر على أي مربع للتبديل، أو استورد من التصميم الحالي:",
            bg="#FAFAFA", fg="#004D40", font=("Arial", 9, "bold")
        ).pack(anchor="w", pady=(0, 6))

        grid_canvas = tk.Canvas(mid, width=320, height=230, bg="#ECEFF1", highlightthickness=1, highlightbackground="#90A4AE")
        grid_canvas.pack(side=tk.LEFT, padx=(0, 12))

        side_actions = tk.Frame(mid, bg="#FAFAFA")
        side_actions.pack(side=tk.LEFT, fill=tk.Y)

        def draw_edit_grid():
            grid_canvas.delete("all")
            pad = 14
            cs = max(10, min((320 - 2 * pad) // max(1, self.treadles), (230 - 2 * pad) // max(1, self.shafts), 34))
            gw = cs * self.treadles
            gh = cs * self.shafts
            ox = (320 - gw) // 2
            oy = (230 - gh) // 2
            for s in range(self.shafts):
                row_idx = self.shafts - 1 - s
                for t in range(self.treadles):
                    x1 = ox + t * cs
                    y1 = oy + row_idx * cs
                    val = edit_mat[s][t]
                    fill = "#00695C" if val == 1 else "#FFFFFF"
                    grid_canvas.create_rectangle(x1, y1, x1 + cs, y1 + cs, fill=fill, outline="#546E7A")
                    grid_canvas.create_text(
                        x1 + cs / 2, y1 + cs / 2, text="1" if val == 1 else "",
                        fill="white", font=("Arial", max(7, cs // 2), "bold")
                    )

        def on_grid_click(event):
            pad = 14
            cs = max(10, min((320 - 2 * pad) // max(1, self.treadles), (230 - 2 * pad) // max(1, self.shafts), 34))
            gw = cs * self.treadles
            gh = cs * self.shafts
            ox = (320 - gw) // 2
            oy = (230 - gh) // 2
            t = int((event.x - ox) // cs)
            row_idx = int((event.y - oy) // cs)
            s = self.shafts - 1 - row_idx
            if 0 <= s < self.shafts and 0 <= t < self.treadles:
                edit_mat[s][t] = 0 if edit_mat[s][t] == 1 else 1
                draw_edit_grid()

        def import_from_current_tieup():
            nonlocal edit_mat
            edit_mat = [
                [1 if self.tieup[s][t] else 0 for t in range(self.treadles)]
                for s in range(self.shafts)
            ]
            draw_edit_grid()

        def clear_edit_grid():
            nonlocal edit_mat
            edit_mat = [[0 for _ in range(self.treadles)] for _ in range(self.shafts)]
            draw_edit_grid()

        def invert_edit_grid():
            nonlocal edit_mat
            edit_mat = [[1 - edit_mat[s][t] for t in range(self.treadles)] for s in range(self.shafts)]
            draw_edit_grid()

        grid_canvas.bind("<Button-1>", on_grid_click)

        tk.Button(side_actions, text="استيراد Tie-Up الحالي", command=import_from_current_tieup,
                  bg="#0277BD", fg="white", font=("Arial", 9, "bold"), pady=4, padx=8, cursor="hand2").pack(fill=tk.X, pady=3)
        tk.Button(side_actions, text="عكس الرباط (Invert)", command=invert_edit_grid,
                  bg="#5E35B1", fg="white", font=("Arial", 9, "bold"), pady=4, padx=8, cursor="hand2").pack(fill=tk.X, pady=3)
        tk.Button(side_actions, text="تفريغ الشبكة", command=clear_edit_grid,
                  bg="#757575", fg="white", font=("Arial", 9, "bold"), pady=4, padx=8, cursor="hand2").pack(fill=tk.X, pady=3)

        draw_edit_grid()

        def save_dialog():
            name_ar_val = ar_var.get().strip()
            name_en_val = en_var.get().strip()
            if not name_ar_val and not name_en_val:
                messagebox.showwarning("بيانات ناقصة", "يرجى إدخال اسم عربي أو إنجليزي للتركيب.", parent=dlg)
                return
            if on_saved:
                on_saved(
                    name_ar_val or name_en_val,
                    name_en_val or name_ar_val,
                    cat_var.get(),
                    desc_var.get().strip(),
                    edit_mat,
                )
            dlg.destroy()

        foot = tk.Frame(dlg, bg="#E0E0E0", pady=8, padx=12)
        foot.pack(side=tk.BOTTOM, fill=tk.X)
        tk.Button(foot, text="حفظ في المكتبة", command=save_dialog,
                  bg="#00897B", fg="white", font=("Arial", 10, "bold"), padx=16, pady=4, cursor="hand2").pack(side=tk.RIGHT, padx=6)
        tk.Button(foot, text="إلغاء", command=dlg.destroy,
                  bg="#9E9E9E", fg="white", font=("Arial", 9, "bold"), padx=12, pady=4, cursor="hand2").pack(side=tk.LEFT, padx=6)

    def open_tieup_library_window(self):
        """نافذة استدعاء وتعديل وإضافة وحذف التراكيب النسجية لرباط الدوس (Tie-Up)."""
        win = tk.Toplevel(self.root)
        win.title("Eng. Morsy - مكتبة التراكيب النسجية لرباط الدوس (Tie-Up Library)")
        win.geometry("820x540")
        win.configure(bg="#F5F5F5")
        win.transient(self.root)

        top_bar = tk.Frame(win, bg="#00695C", padx=10, pady=8)
        top_bar.pack(side=tk.TOP, fill=tk.X)

        tk.Label(
            top_bar, text="تصنيف التراكيب:", bg="#00695C", fg="white", font=("Arial", 9, "bold")
        ).pack(side=tk.LEFT, padx=(0, 6))

        cat_var = tk.StringVar(value="الكل")
        cat_combo = ttk.Combobox(
            top_bar, textvariable=cat_var, values=TieUpWeaveLibrary.CATEGORIES,
            state="readonly", width=34, font=("Arial", 9)
        )
        cat_combo.pack(side=tk.LEFT, padx=4)

        sync_trd_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            top_bar, text="تحديث ترتيب الدوس (Treadling) تلقائياً",
            variable=sync_trd_var, bg="#00695C", fg="#E0F2F1",
            selectcolor="#004D40", activebackground="#00695C", activeforeground="white",
            font=("Arial", 9, "bold")
        ).pack(side=tk.RIGHT, padx=6)

        body = tk.Frame(win, bg="#F5F5F5")
        body.pack(fill=tk.BOTH, expand=True, padx=12, pady=10)

        left_panel = tk.Frame(body, bg="#FFFFFF", bd=1, relief=tk.SOLID)
        left_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

        cols = ("name_ar", "name_en", "category")
        tree = ttk.Treeview(left_panel, columns=cols, show="headings", height=16)
        tree.heading("name_ar", text="اسم التركيب")
        tree.heading("name_en", text="الاسم الإنجليزي")
        tree.heading("category", text="التصنيف")
        tree.column("name_ar", width=210, anchor="w")
        tree.column("name_en", width=165, anchor="w")
        tree.column("category", width=150, anchor="w")
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        sb = ttk.Scrollbar(left_panel, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        right_panel = tk.Frame(body, bg="#FFFFFF", width=240, bd=1, relief=tk.SOLID, padx=10, pady=10)
        right_panel.pack(side=tk.RIGHT, fill=tk.Y)
        right_panel.pack_propagate(False)

        tk.Label(
            right_panel, text="معاينة رباط الدوس (Tie-Up)",
            bg="#FFFFFF", fg="#004D40", font=("Arial", 10, "bold")
        ).pack(pady=(0, 6))

        prev_canvas = tk.Canvas(right_panel, width=190, height=190, bg="#ECEFF1", highlightthickness=1, highlightbackground="#90A4AE")
        prev_canvas.pack(pady=4)

        desc_lbl = tk.Label(
            right_panel, text="", bg="#F9FBE7", fg="#263238", font=("Arial", 9),
            wraplength=215, justify=tk.RIGHT, padx=6, pady=6
        )
        desc_lbl.pack(fill=tk.BOTH, expand=True, pady=8)

        meta_by_iid = {}

        def populate_list(*_, select_key=None):
            for item in tree.get_children():
                tree.delete(item)
            meta_by_iid.clear()
            selected_cat = cat_var.get()
            catalog = TieUpWeaveLibrary.get_catalog()
            target_iid = None
            for idx, entry in enumerate(catalog):
                k, n_ar, n_en, cat, dsc, kind = entry
                if selected_cat != "الكل" and cat != selected_cat:
                    continue
                iid = str(idx)
                meta_by_iid[iid] = entry
                tag_lbl = " [مخصص]" if kind == "custom" else (" [معدّل]" if kind == "override" else "")
                tree.insert("", "end", iid=iid, values=(f"{n_ar}{tag_lbl}", n_en, cat))
                if select_key and k == select_key:
                    target_iid = iid
            children = tree.get_children()
            if children:
                chosen = target_iid if target_iid in children else children[0]
                tree.selection_set(chosen)
                tree.focus(chosen)
                on_select_row()
            else:
                prev_canvas.delete("all")
                desc_lbl.config(text="لا توجد تراكيب مطابقة للتصنيف المحدد.")

        def on_select_row(*_):
            sel = tree.selection()
            prev_canvas.delete("all")
            if not sel:
                desc_lbl.config(text="اختر تركيباً من القائمة لمعاينته.")
                return
            iid = sel[0]
            entry = meta_by_iid.get(iid)
            if not entry:
                return
            k, _, _, _, desc_text, _ = entry
            desc_lbl.config(text=desc_text)

            mat = TieUpWeaveLibrary.build_tieup(k, self.shafts, self.treadles)
            pad = 12
            avail_w = 190 - 2 * pad
            avail_h = 190 - 2 * pad
            cs = max(6, min(avail_w // max(1, self.treadles), avail_h // max(1, self.shafts), 28))
            gw = cs * self.treadles
            gh = cs * self.shafts
            ox = (190 - gw) // 2
            oy = (190 - gh) // 2

            for s in range(self.shafts):
                row_idx = self.shafts - 1 - s
                for t in range(self.treadles):
                    x1 = ox + t * cs
                    y1 = oy + row_idx * cs
                    fill = "#00695C" if mat[s][t] == 1 else "#FFFFFF"
                    prev_canvas.create_rectangle(x1, y1, x1 + cs, y1 + cs, fill=fill, outline="#546E7A")

        def apply_selected():
            sel = tree.selection()
            if not sel:
                return
            entry = meta_by_iid.get(sel[0])
            if not entry:
                return
            k = entry[0]
            self.apply_tieup_pattern(k, sync_treadling=sync_trd_var.get())
            win.destroy()

        cat_combo.bind("<<ComboboxSelected>>", populate_list)
        tree.bind("<<TreeviewSelect>>", on_select_row)
        tree.bind("<Double-1>", lambda _e: apply_selected())

        def add_new_pattern():
            def _on_add(n_ar, n_en, cat, dsc, mat):
                new_k = TieUpWeaveLibrary.add_custom_pattern(n_ar, n_en, cat, dsc, mat)
                populate_list(select_key=new_k)
                messagebox.showinfo("تمت الإضافة", f"تمت إضافة التركيب ({n_ar}) إلى مكتبة Tie-Up.", parent=win)

            self._open_pattern_editor_dialog(
                win,
                "إضافة تركيب جديد إلى مكتبة Tie-Up",
                initial_meta={"category": "مخصص / معدّل (Custom / Edited)"},
                initial_matrix=[[0 for _ in range(self.treadles)] for _ in range(self.shafts)],
                on_saved=_on_add,
            )

        def edit_selected_pattern():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("تنبيه", "اختر تركيباً لتعديله.", parent=win)
                return
            info = meta_by_iid.get(sel[0])
            if not info:
                return
            k, n_ar, n_en, cat, dsc, kind = info
            cur_mat = TieUpWeaveLibrary.build_tieup(k, self.shafts, self.treadles)

            def _on_edit(u_ar, u_en, u_cat, u_dsc, mat):
                TieUpWeaveLibrary.edit_pattern(k, kind, u_ar, u_en, u_cat, u_dsc, mat)
                populate_list(select_key=k)
                messagebox.showinfo("تم التعديل", f"تم حفظ التعديلات على التركيب ({u_ar}).", parent=win)

            self._open_pattern_editor_dialog(
                win,
                f"تعديل التركيب: {n_ar}",
                initial_meta={"name_ar": n_ar, "name_en": n_en, "category": cat, "desc": dsc},
                initial_matrix=cur_mat,
                on_saved=_on_edit,
            )

        def delete_selected_pattern():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("تنبيه", "اختر تركيباً لحذفه.", parent=win)
                return
            info = meta_by_iid.get(sel[0])
            if not info:
                return
            k, n_ar, _, _, _, kind = info
            if messagebox.askyesno("تأكيد الحذف", f"هل تريد حذف التركيب ({n_ar}) من المكتبة؟", parent=win):
                TieUpWeaveLibrary.delete_pattern(k, kind)
                populate_list()

        def restore_builtins():
            if messagebox.askyesno("استعادة الافتراضي", "هل تريد استعادة جميع التراكيب المدمجة الافتراضية وحذف التعديلات عليها؟", parent=win):
                TieUpWeaveLibrary.restore_all_builtins()
                populate_list()

        btn_bar = tk.Frame(win, bg="#E0E0E0", pady=8, padx=12)
        btn_bar.pack(side=tk.BOTTOM, fill=tk.X)
        tk.Button(
            btn_bar, text="تطبيق على Tie-Up", command=apply_selected,
            bg="#00897B", fg="white", font=("Arial", 10, "bold"), padx=14, pady=4, cursor="hand2"
        ).pack(side=tk.RIGHT, padx=4)
        tk.Button(
            btn_bar, text="+ إضافة تركيب", command=add_new_pattern,
            bg="#1565C0", fg="white", font=("Arial", 9, "bold"), padx=10, pady=4, cursor="hand2"
        ).pack(side=tk.RIGHT, padx=4)
        tk.Button(
            btn_bar, text="تعديل المحدد", command=edit_selected_pattern,
            bg="#EF6C00", fg="white", font=("Arial", 9, "bold"), padx=10, pady=4, cursor="hand2"
        ).pack(side=tk.RIGHT, padx=4)
        tk.Button(
            btn_bar, text="حذف المحدد", command=delete_selected_pattern,
            bg="#C62828", fg="white", font=("Arial", 9, "bold"), padx=10, pady=4, cursor="hand2"
        ).pack(side=tk.RIGHT, padx=4)
        tk.Button(
            btn_bar, text="استعادة الافتراضي", command=restore_builtins,
            bg="#546E7A", fg="white", font=("Arial", 9, "bold"), padx=9, pady=4, cursor="hand2"
        ).pack(side=tk.LEFT, padx=4)
        tk.Button(
            btn_bar, text="إغلاق", command=win.destroy,
            bg="#757575", fg="white", font=("Arial", 9, "bold"), padx=10, pady=4, cursor="hand2"
        ).pack(side=tk.LEFT, padx=4)

        populate_list()


    def _refresh_tools_window_if_open(self):
        if hasattr(self, "_refresh_tools_ui") and callable(self._refresh_tools_ui):
            try:
                self._refresh_tools_ui()
            except Exception:
                pass

    def _transform_block(self, block, mode):
        """تطبيق طريقة التكرار على مصفوفة [rows][cols]: طردي، عكسي، فلب، انفرت."""
        if not block:
            return []
        if mode == "طردي":
            return [r[:] for r in block]
        if mode == "عكسي":
            return [list(reversed(r)) for r in reversed(block)]
        if mode == "فلب":
            return [r[:] for r in reversed(block)]
        if mode == "انفرت":
            return [[1 - v for v in r] for r in block]
        return [r[:] for r in block]

    def _transform_colors(self, cols_list, mode):
        if not cols_list:
            return []
        if mode in ("عكسي", "فلب"):
            return list(reversed(cols_list))
        return list(cols_list)

    def _add_or_repeat_selection(self, kind, is_remove=False):
        """إضافة/تكرار السيلكت أو إزالة/تفريغ السيلكت للسدى أو اللحمة حسب طريقة التكرار المحددة."""
        left, low, right, high = self._get_normalized_selection(kind)
        w_cnt = right - left + 1
        h_cnt = high - low + 1
        rep_mode = self.warp_repeat_mode if kind == "warp" else self.weft_repeat_mode

        self._push_history_snapshot(clear_redo=True)

        if kind == "warp":
            if is_remove:
                for x in range(left, right + 1):
                    for s in range(low, high + 1):
                        if 0 <= s < self.shafts and 0 <= x < self.warp_ends:
                            self.threading[s][x] = 0
                self.draw_all()
                self._push_history_snapshot(clear_redo=True)
                self._refresh_tools_window_if_open()
                return

            src_blk = [[self.threading[s][x] for x in range(left, right + 1)] for s in range(low, high + 1)]
            src_cols = self.warp_colors[left:right + 1]
            t_blk = self._transform_block(src_blk, rep_mode)
            t_cols = self._transform_colors(src_cols, rep_mode)

            # لصق في الموضع الحالي ثم تكراره أفقياً بطول التحديد إذا أمكن
            for repeat_step in range(2):
                start_x = left + repeat_step * w_cnt
                if start_x >= self.warp_ends:
                    break
                for dc in range(w_cnt):
                    tx = start_x + dc
                    if tx >= self.warp_ends:
                        break
                    if dc < len(t_cols):
                        self.warp_colors[tx] = t_cols[dc]
                    for dr in range(h_cnt):
                        ts = low + dr
                        if ts >= self.shafts:
                            break
                        val = t_blk[dr][dc]
                        if rep_mode != "انفرت":
                            for i in range(self.shafts):
                                self.threading[i][tx] = 0
                        self.threading[ts][tx] = val

            self.draw_all()
            self._push_history_snapshot(clear_redo=True)
            self._refresh_tools_window_if_open()
            return

        # kind == "weft"
        if is_remove:
            for y in range(low, high + 1):
                if 0 <= y < self.weft_picks:
                    if self.mode == "pegplan":
                        for s in range(left, right + 1):
                            if 0 <= s < self.shafts:
                                self.pegplan[s][y] = 0
                    else:
                        for t in range(self.treadles):
                            self.treadling[y][t] = 0
            self.draw_all()
            self._push_history_snapshot(clear_redo=True)
            self._refresh_tools_window_if_open()
            return

        src_cols = self.weft_colors[low:high + 1]
        t_cols = self._transform_colors(src_cols, rep_mode)

        if self.mode == "pegplan":
            src_blk = [[self.pegplan[s][y] for s in range(left, right + 1)] for y in range(low, high + 1)]
            t_blk = self._transform_block(src_blk, rep_mode)
            for repeat_step in range(2):
                start_y = low + repeat_step * h_cnt
                if start_y >= self.weft_picks:
                    break
                for dr in range(h_cnt):
                    ty = start_y + dr
                    if ty >= self.weft_picks:
                        break
                    if dr < len(t_cols):
                        self.weft_colors[ty] = t_cols[dr]
                    for dc in range(w_cnt):
                        ts = left + dc
                        if ts >= self.shafts:
                            break
                        self.pegplan[ts][ty] = t_blk[dr][dc]
        else:
            src_blk = [self.treadling[y][:] for y in range(low, high + 1)]
            t_blk = self._transform_block(src_blk, rep_mode)
            for repeat_step in range(2):
                start_y = low + repeat_step * h_cnt
                if start_y >= self.weft_picks:
                    break
                for dr in range(h_cnt):
                    ty = start_y + dr
                    if ty >= self.weft_picks:
                        break
                    if dr < len(t_cols):
                        self.weft_colors[ty] = t_cols[dr]
                    for t in range(min(self.treadles, len(t_blk[dr]))):
                        self.treadling[ty][t] = t_blk[dr][t]

        self.draw_all()
        self._push_history_snapshot(clear_redo=True)
        self._refresh_tools_window_if_open()

    def open_tools_window(self):
        """نافذة الأدوات: بالأعلى (القلم، السيلكت، الرسم العشوائي، إضافة، إزالة) وبالأسفل قسمان (السدى واللحمة)."""
        if self.tools_win is not None and self.tools_win.winfo_exists():
            self.tools_win.deiconify()
            self.tools_win.lift()
            self.tools_win.focus_force()
            self._refresh_tools_ui()
            return

        win = tk.Toplevel(self.root)
        self.tools_win = win
        win.title("نافذة الأدوات — السدى واللحمة")
        win.geometry("540x430")
        win.minsize(480, 390)
        win.configure(bg="#E2E8F0")
        win.transient(self.root)

        # شريط علوي أزرق ميتاليك
        hdr = tk.Frame(win, bg="#0F3D75", padx=10, pady=6)
        hdr.pack(side=tk.TOP, fill=tk.X)
        tk.Label(
            hdr, text="صندوق الأدوات وتكرار السيلكت (السدى / اللحمة)",
            bg="#0F3D75", fg="#FFFFFF", font=("Arial", 10, "bold")
        ).pack(side=tk.RIGHT)

        # القسم العلوي: القلم، السيلكت، الرسم العشوائي، إضافة، إزالة
        top_box = tk.LabelFrame(
            win, text=" الأدوات الأساسية ", bg="#F8FAFC", fg="#0F3D75",
            font=("Arial", 9, "bold"), padx=8, pady=8
        )
        top_box.pack(side=tk.TOP, fill=tk.X, padx=10, pady=(8, 4))

        tools_row = tk.Frame(top_box, bg="#F8FAFC")
        tools_row.pack(fill=tk.X)

        def set_pen_mode():
            self.random_draw_active = False
            self.activate_pen_tool()
            self._refresh_tools_ui()

        def set_select_mode():
            self.random_draw_active = False
            target_kind = self.active_sel_tool if self.active_sel_tool in ("warp", "weft") else "warp"
            self.active_tool = target_kind
            self.active_sel_tool = target_kind
            self._clamp_selection_bounds(target_kind)
            self.refresh_selection_buttons()
            self.draw_all()
            self.refresh_followup_bar()
            self._refresh_tools_ui()

        def toggle_random_draw():
            self.random_draw_active = not getattr(self, "random_draw_active", False)
            if self.random_draw_active:
                self.active_tool = "pen"
                self.active_sel_tool = None
                self.dragging_sel_kind = None
                self.refresh_selection_buttons()
            self.draw_all()
            self.refresh_followup_bar()
            self._refresh_tools_ui()

        def on_add_clicked():
            target_kind = self.active_sel_tool if self.active_sel_tool in ("warp", "weft") else "warp"
            self._add_or_repeat_selection(target_kind, is_remove=False)

        def on_remove_clicked():
            target_kind = self.active_sel_tool if self.active_sel_tool in ("warp", "weft") else "warp"
            self._add_or_repeat_selection(target_kind, is_remove=True)

        btn_pen = tk.Button(
            tools_row, text="القلم", command=set_pen_mode,
            font=("Arial", 9, "bold"), bd=0, padx=9, pady=5, cursor="hand2"
        )
        btn_pen.pack(side=tk.RIGHT, padx=3)

        btn_sel = tk.Button(
            tools_row, text="السيلكت", command=set_select_mode,
            font=("Arial", 9, "bold"), bd=0, padx=9, pady=5, cursor="hand2"
        )
        btn_sel.pack(side=tk.RIGHT, padx=3)

        btn_rand = tk.Button(
            tools_row, text="رسم عشوائي", command=toggle_random_draw,
            font=("Arial", 9, "bold"), bd=0, padx=9, pady=5, cursor="hand2"
        )
        btn_rand.pack(side=tk.RIGHT, padx=3)

        btn_add = tk.Button(
            tools_row, text="+ إضافة", command=on_add_clicked,
            bg="#0D9488", fg="#FFFFFF", font=("Arial", 9, "bold"), bd=0, padx=9, pady=5, cursor="hand2"
        )
        btn_add.pack(side=tk.RIGHT, padx=3)

        btn_rem = tk.Button(
            tools_row, text="- إزالة", command=on_remove_clicked,
            bg="#DC2626", fg="#FFFFFF", font=("Arial", 9, "bold"), bd=0, padx=9, pady=5, cursor="hand2"
        )
        btn_rem.pack(side=tk.RIGHT, padx=3)

        # القسم السفلي: مقسّم إلى قسمين (الأول للسدى والثاني للحمة)
        bottom_split = tk.Frame(win, bg="#E2E8F0")
        bottom_split.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=10, pady=(4, 8))

        repeat_options = ["طردي", "عكسي", "فلب", "انفرت"]

        # القسم الأول: السدى
        warp_sec = tk.LabelFrame(
            bottom_split, text=" أولاً: السدى (Warp) ", bg="#EFF6FF", fg="#0F3D75",
            font=("Arial", 9, "bold"), padx=10, pady=8, highlightthickness=1, highlightbackground="#60A5FA"
        )
        warp_sec.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))

        w_start_lbl = tk.Label(warp_sec, text="", bg="#EFF6FF", fg="#0F172A", font=("Arial", 9, "bold"), anchor="e")
        w_start_lbl.pack(fill=tk.X, pady=2)
        w_end_lbl = tk.Label(warp_sec, text="", bg="#EFF6FF", fg="#0F172A", font=("Arial", 9, "bold"), anchor="e")
        w_end_lbl.pack(fill=tk.X, pady=2)
        w_diff_lbl = tk.Label(warp_sec, text="", bg="#DBEAFE", fg="#1D4ED8", font=("Arial", 9, "bold"), anchor="e", padx=6, pady=3)
        w_diff_lbl.pack(fill=tk.X, pady=4)

        tk.Label(warp_sec, text="طريقة تكرار السيلكت (السدى):", bg="#EFF6FF", fg="#0F3D75", font=("Arial", 8, "bold"), anchor="e").pack(fill=tk.X, pady=(6, 2))
        w_mode_var = tk.StringVar(value=self.warp_repeat_mode)
        w_combo = ttk.Combobox(warp_sec, textvariable=w_mode_var, values=repeat_options, state="readonly", font=("Arial", 9, "bold"), justify="center")
        w_combo.pack(fill=tk.X, pady=2)

        w_act_row = tk.Frame(warp_sec, bg="#EFF6FF")
        w_act_row.pack(fill=tk.X, pady=(8, 0))
        tk.Button(
            w_act_row, text="إضافة سدى", command=lambda: self._add_or_repeat_selection("warp", is_remove=False),
            bg="#0284C7", fg="#FFFFFF", font=("Arial", 8, "bold"), bd=0, padx=8, pady=4, cursor="hand2"
        ).pack(side=tk.RIGHT, padx=2)
        tk.Button(
            w_act_row, text="إزالة سدى", command=lambda: self._add_or_repeat_selection("warp", is_remove=True),
            bg="#E11D48", fg="#FFFFFF", font=("Arial", 8, "bold"), bd=0, padx=8, pady=4, cursor="hand2"
        ).pack(side=tk.LEFT, padx=2)

        # القسم الثاني: اللحمة
        weft_sec = tk.LabelFrame(
            bottom_split, text=" ثانياً: اللحمة (Weft) ", bg="#FFFBEB", fg="#92400E",
            font=("Arial", 9, "bold"), padx=10, pady=8, highlightthickness=1, highlightbackground="#F59E0B"
        )
        weft_sec.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5, 0))

        f_start_lbl = tk.Label(weft_sec, text="", bg="#FFFBEB", fg="#0F172A", font=("Arial", 9, "bold"), anchor="e")
        f_start_lbl.pack(fill=tk.X, pady=2)
        f_end_lbl = tk.Label(weft_sec, text="", bg="#FFFBEB", fg="#0F172A", font=("Arial", 9, "bold"), anchor="e")
        f_end_lbl.pack(fill=tk.X, pady=2)
        f_diff_lbl = tk.Label(weft_sec, text="", bg="#FEF3C7", fg="#B45309", font=("Arial", 9, "bold"), anchor="e", padx=6, pady=3)
        f_diff_lbl.pack(fill=tk.X, pady=4)

        tk.Label(weft_sec, text="طريقة تكرار السيلكت (اللحمة):", bg="#FFFBEB", fg="#92400E", font=("Arial", 8, "bold"), anchor="e").pack(fill=tk.X, pady=(6, 2))
        f_mode_var = tk.StringVar(value=self.weft_repeat_mode)
        f_combo = ttk.Combobox(weft_sec, textvariable=f_mode_var, values=repeat_options, state="readonly", font=("Arial", 9, "bold"), justify="center")
        f_combo.pack(fill=tk.X, pady=2)

        f_act_row = tk.Frame(weft_sec, bg="#FFFBEB")
        f_act_row.pack(fill=tk.X, pady=(8, 0))
        tk.Button(
            f_act_row, text="إضافة لحمة", command=lambda: self._add_or_repeat_selection("weft", is_remove=False),
            bg="#D97706", fg="#FFFFFF", font=("Arial", 8, "bold"), bd=0, padx=8, pady=4, cursor="hand2"
        ).pack(side=tk.RIGHT, padx=2)
        tk.Button(
            f_act_row, text="إزالة لحمة", command=lambda: self._add_or_repeat_selection("weft", is_remove=True),
            bg="#DC2626", fg="#FFFFFF", font=("Arial", 8, "bold"), bd=0, padx=8, pady=4, cursor="hand2"
        ).pack(side=tk.LEFT, padx=2)

        def on_w_mode_change(*_):
            self.warp_repeat_mode = w_mode_var.get()

        def on_f_mode_change(*_):
            self.weft_repeat_mode = f_mode_var.get()

        w_mode_var.trace_add("write", on_w_mode_change)
        f_mode_var.trace_add("write", on_f_mode_change)

        def refresh_ui():
            if not win.winfo_exists():
                return
            is_rand = getattr(self, "random_draw_active", False)
            is_pen = (self.active_tool == "pen" and not is_rand)
            is_sel = (self.active_tool in ("warp", "weft"))

            btn_pen.config(
                bg="#10B981" if is_pen else "#E2E8F0",
                fg="#052E16" if is_pen else "#0F172A"
            )
            btn_sel.config(
                bg="#2563EB" if is_sel else "#E2E8F0",
                fg="#FFFFFF" if is_sel else "#0F172A"
            )
            btn_rand.config(
                bg="#8B5CF6" if is_rand else "#E2E8F0",
                fg="#FFFFFF" if is_rand else "#0F172A"
            )

            w_left, w_low, w_right, w_high = self._get_normalized_selection("warp")
            w_start_lbl.config(text=f"نقطة البداية: ({w_left + 1}, {w_low + 1})")
            w_end_lbl.config(text=f"نقطة النهاية: ({w_right + 1}, {w_high + 1})")
            w_diff_lbl.config(text=f"الفارق: ΔX = {w_right - w_left + 1} ، ΔY = {w_high - w_low + 1}")

            f_left, f_low, f_right, f_high = self._get_normalized_selection("weft")
            f_start_lbl.config(text=f"نقطة البداية: ({f_left + 1}, {f_low + 1})")
            f_end_lbl.config(text=f"نقطة النهاية: ({f_right + 1}, {f_high + 1})")
            f_diff_lbl.config(text=f"الفارق: ΔX = {f_right - f_left + 1} ، ΔY = {f_high - f_low + 1}")

        self._refresh_tools_ui = refresh_ui
        refresh_ui()


    def _refresh_mini_sample_window_if_open(self):
        if hasattr(self, "_refresh_mini_sample_ui") and callable(self._refresh_mini_sample_ui):
            try:
                self._refresh_mini_sample_ui()
            except Exception:
                pass

    def open_mini_sample_window(self):
        """نافذة صغيرة مباشرة تعرض صورة عينة القماش وتتحدث لحظياً مع أي تعديل في الرسم أو الألوان."""
        if self.mini_sample_win is not None and self.mini_sample_win.winfo_exists():
            self.mini_sample_win.deiconify()
            self.mini_sample_win.lift()
            self.mini_sample_win.focus_force()
            self._refresh_mini_sample_window_if_open()
            return

        win = tk.Toplevel(self.root)
        self.mini_sample_win = win
        win.title("عينة القماش المباشرة")
        win.geometry("310x350")
        win.minsize(230, 250)
        win.configure(bg="#1E293B")
        win.transient(self.root)

        hdr = tk.Frame(win, bg="#0F3D75", padx=8, pady=4)
        hdr.pack(side=tk.TOP, fill=tk.X)
        tk.Label(
            hdr, text="صورة عينة القماش المباشرة",
            bg="#0F3D75", fg="#FFFFFF", font=("Arial", 9, "bold")
        ).pack(side=tk.RIGHT)

        ctrl = tk.Frame(win, bg="#334155", padx=6, pady=4)
        ctrl.pack(side=tk.TOP, fill=tk.X)

        tk.Label(ctrl, text="تكرار:", bg="#334155", fg="#E2E8F0", font=("Arial", 8, "bold")).pack(side=tk.RIGHT)
        rep_var = tk.IntVar(value=2)
        rep_spin = tk.Spinbox(ctrl, from_=1, to=8, textvariable=rep_var, width=3, font=("Segoe UI", 8, "bold"), justify="center")
        rep_spin.pack(side=tk.RIGHT, padx=(2, 8))

        tk.Label(ctrl, text="حجم الخيط:", bg="#334155", fg="#E2E8F0", font=("Arial", 8, "bold")).pack(side=tk.RIGHT)
        cell_var = tk.IntVar(value=6)
        cell_spin = tk.Spinbox(ctrl, from_=3, to=16, textvariable=cell_var, width=3, font=("Segoe UI", 8, "bold"), justify="center")
        cell_spin.pack(side=tk.RIGHT, padx=2)

        m_canvas = tk.Canvas(win, bg="#0F172A", highlightthickness=1, highlightbackground="#475569")
        m_canvas.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        status_lbl = tk.Label(win, text="", bg="#0F172A", fg="#7DD3FC", font=("Arial", 8, "bold"), pady=3)
        status_lbl.pack(side=tk.BOTTOM, fill=tk.X)

        def render_mini(*_):
            if not win.winfo_exists():
                return
            m_canvas.delete("all")
            try:
                reps = max(1, min(8, int(rep_var.get() or 2)))
            except Exception:
                reps = 2
            try:
                cs = max(3, min(16, int(cell_var.get() or 6)))
            except Exception:
                cs = 6

            base_w = min(self.warp_ends, 48)
            base_h = min(self.weft_picks, 48)
            tot_w = base_w * reps
            tot_h = base_h * reps

            cw_px = max(120, m_canvas.winfo_width() or 280)
            ch_px = max(120, m_canvas.winfo_height() or 230)
            grid_w = tot_w * cs
            grid_h = tot_h * cs
            ox = max(8, (cw_px - grid_w) // 2)
            oy = max(8, (ch_px - grid_h) // 2)

            m_canvas.create_rectangle(ox, oy, ox + grid_w, oy + grid_h, fill="#111827", outline="#38BDF8", width=1)

            grid_up, base_lifts = self._build_lift_lookup(base_w, base_h)
            mini_img = self._render_fast_fabric_photo(tot_w, tot_h, cs, base_w, base_h, grid_up, add_shading=(cs >= 5))
            win._mini_img_ref = mini_img
            m_canvas.create_image(ox, oy, anchor="nw", image=mini_img)

            base_cells = max(1, base_w * base_h)
            warp_pct = (base_lifts / base_cells) * 100.0
            status_lbl.config(text=f"عوم السدى: {warp_pct:.1f}%  |  اللحمة: {100.0 - warp_pct:.1f}%")

        self._refresh_mini_sample_ui = render_mini
        rep_var.trace_add("write", render_mini)
        cell_var.trace_add("write", render_mini)
        m_canvas.bind("<Configure>", lambda _e: render_mini())
        render_mini()




    def open_garment_and_upholstery_window(self):
        """استوديو القمصان والملابس والمفروشات ثلاثي الأبعاد مع ضبط زاوية الرؤية."""
        win = tk.Toplevel(self.root)
        win.title("Engineer Morsy — استوديو القمصان والملابس والمفروشات 3D")
        win.geometry("1240x800")
        win.minsize(1020, 660)
        win.configure(bg="#0B192C")
        win.transient(self.root)

        app_dir = os.path.dirname(os.path.abspath(__file__))
        garment_dir = os.path.join(app_dir, "assets", "garments")
        mannequin_dir = os.path.join(app_dir, "assets", "mannequins")
        upholstery_dir = os.path.join(app_dir, "assets", "upholstery")

        category_models = {
            "قمصان وملابس": {
                "قميص كلاسيكي ثلاثي الأبعاد": os.path.join(garment_dir, "classic-shirt.glb"),
                "مانيكان عرض نسائي كامل": os.path.join(mannequin_dir, "store-display-mannequin.glb"),
                "مجسم جسم نسائي كامل": os.path.join(mannequin_dir, "female-base-mesh-base_female.glb"),
                "مانيكان الجزء العلوي": os.path.join(mannequin_dir, "torso-mannequin.glb"),
            },
            "مفروشات وستائر": {
                "أريكة مودرن (كنبة مفروشات)": os.path.join(upholstery_dir, "modern-sofa.glb"),
                "كرسي استرخاء مبطن": os.path.join(upholstery_dir, "lounge-armchair.glb"),
                "ستارة طيات نسيجية": os.path.join(upholstery_dir, "pleated-curtain.glb"),
            },
        }

        header = tk.Frame(win, bg="#0F3D75", padx=18, pady=12)
        header.pack(fill=tk.X)
        tk.Label(header, text="استوديو القمصان والملابس والمفروشات ثلاثي الأبعاد", bg="#0F3D75", fg="white",
                 font=("Arial", 15, "bold")).pack(side=tk.RIGHT)
        tk.Label(header, text="3D SHIRT, GARMENT & UPHOLSTERY STUDIO", bg="#0F3D75", fg="#BFDBFE",
                 font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)

        body = tk.Frame(win, bg="#0B192C", padx=12, pady=12)
        body.pack(fill=tk.BOTH, expand=True)
        panel = tk.Frame(body, bg="#F8FAFC", width=360, padx=14, pady=12,
                         highlightbackground="#60A5FA", highlightthickness=1)
        panel.pack(side=tk.RIGHT, fill=tk.Y, padx=(12, 0))
        panel.pack_propagate(False)
        viewport = tk.Frame(body, bg="#111F33", highlightbackground="#2563EB", highlightthickness=1)
        viewport.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tk.Label(panel, text="مكتبة القمصان والمفروشات", bg="#F8FAFC", fg="#0F3D75",
                 font=("Arial", 12, "bold"), anchor="e").pack(fill=tk.X, pady=(0, 8))
        model_path = tk.StringVar(value="")
        selected_category = tk.StringVar(value="قمصان وملابس")
        selected_model = tk.StringVar(value="")
        tile_repeat = tk.DoubleVar(value=6.0)
        garment_mode = tk.StringVar(value="تلبيس كامل للمجسم")
        auto_turntable = tk.BooleanVar(value=False)
        lighting_preset = tk.StringVar(value="إضاءة استوديو متوازنة")
        cam_angle = tk.StringVar(value="أمامي (0°)")
        cam_elevation = tk.DoubleVar(value=6.0)

        def section(title):
            box = tk.LabelFrame(panel, text=title, bg="#F8FAFC", fg="#0F3D75",
                                font=("Arial", 10, "bold"), padx=9, pady=8)
            box.pack(fill=tk.X, pady=(0, 8))
            return box

        model_box = section("1. اختر القسم والمجسم (قميص / مانيكان / مفروشات)")
        tk.Label(model_box, text="القسم:", bg="#F8FAFC",
                 fg="#334155", font=("Arial", 9, "bold"), anchor="e").pack(fill=tk.X)
        cat_combo = ttk.Combobox(model_box, textvariable=selected_category,
                                 values=list(category_models.keys()), state="readonly",
                                 justify="right", font=("Arial", 9))
        cat_combo.pack(fill=tk.X, pady=(2, 6))

        tk.Label(model_box, text="المجسم الجاهز:", bg="#F8FAFC",
                 fg="#334155", font=("Arial", 9, "bold"), anchor="e").pack(fill=tk.X)
        model_combo = ttk.Combobox(model_box, textvariable=selected_model,
                                   values=[], state="readonly",
                                   justify="right", font=("Arial", 10))
        model_combo.pack(fill=tk.X, pady=(2, 6))

        model_info = tk.Label(model_box, text="", bg="#F8FAFC", fg="#047857",
                              font=("Arial", 9), anchor="e", justify="right", wraplength=310)
        model_info.pack(fill=tk.X, pady=(0, 6))

        def update_model_choice(_event=None):
            name = selected_model.get()
            cat_dict = category_models.get(selected_category.get(), {})
            path = cat_dict.get(name, "")
            if path and os.path.isfile(path):
                model_path.set(os.path.abspath(path))
                model_info.config(text="جاهز للعرض: " + name, fg="#047857")
            else:
                model_path.set("")
                model_info.config(text="ملف المجسم غير موجود: " + name, fg="#B91C1C")

        def on_category_change(_event=None):
            cat_dict = category_models.get(selected_category.get(), {})
            names = list(cat_dict.keys())
            model_combo["values"] = names
            if names:
                selected_model.set(names[0])
            tile_repeat.set(4.0 if selected_category.get() == "مفروشات وستائر" else 6.0)
            update_model_choice()

        cat_combo.bind("<<ComboboxSelected>>", on_category_change)
        model_combo.bind("<<ComboboxSelected>>", update_model_choice)
        on_category_change()

        def choose_model():
            path = filedialog.askopenfilename(parent=win, title="اختر مجسم قميص أو ملابس أو مفروشات 3D",
                filetypes=[("GLB / GLTF models", "*.glb *.gltf"), ("Panda models", "*.egg *.bam"),
                           ("All files", "*.*")])
            if path:
                model_path.set(os.path.abspath(path))
                model_info.config(text="مجسم خارجي: " + os.path.basename(path), fg="#047857")

        tk.Button(model_box, text="تحميل مجسم خارجي إضافي...", command=choose_model,
                  bg="#0F3D75", fg="white", bd=0, padx=8, pady=6,
                  font=("Arial", 9, "bold")).pack(fill=tk.X)

        view_box = section("2. زاوية الرؤية والتلبيس")
        tk.Label(view_box, text="زاوية الرؤية الأفقية:", bg="#F8FAFC",
                 fg="#334155", font=("Arial", 9, "bold"), anchor="e").pack(fill=tk.X)
        angle_combo = ttk.Combobox(
            view_box, textvariable=cam_angle,
            values=["أمامي (0°)", "مائل يمين (35°)", "جانبي أيمن (90°)", "خلفي (180°)", "جانبي أيسر (-90°)"],
            state="readonly", justify="right", font=("Arial", 9)
        )
        angle_combo.pack(fill=tk.X, pady=(2, 6))

        tk.Label(view_box, text="ميل الرؤية الرأسي (درجة):", bg="#F8FAFC",
                 fg="#334155", font=("Arial", 9, "bold"), anchor="e").pack(fill=tk.X)
        tk.Scale(view_box, from_=-20.0, to=25.0, resolution=1.0, orient=tk.HORIZONTAL,
                 variable=cam_elevation, bg="#F8FAFC", fg="#0F3D75", highlightthickness=0).pack(fill=tk.X, pady=(0, 6))

        tk.Label(view_box, text="أسلوب التلبيس والإضاءة:", bg="#F8FAFC",
                 fg="#334155", font=("Arial", 9, "bold"), anchor="e").pack(fill=tk.X)
        mode_combo = ttk.Combobox(
            view_box, textvariable=garment_mode,
            values=["تلبيس كامل للمجسم", "رداء / فستان على الجزء الرئيسي", "نقشة نسيجية دقيقة (تكرار عالٍ)"],
            state="readonly", justify="right", font=("Arial", 9)
        )
        mode_combo.pack(fill=tk.X, pady=(2, 6))

        light_combo = ttk.Combobox(
            view_box, textvariable=lighting_preset,
            values=["إضاءة استوديو متوازنة", "إضاءة عرض أزياء ساطعة", "إضاءة ناعمة لإبراز الثنايا"],
            state="readonly", justify="right", font=("Arial", 9)
        )
        light_combo.pack(fill=tk.X, pady=(0, 6))

        tk.Label(view_box, text="كثافة تكرار النقشة على القماش:", bg="#F8FAFC",
                 fg="#334155", font=("Arial", 9, "bold"), anchor="e").pack(fill=tk.X)
        tk.Scale(view_box, from_=2.0, to=20.0, resolution=0.5, orient=tk.HORIZONTAL,
                 variable=tile_repeat, bg="#F8FAFC", fg="#0F3D75", highlightthickness=0).pack(fill=tk.X, pady=(0, 4))

        tk.Checkbutton(view_box, text="دوران تلقائي (Space للتبديل)",
                       variable=auto_turntable, bg="#F8FAFC", fg="#0F3D75",
                       font=("Arial", 8, "bold"), anchor="e", justify="right").pack(fill=tk.X)

        action_box = section("3. تشغيل وأدوات العرض")
        tk.Label(action_box,
                 text="ماوس: سحب للدوران + عجلة للتكبير\nمفاتيح: الأسهم للدوران، +/- للتكبير، Space للدوران، R للضبط، Esc للإغلاق",
                 bg="#F8FAFC", fg="#334155", font=("Arial", 8), justify="right", anchor="e").pack(fill=tk.X)

        def _build_weave_texture_fast():
            w_cells = min(max(1, int(getattr(self, "warp_ends", 24) or 24)), 64)
            h_cells = min(max(1, int(getattr(self, "weft_picks", 24) or 24)), 64)
            grid_up, _ = self._build_lift_lookup(w_cells, h_cells)
            tk_fab = self._render_fast_fabric_photo(
                w_cells, h_cells, 4, w_cells, h_cells, grid_up, add_shading=False
            )
            fd, out_ppm = tempfile.mkstemp(prefix="morsy_fast_weave_", suffix=".ppm")
            os.close(fd)
            tk_fab.write(out_ppm, format="ppm")
            return os.path.abspath(out_ppm)

        def _has_panda3d():
            try:
                import panda3d.core  # noqa: F401
                return True
            except Exception:
                return False

        def _parse_heading_deg(txt):
            for deg in ("180", "-90", "90", "35", "0"):
                if f"({deg}°)" in txt:
                    return deg
            return "0"

        def open_new_viewer():
            try:
                import struct
                py_bits = struct.calcsize("P") * 8
                py_ver = sys.version_info

                if not _has_panda3d():
                    if py_bits == 32 and (py_ver.major, py_ver.minor) != (3, 8):
                        messagebox.showwarning(
                            "إصدار Python غير مناسب",
                            "على Windows 7 32-bit يلزم Python 3.8 (32-bit).\n\n"
                            "الإصدار الحالي: {}.{}.{}\nالمسار المستخدم: {}".format(
                                py_ver.major, py_ver.minor, py_ver.micro, sys.executable
                            ), parent=win)
                        return
                    if not messagebox.askyesno(
                        "تثبيت محرك 3D",
                        "محرك Panda3D غير مثبت داخل نسخة Python التي تشغّل البرنامج.\n\n"
                        "هل تريد تثبيته الآن في نفس النسخة؟\n"
                        "يلزم اتصال بالإنترنت لمرة واحدة.", parent=win):
                        return
                    try:
                        pkgs = ["panda3d==1.10.13", "Pillow==10.4.0"] if py_bits == 32 else ["panda3d>=1.10.14", "Pillow>=9.0"]
                        subprocess.check_call([sys.executable, "-m", "pip", "install", "--disable-pip-version-check"] + pkgs)
                    except Exception:
                        pass

                chosen_model = os.path.abspath(model_path.get().strip()) if model_path.get() else ""
                if not chosen_model or not os.path.isfile(chosen_model):
                    messagebox.showwarning(
                        "المجسم غير متاح",
                        "اختر مجسماً موجوداً من المكتبة أو حمّل ملفاً خارجياً.",
                        parent=win
                    )
                    return

                status.config(text="جاري تجهيز الخامة وتشغيل العارض...", fg="#047857")
                win.update_idletasks()

                tex_path = _build_weave_texture_fast()
                viewer = os.path.abspath(os.path.join(app_dir, "panda3d_mannequin.py"))
                if not os.path.isfile(viewer):
                    raise FileNotFoundError("ملف عارض 3D غير موجود: " + viewer)

                repeat_val = str(max(1.0, float(tile_repeat.get() or 6.0)))
                mode_tag = "dress" if "فستان" in garment_mode.get() else ("fine" if "دقيقة" in garment_mode.get() else "full")
                turntable_flag = "1" if auto_turntable.get() else "0"
                l_txt = lighting_preset.get()
                light_tag = "bright" if "ساطعة" in l_txt else ("soft" if "ناعمة" in l_txt else "studio")
                heading_val = _parse_heading_deg(cam_angle.get())
                pitch_val = str(float(cam_elevation.get()))

                log_path = os.path.abspath(os.path.join(app_dir, "3D_error.log"))
                env = os.environ.copy()
                env["PYTHONPATH"] = app_dir + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")

                with open(log_path, "a", encoding="utf-8") as log_file:
                    log_file.write("\n===== طلب تشغيل سريع (قميص + زاوية رؤية) =====\n")
                    log_file.flush()
                    proc = subprocess.Popen(
                        [sys.executable, "-u", viewer, chosen_model, tex_path, repeat_val,
                         mode_tag, turntable_flag, light_tag, heading_val, pitch_val],
                        cwd=app_dir,
                        env=env,
                        stdout=log_file,
                        stderr=subprocess.STDOUT,
                        close_fds=False
                    )

                def _check_early_exit():
                    ret = proc.poll()
                    if ret is not None and ret != 0:
                        status.config(text="توقف العارض. راجع 3D_error.log للتفاصيل.", fg="#B91C1C")
                        messagebox.showerror(
                            "توقف عارض المانيكان",
                            "أغلق محرك العرض برمز خروج {}. راجع ملف السجل:\n{}".format(ret, log_path),
                            parent=win
                        )
                    else:
                        status.config(
                            text="تم تشغيل العرض ثلاثي الأبعاد بنجاح (PID: {}).".format(proc.pid),
                            fg="#047857"
                        )

                win.after(450, _check_early_exit)
            except Exception as exc:
                messagebox.showerror("تعذر فتح العرض ثلاثي الأبعاد", str(exc), parent=win)

        tk.Button(action_box, text="عرض المجسم المحدد ثلاثي الأبعاد", command=open_new_viewer,
                  bg="#059669", fg="white", bd=0, padx=8, pady=10,
                  font=("Arial", 10, "bold")).pack(fill=tk.X, pady=(8, 0))

        tk.Label(viewport, text="3D VIEWPORT — SHIRT & VIEW ANGLE", bg="#111F33", fg="#93C5FD",
                 font=("Segoe UI", 11, "bold")).pack(anchor="ne", padx=14, pady=(12, 4))
        viewport_area = tk.Frame(viewport, bg="#172B45")
        viewport_area.pack(fill=tk.BOTH, expand=True, padx=14, pady=(4, 14))
        tk.Label(viewport_area, text="عرض القمصان والملابس والمفروشات ثلاثي الأبعاد", bg="#172B45", fg="#F8FAFC",
                 font=("Arial", 17, "bold")).pack(pady=(92, 12))
        tk.Label(viewport_area,
                 text="تمت إضافة مجسم «قميص كلاسيكي ثلاثي الأبعاد» وخيارات تعديل زاوية الرؤية الأفقية والراسية.\nاختر المجسم والزاوية واضغط «عرض المجسم المحدد ثلاثي الأبعاد».",
                 bg="#172B45", fg="#CBD5E1", font=("Arial", 11), justify="center").pack()
        status = tk.Label(win, text="جاهز لعرض القمصان وضبط زاوية الرؤية.",
                          bg="#09274C", fg="#BAE6FD", font=("Arial", 9, "bold"), pady=7)
        status.pack(side=tk.BOTTOM, fill=tk.X)

    def show_spec_sheet(self):
        sample_w = min(self.warp_ends, self.MAX_DRAW_WARP_CELLS)
        sample_h = min(self.weft_picks, self.MAX_DRAW_WEFT_CELLS)
        warp_lifts = sum(
            1 for y in range(sample_h) for x in range(sample_w) if self.is_warp_up(x, y)
        )
        total_cells = sample_w * sample_h
        warp_pct = (warp_lifts / total_cells * 100) if total_cells else 0
        weft_pct = 100.0 - warp_pct

        info = (
            f"Mode: {self.mode.upper()}\n"
            f"Shafts: {self.shafts} | Treadles: {self.treadles}\n"
            f"Total Warp Ends: {self.warp_ends:,} | Total Weft Picks: {self.weft_picks:,}\n"
            f"Warp Float Ratio: {warp_pct:.1f}%\n"
            f"Weft Float Ratio: {weft_pct:.1f}%"
        )
        messagebox.showinfo("بطاقة المواصفات الفنية", info)


if __name__ == "__main__":
    root = tk.Tk()
    app = WeavingDesignerApp(root)
    root.mainloop()
