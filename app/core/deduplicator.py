"""
Probe request deduplication logic.
"""
import threading
import logging
from datetime import datetime, timedelta
from typing import Dict, Tuple, Optional
from dataclasses import dataclass

from app.core.packet_parser import ProbeRequestData

logger = logging.getLogger(__name__)


@dataclass
class DeduplicationEntry:
    """Entry in deduplication cache."""
    mac_address: str
    ssid: Optional[str]
    first_seen: datetime
    last_seen: datetime
    count: int
    last_rssi: Optional[int]


class Deduplicator:
    """
    Deduplicates probe requests within a time window.
    
    Keeps track of (MAC, SSID) pairs and suppresses duplicates
    within the configured time window.
    """
    
    def __init__(self, window_seconds: int = 60):
        """
        Initialize deduplicator.
        
        Args:
            window_seconds: Time window for deduplication (seconds)
        """
        self.window_seconds = window_seconds
        self._cache: Dict[Tuple[str, Optional[str]], DeduplicationEntry] = {}
        self._lock = threading.Lock()
    
    def _make_key(self, mac: str, ssid: Optional[str]) -> Tuple[str, Optional[str]]:
        """Create cache key from MAC and SSID."""
        return (mac.upper(), ssid)
    
    def check(self, probe: ProbeRequestData) -> Tuple[bool, Optional[DeduplicationEntry]]:
        """
        Check if probe request is a duplicate.
        
        Args:
            probe: Probe request data
            
        Returns:
            Tuple of (is_new, existing_entry)
            - is_new: True if this is a new (MAC, SSID) pair
            - existing_entry: The entry if it's an update, None if new
        """
        key = self._make_key(probe.mac_address, probe.ssid)
        now = probe.timestamp
        
        with self._lock:
            # Clean expired entries
            self._cleanup(now)
            
            entry = self._cache.get(key)
            
            if entry is None:
                # New entry
                new_entry = DeduplicationEntry(
                    mac_address=probe.mac_address,
                    ssid=probe.ssid,
                    first_seen=now,
                    last_seen=now,
                    count=1,
                    last_rssi=probe.rssi
                )
                self._cache[key] = new_entry
                return True, None
            
            # Existing entry - update it
            entry.last_seen = now
            entry.count += 1
            entry.last_rssi = probe.rssi
            
            return False, entry
    
    def _cleanup(self, now: datetime = None):
        """Remove expired entries from cache."""
        if now is None:
            now = datetime.utcnow()
        
        cutoff = now - timedelta(seconds=self.window_seconds)
        
        expired_keys = [
            key for key, entry in self._cache.items()
            if entry.last_seen < cutoff
        ]
        
        for key in expired_keys:
            del self._cache[key]
    
    def clear(self):
        """Clear all entries from cache."""
        with self._lock:
            self._cache.clear()
    
    def get_stats(self) -> Dict:
        """Get deduplication statistics."""
        with self._lock:
            return {
                'cache_size': len(self._cache),
                'window_seconds': self.window_seconds,
            }
    
    def update_window(self, window_seconds: int):
        """Update deduplication window."""
        self.window_seconds = window_seconds


class ProbeAggregator:
    """
    Aggregates probe requests for batch processing.
    
    Collects probes and flushes them periodically or when
    a threshold is reached.
    """
    
    def __init__(self, flush_interval: float = 1.0, max_batch_size: int = 100):
        """
        Initialize aggregator.
        
        Args:
            flush_interval: Seconds between automatic flushes
            max_batch_size: Maximum probes before forced flush
        """
        self.flush_interval = flush_interval
        self.max_batch_size = max_batch_size
        self._buffer = []
        self._lock = threading.Lock()
        self._last_flush = datetime.utcnow()
    
    def add(self, probe: ProbeRequestData) -> Optional[list]:
        """
        Add probe to buffer.
        
        Args:
            probe: Probe request data
            
        Returns:
            List of probes if flush triggered, None otherwise
        """
        with self._lock:
            self._buffer.append(probe)
            
            # Check if we should flush
            now = datetime.utcnow()
            elapsed = (now - self._last_flush).total_seconds()
            
            if len(self._buffer) >= self.max_batch_size or elapsed >= self.flush_interval:
                return self._do_flush()
            
            return None
    
    def flush(self) -> list:
        """Force flush buffer."""
        with self._lock:
            return self._do_flush()
    
    def _do_flush(self) -> list:
        """Internal flush implementation (must hold lock)."""
        probes = self._buffer
        self._buffer = []
        self._last_flush = datetime.utcnow()
        return probes
    
    def pending_count(self) -> int:
        """Get number of pending probes."""
        with self._lock:
            return len(self._buffer)
