class APIError(Exception):
    def __init__(self, message: str, status_code: int | None = None, body=None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body

class AuthenticationError(APIError):
    pass

class RateLimitError(APIError):
    pass

class APIConnectionError(APIError):
    pass
