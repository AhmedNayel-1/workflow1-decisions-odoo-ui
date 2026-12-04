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
