from .actions import unread_counts


def unread(request):
    """Counts for the header, and whether the user has a workspace."""
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {}
    return {'unread': unread_counts(user), 'has_workspace': hasattr(user, 'agent_profile')}
