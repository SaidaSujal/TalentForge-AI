"""
TalentForge AI — AI Single-Flight Concurrency Coordinator (Subphase 4.8)
========================================================================
Coordinates concurrent identical AI operations across coroutines to ensure
that simultaneous identical requests result in exactly ONE outbound provider call.
Subsequent callers await and reuse the leader's result or receive its error.

Guarantees:
1. Multi-Tenant Scoped: Keys enforce company_id isolation.
2. Safe Lifecycle Cleanup: Keys are cleanly evicted on success, error, timeout, or cancellation.
3. Cancellation Shielding: Cancellation of a follower coroutine does not abort the leader's flight.
4. Exception Propagation: Exact exceptions raised by the leader are cleanly propagated to all waiters.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any, Awaitable, Callable, Dict, Optional, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


def build_single_flight_key(
    company_id: uuid.UUID | str,
    operation: str,
    task_or_model: str,
    normalized_key: str,
) -> str:
    """
    Construct a deterministic, tenant-scoped single-flight in-flight key.

    Format: {company_id}::{operation}::{task_or_model}::{normalized_key}
    """
    return f"{company_id}::{operation}::{task_or_model}::{normalized_key}"


class SingleFlightCoordinator:
    """
    Thread-safe / event-loop-safe coordinator for duplicate in-flight async operations.
    """

    def __init__(self) -> None:
        self._in_flight: Dict[str, asyncio.Future[Any]] = {}
        self._lock: Optional[asyncio.Lock] = None

    @property
    def lock(self) -> asyncio.Lock:
        """Lazily initialize asyncio.Lock inside active running event loop."""
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    async def execute(
        self,
        key: str,
        coro_factory: Callable[[], Awaitable[T]],
    ) -> T:
        """
        Execute an operation under single-flight concurrency protection.

        If an operation with the same key is already running, the caller awaits
        and returns the result of the active flight.
        If no operation is running, this caller becomes the leader, executes
        the coroutine, and broadcasts the result or exception to any waiting followers.

        Args:
            key: Tenant-scoped in-flight key.
            coro_factory: Callable returning the awaitable operation to execute.

        Returns:
            The result of the operation.
        """
        loop = asyncio.get_running_loop()

        async with self.lock:
            if key in self._in_flight:
                future = self._in_flight[key]
                is_leader = False
            else:
                future = loop.create_future()
                self._in_flight[key] = future
                is_leader = True

        if not is_leader:
            logger.info(
                "Single-flight hit: awaiting in-flight operation for key %s", key[:32]
            )
            try:
                # Follower awaits the leader's future protected by shield
                return await asyncio.shield(future)
            except asyncio.CancelledError:
                # Follower was cancelled; do not affect the leader's operation
                raise
            except Exception:
                # Propagate leader's exception directly
                raise

        # Leader path
        try:
            result = await coro_factory()
            if not future.done():
                future.set_result(result)
            return result
        except asyncio.CancelledError:
            if not future.done():
                future.cancel()
            raise
        except BaseException as exc:
            if not future.done():
                future.set_exception(exc)
            raise
        finally:
            if future.done() and not future.cancelled():
                try:
                    _ = future.exception()
                except Exception:
                    pass
            async with self.lock:
                self._in_flight.pop(key, None)

    def is_in_flight(self, key: str) -> bool:
        """Check if a key is currently in flight."""
        return key in self._in_flight

    def in_flight_count(self) -> int:
        """Return the number of operations currently in flight."""
        return len(self._in_flight)

    def reset(self) -> None:
        """Reset internal in-flight state (intended for test teardown)."""
        self._in_flight.clear()


# Module-level singleton
single_flight_coordinator = SingleFlightCoordinator()
