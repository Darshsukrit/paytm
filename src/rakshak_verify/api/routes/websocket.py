"""WebSocket API routes — real-time event delivery with merchant-scoped subscriptions.

WebSocket events notify of persisted backend state changes (not authoritative records).
Clients must be able to retrieve current state via REST API after reconnecting.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from fastapi.security import APIKeyQuery

from rakshak_verify.api.deps import get_container_dep
from rakshak_verify.domain.entities.notification import NotificationEventType
from rakshak_verify.infrastructure.database.session import get_session
from rakshak_verify.infrastructure.di import Container

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ws", tags=["WebSocket"])


@dataclass
class WebSocketConnection:
    """Represents an authenticated WebSocket connection."""

    connection_id: str
    websocket: WebSocket
    user_id: str
    merchant_id: str
    subscribed_event_types: Set[NotificationEventType] = field(default_factory=set)
    connected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_ping_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def matches_event(self, event_type: NotificationEventType) -> bool:
        """Check if this connection should receive the given event type."""
        # If no specific subscriptions, receive all events for the merchant
        if not self.subscribed_event_types:
            return True
        return event_type in self.subscribed_event_types


class ConnectionManager:
    """Manages WebSocket connections with merchant-scoped isolation.

    Each connection is authenticated and scoped to a merchant.
    Connections only receive events for their merchant.
    Supports event-type subscriptions for filtered delivery.
    """

    def __init__(self) -> None:
        # merchant_id -> Set[connection_id]
        self._merchant_connections: Dict[str, Set[str]] = {}
        # connection_id -> WebSocketConnection
        self._connections: Dict[str, WebSocketConnection] = {}
        self._lock = asyncio.Lock()

    async def connect(
        self,
        websocket: WebSocket,
        user_id: str,
        merchant_id: str,
    ) -> WebSocketConnection:
        """Register a new WebSocket connection."""
        await websocket.accept()

        connection_id = uuid.uuid4().hex
        connection = WebSocketConnection(
            connection_id=connection_id,
            websocket=websocket,
            user_id=user_id,
            merchant_id=merchant_id,
        )

        async with self._lock:
            self._connections[connection_id] = connection
            if merchant_id not in self._merchant_connections:
                self._merchant_connections[merchant_id] = set()
            self._merchant_connections[merchant_id].add(connection_id)

        logger.info(
            "WebSocket connected: connection_id=%s, user_id=%s, merchant_id=%s",
            connection_id,
            user_id,
            merchant_id,
        )
        return connection

    async def disconnect(self, connection_id: str) -> None:
        """Remove a WebSocket connection."""
        async with self._lock:
            connection = self._connections.pop(connection_id, None)
            if connection:
                merchant_conns = self._merchant_connections.get(connection.merchant_id)
                if merchant_conns:
                    merchant_conns.discard(connection_id)
                    if not merchant_conns:
                        self._merchant_connections.pop(connection.merchant_id, None)

                logger.info(
                    "WebSocket disconnected: connection_id=%s, user_id=%s, merchant_id=%s",
                    connection_id,
                    connection.user_id,
                    connection.merchant_id,
                )

    async def update_subscriptions(
        self, connection_id: str, event_types: List[NotificationEventType]
    ) -> bool:
        """Update event type subscriptions for a connection."""
        async with self._lock:
            connection = self._connections.get(connection_id)
            if connection:
                connection.subscribed_event_types = set(event_types)
                logger.debug(
                    "Updated subscriptions for connection_id=%s: %s",
                    connection_id,
                    [e.value for e in event_types],
                )
                return True
            return False

    async def send_to_connection(self, connection_id: str, message: Dict[str, Any]) -> bool:
        """Send a message to a specific connection."""
        async with self._lock:
            connection = self._connections.get(connection_id)
            if not connection:
                return False

        try:
            await connection.websocket.send_text(json.dumps(message))
            connection.last_ping_at = datetime.now(timezone.utc)
            return True
        except Exception as e:
            logger.warning("Failed to send to connection %s: %s", connection_id, e)
            await self.disconnect(connection_id)
            return False

    async def broadcast_to_merchant(
        self,
        merchant_id: str,
        event_type: NotificationEventType,
        payload: Dict[str, Any],
        exclude_connection: Optional[str] = None,
    ) -> int:
        """Broadcast an event to all connections for a merchant.

        Returns the number of connections that received the message.
        """
        async with self._lock:
            connection_ids = self._merchant_connections.get(merchant_id, set()).copy()
            connections = {
                cid: self._connections[cid] for cid in connection_ids if cid in self._connections
            }

        if not connections:
            return 0

        message = {
            "type": "event",
            "event_type": event_type.value,
            "payload": payload,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        sent_count = 0
        for connection_id, connection in connections.items():
            if exclude_connection and connection_id == exclude_connection:
                continue
            if connection.matches_event(event_type):
                if await self.send_to_connection(connection_id, message):
                    sent_count += 1

        logger.debug(
            "Broadcast event %s to merchant %s: sent to %d connections",
            event_type.value,
            merchant_id,
            sent_count,
        )
        return sent_count

    async def broadcast_to_all(
        self,
        event_type: NotificationEventType,
        payload: Dict[str, Any],
    ) -> int:
        """Broadcast an event to all connections across all merchants.

        Used for system-wide events.
        """
        async with self._lock:
            connections = dict(self._connections)

        if not connections:
            return 0

        message = {
            "type": "event",
            "event_type": event_type.value,
            "payload": payload,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        sent_count = 0
        for connection_id, connection in connections.items():
            if connection.matches_event(event_type):
                if await self.send_to_connection(connection_id, message):
                    sent_count += 1

        return sent_count

    async def get_connection_count(self, merchant_id: Optional[str] = None) -> int:
        """Get total connection count, optionally filtered by merchant."""
        async with self._lock:
            if merchant_id:
                return len(self._merchant_connections.get(merchant_id, set()))
            return len(self._connections)

    async def ping_connections(self) -> int:
        """Send ping to all connections to detect stale ones.

        Returns the number of connections that were removed.
        """
        async with self._lock:
            connections = dict(self._connections)

        removed = 0
        for connection_id, connection in connections.items():
            try:
                ping_msg = json.dumps(
                    {"type": "ping", "timestamp": datetime.now(timezone.utc).isoformat()}
                )
                await connection.websocket.send_text(ping_msg)
                connection.last_ping_at = datetime.now(timezone.utc)
            except Exception:
                await self.disconnect(connection_id)
                removed += 1

        return removed


# Global connection manager instance
_connection_manager: Optional[ConnectionManager] = None


def get_connection_manager() -> ConnectionManager:
    """Get or create the global connection manager."""
    global _connection_manager
    if _connection_manager is None:
        _connection_manager = ConnectionManager()
    return _connection_manager


# Dependency for WebSocket authentication via query parameter token
api_key_query = APIKeyQuery(name="token", auto_error=False)


async def get_ws_current_user(
    websocket: WebSocket,
    token: str = Depends(api_key_query),
    container: Container = Depends(get_container_dep),
) -> tuple[str, str]:
    """Authenticate WebSocket connection via query parameter token.

    Returns (user_id, merchant_id) tuple.
    """
    if not token:
        code = status.WS_1008_POLICY_VIOLATION
        await websocket.close(code=code, reason="Missing token")
        raise WebSocketDisconnect(code=code)

    # Decode JWT token
    from rakshak_verify.infrastructure.auth.tokens import decode_access_token

    payload = decode_access_token(token, container.settings)
    if payload is None:
        code = status.WS_1008_POLICY_VIOLATION
        await websocket.close(code=code, reason="Invalid token")
        raise WebSocketDisconnect(code=code)

    user_id = payload.get("sub")
    if not user_id or not isinstance(user_id, str):
        code = status.WS_1008_POLICY_VIOLATION
        await websocket.close(code=code, reason="Invalid token payload")
        raise WebSocketDisconnect(code=code)

    # Get user from database to verify they're active and get merchant_id
    from rakshak_verify.application.repositories import UserRepository

    async with get_session() as session:
        repo: UserRepository = container.user_repo(session)
        user = await repo.get_by_id(user_id)

    if user is None or not user.is_active:
        code = status.WS_1008_POLICY_VIOLATION
        await websocket.close(code=code, reason="Invalid or inactive user")
        raise WebSocketDisconnect(code=code)

    return user.id, user.merchant_id


@router.websocket("")
async def websocket_endpoint(
    websocket: WebSocket,
    token: str = Query(...),
    container: Container = Depends(get_container_dep),
) -> None:
    """WebSocket endpoint for real-time event delivery.

    Query parameters:
    - token: JWT access token for authentication
    - subscribe: Comma-separated list of event types to subscribe to (optional)
    """
    manager = get_connection_manager()

    # Authenticate
    from rakshak_verify.infrastructure.auth.tokens import decode_access_token

    payload = decode_access_token(token, container.settings)
    if payload is None:
        code = status.WS_1008_POLICY_VIOLATION
        await websocket.close(code=code, reason="Invalid token")
        return

    user_id = payload.get("sub")
    if not user_id or not isinstance(user_id, str):
        code = status.WS_1008_POLICY_VIOLATION
        await websocket.close(code=code, reason="Invalid token payload")
        return

    # Get user from database
    from rakshak_verify.application.repositories import UserRepository

    async with get_session() as session:
        repo: UserRepository = container.user_repo(session)
        user = await repo.get_by_id(user_id)

    if user is None or not user.is_active:
        code = status.WS_1008_POLICY_VIOLATION
        await websocket.close(code=code, reason="Invalid or inactive user")
        return

    # Parse subscription event types
    subscribe_param = websocket.query_params.get("subscribe", "")
    subscribed_types: Set[NotificationEventType] = set()
    if subscribe_param:
        for event_str in subscribe_param.split(","):
            event_str = event_str.strip()
            try:
                subscribed_types.add(NotificationEventType(event_str))
            except ValueError:
                logger.warning("Invalid event type in subscribe: %s", event_str)

    # Connect
    connection = await manager.connect(websocket, user.id, user.merchant_id)
    connection.subscribed_event_types = subscribed_types

    # Send connection confirmation
    sub_events = [e.value for e in subscribed_types] if subscribed_types else ["all"]
    await manager.send_to_connection(
        connection.connection_id,
        {
            "type": "connected",
            "connection_id": connection.connection_id,
            "merchant_id": user.merchant_id,
            "subscribed_events": sub_events,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )

    try:
        while True:
            # Wait for messages (ping/pong, subscription updates)
            data = await websocket.receive_text()
            try:
                message = json.loads(data)
                await _handle_client_message(manager, connection, message)
            except json.JSONDecodeError:
                logger.warning("Invalid JSON from connection %s", connection.connection_id)
            except Exception as e:
                logger.error("Error handling client message: %s", e)
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected: %s", connection.connection_id)
    except Exception as e:
        logger.error("WebSocket error for connection %s: %s", connection.connection_id, e)
    finally:
        await manager.disconnect(connection.connection_id)


async def _handle_client_message(
    manager: ConnectionManager,
    connection: WebSocketConnection,
    message: Dict[str, Any],
) -> None:
    """Handle incoming client messages."""
    msg_type = message.get("type")

    if msg_type == "ping":
        # Respond with pong
        await manager.send_to_connection(
            connection.connection_id,
            {
                "type": "pong",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    elif msg_type == "subscribe":
        # Update subscriptions
        event_types = []
        for event_str in message.get("event_types", []):
            try:
                event_types.append(NotificationEventType(event_str))
            except ValueError:
                pass
        if event_types:
            await manager.update_subscriptions(connection.connection_id, event_types)
            await manager.send_to_connection(
                connection.connection_id,
                {
                    "type": "subscribed",
                    "event_types": [e.value for e in event_types],
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )

    elif msg_type == "unsubscribe":
        # Remove subscriptions
        event_types = []
        for event_str in message.get("event_types", []):
            try:
                event_types.append(NotificationEventType(event_str))
            except ValueError:
                pass
        if event_types:
            new_subscriptions = connection.subscribed_event_types - set(event_types)
            await manager.update_subscriptions(connection.connection_id, list(new_subscriptions))
            await manager.send_to_connection(
                connection.connection_id,
                {
                    "type": "unsubscribed",
                    "event_types": [e.value for e in event_types],
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )

    elif msg_type == "get_state":
        # Client requests current state - they should use REST API instead
        await manager.send_to_connection(
            connection.connection_id,
            {
                "type": "state_response",
                "message": "Use REST API to retrieve current state",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )
