# -*- coding: utf-8 -*-
"""حزمة برنامج المسح المحلي (scanner_bridge) التي يقدّمها التطبيق للتحميل.

سبب وجود هذا الملف: رابط «تحميل برنامج الاسكانر» كان يقدّم ملف exe يجب رفعه يدوياً
إلى media/downloads/scanner_app.exe، ولم يكن هذا الملف في المستودع ولا على السيرفر،
فكان التحميل ينتهي بصفحة خطأ HTML يحفظها المتصفح باسم download.htm.

الآن تُبنى الحزمة عند كل طلب من مجلد scanner_bridge نفسه داخل المستودع، فلا يعتمد
التحميل على ملف ثنائي مرفوع يدوياً، وما يُقدَّم هو الملفات المصدرية نفسها.
"""
import io
import os
import zipfile

ZIP_NAME = "scanner_bridge.zip"
# مجلدات ومِلحقات لا تُدخل في الحزمة (بيئة محلية أو مخلفات بناء)
SKIP_DIRS = {"__pycache__", ".venv", "venv", "env", "dist", "build", "node_modules"}
SKIP_SUFFIXES = {".pyc", ".pyo"}


def bridge_dir(base_dir):
    """مجلد scanner_bridge داخل جذر المشروع، أو None إن لم يكن موجوداً."""
    if not base_dir:
        return None
    path = os.path.join(str(base_dir), "scanner_bridge")
    return path if os.path.isdir(path) else None


def build_bridge_zip(base_dir):
    """بايتات ZIP لحزمة المسح، أو None إن لم يوجد مجلد scanner_bridge.

    كل الملفات تُوضع تحت مجلد واحد باسم scanner_bridge/ حتى يفك المستخدم الضغط
    ويجد install_and_run.bat في مكان معروف.
    """
    src = bridge_dir(base_dir)
    if not src:
        return None
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(src):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
            for name in sorted(files):
                if name.startswith("."):
                    continue
                if os.path.splitext(name)[1].lower() in SKIP_SUFFIXES:
                    continue
                full = os.path.join(root, name)
                rel = os.path.relpath(full, src).replace(os.sep, "/")
                zf.write(full, "scanner_bridge/" + rel)
    return buf.getvalue()
