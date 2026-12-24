Engineer Morsy – Weaving Designer

This package contains the Weaving Designer application and its supporting assets.

Latest update:
- Added automatic 90-degree rotation when copying a selected area from Warp to Weft or from Weft to Warp.
- Copy/paste within the same direction keeps the original orientation.
- Warp/weft yarn colors are transferred along the corresponding rotated axis.
- Retains selection dragging, selection context menu, straight/freehand/diagonal drawing, and fabric-to-Peg Plan synchronization from the supplied build.

Run the application using the existing launch method in your installation.

Double-cloth mode:
- Enable "تفعيل رسم القماش المزدوج (طبقتان)" from the new strip above the main color toolbar.
- Select a warp range, choose "فتل الوجه" or "فتل الظهر", then use "تعيين التحديد الحالي" to assign that selected range to the chosen layer.
- Choose the active layer before drawing directly on the fabric grid. Face and back lift edits are stored independently; untouched cells continue to follow the base weave plan.
- Open "معاينة الوجه / الظهر" to see only the selected layer's warp ends, compressed side-by-side. The single "تبديل الوجه / الظهر" button switches the preview between the face and back.
- Layer assignments and layer-specific lift edits are included in saved JSON designs and undo/redo snapshots.

Variable warp/weft density zones:
- Select a warp region using the existing Warp selection tool, or a pick region using the Weft selection tool.
- Drag across the required range. When the selection context menu appears, choose "خصائص كثافة المنطقة...".
- Enter a region name and its local density (ends/cm for warp, picks/cm for weft).
- Use the "مناطق الكثافة" toolbar button to review, edit, or delete saved zones.
- Local densities alter the realistic fabric preview spacing and are used in the GSM calculation as a length-weighted average across the full warp-end or weft-pick range. Yarn count and crimp remain the values entered in the GSM calculator.
- Density zones are included in project JSON save/load and undo/redo history. Existing designs without density-zone data continue to load with no overrides.
