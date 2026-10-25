"""
Dashboard permissions.

Role matrix (enforced here and in each view — never by hiding buttons in the UI):

| Permission                    | Admin | Content manager | Employee     |
|-------------------------------|-------|-----------------|--------------|
| Manage users & permissions    | yes   | no              | no           |
| Add / edit companies          | yes   | yes             | no           |
| View / upload / trash files   | yes   | yes / no (*)    | yes / no (*) |
| Permanent delete              | yes   | no              | no           |
| Works, blog, services, team,  | yes   | yes             | drafts only  |
| testimonials (publish/order)  |       |                 | (**)         |
| Site settings                 | yes   | yes             | read only    |
| Contact messages              | yes   | yes             | no           |
| Audit log                     | yes   | no              | no           |

(*) "Manage company files" is one yes/no switch per user (`User.can_manage_files`)
    that covers every company. A user without it can't reach the archive at all.
(**) Employees add unpublished drafts and edit/delete only their own drafts; attaching
    archive media to a work also needs "manage company files".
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
