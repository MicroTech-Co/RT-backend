from apps.core.utils import get_client_ip, get_user_agent

from .models import AuditLog


def log_action(
    request,
    action,
    obj=None,
    *,
    user=None,
    company_id=None,
    object_type='',
    object_id='',
    object_repr='',
    changes=None,
):
    """
    Record an audit entry. `request` may be None (Celery tasks); `obj` fills
    object_type / object_id / object_repr / company automatically.
    """
    if user is None and request is not None:
        request_user = getattr(request, 'user', None)
        if request_user is not None and request_user.is_authenticated:
            user = request_user

    if obj is not None:
        object_type = object_type or obj._meta.model_name
        object_id = object_id or str(obj.pk)
        object_repr = object_repr or str(obj)
        if company_id is None:
            if obj._meta.label == 'companies.Company':
                company_id = obj.pk
            else:
                company_id = getattr(obj, 'company_id', None)

    return AuditLog.objects.create(
        user=user,
        action=action,
        object_type=object_type or '',
        object_id=str(object_id or ''),
        object_repr=(object_repr or '')[:255],
        company_id=company_id,
        changes=changes or {},
        ip=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
