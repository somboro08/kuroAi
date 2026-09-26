class ProviderError(Exception):
    """Base error raised by a provider adapter."""


class ProviderConfigurationError(ProviderError):
    """Provider credentials or configuration are missing."""


class ProviderRequestError(ProviderError):
    """Provider rejected a request or could not be reached."""
