"""
API key authentication dependency.

Usage:
    @router.post("", dependencies=[Depends(verify_api_key)])

When API_KEY is empty (default), authentication is bypassed for
backward compatibility. Set API_KEY env var to enforce auth.
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader

from config import API_KEY

_api_key_header = APIKeyHeader(name="X-Api-Key", auto_error=False)


async def verify_api_key(key: str | None = Depends(_api_key_header)) -> None:
    """Raise 403 if API_KEY is configured and the request key does not match."""
    if not API_KEY:
        return
    if key != API_KEY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing API key",
        )
