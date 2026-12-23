"""RepoError: a refused link, sharing rule or path, with the reason in words."""


class RepoError(ValueError):
    """A linked-repo request was refused; the message is for people."""
