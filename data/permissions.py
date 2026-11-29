from rest_framework.permissions import SAFE_METHODS, BasePermission


class ReadAnyoneAddWithTokenChangeStaff(BasePermission):
    """Who can do what through the API.

    - Anyone can read (GET, HEAD, OPTIONS).
    - Any logged-in user or API token can add (POST). That is all 3kdb does,
      including the eternal powers and satchel posts that update a character's rows.
    - Changing or deleting a record by id (PUT, PATCH, DELETE) needs a staff
      account. A 3kdb token belongs to a non-staff user, so if it leaks it can
      add junk but can't edit or wipe what's already there.
    """

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if request.method == 'POST':
            return True
        return user.is_staff
