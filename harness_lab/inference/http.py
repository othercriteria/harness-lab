"""Reject redirects from local inference and readiness endpoints."""

import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Raising here bypasses urllib's normal close before following a redirect.
        fp.close()
        raise ValueError("Redirects disabled for local model requests")
