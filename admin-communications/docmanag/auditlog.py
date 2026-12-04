"""تسجيل عمليات القرارات (إنشاء / تعديل / حذف / تغيير سنة الترقيم) في سجل التدقيق المركزي. لا يفشل الحفظ أبدا."""


def audit_decision(actor, action, order_id, before=None, after=None, reason=""):
    try:
        from audit.services import AuditService
        AuditService.log_audit(actor=actor, action=action, model_name="OrdersPost", object_id=order_id,
                               before_state=before or {}, after_state=after or {}, reason=reason)
    except Exception:
        pass


def order_snapshot(o):
    return {"order_code": o.order_code, "order_date": str(o.order_date.date()) if o.order_date else "",
            "from_date": str(o.do_order_from_date.date()) if o.do_order_from_date else "",
            "kind_id": o.id_help_id, "numbering_year": o.numbering_year, "numbering_kind": o.numbering_kind,
            "confidentiality_id": o.confidentiality_id, "created_by_id": o.created_by_id, "order_kind_id": o.order_kind_id}
