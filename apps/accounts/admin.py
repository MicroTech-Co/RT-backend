from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import BaseUserCreationForm
from django.contrib.auth.forms import UserChangeForm as BaseUserChangeForm
from django.utils.translation import gettext_lazy as _

from .models import User


class UserCreationForm(BaseUserCreationForm):
    class Meta:
        model = User
        fields = ('email', 'full_name', 'role', 'can_manage_files')


class UserChangeForm(BaseUserChangeForm):
    class Meta:
        model = User
        fields = '__all__'


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    ordering = ['email']
    list_display = ['email', 'full_name', 'role', 'can_manage_files', 'is_active', 'totp_enabled', 'last_login']
    list_filter = ['role', 'can_manage_files', 'is_active', 'totp_enabled']
    search_fields = ['email', 'full_name']
    readonly_fields = ['last_login', 'last_login_ip', 'date_joined', 'totp_enabled']
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        (_('Profile'), {'fields': ('full_name', 'role', 'can_manage_files')}),
        (_('Status'), {'fields': ('is_active', 'is_staff', 'is_superuser', 'totp_enabled')}),
        (_('Activity'), {'fields': ('last_login', 'last_login_ip', 'date_joined')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'full_name', 'role', 'can_manage_files', 'password1', 'password2'),
        }),
    )
    filter_horizontal = []
