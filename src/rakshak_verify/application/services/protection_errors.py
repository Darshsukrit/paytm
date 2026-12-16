"""Expected, sanitized workflow errors."""


class WorkflowError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def require_mode(mode: str, environment: str) -> None:
    if mode == "mock" and environment != "development":
        raise WorkflowError(403, "Mock data is available only in development")
