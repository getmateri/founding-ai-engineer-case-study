"""
Rate Limit Handler

Provides intelligent retry logic for OpenAI API rate limits with:
- Parsing wait times from error messages
- Exponential backoff with configurable parameters
- Logging for debugging rate limit issues
"""
import time
import re
import logging
from typing import Callable, TypeVar, Any

from openai import (
    RateLimitError,
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Retry configuration defaults
DEFAULT_MAX_RETRIES = 5
DEFAULT_BASE_WAIT = 1.0
DEFAULT_MAX_WAIT = 60.0

# Exception types that should trigger retries
RETRYABLE_EXCEPTIONS = (
    RateLimitError,
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
)


class RateLimitHandler:
    """
    Handles rate limit errors with intelligent backoff.

    Features:
    - Extracts recommended wait time from API error messages
    - Applies exponential backoff for subsequent attempts
    - Configurable retry limits and wait times
    - Logs retry attempts for debugging

    Usage:
        handler = RateLimitHandler(max_retries=5)
        result = handler.execute_with_retry(chain.invoke, {"input": "..."})
    """

    def __init__(
        self,
        max_retries: int = DEFAULT_MAX_RETRIES,
        base_wait: float = DEFAULT_BASE_WAIT,
        max_wait: float = DEFAULT_MAX_WAIT,
        wait_multiplier: float = 2.5,
    ):
        """
        Initialize the rate limit handler.

        Args:
            max_retries: Maximum number of retry attempts
            base_wait: Base wait time in seconds (used when API doesn't specify)
            max_wait: Maximum wait time cap in seconds
            wait_multiplier: Buffer multiplier for API-suggested wait times (e.g., 2.5 = 150% buffer)
        """
        self.max_retries = max_retries
        self.base_wait = base_wait
        self.max_wait = max_wait
        self.wait_multiplier = wait_multiplier

    def _extract_wait_time(self, error: Exception) -> float:
        """
        Extract wait time from error message or return base wait.

        Parses OpenAI error messages like:
        "Please try again in 942ms"
        "Please try again in 1.5s"

        Args:
            error: The caught exception

        Returns:
            Wait time in seconds
        """
        error_str = str(error)

        # Try to parse the exact wait time from the error message
        # Matches patterns like "try again in 942ms" or "try again in 1.5s"
        match = re.search(r'try again in (\d+(?:\.\d+)?)\s*(ms|s)', error_str, re.IGNORECASE)
        if match:
            value = float(match.group(1))
            unit = match.group(2).lower()
            wait_time = value / 1000 if unit == 'ms' else value
            # Add buffer to avoid hitting the limit again immediately
            return min(wait_time * self.wait_multiplier, self.max_wait)

        return self.base_wait

    def _calculate_backoff(self, attempt: int, base_wait: float) -> float:
        """
        Calculate exponential backoff time.

        Args:
            attempt: Current attempt number (0-indexed)
            base_wait: Base wait time from error parsing

        Returns:
            Actual wait time with exponential backoff applied
        """
        # Exponential backoff: base_wait * 2^attempt
        backoff_wait = base_wait * (2 ** attempt)
        return min(backoff_wait, self.max_wait)

    def execute_with_retry(
        self,
        func: Callable[..., T],
        *args,
        **kwargs
    ) -> T:
        """
        Execute a function with rate limit retry handling.

        Args:
            func: The function to execute
            *args: Positional arguments to pass to func
            **kwargs: Keyword arguments to pass to func

        Returns:
            The result of func(*args, **kwargs)

        Raises:
            The last caught exception if all retries are exhausted
        """
        last_error = None

        for attempt in range(self.max_retries):
            try:
                return func(*args, **kwargs)
            except RETRYABLE_EXCEPTIONS as e:
                last_error = e
                error_type = type(e).__name__

                # Extract wait time and calculate backoff
                api_wait = self._extract_wait_time(e)
                actual_wait = self._calculate_backoff(attempt, api_wait)

                # Log the retry attempt
                logger.warning(
                    f"[RateLimitHandler] {error_type} (attempt {attempt + 1}/{self.max_retries}). "
                    f"Waiting {actual_wait:.2f}s before retry..."
                )
                print(
                    f"⏳ {error_type} (attempt {attempt + 1}/{self.max_retries}). "
                    f"Waiting {actual_wait:.2f}s..."
                )

                time.sleep(actual_wait)

        # All retries exhausted
        logger.error(f"[RateLimitHandler] Max retries ({self.max_retries}) exhausted. Raising last error.")
        raise last_error


# Global default handler instance for convenience
_default_handler = RateLimitHandler()


def execute_with_rate_limit_retry(
    func: Callable[..., T],
    *args,
    max_retries: int = DEFAULT_MAX_RETRIES,
    base_wait: float = DEFAULT_BASE_WAIT,
    max_wait: float = DEFAULT_MAX_WAIT,
    **kwargs
) -> T:
    """
    Convenience function to execute with rate limit retry using custom parameters.

    Args:
        func: The function to execute
        *args: Positional arguments to pass to func
        max_retries: Maximum number of retry attempts
        base_wait: Base wait time in seconds
        max_wait: Maximum wait time cap in seconds
        **kwargs: Keyword arguments to pass to func

    Returns:
        The result of func(*args, **kwargs)
    """
    handler = RateLimitHandler(
        max_retries=max_retries,
        base_wait=base_wait,
        max_wait=max_wait,
    )
    return handler.execute_with_retry(func, *args, **kwargs)