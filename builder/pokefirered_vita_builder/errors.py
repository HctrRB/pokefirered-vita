"""Plain-language builder errors with stable machine-readable codes."""


class BuilderError(Exception):
    """Actionable build failure surfaced cleanly to CLI or web front ends."""

    def __init__(self, message: str, hint: str = "", code: str = "builder_error") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint
        self.code = code

    def __str__(self) -> str:
        return self.message + ("\n\n" + self.hint if self.hint else "")
