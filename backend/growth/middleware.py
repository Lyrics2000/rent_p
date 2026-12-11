"""The workspace and the admin are not translated yet, so they stay in one language from top to bottom."""
from django.utils import translation


def english_workspace(get_response):
    def middleware(request):
        if not request.path.startswith(('/workspace/', '/admin/', '/numbers/')):
            return get_response(request)
        with translation.override('en'):
            return get_response(request)
    return middleware
