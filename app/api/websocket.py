"""
WebSocket connection manager for real-time updates.
"""
import json
import asyncio
import logging
from typing import Set, Dict, Any, Optional
from datetime import datetime

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Manages WebSocket connections and message broadcasting.
    
    Supports:
    - Broadcasting to all connected clients
    - SSID-specific subscriptions for location updates
    - Periodic stats updates
    """
    
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self.ssid_subscriptions: Dict[str, Set[WebSocket]] = {}
        self._lock = asyncio.Lock()
    
    async def connect(self, websocket: WebSocket):
        """Accept and register new connection."""
        await websocket.accept()
        async with self._lock:
            self.active_connections.add(websocket)
        logger.info(f"WebSocket connected. Total: {len(self.active_connections)}")
    
    async def disconnect(self, websocket: WebSocket):
        """Unregister connection."""
        async with self._lock:
            self.active_connections.discard(websocket)
            
            # Remove from all subscriptions
            for ssid in list(self.ssid_subscriptions.keys()):
                self.ssid_subscriptions[ssid].discard(websocket)
                if not self.ssid_subscriptions[ssid]:
                    del self.ssid_subscriptions[ssid]
        
        logger.info(f"WebSocket disconnected. Total: {len(self.active_connections)}")
    
    async def subscribe_ssid(self, websocket: WebSocket, ssid: str):
        """Subscribe connection to SSID updates."""
        async with self._lock:
            if ssid not in self.ssid_subscriptions:
                self.ssid_subscriptions[ssid] = set()
            self.ssid_subscriptions[ssid].add(websocket)
        logger.debug(f"Subscribed to SSID: {ssid}")
    
    async def unsubscribe_ssid(self, websocket: WebSocket, ssid: str):
        """Unsubscribe connection from SSID updates."""
        async with self._lock:
            if ssid in self.ssid_subscriptions:
                self.ssid_subscriptions[ssid].discard(websocket)
                if not self.ssid_subscriptions[ssid]:
                    del self.ssid_subscriptions[ssid]
        logger.debug(f"Unsubscribed from SSID: {ssid}")
    
    async def broadcast(self, message: Dict[str, Any]):
        """Send message to all connected clients."""
        if not self.active_connections:
            return
        
        data = json.dumps(message, default=str)
        
        async with self._lock:
            dead_connections = set()
            
            for connection in self.active_connections:
                try:
                    await connection.send_text(data)
                except Exception as e:
                    logger.debug(f"Failed to send to connection: {e}")
                    dead_connections.add(connection)
            
            # Clean up dead connections
            for conn in dead_connections:
                self.active_connections.discard(conn)
    
    async def send_to_ssid_subscribers(self, ssid: str, message: Dict[str, Any]):
        """Send message to clients subscribed to specific SSID."""
        async with self._lock:
            subscribers = self.ssid_subscriptions.get(ssid, set())
            if not subscribers:
                return
            
            data = json.dumps(message, default=str)
            dead_connections = set()
            
            for connection in subscribers:
                try:
                    await connection.send_text(data)
                except Exception as e:
                    logger.debug(f"Failed to send to subscriber: {e}")
                    dead_connections.add(connection)
            
            # Clean up dead connections
            for conn in dead_connections:
                subscribers.discard(conn)
    
    async def send_personal(self, websocket: WebSocket, message: Dict[str, Any]):
        """Send message to specific connection."""
        try:
            data = json.dumps(message, default=str)
            await websocket.send_text(data)
        except Exception as e:
            logger.debug(f"Failed to send personal message: {e}")
    
    async def handle_client_message(self, websocket: WebSocket, data: str):
        """Handle incoming message from client."""
        try:
            message = json.loads(data)
            msg_type = message.get('type')
            
            if msg_type == 'subscribe_ssid':
                ssid = message.get('ssid')
                if ssid:
                    await self.subscribe_ssid(websocket, ssid)
                    await self.send_personal(websocket, {
                        'type': 'subscribed',
                        'ssid': ssid
                    })
            
            elif msg_type == 'unsubscribe_ssid':
                ssid = message.get('ssid')
                if ssid:
                    await self.unsubscribe_ssid(websocket, ssid)
                    await self.send_personal(websocket, {
                        'type': 'unsubscribed',
                        'ssid': ssid
                    })
            
            elif msg_type == 'ping':
                await self.send_personal(websocket, {'type': 'pong'})
            
            else:
                logger.debug(f"Unknown message type: {msg_type}")
                
        except json.JSONDecodeError:
            logger.debug("Invalid JSON from client")
        except Exception as e:
            logger.error(f"Error handling client message: {e}")
    
    @property
    def connection_count(self) -> int:
        """Get number of active connections."""
        return len(self.active_connections)


# Global instance
connection_manager = ConnectionManager()


# Helper functions for broadcasting from non-async code

def broadcast_sync(message: Dict[str, Any]):
    """Synchronous broadcast helper (for use from threads)."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.run_coroutine_threadsafe(
                connection_manager.broadcast(message),
                loop
            )
        else:
            loop.run_until_complete(connection_manager.broadcast(message))
    except RuntimeError:
        # No event loop - create new one
        asyncio.run(connection_manager.broadcast(message))


def broadcast_new_probe(probe_data: dict):
    """Broadcast new probe request."""
    broadcast_sync({
        'type': 'new_probe',
        'data': probe_data
    })


def broadcast_probe_update(probe_id: int, update_data: dict):
    """Broadcast probe update."""
    update_data['id'] = probe_id
    broadcast_sync({
        'type': 'update_probe',
        'data': update_data
    })


def broadcast_location_found(ssid: str, data: dict):
    """Broadcast location found."""
    broadcast_sync({
        'type': 'location_found',
        'data': data
    })


def broadcast_location_error(ssid: str, error: str):
    """Broadcast location error."""
    broadcast_sync({
        'type': 'location_error',
        'data': {
            'ssid': ssid,
            'error': error
        }
    })


def broadcast_stats_update(stats: dict):
    """Broadcast stats update."""
    broadcast_sync({
        'type': 'stats_update',
        'data': stats
    })
