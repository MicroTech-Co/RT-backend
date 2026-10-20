"""
Archive (company files) permissions — always checked server-side.

"View company files" is a yes/no switch per user (`User.can_view_files`):
  * no  -> the user can't reach the archive at all (any company).
  * yes -> the user can browse and download files of every company.
Writing on top of viewing:
  * admin            -> everything, including permanent delete.
  * content manager  -> upload + move to trash on every company.
  * employee         -> upload if his CompanyAccess level for that company is
                        `upload` or `manage`; trash only with `manage`.
"""

from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import PermissionDenied

from apps.companies.models import CompanyAccess
from apps.core.permissions import IsStaffMember


class FileAction:
    VIEW = 'view'
    UPLOAD = 'upload'
    DELETE = 'delete'
    PURGE = 'purge'


LEVELS_ALLOWED = {
    FileAction.UPLOAD: {CompanyAccess.Level.UPLOAD, CompanyAccess.Level.MANAGE},
    FileAction.DELETE: {CompanyAccess.Level.MANAGE},
}

DENIED_MESSAGES = {
    FileAction.VIEW: _('You do not have permission to view company files.'),
    FileAction.UPLOAD: _('You do not have permission to upload files to this company.'),
    FileAction.DELETE: _('You do not have permission to delete files of this company.'),
    FileAction.PURGE: _('Only administrators can permanently delete files.'),
}


def _company_levels(user):
    """{company_id: level} for the user, cached on the user object for the request."""
    levels = getattr(user, '_rt_company_levels', None)
    if levels is None:
        levels = dict(CompanyAccess.objects.filter(user=user).values_list('company_id', 'level'))
        user._rt_company_levels = levels
    return levels


def company_access_level(user, company_id):
    return _company_levels(user).get(company_id)


def can_access_files(user, company_id, action):
    if not (user and user.is_authenticated and user.is_active):
        return False
    if user.is_admin:
        return True
    if not user.can_view_files:
        return False
    if action == FileAction.VIEW:
        return True
    if action == FileAction.PURGE:
        return False
    if user.is_content_manager:
        return True
    return company_access_level(user, company_id) in LEVELS_ALLOWED[action]


def ensure_file_access(user, company_id, action):
    if not can_access_files(user, company_id, action):
        raise PermissionDenied(DENIED_MESSAGES[action])


def deletable_company_ids(user):
    """None = every company; otherwise the set of company ids the user may trash/restore in."""
    if user.is_admin or (user.is_content_manager and user.can_view_files):
        return None
    if not user.can_view_files:
        return set()
    return {cid for cid, level in _company_levels(user).items() if level in LEVELS_ALLOWED[FileAction.DELETE]}


class HasFilesAccess(IsStaffMember):
    message = DENIED_MESSAGES[FileAction.VIEW]

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.has_files_access
