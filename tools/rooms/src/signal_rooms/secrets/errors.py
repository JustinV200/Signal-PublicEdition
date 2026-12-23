"""SecretStoreError: what protecting or unprotecting a secret can fail with.

Messages are safe to show: they never hold a secret or key.
"""


class SecretStoreError(Exception):
    """The secret store couldn't protect or unprotect: wrong user or key, tampered or corrupt
    blob, different entropy, or the key itself couldn't be read or stored.
    """
