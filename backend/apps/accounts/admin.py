from django.contrib import admin

from .models import Company, Invite, User

admin.site.register(Company)
admin.site.register(User)
admin.site.register(Invite)
