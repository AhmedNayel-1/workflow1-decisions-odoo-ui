from django import template
from docmanag.models import *
from itertools import zip_longest 
from datetime import datetime
from django.utils.safestring import mark_safe
register = template.Library()

# @register.simple_tag
# def get_qrar_detils(id):
#     qrar_detils=OrderDetails.objects.filter(id=id)  
#     items_li = ""
#     for i in qrar_detils: 
#         if i.date1 and i.last_drga : 
#            d1x= i.date1.strftime("%Y/%m/%d")
#            last_drgax= i.last_drga.strftime("%Y/%m/%d")
#         else:   
#            d1x= i.date1
#            last_drgax=i.last_drga

#         items_li += """ <li>{}-{}-({})-(تاريخ الدرجه{})-(تاريخ المؤقت{})</li>""".format(i.emptid,i.emp_name,i.job_name,last_drgax,d1x)
#         #items_li += """ <tr><td>{}-{}-({})-(تاريخ الدرجه{})-(تاريخ المؤقت{})</td></tr>""".format(i.emptid,i.emp_name,i.job_name,last_drgax,d1x)
#     return mark_safe(items_li)


# @register.simple_tag
# def get_qrar_detils(id):
#     qrar_details = OrderDetails.objects.filter(id=id)
#     rows = ""
#     for i in qrar_details:
#         # تنسيق التواريخ
#         d1x = i.date1.strftime("%Y/%m/%d") if i.date1 else ""
#         last_drgax = i.last_drga.strftime("%Y/%m/%d") if i.last_drga else ""

#         # إنشاء صف لكل موظف في الجدول مع تنسيق مصغر
#         rows += f"""
#         <tr style="font-size: 12px; line-height: 1.2;">
#             <td style="width: 20%; padding: 2px;">{i.emp_name}</td>
#             <td style="width: 10%; padding: 2px;">{i.emptid}</td>
#             <td style="width: 25%; padding: 2px;">{i.job_name}</td>
#             <td style="width: 15%; padding: 2px;">{last_drgax}</td>
#             <td style="width: 15%; padding: 2px;">{d1x}</td>
#         </tr>
#         """
#     return mark_safe(rows)
from django import template
from docmanag.models import OrderDetails
from django.utils.safestring import mark_safe

register = template.Library()

def _d(v):
    from django.utils import timezone
    if not v:
        return ""
    if timezone.is_aware(v):
        v = timezone.localtime(v)
    return v.strftime("%Y/%m/%d")


@register.simple_tag
def get_qrar_detils(id):
    """المنفذ عليهم القرار: بطاقة صغيرة لكل موظف (الاسم، الرقم، الوظيفة، تاريخ الدرجة، تاريخ المؤقت) كما كان في الأرشيف القديم."""
    from django.utils.html import escape
    qrar_details = list(OrderDetails.objects.filter(id=id).order_by("idorder_details"))
    if not qrar_details:
        return mark_safe('<span class="muted">—</span>')

    def card(i):
        name = (i.emp_name or "").strip() or str(i.emptid or "")
        meta = " · ".join(x for x in [("رقم %s" % i.emptid) if i.emptid else "", (i.job_name or "").strip()] if x)
        d1 = _d(i.last_drga)
        d2 = _d(i.date1)
        dates = "".join("<span><i>%s</i> %s</span>" % (l, d) for l, d in (("الدرجة", d1), ("المؤقت", d2)) if d)
        return ('<div class="emp-c"><b class="emp-n">%s</b>%s%s</div>'
                % (escape(name), ('<span class="emp-m">%s</span>' % escape(meta)) if meta else "",
                   ('<span class="emp-ds">%s</span>' % dates) if dates else ""))

    head, rest = qrar_details[:3], qrar_details[3:]
    html = '<div class="emp-list">' + "".join(card(i) for i in head)
    if rest:
        html += ('<details class="emp-more"><summary>+%d موظف آخر</summary><div class="emp-list">%s</div></details>'
                 % (len(rest), "".join(card(i) for i in rest)))
    return mark_safe(html + "</div>")


@register.simple_tag
def get_qrar_dates(id):
    qrar_detils=VSearch.objects.filter(id=id)  
    items_li = ""
    for i in qrar_detils:     
        items_li += """ <li>{}-{}-({})</li>""".format(i.date1,i.last_drga)
    return mark_safe(items_li)

