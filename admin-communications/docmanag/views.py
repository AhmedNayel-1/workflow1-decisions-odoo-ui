import os
from django.contrib.auth import get_user_model
User = get_user_model()
from django.db.models.query_utils import select_related_descend
#from .models import HellpAll, VSearch, emp_resevers ,OrdersPost,OrderDetails,EmpReservers,AllAllData,EmpData,Alldataforuser,uploadfile,uploadfile_record,Empqrarat,NotReseved,CountUsersNotReseved,Employee,QararKinds,DocumentEmployee, DocumentHRStaff,HrTabtadrgOnetadrgView
from . import classification
from .models import (
    HellpAll, VSearch, emp_resevers, OrdersPost, OrderDetails, EmpReservers, 
    AllAllData, EmpData, Alldataforuser, uploadfile, uploadfile_record, 
    Empqrarat, NotReseved, CountUsersNotReseved, Employee, QararKinds, 
    DocumentEmployee, DocumentHRStaff, HrTabtadrgOnetadrgView,DistributionTable
)
from django.shortcuts import render ,redirect ,get_object_or_404 
from django.http import JsonResponse, Http404
# Create your views here.
from django.shortcuts import render
from .forms import OrdersPostForm,EmpReserversForm
from datetime import datetime ,date
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.contrib import messages


def _is_archive_admin(user):
    return bool(user.is_authenticated and (user.is_staff or user.is_superuser or getattr(user, 'is_system_admin', False)))


from .secret import visible_orders, can_view_order

def can_create_decision(user):
    """إنشاء القرار: الرؤساء (قطاع/إدارة/قسم) وسكرتاريتهم ومسؤول النظام؛ الموظف العادي لا (نفس قاعدة تسجيل الموضوع)."""
    from accounts.services import PermissionService
    return bool(user.is_authenticated and (_is_archive_admin(user) or PermissionService.can_register_subject(user)))


