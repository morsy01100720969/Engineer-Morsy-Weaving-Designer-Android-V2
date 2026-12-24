"""
مكتبة التراكيب النسجية القابلة للتعديل والإضافة والحذف لرباط الدوس (Tie-Up Library)
تدعم:
1) التراكيب المدمجة المولّدة ديناميكياً لأي عدد من الإطارات (shafts) والدواسات (treadles).
2) حفظ التراكيب المضافة أو المعدلة في ملف JSON خارجي (custom_tieup_library.json) مع إمكانية استعادة/حذف التراكيب المخصصة.
"""
import json
import os


class TieUpWeaveLibrary:
    """مكتبة شاملة وقابلة للتعديل والإضافة والحذف لرباط الدوس (Tie-Up)."""

    DEFAULT_CUSTOM_FILE = "custom_tieup_library.json"

    CATEGORIES = [
        "الكل",
        "سادة (Plain)",
        "مبرد (Twill)",
        "أطلس (Satin)",
        "هندسي / معينات (Diamond & Herringbone)",
        "متقاطع / سلة / هوني كومب (Basket & Honeycomb)",
        "مخصص / معدّل (Custom / Edited)",
    ]

    @staticmethod
    def _empty_tieup(shafts, treadles):
        return [[0 for _ in range(treadles)] for _ in range(shafts)]

    @classmethod
    def get_builtin_catalog(cls):
        """إرجاع قائمة التراكيب المدمجة (المفتاح، الاسم العربي، الاسم الإنجليزي، التصنيف، الوصف)."""
        return [
            ("plain_1_1", "سادة 1/1 (Plain Weave)", "Plain 1/1", "سادة (Plain)",
             "أبسط تركيب نسجي وأكثره تماسكاً؛ الإطارات الفردية على دواسة والزوجية على أخرى."),
            ("warp_rib_2_2", "ريب سدى 2/2 (Warp Rib)", "Warp Rib 2/2", "سادة (Plain)",
             "تضليع عرضي ناتج عن رفع مجموعتين متبادلتين من الإطارات."),
            ("weft_rib_2_2", "ريب لحمة 2/2 (Weft Rib)", "Weft Rib 2/2", "سادة (Plain)",
             "تضليع طولي عبر تكرار الدوس على كل مجموعة من الإطارات."),
            ("twill_2_1_z", "مبرد 2/1 اتجاه Z", "Twill 2/1 (Z)", "مبرد (Twill)",
             "مبرد خفيف ثلاثي؛ كل حدفة ترفع إطارين متجاورين مع إزاحة مائلة لليمين."),
            ("twill_2_1_s", "مبرد 2/1 اتجاه S", "Twill 2/1 (S)", "مبرد (Twill)",
             "مبرد خفيف ثلاثي بزاوية ميل معاكسة (اتجاه S)."),
            ("twill_2_2_z", "مبرد 2/2 اتجاه Z (متوازن)", "Twill 2/2 (Z)", "مبرد (Twill)",
             "مبرد رباعي متوازن كلاسيكي؛ رفع إطارين متجاورين ثم خفض إطارين."),
            ("twill_2_2_s", "مبرد 2/2 اتجاه S (متوازن)", "Twill 2/2 (S)", "مبرد (Twill)",
             "مبرد رباعي متوازن بزاوية ميل S."),
            ("twill_3_1_z", "مبرد 3/1 سدى بارز (Z)", "Twill 3/1 Warp-Faced", "مبرد (Twill)",
             "مبرد يبرز فيه السدى على الوجه العلوي بنسبة رفع 75%."),
            ("twill_1_3_z", "مبرد 1/3 لحمة بارز (Z)", "Twill 1/3 Weft-Faced", "مبرد (Twill)",
             "مبرد يبرز فيه اللحمة على الوجه العلوي بنعومة وانسيابية عالية."),
            ("steep_twill_2_1", "مبرد حاد الزاوية (Steep Twill)", "Steep Twill", "مبرد (Twill)",
             "مبرد ذو زاوية ميل حادة مناسبة للخامات السميكة والجاكيتات."),
            ("broken_twill", "مبرد متقطع (Broken Twill)", "Broken Twill", "مبرد (Twill)",
             "مبرد تتكسر فيه خطوط المائلة بانتظام لإعطاء ملمس حيوي."),
            ("satin_5_warp", "أطلس سدى خماسي (5-End Warp Satin)", "5-Shaft Warp Satin", "أطلس (Satin)",
             "سطح ناعم لامع يهيمن عليه السدى بخطوة إزاحة متباعدة."),
            ("satin_5_weft", "أطلس لحمة خماسي (5-End Weft Satin)", "5-Shaft Weft Satin", "أطلس (Satin)",
             "أطلس يبرز فيه خيط اللحمة بملمس حريري ناعم."),
            ("satin_8_warp", "أطلس سدى ثماني (8-End Warp Satin)", "8-Shaft Warp Satin", "أطلس (Satin)",
             "أطلس ثماني ذو عوم أطول ولمعان مرتفع للأقمشة الفاخرة."),
            ("herringbone_2_2", "سمكة / متعرج 2/2 (Herringbone)", "Herringbone 2/2",
             "هندسي / معينات (Diamond & Herringbone)",
             "تبديل اتجاه الميل (Z ثم S) لتكوين نمط حرف V / عظمة السمكة."),
            ("diamond_twill", "معين مبرد (Diamond Twill)", "Diamond Twill",
             "هندسي / معينات (Diamond & Herringbone)",
             "تشكيل معينات هندسية متناظرة عبر عكس الاتجاه طولياً وعرضياً."),
            ("basket_2_2", "سلة 2/2 (Basket / Panama 2x2)", "Basket 2/2",
             "متقاطع / سلة / هوني كومب (Basket & Honeycomb)",
             "تجميع كل إطارين معاً في السدى واللحمة لإنتاج مظهر سلة متشابك."),
            ("honeycomb_4", "خلية نحل (Honeycomb)", "Honeycomb Weave",
             "متقاطع / سلة / هوني كومب (Basket & Honeycomb)",
             "تركيب بارز يشكّل خلايا غائرة ومرتفعة تعطي سماكة وامتصاصاً جيداً."),
        ]

    @classmethod
    def load_custom_store(cls, store_path=None):
        """تحميل ملف التراكيب المخصصة والمعدّلة والمحذوفة."""
        path = store_path or cls.DEFAULT_CUSTOM_FILE
        default_data = {
            "custom_items": {},      # key -> dict(name_ar, name_en, category, desc, matrix)
            "overrides": {},         # builtin_key -> dict(name_ar, name_en, category, desc, matrix)
            "deleted_builtins": [],  # list of builtin_key removed by user
        }
        if not os.path.exists(path):
            return default_data
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return default_data
            data.setdefault("custom_items", {})
            data.setdefault("overrides", {})
            data.setdefault("deleted_builtins", [])
            return data
        except Exception:
            return default_data

    @classmethod
    def save_custom_store(cls, data, store_path=None):
        """حفظ ملف التراكيب المخصصة والمعدّلة والمحذوفة."""
        path = store_path or cls.DEFAULT_CUSTOM_FILE
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    @classmethod
    def get_catalog(cls, store_path=None):
        """إرجاع الكتالوج الكامل الفعلي بعد تطبيق التعديلات والإضافات والحذف."""
        store = cls.load_custom_store(store_path)
        deleted = set(store.get("deleted_builtins", []))
        overrides = store.get("overrides", {})
        custom_items = store.get("custom_items", {})

        items = []
        for k, n_ar, n_en, cat, desc in cls.get_builtin_catalog():
            if k in deleted:
                continue
            if k in overrides:
                ov = overrides[k]
                items.append((
                    k,
                    ov.get("name_ar", n_ar),
                    ov.get("name_en", n_en),
                    ov.get("category", cat),
                    ov.get("desc", desc),
                    "override",
                ))
            else:
                items.append((k, n_ar, n_en, cat, desc, "builtin"))

        for k, c_item in custom_items.items():
            items.append((
                k,
                c_item.get("name_ar", k),
                c_item.get("name_en", k),
                c_item.get("category", "مخصص / معدّل (Custom / Edited)"),
                c_item.get("desc", "تركيب مضاف يدوياً إلى المكتبة."),
                "custom",
            ))
        return items

    @staticmethod
    def _resize_matrix(raw_mat, shafts, treadles):
        """ملاءمة مصفوفة محفوظة مع أبعاد الإطارات والدواسات الحالية."""
        res = [[0 for _ in range(treadles)] for _ in range(shafts)]
        if not isinstance(raw_mat, list):
            return res
        for s in range(min(shafts, len(raw_mat))):
            row = raw_mat[s]
            if not isinstance(row, list):
                continue
            for t in range(min(treadles, len(row))):
                res[s][t] = 1 if row[t] else 0
        return res

    @staticmethod
    def _find_coprime_step(n):
        if n <= 4:
            return 2 if n == 3 else 1
        for candidate in [3, 2, 5, 7]:
            if candidate < n:
                a, b = n, candidate
                while b:
                    a, b = b, a % b
                if a == 1:
                    return candidate
        return 2

    @classmethod
    def build_tieup(cls, key, shafts, treadles, store_path=None):
        """بناء مصفوفة tieup[s][t] بمقاس (shafts x treadles) للتركيب المطلوب."""
        shafts = max(2, int(shafts))
        treadles = max(2, int(treadles))
        store = cls.load_custom_store(store_path)
        overrides = store.get("overrides", {})
        custom_items = store.get("custom_items", {})

        if key in custom_items and "matrix" in custom_items[key]:
            return cls._resize_matrix(custom_items[key]["matrix"], shafts, treadles)

        if key in overrides and "matrix" in overrides[key]:
            return cls._resize_matrix(overrides[key]["matrix"], shafts, treadles)

        tie = cls._empty_tieup(shafts, treadles)

        if key == "plain_1_1":
            for t in range(treadles):
                for s in range(shafts):
                    if (s % 2) == (t % 2):
                        tie[s][t] = 1
            return tie

        if key == "warp_rib_2_2":
            for t in range(treadles):
                group = (t // 2) % 2
                for s in range(shafts):
                    if ((s // 2) % 2) == group:
                        tie[s][t] = 1
            return tie

        if key == "weft_rib_2_2":
            for t in range(treadles):
                parity = (t // 2) % 2
                for s in range(shafts):
                    if (s % 2) == parity:
                        tie[s][t] = 1
            return tie

        if key in ("twill_2_1_z", "twill_2_1_s", "steep_twill_2_1"):
            step = 2 if key == "steep_twill_2_1" else 1
            for t in range(treadles):
                base = (t * step) % shafts if key != "twill_2_1_s" else (-t * step) % shafts
                for k in range(min(2, shafts)):
                    s = (base + k) % shafts
                    tie[s][t] = 1
            return tie

        if key in ("twill_2_2_z", "twill_2_2_s"):
            for t in range(treadles):
                base = t % shafts if key == "twill_2_2_z" else (-t) % shafts
                for k in range(min(2, shafts)):
                    s = (base + k) % shafts
                    tie[s][t] = 1
            return tie

        if key == "twill_3_1_z":
            lift_cnt = max(1, min(shafts - 1, 3))
            for t in range(treadles):
                base = t % shafts
                for k in range(lift_cnt):
                    tie[(base + k) % shafts][t] = 1
            return tie

        if key == "twill_1_3_z":
            for t in range(treadles):
                s = t % shafts
                tie[s][t] = 1
            return tie

        if key == "broken_twill":
            half = max(1, treadles // 2)
            for t in range(treadles):
                if t < half:
                    base = t % shafts
                else:
                    base = (shafts - 1 - ((t - half) % shafts))
                for k in range(min(2, shafts)):
                    tie[(base + k) % shafts][t] = 1
            return tie

        if key in ("satin_5_warp", "satin_8_warp"):
            move = cls._find_coprime_step(shafts)
            for t in range(treadles):
                s = (t * move) % shafts
                tie[s][t] = 1
                if shafts >= 5:
                    tie[(s + 1) % shafts][t] = 1
            return tie

        if key == "satin_5_weft":
            move = cls._find_coprime_step(shafts)
            for t in range(treadles):
                down_s = (t * move) % shafts
                for s in range(shafts):
                    if s != down_s:
                        tie[s][t] = 1
            return tie

        if key == "herringbone_2_2":
            period = max(2, shafts * 2)
            for t in range(treadles):
                pos = t % period
                if pos < shafts:
                    base = pos % shafts
                else:
                    base = (shafts - 1 - (pos - shafts)) % shafts
                for k in range(min(2, shafts)):
                    tie[(base + k) % shafts][t] = 1
            return tie

        if key == "diamond_twill":
            period = max(2, shafts * 2)
            for t in range(treadles):
                pos = t % period
                base = pos if pos < shafts else (period - 1 - pos)
                base %= shafts
                for k in range(min(2, shafts)):
                    tie[(base + k) % shafts][t] = 1
            return tie

        if key == "basket_2_2":
            for t in range(treadles):
                block = (t // 2) % max(1, shafts // 2)
                s0 = (block * 2) % shafts
                s1 = (s0 + 1) % shafts
                tie[s0][t] = 1
                if s1 != s0:
                    tie[s1][t] = 1
            return tie

        if key == "honeycomb_4":
            for t in range(treadles):
                for s in range(shafts):
                    if ((s + t) % 2 == 0) and not (s == 0 and t % 4 == 2):
                        tie[s][t] = 1
                if all(tie[s][t] == 0 for s in range(shafts)):
                    tie[t % shafts][t] = 1
            return tie

        for t in range(treadles):
            tie[t % shafts][t] = 1
            tie[(t + 1) % shafts][t] = 1
        return tie

    @classmethod
    def add_custom_pattern(cls, name_ar, name_en, category, desc, matrix, store_path=None):
        """إضافة تركيب جديد إلى المكتبة وحفظه."""
        store = cls.load_custom_store(store_path)
        slug_base = "".join(ch if ch.isalnum() else "_" for ch in (name_en or name_ar).lower()).strip("_") or "custom_weave"
        key = f"custom_{slug_base}"
        idx = 1
        while key in store["custom_items"]:
            key = f"custom_{slug_base}_{idx}"
            idx += 1

        store["custom_items"][key] = {
            "name_ar": name_ar.strip() or key,
            "name_en": name_en.strip() or key,
            "category": category.strip() or "مخصص / معدّل (Custom / Edited)",
            "desc": desc.strip() or "تركيب مضاف إلى مكتبة Tie-Up.",
            "matrix": [row[:] for row in matrix],
        }
        cls.save_custom_store(store, store_path)
        return key

    @classmethod
    def edit_pattern(cls, key, source_kind, name_ar, name_en, category, desc, matrix, store_path=None):
        """تعديل تركيب موجود (سواء مدمج أو مخصص) وحفظه."""
        store = cls.load_custom_store(store_path)
        payload = {
            "name_ar": name_ar.strip() or key,
            "name_en": name_en.strip() or key,
            "category": category.strip() or "مخصص / معدّل (Custom / Edited)",
            "desc": desc.strip() or "تركيب معدّل في مكتبة Tie-Up.",
            "matrix": [row[:] for row in matrix],
        }
        if source_kind == "custom" and key in store["custom_items"]:
            store["custom_items"][key] = payload
        else:
            store["overrides"][key] = payload
        cls.save_custom_store(store, store_path)

    @classmethod
    def delete_pattern(cls, key, source_kind, store_path=None):
        """حذف تركيب من المكتبة (سواء مخصص أو مدمج)."""
        store = cls.load_custom_store(store_path)
        if source_kind == "custom":
            store["custom_items"].pop(key, None)
        else:
            store["overrides"].pop(key, None)
            if key not in store["deleted_builtins"]:
                store["deleted_builtins"].append(key)
        cls.save_custom_store(store, store_path)

    @classmethod
    def restore_all_builtins(cls, store_path=None):
        """استعادة جميع التراكيب المدمجة المحذوفة أو المعدّلة."""
        store = cls.load_custom_store(store_path)
        store["overrides"] = {}
        store["deleted_builtins"] = []
        cls.save_custom_store(store, store_path)
