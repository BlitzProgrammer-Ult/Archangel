
"""Validate Windows Event Log checkpoints for Archangel."""


class InvalidLogCheckpoint(RuntimeError):
    """The saved checkpoint cannot safely be resumed."""


def validate_checkpoint(checkpoint, oldest, newest):
    """Check whether a saved record number is still valid."""

    if checkpoint is None:
        return

    if checkpoint > newest:
        raise InvalidLogCheckpoint(
            "Saved checkpoint is newer than the Windows log. "
            "The log may have been cleared or reset."
        )

    if checkpoint < oldest - 1:
        raise InvalidLogCheckpoint(
            "Saved checkpoint is older than available records. "
            "Some Windows events may have been overwritten."
        )
