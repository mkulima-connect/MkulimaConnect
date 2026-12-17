"""Axes backend that tolerates programmatic authentication without a request."""

from axes.backends import AxesBackend


class RequestAwareAxesBackend(AxesBackend):
    """Skip Axes checks when ``authenticate()`` is called without a request.

    Django's test client and management commands call ``authenticate()``
    without an HTTP request. Real login views always supply one, so throttling
    remains active for web requests while those internal callers keep working.
    """

    def authenticate(self, request=None, username=None, password=None, **kwargs):
        if request is None:
            return None
        return super().authenticate(
            request,
            username=username,
            password=password,
            **kwargs,
        )
