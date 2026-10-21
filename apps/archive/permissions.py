"""
Archive (company files) permissions — always checked server-side.

"Manage company files" is a yes/no switch per user (`User.can_manage_files`),
applied to every company at once:
  * no  -> the user can't reach the archive at all.
  * yes -> browse, download, upload and move files to the trash in every company.
Permanent delete is for admins only (admins always have the switch on).
"""

from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import PermissionDenied

from apps.core.permissions import IsStaffMember


class FileAction:
    VIEW = 'view'
    UPLOAD = 'upload'
    DELETE = 'delete'
    PURGE = 'purge'


DENIED_MESSAGES = {
    FileAction.VIEW: _('You do not have permission to view company files.'),
    FileAction.UPLOAD: _('You do not have permission to upload company files.'),
    FileAction.DELETE: _('You do not have permission to delete company files.'),
    FileAction.PURGE: _('Only administrators can permanently delete files.'),
}


def can_access_files(user, action):
    if not (user and user.is_authenticated and user.is_active):
        return False
    if user.is_admin:
        return True
    if action == FileAction.PURGE:
        return False
    return user.can_manage_files


def ensure_file_access(user, action):
    if not can_access_files(user, action):
        raise PermissionDenied(DENIED_MESSAGES[action])


class HasFilesAccess(IsStaffMember):
    message = DENIED_MESSAGES[FileAction.VIEW]

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.has_files_access
