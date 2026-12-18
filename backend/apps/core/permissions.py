from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.models import Role

ALL_ROLES = frozenset({Role.ADMIN, Role.MANAGER, Role.STAFF})
ADMIN_ONLY = frozenset({Role.ADMIN})
ADMIN_MANAGER = frozenset({Role.ADMIN, Role.MANAGER})


class RolePermission(BasePermission):
    """
    Views declare `read_roles` / `write_roles`. Default: everyone reads, only admins write
    (deny-by-default for anything a developer forgets to annotate).
    The role is read from the DB user on every request, so role changes and
    deactivation take effect immediately, not when the JWT expires.
    """

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated and user.is_active and user.company_id):
            return False
        if request.method in SAFE_METHODS:
            roles = getattr(view, "read_roles", ALL_ROLES)
        else:
            roles = getattr(view, "write_roles", ADMIN_ONLY)
        return user.role in roles

    def has_object_permission(self, request, view, obj):
        # Defence in depth on top of queryset scoping.
        company_id = getattr(obj, "company_id", None)
        return company_id is None or company_id == request.user.company_id
