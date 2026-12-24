Engineer Morsy - Weaving Designer
3D mannequin engine setup (v34)
================================

Windows 7 32-bit
----------------
- Use Python 3.8 32-bit for the application and the 3D engine.
- Run install_3d_engine.bat from this folder using that same Python installation.
- The installer selects Panda3D 1.10.13 (32-bit) and compatible pinned packages.

Windows 10 64-bit
-----------------
- Use Python 3.8 or newer, 64-bit.
- Run install_3d_engine.bat from this folder using the same Python installation as the application.
- The installer installs the 64-bit packages from requirements-3d.txt.

After installation
------------------
1. Close and reopen the main application.
2. Open the mannequin / garment studio.
3. Select one of the included GLB models.
4. Press the 3D display button.

The fabric texture is generated from the currently open weave design (warp colours,
weft colours and interlacement data) each time the viewer is launched.

Important
---------
- Internet is required only during the one-time package installation.
- The 3D viewer opens in a separate Panda3D window.
- The GLB model must contain UV mapping for the fabric texture to appear correctly.
- Windows 7 32-bit support depends on a compatible Python 3.8 32-bit installation
  and the graphics driver/OpenGL support on that computer. This package has been
  syntax-checked, but has not been runtime-tested on the user's Windows 7 hardware.


إصلاح v35:
- أصبح زر عرض المانيكان يتحقق من استيراد panda3d.core فعلياً.
- إذا لم يكن المحرك مثبتاً، يعرض البرنامج سؤالاً لتثبيته تلقائياً.
- التثبيت يتم باستخدام نفس مفسر Python الذي شغّل البرنامج (sys.executable)،
  لتجنب تثبيت المكتبات في نسخة Python أخرى موجودة في PATH.
- على Windows 7 32-bit يجب تشغيل البرنامج باستخدام Python 3.8 32-bit.


إضافة الإصدار v36 (معالجة توقف نافذة العرض):
- تم إضافة سجل تشخيصي دائم باسم 3D_error.log داخل مجلد البرنامج.
- يتم تسجيل نسخة Python ومسارات المجسم والنسيج وأخطاء تحميل Panda3D وGLB.
- تمت إضافة إعدادات عرض محافظة لتقليل مشاكل تعريفات الرسوميات القديمة في Windows 7.
- قاعدة العرض الزخرفية أصبحت اختيارية حتى لا يؤدي غيابها إلى إغلاق العارض.
- عند حدوث استثناء برمجي تظهر رسالة بالخطأ ومسار السجل بدلاً من الإغلاق الصامت.
ملاحظة: إذا تسبب تعريف OpenGL أو مكتبة النظام في انهيار أصلي (Native crash)، فقد لا يظهر مربع الخطأ؛ لكن سجل بدء التشغيل سيساعد على تحديد آخر مرحلة وصل إليها العارض. لم يتم اختبار التشغيل على جهاز Windows 7 فعلي.


إصلاح الإصدار v37 (مكتبة GLB):
- كان فحص v36 يتحقق من وجود panda3d.core فقط، رغم أن تحميل ملفات GLB يحتاج أيضاً إلى panda3d_gltf.
- أصبح البرنامج يتحقق من المكتبتين معاً قبل تشغيل العارض.
- عند غياب أي منهما، يعرض التثبيت داخل نفس مفسر Python، ثم يعيد اختبار الاستيرادين قبل متابعة العرض.
- ملف التثبيت اليدوي يتحقق الآن من وجود مكتبة GLB بعد انتهاء pip.