def decision_creator_required(view):
    from functools import wraps

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not can_create_decision(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


def archive_admin_required(view):
    from functools import wraps

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not _is_archive_admin(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper
from .filter import EventsFilter,Empqrarat_Filter
from django.views.generic import TemplateView, View, DeleteView
from django.core.exceptions import ObjectDoesNotExist , MultipleObjectsReturned
from django.db.models import Count ,Sum
from managers.models import ReportSecret2021
import pandas as pd 
from django.db import connection
import re 
import requests
from django.forms import formset_factory
import json
import os
from django.conf import settings


# Create your views here.
# def order_entry(request):
#     QararKinds=HellpAll.objects.filter(catogry=39)
#     emp=VSearch.objects.all()
#     resevers=emp_resevers.objects.all()
    
#     if request.method == 'POST':
#         form = OrdersPostForm(request.POST)
#         if form.is_valid():
#             form.save(commit=True)
#             form.save()
#     else:
#         form = OrdersPostForm()
#         context={
#                 'QararKinds':QararKinds,
#                 'emp':emp,
#                 'resevers':resevers,
#                 'form': form

#         }
#     return render(request, 'archive/home.html', context)
def mobile(request):
        #    """Return True if the request comes from a mobile device."""

    MOBILE_AGENT_RE=re.compile(r".*(iphone|mobile|androidtouch)",re.IGNORECASE)

    if MOBILE_AGENT_RE.match(request.META.get('HTTP_USER_AGENT', '')):
        return True
    else:
        return False






def _log_simple(request, order_id, label, removed, added, received=()):
    from .editlog import record_edit
    try:
        record_edit(order_id, request.user, [_set_change(label, removed, added)], received)
    except Exception:
        pass


EFFECT_FIELDS = [("efect_tarkea", "customSwitch", "يؤثر في الترقيات"), ("efect_alwat", "customSwitch1", "يؤثر في العلاوات"),
                 ("efect_tqarer", "customSwitch2", "يؤثر في التقارير"), ("eskat_moda", "customSwitch3", "إسقاط مدة"),
                 ("efect_1", "customSwitch4", "يؤثر في قطاع الإسكندرية"), ("efect_2", "customSwitch5", "يؤثر في قطاع البحيرة")]


def _fmt_date(d):
    if not d:
        return ""
    if timezone.is_aware(d):
        d = timezone.localtime(d)
    return d.strftime("%Y-%m-%d")


def _set_change(label, removed, added):
    return {"label": label, "kind": "set", "removed": removed[:25], "added": added[:25],
            "removed_n": len(removed), "added_n": len(added)}


def _numbering_checks(P, code, date_str, exclude_id=None, fixed=None):
    """سنة الترقيم لا تُدخل في النموذج: تؤخذ من الإعداد الحالي (أو من القرار نفسه عند التعديل).
    الفحص: منع تكرار الرقم داخل نفس السنة والنوع. + درجة السرية."""
    from django.db.models import Q
    from core.models import ConfidentialityLevel
    from . import numbering
    from .numbering import CALENDAR, FISCAL, label
    errs = []
    kind, ny = fixed if fixed else numbering.current()
    conf = None
    cid = P.get('confidentiality_id')
    if cid:
        conf = ConfidentialityLevel.objects.filter(id=cid, is_active=True).first() if str(cid).isdigit() else None
        if conf is None:
            errs.append('درجة السرية غير صحيحة.')
    if ny is not None and code is not None and not errs:
        dup = OrdersPost.objects.filter(order_code=code)
        if kind == FISCAL:
            dup = dup.filter(numbering_kind=FISCAL, numbering_year=ny)
        else:
            dup = dup.filter(Q(numbering_kind=CALENDAR) | Q(numbering_kind__isnull=True)).filter(
                Q(numbering_year=ny) | Q(numbering_year__isnull=True, order_date__year=ny))
        if exclude_id:
            dup = dup.exclude(id=exclude_id)
        if dup.exists():
            errs.append('رقم القرار %s مسجّل من قبل في سنة الترقيم %s.' % (code, label(ny, kind)))
    return ny, kind, conf, errs


def _can_edit_order(user, order):
    """التعديل: منشئ القرار نفسه، أو مسؤول (مسؤول النظام / مسؤول قطاع أو إدارة عامة)."""
    if _is_archive_admin(user):
        return True
    from accounts.services import PermissionService
    if PermissionService.get_effective_role_codes(user) & {"SECTOR_DIR_ADMIN"}:
        return True
    return bool(order.created_by_id == user.id and can_create_decision(user))


@login_required
def my_view(request, id):
    """تعديل القرار: نفس نموذج الإنشاء معبأ ببيانات القرار، وحفظ واحد يعدّل ويسجل ويُشعر من استلم."""
    from .editlog import record_edit
    instance = get_object_or_404(OrdersPost, id=id)
    if not _can_edit_order(request.user, instance):
        raise PermissionDenied
    users_list = User.objects.all()
    kinds = QararKinds.objects.all()
    errors = []
    old_emp = {d.emptid: d.emp_name for d in OrderDetails.objects.filter(id=id) if d.emptid is not None}
    old_res = {r.user_re_id: r for r in EmpReservers.objects.filter(id=id) if r.user_re_id}

    if request.method == 'POST':
        code_raw = (request.POST.get('order_code') or '').strip()
        try:
            new_code = int(code_raw)
            if not (0 < new_code <= 2147483647):
                raise ValueError
        except ValueError:
            new_code = None
            errors.append('رقم القرار يجب أن يكون رقما صحيحا.')
        try:
            new_date = datetime.strptime(request.POST.get('order_date', ''), '%Y-%m-%d')
            new_from = datetime.strptime(request.POST.get('do_order_from_date', ''), '%Y-%m-%d')
        except ValueError:
            errors.append('تاريخ القرار وتاريخ "اعتبارا من" مطلوبان.')
        kind_id = request.POST.get('kind') or None
        new_kind = QararKinds.objects.filter(id=kind_id).first() if kind_id else None
        _fx = (instance.numbering_kind or 1, instance.numbering_year or (instance.order_date.year if instance.order_date else None))
        new_ny, new_nk, new_conf, ne = _numbering_checks(request.POST, new_code, request.POST.get('order_date', ''), exclude_id=instance.id, fixed=_fx)
        errors.extend(ne)
        new_cls, _cls_ok = classification.parse(request.POST.get('classification'), instance.order_kind_id)
        if not _cls_ok:
            errors.append('تصنيف القرار غير صحيح.')
        if not errors:
            changes = []
            received = {uid for uid, r in old_res.items() if r.done == 1}
            with transaction.atomic():
                def chg(label, old, new):
                    if (old or "") != (new or ""):
                        changes.append({"label": label, "kind": "val", "old": str(old) if old not in (None, "") else "—",
                                        "new": str(new) if new not in (None, "") else "—"})
                chg("رقم القرار", instance.order_code, new_code)
                chg("نوع القرار", instance.id_help.help_name if instance.id_help_id else "", new_kind.help_name if new_kind else "")
                chg("تاريخ القرار", _fmt_date(instance.order_date), _fmt_date(new_date))
                chg("اعتبارا من", _fmt_date(instance.do_order_from_date), _fmt_date(new_from))
                new_note = request.POST.get('order_note_1', '')
                if new_note.strip() or not request.FILES.getlist("uploadfoles"):
                    chg("ملاحظات القرار", instance.order_note_1 or "", new_note)
                    instance.order_note_1 = new_note
                for fld, post, label in EFFECT_FIELDS:
                    old_v = bool(getattr(instance, fld))
                    new_v = request.POST.get(post) == "True"
                    if old_v != new_v:
                        chg(label, "نعم" if old_v else "لا", "نعم" if new_v else "لا")
                    setattr(instance, fld, new_v)
                old_code = instance.order_code
                instance.order_code = new_code
                instance.order_date = new_date
                instance.do_order_from_date = new_from
                instance.id_help = new_kind
                chg("تصنيف القرار", classification.label(instance), new_cls.OrderkindName if new_cls else "")
                instance.order_kind = new_cls
                chg("درجة السرية", instance.confidentiality.name if instance.confidentiality_id else "", new_conf.name if new_conf else "")
                instance.numbering_year = new_ny
                instance.numbering_kind = new_nk
                instance.confidentiality = new_conf
                instance.save()
                if old_code != new_code:
                    OrderDetails.objects.filter(id=id).update(code_order=new_code)

                # الموظفون داخل القرار
                want_emp = {int(x) for x in request.POST.getlist('emp_in') if str(x).isdigit()}
                gone = [e for e in old_emp if e not in want_emp]
                new_ids = [e for e in want_emp if e not in old_emp]
                added_names = []
                for emp_id in new_ids:
                    ed = VSearch.objects.filter(id=emp_id).first()
                    if ed is None:
                        continue
                    OrderDetails.objects.create(id=instance, emptid=ed.id, emp_name=ed.empname, code_order=new_code,
                                                job_name=ed.jobname, num_drga=ed.num_drga, num_drga_text=ed.drga,
                                                num_mgal=ed.num_mgal, num_mgal_text=ed.mgal, department=ed.deparments_code,
                                                department_text=ed.departments, sector=ed.sector, date1=ed.date1,
                                                last_drga=ed.last_drga)
                    added_names.append(ed.empname or str(ed.id))
                removed_names = [old_emp[e] or str(e) for e in gone]
                if gone:
                    OrderDetails.objects.filter(id=id, emptid__in=gone).delete()
                if added_names or removed_names:
                    changes.append(_set_change("الموظفون داخل القرار", removed_names, added_names))

                # المنفذون المسؤولون عن الاستلام
                want_res = {int(x) for x in request.POST.getlist('resevers') if str(x).isdigit()}
                if request.POST.get('resevers_all_settlements'):
                    want_res |= {u.id for u in scope_users(request.user)}
                gone_r = [u for u in old_res if u not in want_res]
                add_r = [u for u in want_res if u not in old_res]
                add_users = list(User.objects.filter(id__in=add_r))
                for u in add_users:
                    EmpReservers.objects.create(user_re=u, reserver_name=(u.first_name or u.username)[:50],
                                                reserved_data=timezone.now(), id=instance)
                rem_names = [(old_res[u].reserver_name or str(u)) + (" (استلم)" if old_res[u].done == 1 else "") for u in gone_r]
                if gone_r:
                    EmpReservers.objects.filter(id=id, user_re_id__in=gone_r).delete()
                if add_users or rem_names:
                    changes.append(_set_change("المنفذون المسؤولون عن الاستلام", rem_names,
                                               [u.first_name or u.username for u in add_users]))

                # المرفقات الجديدة
                from .templatetags_helpers import file_label
                files = request.FILES.getlist("uploadfoles")
                own = {str(u.id): u for u in uploadfile.objects.filter(order_id=id)}
                replaced = set()
                for key, up in request.FILES.items():
                    if key.startswith("replace_") and key[8:] in own and not own[key[8:]].is_hidden:
                        old_f = own[key[8:]]
                        uploadfile.objects.create(order=instance, files=up, sort_pos=old_f.sort_pos or old_f.id)
                        old_f.is_hidden, old_f.hidden_at = True, timezone.now()
                        old_f.save(update_fields=["is_hidden", "hidden_at"])
                        replaced.add(key[8:])
                        changes.append({"label": "استبدال مرفق", "kind": "val", "old": file_label(old_f), "new": up.name})
                # ملف محذوف + ملف جديد: الجديد يأخذ مكان المحذوف (بالترتيب)، والزائد إضافة أو حذف عاديين
                del_ids = []
                for fid in request.POST.getlist("del_file"):
                    f0 = own.get(fid)
                    if f0 and not f0.is_hidden and fid not in replaced and fid not in del_ids:
                        del_ids.append(fid)
                del_ids.sort(key=lambda x: ((own[x].sort_pos or own[x].id), own[x].id))
                for fid in del_ids:
                    f0 = own[fid]
                    if files:
                        nf = files.pop(0)
                        uploadfile.objects.create(order=instance, files=nf, sort_pos=f0.sort_pos or f0.id)
                        changes.append({"label": "استبدال مرفق", "kind": "val", "old": file_label(f0), "new": nf.name})
                    else:
                        changes.append({"label": "حذف مرفق", "kind": "val", "old": file_label(f0), "new": "حُذف (يمكن استعادته)"})
                    f0.is_hidden, f0.hidden_at = True, timezone.now()
                    f0.save(update_fields=["is_hidden", "hidden_at"])
                for f in files:
                    uploadfile.objects.create(order=instance, files=f)
                if files:
                    changes.append({"label": "المرفقات", "kind": "val", "old": "—", "new": "أضيف %d ملف" % len(files)})
                for fid in request.POST.getlist("restore_file"):
                    f0 = own.get(fid)
                    if f0 and f0.is_hidden and fid not in request.POST.getlist("del_file"):
                        f0.is_hidden, f0.hidden_at = False, None
                        f0.save(update_fields=["is_hidden", "hidden_at"])
                        changes.append({"label": "استعادة مرفق", "kind": "val", "old": "محذوف", "new": file_label(f0)})
                sync_order(id)
                record_edit(id, request.user, changes, received)
            messages.success(request, "تم حفظ التعديل." if changes else "لا توجد تغييرات للحفظ.")
            return redirect('docmanag:get_qrar_detils', id)

    emp_ids = list(old_emp)
    # القائمة تُجلب أثناء الكتابة من api؛ هنا فقط المعيّنون حاليا (حتى لو خارج القطاعين)
    emps_data = list(VSearch.objects.filter(id__in=emp_ids))
    from docmanag import numbering as _nb
    _cur_kind, _cur_year = _nb.current()
    _num_year = instance.numbering_year or (instance.order_date.year if instance.order_date else None) or _cur_year
    pf = {"order_code": instance.order_code if instance.order_code is not None else "", "kind_id": instance.id_help_id,
          "order_date": _fmt_date(instance.order_date), "from_date": _fmt_date(instance.do_order_from_date),
          "numbering_label": _nb.label(_num_year, instance.numbering_kind or _cur_kind),
          "conf_id": instance.confidentiality_id,
          "classification": instance.order_kind_id,
          "kind_extra": ((instance.order_kind_id, instance.order_kind.OrderkindName) if instance.order_kind_id and instance.order_kind.OrderkindName not in classification.NAMES else None),
          "note": instance.order_note_1 or "", "emp_ids": emp_ids, "res_ids": list(old_res),
          "eff": [bool(getattr(instance, f)) for f, _p, _l in EFFECT_FIELDS],
          "files": list(uploadfile.objects.filter(order_id=id, is_hidden=False)),
          "hidden_files": list(uploadfile.objects.filter(order_id=id, is_hidden=True)), "errors": errors}
    ctx = {'QararKinds': kinds, 'emps_data': emps_data, 'users_list': users_list, 'pf': pf, 'edit_obj': instance}
    ctx.update(form_context(request.user, users_list))
    return render(request, 'archive/edit_order.html', ctx)  




# def EventCreateView_new(request,id):
#     #emps_data=EmpData.objects.filter(sector=id)
#     #emps_data=VSearch.objects.filter(sector=id)
#     emps_data=VSearch.objects.filter(sector__in=[1,2])#,stut_alpha_m=0
#     QararKinds=HellpAll.objects.filter(catogry=39)
#     emp=VSearch.objects.all()
#     resevers=emp_resevers.objects.all()
#     users_list= User.objects.all()
#     if request.method=='POST' :
#           order_code        = request.POST.get('order_code')
#           order_date        = request.POST['order_date']
#           do_order_from_date= request.POST['do_order_from_date']
#           id_help           = request.POST.get('kind', None)
#           order_note_1      = request.POST.get('order_note_1', None)
#           customSwitch      = request.POST.get('customSwitch', None)
#           customSwitch1     = request.POST.get('customSwitch1', None)
#           customSwitch2     = request.POST.get('customSwitch2', None)
#           customSwitch3     = request.POST.get('customSwitch3', None)
#           customSwitch4     = request.POST.get('customSwitch4', None)
#           customSwitch5     = request.POST.get('customSwitch5', None)
#           emp_list          = request.POST.getlist('emp_in', None)
#           emps              = VSearch.objects.filter(id__in=emp_list)
#           emp_users_list    = request.POST.getlist('resevers', None)
#           users             = User.objects.filter(id__in=emp_users_list)
#           myfile            = request.FILES.getlist("uploadfoles")
#           #myfile            = request.POST.get('uploadfoles')
#     #     branch_event   = Branch.objects.get(pk=request.POST.get('branch'))
#     #     area_list      = request.POST.getlist('area')
#     #     event_area     = pricing.objects.filter(pk__in=area_list)
#     #     category       = Category.objects.get(pk=request.POST.get('cat'))
#     #     user           = request.user
#     #     areas = pricing.objects.filter(pk__in=area_list)
#     #     #servic_kind    = request.POST['cat']
#         #   for f in myfile:
#         #       OrdersPost(myfiles=f).save()
       
        
#           print(myfile)
        
#           obj = OrdersPost.objects.create(
#             order_code = order_code,
#             order_date = datetime.strptime(order_date, '%Y-%m-%d'),
#             do_order_from_date = datetime.strptime(do_order_from_date, '%Y-%m-%d'),
#             order_note_1=order_note_1,
#             id_help=HellpAll.objects.get(id=id_help),
#             sector=id,
#             reserved_date=datetime.now(),
            
            

#             )

#           obj2=OrdersPost.objects.get(id=obj.id) 
#           if  customSwitch == "True" :
#              obj2.efect_tarkea =1
#              obj2.save()
#           if  customSwitch1 == "True" :
#             obj2.efect_alwat =1
#             obj2.save() 
#           if  customSwitch2 == "True" :
#             obj2.efect_tqarer =1
#             obj2.save()
#           if  customSwitch3 == "True" :
#             obj2.eskat_moda =1
#             obj2.save()
#           if  customSwitch4 == "True" :
#             obj2.efect_1 =1
#             obj2.save()
#           if  customSwitch5 == "True" :
#             obj2.efect_2 =1
#             obj2.save() 
          
#           for ar in emps:
#              obj3=OrderDetails.objects.create(
#                      id=OrdersPost.objects.get(id=obj.id) ,
#                      emptid=ar.id,   #VSearch.objects.get(id=ar.id),
#                      emp_name= VSearch.objects.get(id=ar.id).empname,
#                      code_order=order_code , 
#                      job_name = VSearch.objects.get(id=ar.id).jobname,
#                      #kind = VSearch.objects.get(id=ar.id).kind,
#                      #ordee_desc = VSearch.objects.get(id=ar.id).ordee_desc,
#                      #kind_text = VSearch.objects.get(id=ar.id).kind_text,
#                      num_drga = VSearch.objects.get(id=ar.id).num_drga,
#                      num_drga_text = VSearch.objects.get(id=ar.id).drga,
#                      num_mgal = VSearch.objects.get(id=ar.id).num_mgal,
#                      num_mgal_text = VSearch.objects.get(id=ar.id).mgal,
#                      department = VSearch.objects.get(id=ar.id).deparments_code,
#                      department_text = VSearch.objects.get(id=ar.id).departments,
#                      sector = VSearch.objects.get(id=ar.id).sector,  
#                      date1  = VSearch.objects.get(id=ar.id).date1,
#                      last_drga  = VSearch.objects.get(id=ar.id).last_drga,
#                      )
          
#           for re in users:
#              obj4=EmpReservers.objects.create(
#                      user_re=User.objects.get(pk=re.id),
#                      reserver_name=re.first_name,
#                      reserved_data=datetime.now(),
#                      id=OrdersPost.objects.get(id=obj.id)
#              )



#           for f in myfile:
#             obj5=uploadfile.objects.create(order=OrdersPost.objects.get(id=obj.id),files=f)
        
        
#           return redirect ('docmanag:get_qrar_detils' ,obj.id)
#     else:
#         context={
#                         'QararKinds':QararKinds,
#                         'emp':emp,
#                         'resevers':resevers,
#                         'users_list':users_list,
#                         'emps_data':emps_data
                        

#                 }
      
            
#         return render(request, 'archive/home.html', context)



try:
    import pytesseract
except ImportError:
    pytesseract = None
from PIL import Image
from datetime import datetime
from django.utils import timezone
import re
from .distribution import form_context
from .sync import sync_order, remove_order, refresh_counts, settlements_users, scope_users
try:
    import cv2
except ImportError:
    cv2 = None
try:
    import numpy as np
except ImportError:
    np = None
import re
# تحديد مكان تثبيت Tesseract
if pytesseract is not None and os.name == 'nt':
    pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

def preprocess_image(image_path):
    # تحميل الصورة
    image = Image.open(image_path)
    # تحويل الصورة إلى مصفوفة Numpy
    open_cv_image = np.array(image)
    # تحويل الصورة إلى رمادية
    gray_image = cv2.cvtColor(open_cv_image, cv2.COLOR_BGR2GRAY)
    # تطبيق فلتر لزيادة التباين
    _, binary_image = cv2.threshold(gray_image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # تحسين الصورة باستخدام فلتر Gaussian
    denoised_image = cv2.GaussianBlur(binary_image, (5, 5), 0)
    return Image.fromarray(denoised_image)

def extract_text_between_madda(image_path):
    # معالجة الصورة
    preprocessed_image = preprocess_image(image_path)
    # استخراج النصوص من الصورة
    extracted_text = pytesseract.image_to_string(preprocessed_image, lang='ara', config='--psm 6')

    # العثور على النص بين الكلمات المفتاحية
    start_keywords = ["ماده", "مادة"]
    end_keywords = ["ماده", "مادة"]
    start_index = None
    end_index = None

    # العثور على أول ظهور للكلمة المفتاحية البداية
    for keyword in start_keywords:
        if keyword in extracted_text:
            start_index = extracted_text.index(keyword)
            break

    # العثور على آخر ظهور للكلمة المفتاحية النهاية
    for keyword in reversed(end_keywords):
        if keyword in extracted_text:
            end_index = extracted_text.rindex(keyword)
            break

    if start_index is not None and end_index is not None:
        relevant_text = extracted_text[start_index:end_index]

        # تحسين تنسيق النص
        relevant_text = relevant_text.replace('\n', ' ').replace('\r', '')
        # تحسين البحث عن الأرقام والتواريخ
        number_pattern = r'\d{1,2}/\d{1,2}/\d{4}|\d{4}/\d{1,2}/\d{1,2}'  # دعم تنسيق تواريخ مختلف
        date_pattern = r'\d{1,2}/\d{1,2}/\d{4}'  # دعم تنسيق تواريخ محدد
        numbers_found = re.findall(number_pattern, relevant_text)
        dates_found = re.findall(date_pattern, relevant_text)

        # دمج الأرقام والتواريخ في سلسلة واحدة (اختياري)
        numbers_string = ', '.join(numbers_found)
        dates_string = ', '.join(dates_found)

        return relevant_text
    else:
        return ""

@decision_creator_required
def EventCreateView_new(request, id):
    emps_data = []  # الموظفون يُجلبون أثناء الكتابة من api
    QararKinds_list = QararKinds.objects.all()
    emp = VSearch.objects.all()
    resevers = EmpReservers.objects.all()
    users_list = User.objects.all()

    errors = []
    if request.method == 'POST':
        order_code = (request.POST.get('order_code') or '').strip()
        order_date = request.POST.get('order_date', '')
        do_order_from_date = request.POST.get('do_order_from_date', '')
        try:
            if not (0 < int(order_code) <= 2147483647):
                raise ValueError
        except ValueError:
            errors.append('رقم القرار يجب أن يكون رقما صحيحا.')
        try:
            datetime.strptime(order_date, '%Y-%m-%d')
            datetime.strptime(do_order_from_date, '%Y-%m-%d')
        except ValueError:
            errors.append('تاريخ القرار وتاريخ "اعتبارا من" مطلوبان.')
        id_help = request.POST.get('kind', None)
        if id_help and not (str(id_help).isdigit() and QararKinds.objects.filter(id=int(id_help)).exists()):
            errors.append('نوع القرار غير صحيح.')
        _code_i = int(order_code) if order_code.isdigit() else None
        c_ny, c_nk, c_conf, ne = _numbering_checks(request.POST, _code_i, order_date)
        errors.extend(ne)
        c_cls, _cls_ok = classification.parse(request.POST.get('classification'))
        if not _cls_ok:
            errors.append('تصنيف القرار غير صحيح.')
    if request.method == 'POST' and errors:
        P = request.POST
        pf = {"order_code": P.get('order_code', ''), "kind_id": int(P['kind']) if str(P.get('kind', '')).isdigit() else None,
              "order_date": P.get('order_date', ''), "from_date": P.get('do_order_from_date', ''),
              "note": P.get('order_note_1', ''),
              "conf_id": int(P['confidentiality_id']) if str(P.get('confidentiality_id', '')).isdigit() else None,
              "classification": int(P['classification']) if str(P.get('classification', '')).isdigit() else None, "posted": True,
              "emp_ids": [int(x) for x in P.getlist('emp_in') if str(x).isdigit()],
              "res_ids": [int(x) for x in P.getlist('resevers') if str(x).isdigit()],
              "eff": [P.get(k) == 'True' for k in ('customSwitch', 'customSwitch1', 'customSwitch2', 'customSwitch3', 'customSwitch4', 'customSwitch5')],
              "files": [], "hidden_files": [], "errors": errors}
        context = {'QararKinds': QararKinds_list, 'emp': emp, 'resevers': resevers, 'users_list': users_list,
                   'emps_data': list(VSearch.objects.filter(id__in=pf["emp_ids"])), 'pf': pf}
        context.update(form_context(request.user, users_list))
        return render(request, 'archive/home.html', context)
    if request.method == 'POST':
        id_help = request.POST.get('kind', None)
        customSwitch = request.POST.get('customSwitch', None)
        customSwitch1 = request.POST.get('customSwitch1', None)
        customSwitch2 = request.POST.get('customSwitch2', None)
        customSwitch3 = request.POST.get('customSwitch3', None)
        customSwitch4 = request.POST.get('customSwitch4', None)
        customSwitch5 = request.POST.get('customSwitch5', None)
        emp_list = [int(x) for x in request.POST.getlist('emp_in') if str(x).isdigit()]
        emps = VSearch.objects.filter(id__in=emp_list)
        emp_users_list = [int(x) for x in request.POST.getlist('resevers') if str(x).isdigit()]
        users = User.objects.filter(id__in=emp_users_list)
        myfile = request.FILES.getlist("uploadfoles")
        note_1 = request.POST.get('order_note_1', '')

        if note_1.strip():  # Check if note_1 is not empty or contains only whitespace
            order_note_1 = note_1
        elif myfile:
            # استخراج النص من أول ملف صورة مرفوع
            try:
                image = Image.open(myfile[0])
                extracted_text = pytesseract.image_to_string(image, lang='ara')  # تأكد من استخدام اللغة العربية هنا
                relevant_text = extract_text_between_madda(extracted_text)
                order_note_1 = relevant_text
            except Exception as e:
                pass
                order_note_1 = ""
        else:
            order_note_1 = ""

        obj = OrdersPost.objects.create(
            order_code=order_code,
            order_date=datetime.strptime(order_date, '%Y-%m-%d'),
            do_order_from_date=datetime.strptime(do_order_from_date, '%Y-%m-%d'),
            order_note_1=order_note_1,
            id_help=QararKinds.objects.get(id=id_help) if id_help else None,
            sector=id,
            reserved_date=timezone.now(),
            numbering_year=c_ny,
            numbering_kind=c_nk,
            confidentiality=c_conf,
            created_by_id=request.user.id,
            order_kind=c_cls,
        )

        if customSwitch == "True":
            obj.efect_tarkea = 1
        if customSwitch1 == "True":
            obj.efect_alwat = 1
        if customSwitch2 == "True":
            obj.efect_tqarer = 1
        if customSwitch3 == "True":
            obj.eskat_moda = 1
        if customSwitch4 == "True":
            obj.efect_1 = 1
        if customSwitch5 == "True":
            obj.efect_2 = 1
        obj.save()

        for ar in emps:
            emp_details = VSearch.objects.get(id=ar.id)
            OrderDetails.objects.create(
                id=obj,
                emptid=ar.id,
                emp_name=emp_details.empname,
                code_order=order_code,
                job_name=emp_details.jobname,
                num_drga=emp_details.num_drga,
                num_drga_text=emp_details.drga,
                num_mgal=emp_details.num_mgal,
                num_mgal_text=emp_details.mgal,
                department=emp_details.deparments_code,
                department_text=emp_details.departments,
                sector=emp_details.sector,
                date1=emp_details.date1,
                last_drga=emp_details.last_drga,
            )

        if request.POST.get('resevers_all_settlements'):
            users = (users | scope_users(request.user)).distinct()
        for re in users:
            EmpReservers.objects.create(
                user_re=re,
                reserver_name=re.first_name,
                reserved_data=timezone.now(),
                id=obj
            )
        sync_order(obj.id)

        for f in myfile:
            uploadfile.objects.create(order=obj, files=f)

        from .auditlog import audit_decision, order_snapshot
        audit_decision(request.user, 'DECISION_CREATE', obj.id, after=order_snapshot(obj))
        return redirect('docmanag:get_qrar_detils', obj.id)
    else:
        context = {
            'QararKinds': QararKinds_list,
            'emp': emp,
            'resevers': resevers,
            'users_list': users_list,
            'emps_data': emps_data
        }
        context.update(form_context(request.user, users_list))

        return render(request, 'archive/home.html', context)


try:
    import pytesseract
except ImportError:
    pytesseract = None
from PIL import Image
from datetime import datetime
from django.utils import timezone
import re

# تحديد مسار Tesseract إذا لزم الأمر
if pytesseract is not None and os.name == 'nt':
    pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'



def extract_text_between_madda(text):
    start_keywords = ["ماده", "مادة", "مـــــادة" "مـــادة", "مــادة", "مـادة"]
    end_keywords = ["ماده", "مادة", "مـــــاده" "مـــاده", "مــاده", "مـاده"]
    start_index = None
    end_index = None

    # Find first occurrence of any start_keyword
    for keyword in start_keywords:
        if keyword in text:
            start_index = text.index(keyword)
            break

    # Find last occurrence of any end_keyword
    for keyword in reversed(end_keywords):
        if keyword in text:
            end_index = text.rindex(keyword)
            break

    if start_index is not None and end_index is not None:
        relevant_text = text[start_index:end_index]

        # Search for dates in the extracted relevant_text
        date_pattern = r'\d{1,2}/\d{1,2}/\d{4}'  # يمكن تعديل هذا النمط حسب التنسيق المتوقع للتواريخ
        dates_found = re.findall(date_pattern, relevant_text)

        # Join the dates found into a single string (optional step)
        dates_string = ', '.join(dates_found)

        return relevant_text
    else:
        return ""


@decision_creator_required
def EventCreateView_new_2(request, id):
    emps_data = []  # الموظفون يُجلبون أثناء الكتابة من api
    #QararKinds = HellpAll.objects.filter(catogry=39)    
    QararKind = QararKinds.objects.all()   
    emp = VSearch.objects.all()
    resevers = EmpReservers.objects.all()
    users_list = User.objects.all()
    if request.method == 'POST':
        order_code = request.POST.get('order_code')
        order_date = request.POST['order_date']
        do_order_from_date = request.POST['do_order_from_date']
        id_help = request.POST.get('kind', None)
        customSwitch = request.POST.get('customSwitch', None)
        customSwitch1 = request.POST.get('customSwitch1', None)
        customSwitch2 = request.POST.get('customSwitch2', None)
        customSwitch3 = request.POST.get('customSwitch3', None)
        customSwitch4 = request.POST.get('customSwitch4', None)
        customSwitch5 = request.POST.get('customSwitch5', None)
        emp_list = request.POST.getlist('emp_in', None)
        emps = VSearch.objects.filter(id__in=emp_list)
        emp_users_list = request.POST.getlist('resevers', None)
        users = User.objects.filter(id__in=emp_users_list)
        myfile = request.FILES.getlist("uploadFiles")
        note_1 = request.POST.get('order_note_1', '')

        if note_1.strip():  # Check if note_1 is not empty or contains only whitespace
            order_note_1 = note_1
        elif myfile:
            # استخراج النص من أول ملف صورة مرفوع
            try:
                image = Image.open(myfile[0])
                extracted_text = pytesseract.image_to_string(image, lang='ara')  # تأكد من استخدام اللغة العربية هنا
                relevant_text = extract_text_between_madda(extracted_text)
                order_note_1 = relevant_text
            except Exception as e:
                pass
                order_note_1 = ""
        else:
            order_note_1 = ""

        obj = OrdersPost.objects.create(
            order_code=order_code,
            order_date=datetime.strptime(order_date, '%Y-%m-%d'),
            do_order_from_date=datetime.strptime(do_order_from_date, '%Y-%m-%d'),
            order_note_1=order_note_1,
            #id_help=HellpAll.objects.get(id=id_help) if id_help else None,
            id_help=QararKinds.objects.get(id=id_help) if id_help else None,
            sector=id,
            reserved_date=timezone.now(),
        )

        if customSwitch == "True":
            obj.efect_tarkea = 1
        if customSwitch1 == "True":
            obj.efect_alwat = 1
        if customSwitch2 == "True":
            obj.efect_tqarer = 1
        if customSwitch3 == "True":
            obj.eskat_moda = 1
        if customSwitch4 == "True":
            obj.efect_1 = 1
        if customSwitch5 == "True":
            obj.efect_2 = 1
        obj.save()

        for ar in emps:
            emp_details = VSearch.objects.get(id=ar.id)
            # نجيب المسؤول من جدول التوزيع بناءً على المجال والدرجة
            # نجيب المسؤول من جدول التوزيع بناءً على المجال والدرجة
            try:
              distribution = DistributionTable.objects.get(
              field=emp_details.mgal,  # المجال
              level=emp_details.drga  # الدرجة/الرتبة
              )
              responsible_user = distribution.user  # User المسؤول
            except DistributionTable.DoesNotExist:
             responsible_user = None  # لو مفيش محدد المسؤولية نسيبها فارغة
            OrderDetails.objects.create(
                id=obj,
                emptid=ar.id,
                emp_name=emp_details.empname,
                code_order=order_code,
                job_name=emp_details.jobname,
                num_drga=emp_details.num_drga,
                num_drga_text=emp_details.drga,
                num_mgal=emp_details.num_mgal,
                num_mgal_text=emp_details.mgal,
                department=emp_details.deparments_code,
                department_text=emp_details.departments,
                sector=emp_details.sector,
                date1=emp_details.date1,
                last_drga=emp_details.last_drga,
                responsible_user=responsible_user
            )

        if request.POST.get('resevers_all_settlements'):
            users = (users | scope_users(request.user)).distinct()
        for re in users:
            EmpReservers.objects.create(
                user_re=re,
                reserver_name=re.first_name,
                reserved_data=timezone.now(),
                id=obj
            )
        sync_order(obj.id)

        for f in myfile:
            uploadfile.objects.create(order=obj, files=f)

        # return redirect('docmanag:get_qrar_detils', obj.id)
        return redirect('docmanag:order_details', obj.id)
    else:
        context = {
            'QararKind': QararKind,
            'emp': emp,
            'resevers': resevers,
            'users_list': users_list,
            'emps_data': emps_data
        }
        context.update(form_context(request.user, users_list))

        return render(request, 'archive/home_2.html', context)


from django.http import JsonResponse
from .models import Employee  # افترض انك عندك موديل باسم Employee

@login_required
def employee_search(request):
    query = request.GET.get('q', '')
    #employees = VSearch.objects.filter(empname__icontains=query,sector__in=[1, 2])#[:10]  # عدل حسب الحاجة
    employees = VSearch.objects.filter(
    Q(empname__icontains=query) | Q(id__icontains=query),  # البحث بالاسم أو الرقم
    sector__in=[1, 2])
    
    results = []
    for employee in employees:
        results.append({
            'id': employee.id,
            'empname': employee.empname,
            'mgal': employee.mgal
        })
    return JsonResponse(results, safe=False)


from django.http import JsonResponse
from django.contrib.auth import get_user_model
User = get_user_model()
from django.db.models import Q



# في views.py
from django.shortcuts import render
try:
    import pyinsane2  # optional: only needed on the scanner PC
except ImportError:
    pyinsane2 = None
import sys















@login_required
@require_POST
def destroy(request, id):
    orders = get_object_or_404(OrdersPost, id=id)
    if not _can_edit_order(request.user, orders):
        raise PermissionDenied
    _code = orders.order_code
    from .auditlog import audit_decision, order_snapshot
    audit_decision(request.user, 'DECISION_DELETE', id, before=order_snapshot(orders))
    with transaction.atomic():
        orders.delete()
        remove_order(id, _code)
    messages.success(request, 'تم حذف القرار')
    return redirect('docmanag:data_filter')

@login_required
def test(request):

    today = datetime.today()    
    if request.user.is_staff:
        all_count=OrdersPost.objects.all().count()    
        today_count=OrdersPost.objects.filter(order_date=today).count()
        notdone = Alldataforuser.objects.filter(done__isnull=True).count()
        done = Alldataforuser.objects.filter(done=1).count()
        #result = (NotReseved.objects.values('reserver_name').annotate(dcount=Count('done')).order_by())
        # result = Alldataforuser.objects.filter(user_re_id__isnull=False,done__isnull=True).values('reserver_name').order_by('reserver_name').annotate(total_price=Count('done')).annotate(price=Sum('done'))                           
        # all_users=User.objects.all() 
        # for i in  all_users:
        notdone_users = CountUsersNotReseved.objects.all()
    # context={
            
    else:
        all_count = Alldataforuser.objects.filter(user_re_id=request.user.id).count()
        today_count = Alldataforuser.objects.filter(user_re_id=request.user.id,order_date=today).count()
        notdone = Alldataforuser.objects.filter(user_re_id=request.user.id,done__isnull=True).count()
        done = Alldataforuser.objects.filter(user_re_id=request.user.id,done=1).count()
        #result = NotReseved.objects.filter(user_re_id__isnull=False,done__isnull=True).values('reserver_name').order_by('reserver_name').annotate(total_price=Count('done')).annotate(price=Sum('done'))                           
        notdone_users = CountUsersNotReseved.objects.all()
    # context={
    #             'reserv_all_count':all_count,
    #             'reserv_today_count':today_count,
    #             'notdone':notdone,
    #             'done':done,
    #             'result':result,
    #             'notdone_users':notdone_users           

    #         }
    
    #file_path = 'D:\\posta\\posta\\core\\\core\\staticfiles\\data.json'
       # تحديد المسار إلى مجلد static داخل تطبيقك
    # تحديد المسار إلى مجلد data داخل static في تطبيق docmanag
    data_dir = os.path.join(settings.BASE_DIR, 'static')
    file_path = os.path.join(data_dir, 'data.json')

    # احصل على بيانات الموظفين من قاعدة البيانات
    employees = VSearch.objects.filter(sector__in=[1, 2])
    results = [{'id': e.id, 'empname': e.empname, 'mgal': e.mgal} for e in employees]

    # تأكد من وجود المجلد الذي يحتوي على الملف
    os.makedirs(os.path.dirname(file_path), exist_ok=True)

    # اكتب البيانات في ملف JSON
    with open(file_path, 'w') as f:
        json.dump(results, f)



    if request.user.is_staff:
       context={
                'reserv_all_count':all_count,
                'reserv_today_count':today_count,
                'notdone':notdone,
                'done':done,
                 #'result':result,
                 'notdone_users':notdone_users           

            }

    else: 
        context={
                'reserv_all_count':all_count,
                'reserv_today_count':today_count,
                'notdone':notdone,
                'done':done,
                # 'result':result,
                 'notdone_users':notdone_users           

            }           
    return render(request, 'archive/index.html', context)
    
@login_required
def all_orders(request):
        all_orders=visible_orders(OrdersPost.objects.all(), request.user).order_by('-order_date', '-id')

        _adm = _is_archive_admin(request.user)
        _edit_all = _adm or _can_edit_order(request.user, OrdersPost(created_by_id=-1))
        _mine = set() if _edit_all or not can_create_decision(request.user) else set(OrdersPost.objects.filter(created_by_id=request.user.id).values_list('id', flat=True))
        return render(request, 'archive/data_table.html', {'all_orders':all_orders, 'can_edit_all': _edit_all, 'my_order_ids': _mine})
# from django.db.models import Q, query 
# def delivery_report(request):
#         today = datetime.now().date() 
        
#         #all_orders = OrdersPost.objects.filter(reserved_date__gte=today).exclude( order_code__in=[1021,1022,1023,1024,1025,1026,1031,1032])

#         #target_date = (reserved_date__year='2025', reserved_date__month='07',reserved_date__day='13')                                               
#         all_orders=OrdersPost.objects.filter(reserved_date__gte=today)#(reserved_date__gte=today)#(order_code__in=[1154,1132,1186,1187])#(reserved_date=date(2022,1,6))#(reserved_date__gte=today)
#         #lookups= (Q(efect_tarkea=1) | Q(efect_tqarer=1) )
#         #all_orders=OrdersPost.objects.all()
#         return render(request, 'archive/data_table_delivery.html', {'all_orders':all_orders})       


from django.db.models import Q
from datetime import datetime

@login_required
def delivery_report(request):
    # استقبال التاريخ من طلب الـ GET
    date_str = request.GET.get('report_date')
    
    if date_str:
        try:
            # تحويل النص إلى كائن تاريخ
            target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            # في حال وجود خطأ في تنسيق التاريخ نعود لليوم
            target_date = datetime.now().date()
    else:
        target_date = datetime.now().date()

    # التعديل الهام هنا: استخدام __date لضمان الفلترة الصحيحة 
    # سواء كان الحقل DateField أو DateTimeField
    all_orders = visible_orders(OrdersPost.objects.filter(reserved_date__date=target_date), request.user)
    
    context = {
        'all_orders': all_orders,
        'selected_date': target_date.strftime('%Y-%m-%d')
    }
    return render(request, 'archive/data_table_delivery.html', context)


def event(request):
    all_orders=OrdersPost.objects.all()
    events_list =AllAllData.objects.all()    
    filter = EventsFilter(request.GET, queryset=visible_orders(OrdersPost.objects.all(), request.user).order_by('-order_date', '-id'))

    context = {
                'events_list':events_list,
                'filter':filter,
                'all_orders':all_orders,


        }
    return render(request,'archive/calendar_last.html',context)  


def data_filter(request):
    if not request.GET:
       filter =EventsFilter(request.GET, queryset=OrdersPost.objects.none())
       
       
    else:   
       filter = EventsFilter(request.GET, queryset=visible_orders(OrdersPost.objects.all(), request.user))
       
    context={
              'filter':filter
            }
    return render(request,'archive/data_table _filter.html',context) 

# def emp_filter(request):
#     if request.GET is None:
#        filter =Empqrarat_Filter(request.GET, queryset=Empqrarat.objects.filter(order_code=100000000000))
       
#     else:   
#        filter = Empqrarat_Filter(request.GET, queryset=Empqrarat.objects.all())
       
#     context={
#               'filter':filter
#             }
#     return render(request,'archive/emp_table _filter.html',context) 


# def emp_filter(request):
#     if not request.GET:
#        filter =Empqrarat_Filter(request.GET,  queryset=Empqrarat.objects.none())
       
#     else:   
#        filter = Empqrarat_Filter(request.GET, queryset=Empqrarat.objects.all())
       
#     context={
#               'filter':filter
#             }
#     return render(request,'archive/emp_table _filter.html',context) 


# views.py
def emp_filter(request):
    query_params = request.GET
    # التحقق مما إذا كان هناك بحث فعلي (تجاوز مجرد وجود البارامترات الفارغة)
    has_filter = any(field in query_params for field in ['emptid', 'emp_name']) and any(query_params.values())

    if not has_filter:
        filter = Empqrarat_Filter(request.GET, queryset=Empqrarat.objects.none())
    else:
        filter = Empqrarat_Filter(request.GET, queryset=Empqrarat.objects.all().order_by('-order_date', '-id'))

    context = {
        'filter': filter,
        'has_filter': has_filter # سنستخدم هذا في القالب
    }
    return render(request, 'archive/emp_table _filter.html', context)



from django.db import connection




def get_qrar_detils(request,id):
    qrar_detils=OrderDetails.objects.filter(id=id)
    
    return  render(request,'test2.html',{'qrar_detils':qrar_detils})

@login_required
def scanner_app_file(request):
    """تقديم برنامج المسح المحلي للتحميل من داخل التطبيق.

    إن وُجد ملف exe مبني على السيرفر (SCANNER_APP_PATH) يُقدَّم كما هو بنوع
    application/octet-stream، فلا يحتاج جهاز المستخدم بايثون ولا فك ضغط.
    وإلا تُقدَّم حزمة ZIP مبنية من مجلد scanner_bridge في المستودع نفسه،
    فلا يبقى التحميل معطّلاً بسبب ملف ثنائي لم يُرفع إلى media.
    """
    from django.conf import settings as dj_settings
    from django.http import FileResponse, HttpResponse
    from .scanner_package import ZIP_NAME, build_bridge_zip

    path = getattr(dj_settings, 'SCANNER_APP_PATH', '') or ''
    if path and os.path.exists(path):
        resp = FileResponse(open(path, 'rb'), as_attachment=True, filename='scanner_app.exe')
        # نوع ثابت لا يعتمد على /etc/mime.types في السيرفر، حتى لا يخمّنه المتصفح
        # صفحةً أو يرفضه. الرابط يقدّم ملفاً ثنائياً واحداً فقط.
        resp['Content-Type'] = 'application/octet-stream'
        resp['Content-Length'] = str(os.path.getsize(path))
        resp['Cache-Control'] = 'no-store'
        return resp

    data = build_bridge_zip(getattr(dj_settings, 'BASE_DIR', ''))
    if not data:
        return HttpResponse(
            'برنامج الاسكانر غير متوفر على هذا السيرفر.',
            status=404, content_type='text/plain; charset=utf-8')
    resp = HttpResponse(data, content_type='application/zip')
    resp['Content-Disposition'] = 'attachment; filename="%s"' % ZIP_NAME
    resp['Content-Length'] = str(len(data))
    return resp


def all_detils(request,id):                                                        
    master       =get_object_or_404(OrdersPost, id=id)
    if not can_view_order(request.user, master):
        raise Http404
    qrar_detils  =OrderDetails.objects.filter(id=id) 
    emp_detils   =EmpReservers.objects.filter(id=id)
    uploadfiles  =uploadfile.objects.filter(order_id=id, is_hidden=False)
    firstfile    =uploadfile.objects.filter(order_id=id, is_hidden=False)[:1]
    obj = get_object_or_404(OrdersPost, id=id)
    myfile= request.FILES.getlist("uploadfoles")
    #return  render(request,'archive/invoice.html',{'qrar_detils':qrar_detils,'emp_detils':emp_detils,'master':master})    detils-pic.html
    for f in myfile:
            obj5=uploadfile.objects.create(order=OrdersPost.objects.get(id=obj.id),files=f) 

    from .editlog import logs_for
    rec_total = len(emp_detils)
    rec_done  = sum(1 for p in emp_detils if p.done)
    # نفس شرط زر «تعديل» في سجل القرارات: مدير الأرشيف، أو من يملك تعديل القرار، أو منشئ القرار
    _adm = _is_archive_admin(request.user)
    _edit_all = _adm or _can_edit_order(request.user, OrdersPost(created_by_id=-1))
    _mine = set() if _edit_all or not can_create_decision(request.user) else set(OrdersPost.objects.filter(created_by_id=request.user.id).values_list('id', flat=True))
    return  render(request,'archive/detils-pic2.html',{'qrar_detils':qrar_detils,'emp_detils':emp_detils,'master':master,'uploadfiles':uploadfiles,'firstfile':firstfile,'edit_logs':logs_for(id),'rec_total':rec_total,'rec_done':rec_done,'can_edit_all':_edit_all,'my_order_ids':_mine,'scan_bridge_url':getattr(settings,'SCANNER_BRIDGE_URL','http://127.0.0.1:8767'),'scan_bridge_token':getattr(settings,'SCANNER_BRIDGE_TOKEN','')}) 


def home(request):        
    #skills = OrdersPost.objects.all().prefetch_related('id__OrderDetails_set') # optimizing
    skills = OrdersPost.objects.all().prefetch_related('orderpostr') # optimizing 
    context = {'skills':skills}
    return render(request, 'archive/test.html', context)



def _kind_tabs(request, qs, base_params=None):
    """تصنيف القرارات حسب النوع بالعدد: شرائح تبويبات تُفلتر بمعرّف النوع (kind_id).
    الأعداد تُحسب من نفس مجموعة الصفحة (بعد فلتر الصفحة نفسه) لا من الإجمالي العام."""
    from django.db.models import Count, Min
    from urllib.parse import urlencode
    kid = (request.GET.get("kind_id") or "").strip()
    base = dict(base_params or {})
    tabs, total = [], 0
    for r in qs.values("id_help").annotate(n=Count("id"), name=Min("help_name")).order_by("-n", "name"):
        total += r["n"]
        d = dict(base)
        d["kind_id"] = r["id_help"] or 0
        tabs.append({"name": r["name"] or "بدون نوع", "n": r["n"],
                     "sel": str(r["id_help"] or 0), "qs": urlencode(d)})
    if kid.isdigit():
        qs = qs.filter(id_help__isnull=True) if int(kid) == 0 else qs.filter(id_help=int(kid))
    return qs, {"kind_tabs": tabs, "kind_total": total, "kind_all_qs": urlencode(base), "kind_sel": kid}


@login_required
def qrar_for_users(request):
    qrarat=Alldataforuser.objects.filter(user_re_id=request.user.id).order_by('-order_date', '-id') 
    qrarat, tabs = _kind_tabs(request, qrarat)
    context = {'qrarat':qrarat, **tabs}
    return render(request, 'archive/data_table_user.html', context)  

@login_required
def qrar_for_users_notdone(request):
    qrarat=Alldataforuser.objects.filter(user_re_id=request.user.id,done__isnull=True).order_by('-order_date', '-id') 
    qrarat, tabs = _kind_tabs(request, qrarat)
    context = {'qrarat':qrarat, **tabs}
    return render(request, 'archive/data_table_user_notdone.html', context) 


@login_required
def qrar_for_users_done(request):
    qrarat=Alldataforuser.objects.filter(user_re_id=request.user.id,done=1).order_by('-order_date', '-id') 
    qrarat, tabs = _kind_tabs(request, qrarat)
    context = {'qrarat':qrarat, **tabs}
    return render(request, 'archive/data_table_user_done.html', context)           

# def done(requset,id):
#     a=get_object_or_404(EmpReservers, id=id,user_re=requset.user)
#     a.done = 1
#     a.save()
#     return redirect('/qrardone')  





@login_required
@require_POST
def done(requset,id):
    #a = get_object_or_404 (EmpReservers, id=id,user_re=requset.user)
    a=get_object_or_404(EmpReservers, id=id,user_re=requset.user)
    a.done = 1
    a.save()
    sync_order(a.id_id)
    return redirect('/archive/qrarnotdone')    











@archive_admin_required
def remove_resever(request, id , user_re_id ):
    qs=get_object_or_404(EmpReservers, id=id,user_re_id=user_re_id) 
    _gone = (qs.reserver_name or str(user_re_id)) + (" (استلم)" if qs.done == 1 else "")
    _recv = set(EmpReservers.objects.filter(id=id, done=1).values_list('user_re_id', flat=True))
    rid = qs.reserver_id
    qs.delete()
    from .models import Alldataforuser
    Alldataforuser.objects.filter(id=id, user_re_id=user_re_id).delete()
    sync_order(id)
    _log_simple(request, id, "المنفذون المسؤولون عن الاستلام", [_gone], [], _recv)
    return redirect('docmanag:get_qrar_detils', id=id)   




        #{{ table_content | safe }}        



        
                
# def Reservers_add(request,id):
#     # if this is a POST request we need to process the form data
#     emps=EmpReservers.objects.filter(id=id)
#     all_users=User.objects.all()
#     if request.method == 'POST':
#         # create a form instance and populate it with data from the request:
#         form = EmpReserversForm(request.POST)
#         # check whether it's valid:
#         if form.is_valid():
#             # process the data in form.cleaned_data as required
#             # ...
#             # redirect to a new URL:
#             return redirect('docmanag:get_qrar_detils', id=id)

#     # if a GET (or any other method) we'll create a blank form
#     else:
#         form = EmpReserversForm()

#     return render(request, 'archive/Reservers_add_form.html', {'form': form,'emps':emps,'all_users':all_users})   



def Reservers_add(request,id):
        obj = get_object_or_404(OrdersPost, id=id)
        emps=EmpReservers.objects.filter(id=id)
        all_users=User.objects.all()
        #re=User.objects.filter(id=id)
        if request.method=='POST' and request.POST.get('all_settlements'):
           have = set(EmpReservers.objects.filter(id=obj.id).values_list('user_re_id', flat=True))
           _recv = set(EmpReservers.objects.filter(id=obj.id, done=1).values_list('user_re_id', flat=True))
           _added = []
           for su in scope_users(request.user):
               if su.id not in have:
                   EmpReservers.objects.create(user_re=su, reserver_name=su.first_name, reserved_data=datetime.now(), id=obj)
                   _added.append(su.first_name or su.username)
           sync_order(obj.id)
           _log_simple(request, obj.id, "المنفذون المسؤولون عن الاستلام", [], _added, _recv)
           return redirect('docmanag:get_qrar_detils', id=id)
        if request.method=='POST' :
           u_id = request.POST.get('emp_in') 
           #re=User.objects.filter(pk=u_id)
           user = User.objects.get(id=u_id)
           obj4=EmpReservers.objects.create(user_re_id=u_id,reserver_name=user.first_name,reserved_data=datetime.now(),id=OrdersPost.objects.get(id=obj.id))
           sync_order(obj.id)
           _log_simple(request, obj.id, "المنفذون المسؤولون عن الاستلام", [], [user.first_name or user.username],
                       set(EmpReservers.objects.filter(id=obj.id, done=1).values_list('user_re_id', flat=True)))
           return redirect('docmanag:get_qrar_detils', id=id)

        else:
            return render(request, 'archive/Reservers_add_form.html', {'emps':emps,'all_users':all_users})      



def lookups_search(request):
   # userslog(request,lookups_search) 
    if request.method == 'GET':
        query = request.GET.get('q')
       #books = EmplyDetailsOldView.objects.all()
        if query:
                query = query.split()
                q_obj = Q(
                    *[Q(('empname__icontains', item)) for item in query],_connector=Q.AND)
                    
                
                #print(q_obj)
                results = VSearch.objects.filter(q_obj)#.exclude(qempname__isnull=True).order_by('empname')
                # if request.method=='POST' :
                #     myfile            = request.FILES.getlist("uploadfoles")
                #     emp               = request.POST['emp']
                #     #uploadfile_record
                #     for f in myfile:
                #      obj5=uploadfile_record.objects.create(emp=emp,files=f)
   
        else:
            results= VSearch.objects.none()
            #results= VsearchView.objects.none()
        if mobile(request):
           return render(request, 'archive/search_lookup.html', {'results': results}) #'archive/search_lookup_mobile.html'
        else:   
            return render(request, 'archive/search_lookup.html', {'results': results})




@archive_admin_required
def up_file(request):
    if request.method == "POST":
        order_id = request.POST.get('order_id')
        order = OrdersPost.objects.filter(id=order_id).first() if order_id and str(order_id).isdigit() else None
        if order is None:
            messages.error(request, 'اختر القرار أولاً قبل رفع الملفات')
            return redirect("/archive/lookups_search")
        for f in request.FILES.getlist("uploadfiles"):
            uploadfile.objects.create(order=order, files=f)
        messages.success(request, 'تم رفع الملفات')
    return redirect("/archive/lookups_search")


def detils_user(request,id):
    detils_user=NotReseved.objects.filter(user_re_id=id)
    
    return  render(request,'archive/detils_user.html',{'detils_user':detils_user})    


from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


    # for i in meals:
    #             meal_data = Meal(
    #             name = i['strMeal'],
    #             category = i['strCategory'],
    #             instructions = i['strInstructions'],
    #             region = i['strArea'],
    #             slug = i['idMeal'],
    #             image_url = i['strMealThumb']
    #              )
    #             meal_data.save()
    #             all_meals = Meal.objects.all().order_by('-id')

    # return render (request, 'meals/meal.html', { "all_meals": 
    # all_meals} )


#functions useing AI:

from django.views.generic import ListView
from .models import OrdersPost
from django.utils import timezone 
from django.utils.timezone import timedelta










# from datetime import datetime, timedelta
# from django import forms
# from django.shortcuts import render




from django.shortcuts import render
from django.http import HttpResponseRedirect
from .models import Employee, Record
from django.core.files.uploadedfile import InMemoryUploadedFile
from PIL import Image
import io


from django.shortcuts import render
from .models import Employee

    



# views.py
from django.shortcuts import render, get_object_or_404
from .models import EmpFullData

def employee_detail(request, employee_id):
    # استرجاع بيانات الموظف بناءً على الـ ID
    employee = get_object_or_404(EmpFullData, id=employee_id)
    qrarat_emp =Empqrarat.objects.filter(emptid=employee_id)
    Onetadrg = HrTabtadrgOnetadrgView.objects.filter(id_emp=employee_id).order_by('date_datarg')
    return render(request, 'employee_detail.html', {'employee': employee,'qrarat_emp': qrarat_emp ,'Onetadrg': Onetadrg})






from .models import Document







from django.shortcuts import render, redirect, get_object_or_404
from .models import Document
from django.contrib.auth import get_user_model
User = get_user_model()



# from django.db.models import Max

# def filter_tab_tadrg(emp_id):
#     # جلب أكبر قيمة من id_tadrg
#     max_id_tadrg = TabTadrg.objects.aggregate(max_id=Max('id_tadrg'))['max_id']

#     # الحصول على القيمة id_t_606 للصف اللي فيه id_tadrg هو الأكبر
#     id_t_606_value = TabTadrg.objects.filter(id_tadrg=max_id_tadrg).values('id_t_606').first()['id_t_606']

#     # فلترة الصفوف بناءً على id_emp و id_t_606
#     filtered_rows = TabTadrg.objects.filter(id_emp=emp_id, id_t_606=id_t_606_value)

#     return filtered_rows


from django.http import JsonResponse
from django.core.serializers import serialize
from django.views.decorators.http import require_GET
from django.utils.dateparse import parse_date
from .models import OrdersPost
from .templatetags.qrar_detils import get_qrar_detils

def orders_page(request):
    QararKind = QararKinds.objects.all() 
    return render(request, 'archive/orders_page.html', {'QararKind': QararKind})



@require_GET
@login_required
def get_qrar_details_ajax(request, id):
    details_html = get_qrar_detils(id)
    return JsonResponse({'details_html': details_html})

@require_GET
@login_required
def search_orders(request):
    order_code = request.GET.get('order_code')
    order_kind = request.GET.getlist('order_kind[]')
    #emp_name = request.GET.get('emp_name')
    order_name  = request.GET.get('order_name')
    emp_id = request.GET.get('emp_id')
    order_year = request.GET.get('order_year')
    from_date = request.GET.get('from_date')
    to_date = request.GET.get('to_date')

    orders = visible_orders(OrdersPost.objects.all(), request.user).order_by('-order_date', '-id')

    if order_code:
        orders = orders.filter(order_code__icontains=order_code)

    if order_kind:
        orders = orders.filter(order_kind__id__in=order_kind)

    if order_name:
        orders = orders.filter(id_help__help_name__icontains=order_name )

    # if emp_name:
    #     orders = orders.filter(id_help__help_name__icontains=emp_name )    

    if emp_id:
        orders = orders.filter(id_help__id=emp_id)

    if order_year:
        orders = orders.filter(order_date__year=order_year)

    if from_date:
        from_date_parsed = parse_date(from_date)
        if from_date_parsed:
            orders = orders.filter(order_date__gte=from_date_parsed)

    if to_date:
        to_date_parsed = parse_date(to_date)
        if to_date_parsed:
            orders = orders.filter(order_date__lte=to_date_parsed)

    data = [
        {   "id": order.id,
            "order_code": order.order_code,
            #"order_kind": order.order_kind.order_name if order.order_kind else "",
            "order_date": order.order_date.strftime('%Y-%m-%d') if order.order_date else "",
            "do_order_from_date": order.do_order_from_date.strftime('%Y-%m-%d') if order.do_order_from_date else "",
            "emp_id": order.id_help.id if order.id_help else "",
            #"emp_name": order.id_help.help_name if order.id_help else "",
            "order_name": order.id_help.help_name if order.id_help else "",
            "notes": order.order_note_1 or ""
        }
        for order in orders
    ]

    return JsonResponse({"results": data}, safe=False)




# def order_details(request, id):                                                         
#     master       =OrdersPost.objects.get(id=id)
#     qrar_detils  =OrderDetails.objects.filter(id=id) 
#     emp_detils   =EmpReservers.objects.filter(id=id)
#     uploadfiles  =uploadfile.objects.filter(order_id=id)
#     firstfile    =uploadfile.objects.filter(order_id=id)[:1]
#     obj = OrdersPost.objects.get(id=id)
#     myfile= request.FILES.getlist("uploadfoles")
#     #return  render(request,'archive/invoice.html',{'qrar_detils':qrar_detils,'emp_detils':emp_detils,'master':master})    detils-pic.html
#     for f in myfile:
#             obj5=uploadfile.objects.create(order=OrdersPost.objects.get(id=obj.id),files=f)

#     return render(request, 'archive/partials/details_modal.html', {
#         'qrar_detils': qrar_detils,
#         'emp_detils': emp_detils,
#         'master': master,
#         'uploadfiles': uploadfiles,
#         'firstfile': firstfile
#     })

from django.shortcuts import redirect
from django.contrib import messages

@login_required
def order_details(request, id):                                                         
    master       = get_object_or_404(OrdersPost, id=id)
    if not can_view_order(request.user, master):
        raise Http404
    qrar_detils  = OrderDetails.objects.filter(id=id) 
    emp_detils   = EmpReservers.objects.filter(id=id)
    uploadfiles  = uploadfile.objects.filter(order_id=id, is_hidden=False)
    firstfile    = uploadfile.objects.filter(order_id=id, is_hidden=False)[:1]

    # لو المستخدم رفع صورة
    if request.method == 'POST' and 'upload_image_btn' in request.POST:
        myfiles = request.FILES.getlist("uploadFiles")  # صححنا الاسم هنا

        for f in myfiles:
            uploadfile.objects.create(order=master, files=f)

        messages.success(request, "✅ تم رفع الصور بنجاح.")
        return redirect('docmanag:order_details', id=id)  # رجع لنفس الصفحة بعد رفع الصورة

    return render(request, 'archive/partials/details_modal.html', {
        'qrar_detils': qrar_detils,
        'emp_detils': emp_detils,
        'master': master,
        'uploadfiles': uploadfiles,
        'firstfile': firstfile,
        'edit_logs': __import__('docmanag.editlog', fromlist=['logs_for']).logs_for(id)
    })


from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from datetime import datetime
from django.utils import timezone
from .models import OrdersPost, OrderDetails, EmpReservers, uploadfile, VSearch, QararKinds




from django.shortcuts import render
from django.db import connection



def date_calc (request):

    return render(request, "archive/date_calc.html")

@login_required
@require_POST
def executor_favorite_toggle(request, user_id):
    """إضافة/إزالة منفذ من مفضلة المستخدم الحالي (تخص صاحبها فقط)."""
    from .models import ExecutorFavorite
    target = get_object_or_404(User, id=user_id, is_active=True)
    row = ExecutorFavorite.objects.filter(owner=request.user, target=target).first()
    if row:
        row.delete()
        return JsonResponse({"favorite": False})
    ExecutorFavorite.objects.create(owner=request.user, target=target)
    return JsonResponse({"favorite": True})


@login_required
@require_POST
def executor_group_save(request):
    """حفظ مجموعة منفذين باسم من اختيار المستخدم (إنشاء أو تحديث بنفس الاسم)."""
    from .models import ExecutorGroup
    name = (request.POST.get('name') or '').strip()[:80]
    ids = [int(x) for x in request.POST.getlist('ids') if str(x).isdigit()]
    if not name or not (ids or request.POST.getlist('units')):
        return JsonResponse({"error": "الاسم والأعضاء مطلوبان"}, status=400)
    from organization.models import OrgUnit
    from .distribution import form_context, groups_data
    uids = [int(x) for x in request.POST.getlist('units') if str(x).isdigit()]
    members = list(User.objects.filter(id__in=ids, is_active=True))
    g, _ = ExecutorGroup.objects.get_or_create(owner=request.user, name=name)
    g.members.set(members)
    g.units.set(OrgUnit.objects.filter(id__in=uids))
    tree = form_context(request.user, User.objects.filter(is_active=True))["scope_tree"]
    return JsonResponse([x for x in groups_data(request.user, tree) if x["id"] == g.id][0])


@login_required
@require_POST
def executor_group_delete(request, group_id):
    from .models import ExecutorGroup
    get_object_or_404(ExecutorGroup, id=group_id, owner=request.user).delete()
    return JsonResponse({"deleted": True})


@archive_admin_required
def numbering_settings(request):
    """إعداد سنة ترقيم القرارات (للمسؤول فقط): ميلادية أو مالية + قيمة السنة."""
    from . import numbering
    kind, year = numbering.current()
    msg = ""
    if request.method == 'POST':
        k = 2 if request.POST.get('kind') == '2' else 1
        y = (request.POST.get('year') or '').strip()
        if y.isdigit() and 1900 <= int(y) <= 2200:
            from .models import NumberingSetting
            from .auditlog import audit_decision
            audit_decision(request.user, 'NUMBERING_SETTING_UPDATE', 1, before={'kind': kind, 'year': year}, after={'kind': k, 'year': int(y)})
            NumberingSetting.objects.update_or_create(pk=1, defaults={"kind": k, "year": int(y), "updated_by_id": request.user.id})
            kind, year = k, int(y)
            msg = "تم الحفظ."
        else:
            msg = "السنة غير صحيحة (من 1900 إلى 2200)."
    return render(request, 'archive/numbering_settings.html', {"kind": kind, "year": year, "label": numbering.label(year, kind), "msg": msg})
