"""Progress events: the worker records them, the API streams them to browsers.

Postgres holds the events. Redis only announces that there is a new one, so a lost
announcement can delay an event but never lose it.
"""

import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import ColumnElement, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.models import Run, RunEvent

log = structlog.get_logger()

FINAL_EVENTS = {"completed", "failed", "cancelled"}
PING_SECONDS = 5


def _channel(run_id: UUID) -> str:
    return f"run:{run_id}"


async def record_event(
    db: AsyncSession,
    redis: Redis,
    run_id: UUID,
    event_type: str,
    payload: dict[str, Any],
    *conditions: ColumnElement[bool],
    **changes: Any,
) -> bool:
    """Update the run and add an event in one transaction, so the two can never disagree.

    If the run doesn't meet the conditions (any more), nothing changes and this returns False.
    """
    seq = await db.scalar(
        update(Run)
        .where(Run.id == run_id, *conditions)
        .values(last_event_seq=Run.last_event_seq + 1, **changes)
        .returning(Run.last_event_seq)
    )
    if seq is None:
        await db.rollback()
        return False
    db.add(RunEvent(run_id=run_id, seq=seq, type=event_type, payload=payload))
    await db.commit()
    try:
        await redis.publish(_channel(run_id), "new event")
    except RedisError:
        log.warning("event_not_announced", run_id=str(run_id))  # streams still find it, later
    return True


async def sse_stream(
    engine: AsyncEngine, redis: Redis, run_id: UUID, last_seq: int
) -> AsyncIterator[str]:
    """Yield every event after `last_seq`, then wait for new ones until the run ends."""
    async with redis.pubsub() as announcements:
        # Subscribe before the first read. The other way round, an event recorded
        # in between would be missed.
        await announcements.subscribe(_channel(run_id))
        while True:
            async with AsyncSession(engine) as db:
                events = await db.scalars(
                    select(RunEvent)
                    .where(RunEvent.run_id == run_id, RunEvent.seq > last_seq)
                    .order_by(RunEvent.seq)
                )
                new_events = events.all()

            for event in new_events:
                yield _format(event)
                last_seq = event.seq
                if event.type in FINAL_EVENTS:
                    return

            message = await announcements.get_message(
                ignore_subscribe_messages=True, timeout=PING_SECONDS
            )
            if message is None:
                # A connection can die without the browser noticing. Regular pings let the page
                # tell "nothing new" apart from "connection dead".
                yield "event: ping\ndata:\n\n"


def _format(event: RunEvent) -> str:
    data = {
        "seq": event.seq,
        "type": event.type,
        "payload": event.payload,
        "created_at": event.created_at.isoformat(),
    }
    return f"id: {event.seq}\ndata: {json.dumps(data)}\n\n"
