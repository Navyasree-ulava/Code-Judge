"""The queue of submission IDs, stored in a Redis Stream.

Only IDs are queued. PostgreSQL stays the one source of truth, so losing the
queue can delay a submission but never lose it.
"""

import os

from redis import Redis, ResponseError
from redis.backoff import NoBackoff
from redis.retry import Retry

REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6380/0")
STREAM = os.environ.get("QUEUE_STREAM", "submissions")
GROUP = "workers"  # Redis gives each message to only one member of a group


def connect(timeout: float) -> Redis:
    """Create a client. It connects when first used."""
    return Redis.from_url(
        REDIS_URL,
        socket_connect_timeout=timeout,
        socket_timeout=timeout,
        retry=Retry(NoBackoff(), 0),  # fail fast, our callers handle errors
        decode_responses=True,
    )


def create_group(redis: Redis) -> None:
    try:
        redis.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
    except ResponseError as error:
        if "BUSYGROUP" not in str(error):  # it already exists, which is fine
            raise


def enqueue(redis: Redis, submission_id: int) -> None:
    redis.xadd(STREAM, {"submission_id": submission_id})


def take_new(redis: Redis, worker: str, wait_ms: int) -> tuple[str, int] | None:
    """Wait for the next message and return (message ID, submission ID)."""
    streams = redis.xreadgroup(GROUP, worker, {STREAM: ">"}, count=1, block=wait_ms)
    if not streams:
        return None
    [[_, messages]] = streams  # one stream was asked for, so one comes back
    message_id, fields = messages[0]
    return message_id, int(fields["submission_id"])


def take_abandoned(redis: Redis, worker: str, idle_ms: int) -> tuple[str, int] | None:
    """Take over a message whose worker has shown no sign of life for idle_ms."""
    messages = redis.xautoclaim(STREAM, GROUP, worker, min_idle_time=idle_ms, count=1)[1]
    if not messages:
        return None
    message_id, fields = messages[0]
    return message_id, int(fields["submission_id"])


def still_working(redis: Redis, worker: str, message_id: str) -> None:
    """Reset the message's idle time, so nobody else takes it over."""
    redis.xclaim(STREAM, GROUP, worker, min_idle_time=0, message_ids=[message_id], justid=True)


def acknowledge(redis: Redis, message_id: str) -> None:
    """The work is finished: forget the message."""
    redis.xack(STREAM, GROUP, message_id)
    redis.xdel(STREAM, message_id)
