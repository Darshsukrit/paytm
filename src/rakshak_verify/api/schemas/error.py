"""RFC 7807 Problem Details error responses.

Standard error format for all API errors. Never leaks internals.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ProblemDetail(BaseModel):
    """RFC 7807 Problem Details object."""

    type: str = Field(
        default="about:blank",
        description="A URI reference that identifies the problem type",
    )
    title: str = Field(description="A short, human-readable summary of the problem")
    status: int = Field(description="The HTTP status code")
    detail: str | None = Field(
        default=None, description="A human-readable explanation specific to this occurrence"
    )
    instance: str | None = Field(
        default=None, description="A URI reference that identifies the specific occurrence"
    )


def problem(
    status_code: int,
    title: str,
    detail: str | None = None,
    instance: str | None = None,
    problem_type: str = "about:blank",
) -> ProblemDetail:
    """Create an RFC 7807 ProblemDetail."""
    return ProblemDetail(
        type=problem_type,
        title=title,
        status=status_code,
        detail=detail,
        instance=instance,
    )
