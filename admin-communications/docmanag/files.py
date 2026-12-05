"""تنزيل مرفقات القرارات بعد التحقق من الدخول وصلاحية الاطلاع على القرار (بدل تقديم /media/ للجميع)."""
import mimetypes
import os

from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404

from .models import uploadfile
from .secret import _is_admin, can_view_order


@login_required
def archive_file(request, pk):
    att = uploadfile.objects.select_related("order", "order__confidentiality").filter(pk=pk).first()
    if att is None or not att.files:
        raise Http404()
    order = att.order
    if order is None:
        if not _is_admin(request.user):
            raise Http404()
    elif not can_view_order(request.user, order):
        raise Http404()
    elif att.is_hidden and not (_is_admin(request.user) or order.created_by_id == request.user.id):
        raise Http404()
    try:
        fh = att.files.open("rb")
    except (FileNotFoundError, ValueError, OSError):
        raise Http404()
    ctype = mimetypes.guess_type(att.files.name)[0] or "application/octet-stream"
    resp = FileResponse(fh, content_type=ctype)
    resp["Content-Disposition"] = 'inline; filename="%s"' % os.path.basename(att.files.name).replace('"', "")
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Cache-Control"] = "private, no-store"
    return resp


def _visible_att(request, att):
    order = att.order
    if order is None:
        return _is_admin(request.user)
    return can_view_order(request.user, order)


@login_required
def order_preview(request, order_id):
    """أول مرفق ظاهر للقرار: نوعه ورابطه لعرضه داخل اللوحة الجانبية."""
    from django.http import JsonResponse
    from .models import OrdersPost
    order = OrdersPost.objects.filter(pk=order_id).first()
    if order is None or not can_view_order(request.user, order):
        raise Http404()
    att = uploadfile.objects.filter(order_id=order_id, is_hidden=False).first()
    if att is None or not att.files:
        return JsonResponse({"kind": "none"})
    ext = os.path.splitext(att.files.name)[1].lower()
    kind = "image" if ext in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp") else ("pdf" if ext == ".pdf" else "other")
    return JsonResponse({"kind": kind, "url": "/archive/file/%d/" % att.pk, "page": "/archive/file/%d/page/" % att.pk})


@login_required
def archive_file_page(request, pk):
    """الصفحة الأولى من ملف PDF كصورة PNG (إن توفر poppler)."""
    import shutil
    import subprocess
    import tempfile
    from django.http import HttpResponse
    att = uploadfile.objects.select_related("order", "order__confidentiality").filter(pk=pk).first()
    if att is None or not att.files or not _visible_att(request, att):
        raise Http404()
    if att.is_hidden and not (_is_admin(request.user) or (att.order and att.order.created_by_id == request.user.id)):
        raise Http404()
    exe = shutil.which("pdftoppm")
    if not exe or not att.files.name.lower().endswith(".pdf"):
        raise Http404()
    try:
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "in.pdf")
            with att.files.open("rb") as fh, open(src, "wb") as out:
                out.write(fh.read())
            subprocess.run([exe, "-png", "-f", "1", "-l", "1", "-r", "110", "-singlefile", src, os.path.join(d, "o")], check=True, timeout=20)
            with open(os.path.join(d, "o.png"), "rb") as f:
                data = f.read()
    except Exception:
        raise Http404()
    resp = HttpResponse(data, content_type="image/png")
    resp["Cache-Control"] = "private, no-store"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp
