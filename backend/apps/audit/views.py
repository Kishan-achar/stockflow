from rest_framework import viewsets

from apps.core.permissions import ADMIN_ONLY
from apps.core.tenancy import TenantQuerySetMixin

from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogViewSet(TenantQuerySetMixin, viewsets.ReadOnlyModelViewSet):
    queryset = AuditLog.objects.select_related("actor")
    serializer_class = AuditLogSerializer
    read_roles = ADMIN_ONLY
    filterset_fields = ["action", "entity_type", "actor"]
    ordering_fields = ["created_at"]
