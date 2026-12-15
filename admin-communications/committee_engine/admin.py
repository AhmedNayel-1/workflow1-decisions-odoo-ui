from django.contrib import admin

from .models import Committee, CommitteeAccess, CommitteeMember, CommitteeSession, SessionTopic

for model in (Committee, CommitteeMember, CommitteeAccess, CommitteeSession, SessionTopic):
    admin.site.register(model)
