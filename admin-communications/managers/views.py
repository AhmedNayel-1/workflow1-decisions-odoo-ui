from django.shortcuts import render ,redirect ,get_object_or_404
from .forms import m_managersForm ,d_managersForm 
from .models import m_managers,d_managers,types 
from django.db.models import Q
import re
from django.views import generic
from django.contrib import messages
# Create your views here.
def mobile(request):
        #    """Return True if the request comes from a mobile device."""

    MOBILE_AGENT_RE=re.compile(r".*(iphone|mobile|androidtouch)",re.IGNORECASE)

    if MOBILE_AGENT_RE.match(request.META.get('HTTP_USER_AGENT', '')):
        return True
    else:
        return False


# def managers_presonal(request):
    
#     form = m_managersForm(request.POST or None )
#     if form.is_valid():
#           #form.save(commit=False)
#           form.save()  
#           #return redirect('docmanag:items-list2' ,id)
#           return redirect('/')
#     return render(request, 'managers_presonal.html', {'form': form})  




def managers_presonal_edit(request, id):
    instance = m_managers.objects.get(pk=id)
    form = m_managersForm(request.POST or None , instance=instance)
    if form.is_valid():
          form.save(commit=False)
          form.save()  
          return redirect('/archive/')
    return render(request, 'archive/managers_presonal_edit.html', {'form': form})  



def lookups_search(request):
   # userslog(request,lookups_search) 
    Patients= m_managers.objects.all()
    if request.method == 'GET':
        query= request.GET.get('q')
      
        submitbutton= request.GET.get('submit')

        if query is not None:
            lookups= Q(name__icontains=query) #| Q(id__icontains=query) | Q(National_ID__icontains=query)
            
            #emptid=query
            results= m_managers.objects.filter(lookups)#.distinct()
            #results= EmplyDetailsOldView.objects.all()
            context={'results': results,
                     'submitbutton': submitbutton,
                    #  'Patients':Patients
                     }
        else:
            results= m_managers.objects.all()
        if mobile(request):
           #return render(request, 'archive/search_lookup_mobile.html', {'results': results}) 
           return render(request, 'archive/search_lookup_mobile.html', {'results': results}) 
        else:   
            return render(request, 'archive/search_lookup.html', {'results': results})      



def emp_data(request,id):
   # userslog(request,emp_data) 
    emp_data=m_managers.objects.get(pk=id)
    experiences=d_managers.objects.filter(m_id=id,d_type=2)
    qualifications=d_managers.objects.filter(m_id=id,d_type=6)
    training=d_managers.objects.filter(m_id=id,d_type=4)
    punishment=d_managers.objects.filter(m_id=id,d_type=5)
    jobs=d_managers.objects.filter(m_id=id,d_type=1)
    object_list2=d_managers.objects.filter(m_id=id,d_type=1)
    context={   
        'emp_data':emp_data ,
        'experiences':experiences ,
        'qualifications':qualifications ,
        'training':training ,
        'punishment':punishment ,
        'jobs':jobs ,

    
    }
    return render(request,'archive/emp_data.html', context)               




# def detils(request):
# 	context ={}

# 	# create object of form
# 	form = d_managersForm(request.POST or None)
	
# 	# check if form data is valid
# 	if form.is_valid():
# 		# save the form data to model
# 		form.save()
#         return redirect('/')
       
#     #context['form']= form
#     return render(request, "archive/managers_presonal_edit.html", context)


def detils(request,id,type_id):
    emp_id=m_managers.objects.get(pk=id)
    type_idd=types.objects.get(id=type_id)
    if request.method == "POST":
            form = d_managersForm(request.POST, request.FILES)
            if form.is_valid():
                new_form=form.save(commit=False)
                new_form.m_id=emp_id.id
                new_form.d_type=types.objects.get(id=type_id)               
                new_form.save()
                messages.success(request, ('Your movie was successfully added!'))
            else:
                messages.error(request, 'Error saving form')
            
            
            return redirect("managers:emp_data" ,id)
    form = d_managersForm()
        
    return render(request, "archive/managers_presonal_edit.html", {'form':form})    


def detils_update(request, id,empid):
    instance = d_managers.objects.get(id=id)
    form = d_managersForm(request.POST or None , instance=instance)
    if form.is_valid():
          form.save(commit=False)
          form.save()  
          return redirect("managers:emp_data" ,empid)
    return render(request, 'archive/managers_presonal_edit.html', {'form': form})  

# def detils_update(request,id):
#     obj = get_object_or_404(d_managers, id=id)
#     form = d_managersForm(request.POST or None,instance=obj)
#     if request.method == "POST":
#             new_form = d_managersForm(request.POST)
#             if new_form.is_valid():
#                 new_form.save()
#                 messages.success(request, ('Your movie was successfully added!'))
#             else:
#                 messages.error(request, 'Error saving form')
            
            
#             return redirect("/")
#     form = d_managersForm()
        
#     return render(request, "archive/managers_presonal_edit.html", {'form':form})        



def destroy(request, id):
    orders = d_managers.objects.get(id=id)
    iid=orders.m_id
    orders.delete()
    return redirect("managers:emp_data" ,iid)