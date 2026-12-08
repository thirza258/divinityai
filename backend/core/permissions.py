from rest_framework.permissions import BasePermission


class IsStaff(BasePermission):
    """Administrative endpoints require an active staff account."""

    message = 'Administrator access is required.'

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_staff)


class IsOwner(BasePermission):
    """Object ownership check used by private resources.

    Views still filter querysets by ``request.user``; this permission is the
    second line of defence for object-level access.
    """

    owner_field = 'user'

    def has_object_permission(self, request, view, obj):
        owner = getattr(obj, getattr(view, 'owner_field', self.owner_field), None)
        return bool(owner is not None and owner == request.user)