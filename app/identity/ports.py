"""Port d'identité (pur) : `IdentityVerifier` et ses erreurs (ticket 02)."""


class IdentityError(Exception):
    pass


class IdentityUnavailable(Exception):
    pass
