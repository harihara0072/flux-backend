# users/authentication.py
from rest_framework.authentication import SessionAuthentication


class CookieSessionAuthentication(SessionAuthentication):
    """
    DRF's stock SessionAuthentication.authenticate_header() returns None by
    design, so an unauthenticated request whose ONLY configured authenticator
    is SessionAuthentication gets its NotAuthenticated/AuthenticationFailed
    response coerced from 401 to 403 (DRF's get_authenticate_header() only
    consults the first configured authenticator). Since flux-frontend's
    apiClient branches on 401 specifically (isAxiosError checks), this
    subclass supplies a WWW-Authenticate header so those responses stay 401.
    """

    def authenticate_header(self, request):
        return "Session"
