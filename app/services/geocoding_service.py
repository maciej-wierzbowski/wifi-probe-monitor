"""
Geocoding service using Nominatim (OpenStreetMap).
"""
import logging
import time
from typing import Optional, Dict, Any
from dataclasses import dataclass
from datetime import datetime

import httpx

logger = logging.getLogger(__name__)


class GeocodingError(Exception):
    """Base exception for geocoding errors."""
    pass


class GeocodingRateLimitError(GeocodingError):
    """Rate limit exceeded."""
    pass


@dataclass
class Address:
    """Geocoded address."""
    country: Optional[str] = None
    country_code: Optional[str] = None
    state: Optional[str] = None
    city: Optional[str] = None
    street: Optional[str] = None
    house_number: Optional[str] = None
    postcode: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'country': self.country,
            'country_code': self.country_code,
            'state': self.state,
            'city': self.city,
            'street': self.street,
            'house_number': self.house_number,
            'postcode': self.postcode,
        }


class GeocodingService:
    """
    Reverse geocoding service using Nominatim.
    
    Nominatim (OpenStreetMap) requirements:
    - Maximum 1 request per second
    - Custom User-Agent required
    - No heavy usage without permission
    """
    
    NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
    
    def __init__(
        self, 
        user_agent: str = "WiFiProbeMonitor/1.0",
        rate_limit: float = 1.0  # requests per second
    ):
        """
        Initialize geocoding service.
        
        Args:
            user_agent: User-Agent string (required by Nominatim)
            rate_limit: Maximum requests per second
        """
        self.user_agent = user_agent
        self.rate_limit = rate_limit
        self._last_request: Optional[datetime] = None
        self._client: Optional[httpx.Client] = None
    
    def _get_client(self) -> httpx.Client:
        """Get or create HTTP client."""
        if self._client is None:
            self._client = httpx.Client(
                headers={
                    "User-Agent": self.user_agent,
                    "Accept": "application/json",
                },
                timeout=30.0
            )
        return self._client
    
    def _wait_for_rate_limit(self):
        """Wait if needed to respect rate limit."""
        if self._last_request is None:
            return
        
        elapsed = (datetime.utcnow() - self._last_request).total_seconds()
        wait_time = (1.0 / self.rate_limit) - elapsed
        
        if wait_time > 0:
            time.sleep(wait_time)
    
    def reverse_geocode(
        self, 
        latitude: float, 
        longitude: float
    ) -> Optional[Address]:
        """
        Convert coordinates to address.
        
        Args:
            latitude: Latitude coordinate
            longitude: Longitude coordinate
            
        Returns:
            Address object or None if geocoding fails
        """
        # Respect rate limit
        self._wait_for_rate_limit()
        
        try:
            client = self._get_client()
            
            params = {
                "lat": latitude,
                "lon": longitude,
                "format": "json",
                "addressdetails": 1,
                "zoom": 18,  # Highest detail level
            }
            
            self._last_request = datetime.utcnow()
            response = client.get(self.NOMINATIM_URL, params=params)
            
            if response.status_code == 429:
                raise GeocodingRateLimitError("Rate limit exceeded")
            
            if response.status_code == 404:
                # No result found (e.g., ocean)
                return None
            
            response.raise_for_status()
            data = response.json()
            
            # Extract address details
            addr = data.get('address', {})
            
            # Determine city from various fields
            city = (
                addr.get('city') or 
                addr.get('town') or 
                addr.get('village') or
                addr.get('municipality') or
                addr.get('county')
            )
            
            # Determine street
            street = (
                addr.get('road') or
                addr.get('pedestrian') or
                addr.get('footway') or
                addr.get('street')
            )
            
            return Address(
                country=addr.get('country'),
                country_code=addr.get('country_code', '').upper() if addr.get('country_code') else None,
                state=addr.get('state') or addr.get('region'),
                city=city,
                street=street,
                house_number=addr.get('house_number'),
                postcode=addr.get('postcode'),
            )
            
        except GeocodingRateLimitError:
            raise
        except httpx.TimeoutException:
            logger.warning("Geocoding request timeout")
            return None
        except Exception as e:
            logger.error(f"Geocoding error: {e}")
            return None
    
    def geocode_batch(
        self, 
        coordinates: list,
        max_per_ssid: int = 50
    ) -> Dict[int, Address]:
        """
        Geocode multiple coordinates.
        
        Args:
            coordinates: List of (id, lat, lon) tuples
            max_per_ssid: Maximum locations to geocode
            
        Returns:
            Dict mapping id to Address
        """
        results = {}
        
        for i, (loc_id, lat, lon) in enumerate(coordinates[:max_per_ssid]):
            try:
                address = self.reverse_geocode(lat, lon)
                if address:
                    results[loc_id] = address
                    
                # Log progress for large batches
                if (i + 1) % 10 == 0:
                    logger.debug(f"Geocoded {i + 1}/{len(coordinates)} locations")
                    
            except GeocodingRateLimitError:
                logger.warning("Geocoding rate limit hit, stopping batch")
                break
            except Exception as e:
                logger.error(f"Failed to geocode location {loc_id}: {e}")
        
        return results
    
    def close(self):
        """Close HTTP client."""
        if self._client:
            self._client.close()
            self._client = None


# Global instance
geocoding_service = GeocodingService()
