from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.audit.models import AuditLog
from apps.audit.services import log_action


class AuditMixin:
    """Writes an AuditLog entry for every create / update / delete of a ModelViewSet."""

    def get_create_kwargs(self):
        return {}

    def perform_create(self, serializer):
        instance = serializer.save(**self.get_create_kwargs())
        log_action(self.request, AuditLog.Action.CREATE, instance)

    def perform_update(self, serializer):
        instance = serializer.save()
        log_action(
            self.request, AuditLog.Action.UPDATE, instance,
            changes={'fields': sorted(serializer.validated_data.keys())},
        )

    def perform_destroy(self, instance):
        snapshot = {
            'object_type': instance._meta.model_name,
            'object_id': str(instance.pk),
            'object_repr': str(instance)[:255],
            'company_id': getattr(instance, 'company_id', None),
        }
        instance.delete()
        log_action(self.request, AuditLog.Action.DELETE, **snapshot)


class ReorderSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField(min_value=1), allow_empty=False, max_length=1000)


class ReorderMixin:
    """POST <list>/reorder/ {"ids": [3, 1, 2]} — drag & drop ordering (sets `order`)."""

    @action(detail=False, methods=['post'], serializer_class=ReorderSerializer)
    def reorder(self, request):
        serializer = ReorderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ids = serializer.validated_data['ids']
        model = self.get_queryset().model
        positions = {pk: index for index, pk in enumerate(ids)}
        objects = list(model.objects.filter(pk__in=ids))
        if len(objects) != len(set(ids)):
            return Response({'detail': _('Some ids do not exist.')}, status=status.HTTP_400_BAD_REQUEST)
        for obj in objects:
            obj.order = positions[obj.pk]
        with transaction.atomic():
            model.objects.bulk_update(objects, ['order'])
        # bulk_update sends no signals: views define after_reorder() to refresh the website.
        after_reorder = getattr(self, 'after_reorder', None)
        if after_reorder is not None:
            after_reorder(objects)
        log_action(
            request, AuditLog.Action.UPDATE,
            object_type=model._meta.model_name, object_repr='reorder', changes={'ids': ids},
        )
        return Response({'detail': _('Order saved.')})
