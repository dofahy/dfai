"""
Alternative Flask session interface.

Considered but not implemented.
HMAC-SHA256 increases cookie size without a
meaningful security benefit for dfai.
"""

import hashlib

from flask.sessions import SecureCookieSessionInterface


class SHA256SessionInterface(SecureCookieSessionInterface):
    digest_method = staticmethod(hashlib.sha256)
