"""
Background worker for processing SSID lookups.
"""
import threading
import logging
import time
from typing import Callable, Optional, List
from datetime import datetime

from app.database import (
    db, LocationRepository, QueueRepository, 
    WigleRateLimitRepository, SSIDLocation
)
from app.services.wigle_service import (
    wigle_service, WigleSearchResult, WigleError,
    WigleRateLimitError, WigleAuthError
)
from app.services.geocoding_service import geocoding_service, Address
from app.config import settings

logger = logging.getLogger(__name__)


class BackgroundWorker:
    """
    Background worker for processing SSID location lookups.
    
    Processes items from the lookup queue:
    1. Fetches SSID locations from Wigle.net
    2. Performs reverse geocoding for each location
    3. Updates database with results
    4. Broadcasts updates via callback
    """
    
    MAX_ATTEMPTS = 3
    PROCESS_INTERVAL = 5.0  # seconds between queue checks
    
    def __init__(
        self,
        on_location_found: Callable[[str, dict], None] = None,
        on_location_error: Callable[[str, str], None] = None
    ):
        """
        Initialize worker.
        
        Args:
            on_location_found: Callback when location found (ssid, data)
            on_location_error: Callback when lookup fails (ssid, error)
        """
        self.on_location_found = on_location_found
        self.on_location_error = on_location_error
        
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        
        # Statistics
        self.stats = {
            'processed': 0,
            'found': 0,
            'not_found': 0,
            'errors': 0,
            'started_at': None,
        }
    
    def start(self):
        """Start background worker."""
        if self._running:
            logger.warning("Worker already running")
            return
        
        self._stop_event.clear()
        self._running = True
        self.stats['started_at'] = datetime.utcnow()
        
        self._thread = threading.Thread(
            target=self._process_loop,
            name="BackgroundWorker",
            daemon=True
        )
        self._thread.start()
        logger.info("Background worker started")
    
    def stop(self):
        """Stop background worker."""
        if not self._running:
            return
        
        logger.info("Stopping background worker...")
        self._running = False
        self._stop_event.set()
        
        if self._thread:
            self._thread.join(timeout=10.0)
            self._thread = None
        
        logger.info("Background worker stopped")
    
    @property
    def is_running(self) -> bool:
        """Check if worker is running."""
        return self._running
    
    def add_to_queue(self, ssid: str, priority: int = 0) -> int:
        """
        Add SSID to lookup queue.
        
        Args:
            ssid: SSID to look up
            priority: Priority (higher = processed first)
            
        Returns:
            Queue position
        """
        with db.get_session() as session:
            queue_repo = QueueRepository(session)
            location_repo = LocationRepository(session)
            
            # Check if already have location data
            metadata = location_repo.get_metadata(ssid)
            if metadata and metadata.status in ('found', 'not_found'):
                return -1  # Already processed
            
            # Add to queue
            item, is_new = queue_repo.add_to_queue(ssid, priority)
            
            # Create metadata if needed
            if is_new:
                location_repo.get_or_create_metadata(ssid)
            
            return queue_repo.get_queue_position(ssid)
    
    def _process_loop(self):
        """Main processing loop."""
        logger.info("Worker processing loop started")
        
        while not self._stop_event.is_set():
            try:
                # Reset stale processing items
                with db.get_session() as session:
                    QueueRepository(session).reset_stale_processing()
                
                # Check Wigle rate limit
                with db.get_session() as session:
                    rate_repo = WigleRateLimitRepository(session)
                    remaining = rate_repo.get_remaining(settings.wigle_daily_limit)
                    
                    if remaining <= 0:
                        logger.debug("Wigle daily limit reached")
                        self._stop_event.wait(60.0)  # Wait longer when rate limited
                        continue
                
                # Get next item from queue
                with db.get_session() as session:
                    queue_repo = QueueRepository(session)
                    item = queue_repo.get_next_pending()
                    
                    if not item:
                        # No items to process
                        self._stop_event.wait(self.PROCESS_INTERVAL)
                        continue
                    
                    ssid = item.ssid
                    
                    # Mark as processing
                    queue_repo.update_status(ssid, 'processing')
                
                # Process the SSID
                self._process_ssid(ssid)
                
            except Exception as e:
                logger.error(f"Worker loop error: {e}")
                self._stop_event.wait(self.PROCESS_INTERVAL)
        
        logger.info("Worker processing loop ended")
    
    def _process_ssid(self, ssid: str):
        """Process single SSID lookup."""
        logger.info(f"Processing SSID: {ssid}")
        self.stats['processed'] += 1
        
        try:
            # Check if Wigle is configured
            if not wigle_service.is_configured:
                self._mark_error(ssid, "Wigle API not configured")
                return
            
            # Search Wigle
            result = wigle_service.search_ssid(
                ssid, 
                max_results=settings.wigle_max_results_per_ssid
            )
            
            # Increment rate limit counter
            with db.get_session() as session:
                WigleRateLimitRepository(session).increment_count()
            
            if not result.success:
                self._mark_error(ssid, result.error or "Search failed")
                return
            
            if not result.networks:
                # SSID not found in Wigle
                self._mark_not_found(ssid)
                return
            
            # Save locations
            self._save_locations(ssid, result)
            
            # Geocode locations
            self._geocode_locations(ssid)
            
            # Mark as complete
            self._mark_complete(ssid, len(result.networks))
            
        except WigleRateLimitError:
            logger.warning(f"Wigle rate limit hit for {ssid}")
            self._mark_retry(ssid, "Rate limit exceeded")
        except WigleAuthError as e:
            self._mark_error(ssid, str(e))
        except WigleError as e:
            self._mark_retry(ssid, str(e))
        except Exception as e:
            logger.error(f"Failed to process {ssid}: {e}")
            self._mark_retry(ssid, str(e))
    
    def _save_locations(self, ssid: str, result: WigleSearchResult):
        """Save locations to database."""
        with db.get_session() as session:
            location_repo = LocationRepository(session)
            
            locations = []
            for network in result.networks:
                locations.append({
                    'ssid': ssid,
                    'wigle_netid': network.netid,
                    'latitude': network.latitude,
                    'longitude': network.longitude,
                    'city': network.city,
                    'country': network.country,
                })
            
            count = location_repo.add_locations_batch(locations)
            logger.info(f"Saved {count} locations for {ssid}")
    
    def _geocode_locations(self, ssid: str):
        """Geocode locations for SSID."""
        with db.get_session() as session:
            location_repo = LocationRepository(session)
            
            # Get locations without geocoding
            locations, _ = location_repo.get_locations(
                ssid, 
                limit=settings.geocoding_max_per_ssid
            )
            
            # Filter to those needing geocoding
            to_geocode = [
                (loc.id, loc.latitude, loc.longitude)
                for loc in locations
                if not loc.geocoded_at
            ]
            
            if not to_geocode:
                return
            
            logger.info(f"Geocoding {len(to_geocode)} locations for {ssid}")
            
            # Geocode batch
            results = geocoding_service.geocode_batch(
                to_geocode,
                max_per_ssid=settings.geocoding_max_per_ssid
            )
            
            # Update database
            for loc_id, address in results.items():
                location_repo.update_location_geocoding(loc_id, address.to_dict())
            
            logger.info(f"Geocoded {len(results)} locations for {ssid}")
    
    def _mark_complete(self, ssid: str, total_networks: int):
        """Mark SSID as successfully processed."""
        with db.get_session() as session:
            location_repo = LocationRepository(session)
            queue_repo = QueueRepository(session)
            
            location_repo.update_metadata(
                ssid, 
                status='found',
                total_networks=total_networks
            )
            queue_repo.update_status(ssid, 'done')
        
        self.stats['found'] += 1
        
        # Callback
        if self.on_location_found:
            try:
                # Get summary data
                with db.get_session() as session:
                    location_repo = LocationRepository(session)
                    locations, total = location_repo.get_locations(ssid, limit=5)
                    filters = location_repo.get_available_filters(ssid)
                    
                    data = {
                        'ssid': ssid,
                        'total_networks': total_networks,
                        'locations_sample': [loc.to_dict() for loc in locations],
                        'countries_count': len(filters['countries']),
                        'cities_count': sum(
                            len(cities) 
                            for cities in filters['cities_by_country'].values()
                        ),
                    }
                    
                self.on_location_found(ssid, data)
            except Exception as e:
                logger.error(f"Location found callback error: {e}")
    
    def _mark_not_found(self, ssid: str):
        """Mark SSID as not found in Wigle."""
        with db.get_session() as session:
            location_repo = LocationRepository(session)
            queue_repo = QueueRepository(session)
            
            location_repo.update_metadata(ssid, status='not_found')
            queue_repo.update_status(ssid, 'done')
        
        self.stats['not_found'] += 1
        
        if self.on_location_error:
            try:
                self.on_location_error(ssid, "Not found in Wigle database")
            except Exception as e:
                logger.error(f"Location error callback error: {e}")
    
    def _mark_error(self, ssid: str, error: str):
        """Mark SSID with permanent error."""
        with db.get_session() as session:
            location_repo = LocationRepository(session)
            queue_repo = QueueRepository(session)
            
            location_repo.update_metadata(ssid, status='error', error_message=error)
            queue_repo.update_status(ssid, 'failed', error)
        
        self.stats['errors'] += 1
        
        if self.on_location_error:
            try:
                self.on_location_error(ssid, error)
            except Exception as e:
                logger.error(f"Location error callback error: {e}")
    
    def _mark_retry(self, ssid: str, error: str):
        """Mark SSID for retry or permanent failure."""
        with db.get_session() as session:
            queue_repo = QueueRepository(session)
            
            # Get current attempts
            item = queue_repo.get_next_pending()
            attempts = 0
            if item and item.ssid == ssid:
                attempts = item.attempts
            
            if attempts >= self.MAX_ATTEMPTS:
                self._mark_error(ssid, f"Max retries exceeded: {error}")
            else:
                queue_repo.update_status(ssid, 'pending', error)
                logger.info(f"Will retry {ssid} (attempt {attempts + 1}/{self.MAX_ATTEMPTS})")
    
    def get_stats(self) -> dict:
        """Get worker statistics."""
        stats = self.stats.copy()
        if stats['started_at']:
            stats['uptime_seconds'] = (
                datetime.utcnow() - stats['started_at']
            ).total_seconds()
            stats['started_at'] = stats['started_at'].isoformat()
        return stats


# Global instance
background_worker = BackgroundWorker()