@register.simple_tag
def get_qrar_resevers(id):
    qrar_detils=EmpReservers.objects.filter(id=id)
    items_li = ""
    for i in qrar_detils:
        items_li += """<tr><td>{}</td></tr>""".format(i.reserver_name)
    return mark_safe(items_li)



@register.simple_tag
def get_qrar_resevers_names(id):
    qrar_detils=EmpReservers.objects.filter(id=id)
    items_li = ""
    for i in qrar_detils:
        items_li += """<tr><td>{}</td></tr>""".format(i.reserver_name)
    return qrar_detils  




@register.simple_tag
def notice(user):
    items = Alldataforuser.objects.filter(user_re_id=user.id,done__isnull=True) .order_by('order_date')
    items_li = ""
    for i in items:
        time=i.order_date
        #items_li += """<li><a href="/detils/{}"> {}{}تم ارسال قرار رقم </a></li>""".format(i.id, i.help_name,i.order_note_1)
        items_li +="""<div class="dropdown-divider"></div>
          <a   href="/detils/{}" class="dropdown-item">
            <!-- Message Start -->
            <div class="media">
              <img src="/static/assets/img/user3-128x128.jpg" alt="User Avatar" class="img-size-50 img-circle mr-3">
              <div class="media-body">
                <h3 class="dropdown-item-title">
                  {}
                  <span class="float-right text-sm text-warning"><i class="fas fa-star"></i></span>
                </h3>
                <p class="text-sm">{}</p>
                <p class="text-sm text-muted"><i class="far fa-clock mr-1"></i>{}</p>
              </div>
            </div>""".format(i.id, i.help_name,i.order_note_1,time)
    return mark_safe(items_li) 


@register.simple_tag
def notice_count(user):
    if user.is_authenticated:
        qs = Alldataforuser.objects.filter(user_re_id=user.id,done__isnull=True).count()
    else:
        qs=0   
    return qs  

   

@register.filter
def blank(value):
    """يرجع فراغ بدل None أو النص "None"/"NULL" القادم من البيانات القديمة."""
    if value is None:
        return ""
    txt = str(value).strip()
    if txt.lower() in ("none", "null", "nan", "-"):
        return ""
    return txt


@register.filter
def numbering_label(order):
    """سنة الترقيم كما تُعرض بجانب رقم القرار: ميلادية 2026 أو مالية 2026/2027."""
    from docmanag.numbering import label
    y = order.numbering_year or (order.order_date.year if order.order_date else None)
    return label(y, order.numbering_kind)


@register.simple_tag
def get_qrar_emps_short(id):
    """سطر واحد للقائمة: اسم أول منفذ عليه و +N للباقين. البطاقات الكاملة في اللوحة الجانبية."""
    from django.utils.html import escape
    rows = list(OrderDetails.objects.filter(id=id).order_by("idorder_details").values_list("emp_name", "emptid"))
    if not rows:
        return mark_safe('<span class="muted">—</span>')
    name = (rows[0][0] or "").strip() or str(rows[0][1] or "")
    more = ' <span class="dl-more" dir="ltr">+%d</span>' % (len(rows) - 1) if len(rows) > 1 else ""
    return mark_safe('<span class="dl-emp">%s</span>%s' % (escape(name), more))


@register.simple_tag
def get_qrar_table(id):
    """المنفذ عليهم القرار كجدول صغير: الاسم، الرقم، الوظيفة، الدرجة، المؤقت."""
    from django.utils.html import escape
    rows = list(OrderDetails.objects.filter(id=id).order_by("idorder_details"))
    if not rows:
        return mark_safe('<span class="muted">—</span>')
    body = "".join(
        "<tr><td>%s</td><td class=\"num\">%s</td><td>%s</td><td class=\"num\">%s</td><td class=\"num\">%s</td></tr>"
        % (escape((i.emp_name or "").strip() or "—"), escape(i.emptid or "—"), escape((i.job_name or "").strip() or "—"),
           _d(i.last_drga) or "—", _d(i.date1) or "—") for i in rows)
    return mark_safe('<table class="dl-emp-t"><thead><tr><th>الاسم</th><th>الرقم</th><th>الوظيفة</th><th>الدرجة</th><th>المؤقت</th></tr></thead><tbody>%s</tbody></table>' % body)
