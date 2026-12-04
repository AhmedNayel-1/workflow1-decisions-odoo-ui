"""سجل تعديل القرار والإشعار لمن استلم القرار."""
from django.utils import timezone


def _name(u):
    return (getattr(u, "first_name", "") or getattr(u, "username", "") or "")[:80]


def record_edit(order_id, editor, changes, received_user_ids=()):
    """يسجل التعديل، ويرسل إشعارا لكل من استلم القرار قبل التعديل. لا يفشل الحفظ أبدا بسبب الإشعار."""
    if not changes:
        return None
    from .models import OrderEditLog, OrdersPost
    try:
        from .auditlog import audit_decision
        audit_decision(editor if getattr(editor, 'pk', None) else None, 'DECISION_UPDATE', order_id, after={'changes': changes})
    except Exception:
        pass
    log = OrderEditLog.objects.create(order_id_ref=order_id, editor=editor if getattr(editor, "pk", None) else None,
                                      editor_name=_name(editor), after_receipt=bool(received_user_ids), changes=changes)
    try:
        from django.contrib.auth import get_user_model
        from notifications.services import NotificationService
        from notifications.models import Notification
        op = OrdersPost.objects.filter(id=order_id).first()
        code = op.order_code if op else order_id
        labels = "، ".join(dict.fromkeys(c["label"] for c in changes))
        for u in get_user_model().objects.filter(id__in=list(received_user_ids)):
            if editor is not None and u.pk == getattr(editor, "pk", None):
                continue
            NotificationService.notify(
                recipient=u, title="تم تعديل قرار استلمته (رقم %s)" % code,
                message="عدّل %s القرار. ما تغير: %s. افتح القرار للتفاصيل." % (_name(editor) or "مسؤول", labels),
                category=Notification.Category.DECISION, link_url="/archive/detils/%s" % order_id)
    except Exception:
        pass
    return log


def logs_for(order_id, limit=8):
    from .models import OrderEditLog
    return list(OrderEditLog.objects.filter(order_id_ref=order_id)[:limit])
