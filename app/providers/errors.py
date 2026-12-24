class ProviderError(Exception):
    """Base error raised by a provider adapter."""


class ProviderConfigurationError(ProviderError):
    """Provider credentials or configuration are missing."""


class ProviderRequestError(ProviderError):
    """Provider rejected a request or could not be reached."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
