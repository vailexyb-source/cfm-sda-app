"""Test-only secrets, used when the environment (CI) does not provide them.

Environment variables override .env, so a developer's real .env values still win locally.
"""

import base64
import os

os.environ.setdefault("JWT_SECRET", "test-only-jwt-secret-" + "x" * 32)
os.environ.setdefault("ENCRYPTION_KEY", base64.b64encode(b"k" * 32).decode())
