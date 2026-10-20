"""
Dashboard permissions.

Role matrix (enforced here and in each view — never by hiding buttons in the UI):

| Permission                    | Admin | Content manager | Employee                  |
|-------------------------------|-------|-----------------|---------------------------|
| Manage users & permissions    | yes   | no              | no                        |
| Add / edit companies          | yes   | yes             | no                        |
| View company files            | yes   | yes / no (*)    | yes / no (*)              |
| Upload files                  | yes   | yes (*)         | if access level >= upload |
| Delete file (to trash)        | yes   | yes (*)         | if access level = manage  |
| Permanent delete              | yes   | no              | no                        |
| Publish portfolio & blog      | yes   | yes             | drafts only               |
| Audit log                     | yes   | no              | no                        |

(*) "View company files" is a yes/no switch per user (`User.can_view_files`).
    A user who can't view files can't reach the archive at all.
"""

from django.conf import settings
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission


def mfa_verified(request):
    if not settings.TOTP_REQUIRED:
        return True
    token = request.auth
    return bool(token is not None and hasattr(token, 'get') and token.get('mfa', False))


class IsStaffMember(BasePermission):
    """Active employee whose session passed two-factor verification."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated and user.is_active):
            return False
        if not mfa_verified(request):
            raise PermissionDenied(
                detail=_('Two-factor verification is required. Set up or verify your authenticator code.'),
                code='mfa_required',
            )
        return True


class IsAdminRole(IsStaffMember):
    message = _('Only administrators can perform this action.')

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.is_admin


class IsContentManager(IsStaffMember):
    """Admin or content manager."""

    message = _('Only administrators and content managers can perform this action.')

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.can_manage_content
