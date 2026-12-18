from rest_framework import serializers


class TenantQuerySetMixin:
    """Every query on a tenant-owned model is filtered by the caller's company."""

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        return qs.filter(company_id=self.request.user.company_id)

    def perform_create(self, serializer):
        serializer.save(company=self.request.user.company)


class TenantPrimaryKeyRelatedField(serializers.PrimaryKeyRelatedField):
    """FK input only resolves to rows of the caller's company (blocks cross-tenant references)."""

    def get_queryset(self):
        qs = super().get_queryset()
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return qs.none()
        return qs.filter(company_id=request.user.company_id)
