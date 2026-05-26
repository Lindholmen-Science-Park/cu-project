from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass


class QueueFullError(Exception):
    pass


@dataclass(frozen=True)
class QueueState:
    active: int
    queued: int


class AsyncRequestLimiter:
    def __init__(self, max_active: int, max_queue: int):
        self._max_active = max(1, max_active)
        self._max_queue = max(0, max_queue)
        self._active = 0
        self._queued = 0
        self._condition = asyncio.Condition()

    @property
    def state(self) -> QueueState:
        return QueueState(active=self._active, queued=self._queued)

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[QueueState]:
        async with self._condition:
            if self._active >= self._max_active:
                if self._queued >= self._max_queue:
                    raise QueueFullError()
                self._queued += 1
                try:
                    await self._condition.wait_for(lambda: self._active < self._max_active)
                finally:
                    self._queued = max(0, self._queued - 1)

            self._active += 1
            state = self.state

        try:
            yield state
        finally:
            async with self._condition:
                self._active = max(0, self._active - 1)
                self._condition.notify(1)
