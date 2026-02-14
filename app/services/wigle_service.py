"""
Wigle.net API client for SSID location lookup.
"""
import base64
import logging
import time
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
from datetime import datetime

import httpx

logger = logging.getLogger(__name__)


class WigleError(Exception):
    """Base exception for Wigle API errors."""
    pass


class WigleAuthError(WigleError):
    """Authentication error."""
    pass


class WigleRateLimitError(WigleError):
    """Rate limit exceeded."""
    pass


class WigleNetworkError(WigleError):
    """Network/connection error."""
    pass


@dataclass
class WigleNetwork:
    """Single network result from Wigle."""
    netid: str  # BSSID
    ssid: str
    latitude: float
    longitude: float
    city: Optional[str] = None
    country: Optional[str] = None
    region: Optional[str] = None
    channel: Optional[int] = None
    last_update: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'netid': self.netid,
            'ssid': self.ssid,
            'latitude': self.latitude,
            'longitude': self.longitude,
            'city': self.city,
            'country': self.country,
            'region': self.region,
            'channel': self.channel,
            'last_update': self.last_update,
        }


@dataclass
class WigleSearchResult:
    """Search result from Wigle API."""
    success: bool
    total_results: int
    networks: List[WigleNetwork]
    search_after: Optional[str] = None  # For pagination
    error: Optional[str] = None


class WigleService:
    """
    Wigle.net API client.
    
    Handles authentication, rate limiting, and retries.
    """
    
    API_BASE = "https://api.wigle.net/api/v2"
    
    def __init__(
        self, 
        api_name: str = None, 
        api_token: str = None,
        max_retries: int = 3,
        retry_delay: float = 1.0
    ):
        """
        Initialize Wigle client.
        
        Args:
            api_name: Wigle API name (username)
            api_token: Wigle API token
            max_retries: Maximum retry attempts
            retry_delay: Base delay between retries (exponential backoff)
        """
        self.api_name = api_name
        self.api_token = api_token
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        
        self._client: Optional[httpx.Client] = None
    
    def configure(self, api_name: str, api_token: str):
        """Update API credentials."""
        self.api_name = api_name
        self.api_token = api_token
        self._client = None  # Reset client to use new credentials
    
    @property
    def is_configured(self) -> bool:
        """Check if API credentials are configured."""
        return bool(self.api_name and self.api_token)
    
    def _get_client(self) -> httpx.Client:
        """Get or create HTTP client with authentication."""
        if self._client is None:
            if not self.is_configured:
                raise WigleAuthError("Wigle API credentials not configured")
            
            # Create Basic Auth header
            credentials = f"{self.api_name}:{self.api_token}"
            encoded = base64.b64encode(credentials.encode()).decode()
            
            self._client = httpx.Client(
                base_url=self.API_BASE,
                headers={
                    "Authorization": f"Basic {encoded}",
                    "Accept": "application/json",
                },
                timeout=30.0
            )
        
        return self._client
    
    def search_ssid(
        self, 
        ssid: str, 
        max_results: int = 100
    ) -> WigleSearchResult:
        """
        Search for networks by SSID.
        
        Args:
            ssid: SSID to search for
            max_results: Maximum results to return
            
        Returns:
            WigleSearchResult with found networks
            
        Raises:
            WigleAuthError: Authentication failed
            WigleRateLimitError: Rate limit exceeded
            WigleNetworkError: Network error
        """
        if not self.is_configured:
            return WigleSearchResult(
                success=False,
                total_results=0,
                networks=[],
                error="API credentials not configured"
            )
        
        all_networks = []
        search_after = None
        
        while len(all_networks) < max_results:
            try:
                result = self._do_search(ssid, search_after)
                
                if not result['success']:
                    return WigleSearchResult(
                        success=False,
                        total_results=0,
                        networks=[],
                        error=result.get('message', 'Search failed')
                    )
                
                # Parse results
                results = result.get('results', [])
                if not results:
                    break
                
                for r in results:
                    if len(all_networks) >= max_results:
                        break
                    
                    network = WigleNetwork(
                        netid=r.get('netid', ''),
                        ssid=r.get('ssid', ssid),
                        latitude=r.get('trilat', 0),
                        longitude=r.get('trilong', 0),
                        city=r.get('city'),
                        country=r.get('country'),
                        region=r.get('region'),
                        channel=r.get('channel'),
                        last_update=r.get('lastupdt'),
                    )
                    all_networks.append(network)
                
                # Check for pagination
                search_after = result.get('searchAfter')
                if not search_after or len(results) < 100:
                    break
                    
            except WigleError:
                raise
            except Exception as e:
                logger.error(f"Wigle search error: {e}")
                raise WigleNetworkError(str(e))
        
        return WigleSearchResult(
            success=True,
            total_results=len(all_networks),
            networks=all_networks
        )
    
    def _do_search(self, ssid: str, search_after: str = None) -> dict:
        """Execute single search request with retries."""
        params = {
            "ssid": ssid,
            "resultsPerPage": 100,
        }
        if search_after:
            params["searchAfter"] = search_after
        
        last_error = None
        
        for attempt in range(self.max_retries):
            try:
                client = self._get_client()
                response = client.get("/network/search", params=params)
                
                if response.status_code == 401:
                    raise WigleAuthError("Invalid API credentials")
                
                if response.status_code == 429:
                    raise WigleRateLimitError("Rate limit exceeded")
                
                if response.status_code == 404:
                    # SSID not found - this is a valid result
                    return {'success': True, 'results': []}
                
                if response.status_code >= 500:
                    # Server error - retry
                    raise WigleNetworkError(f"Server error: {response.status_code}")
                
                response.raise_for_status()
                return response.json()
                
            except (WigleAuthError, WigleRateLimitError):
                raise
            except httpx.TimeoutException:
                last_error = WigleNetworkError("Request timeout")
            except httpx.RequestError as e:
                last_error = WigleNetworkError(f"Request failed: {e}")
            except Exception as e:
                last_error = WigleNetworkError(str(e))
            
            # Wait before retry (exponential backoff)
            if attempt < self.max_retries - 1:
                delay = self.retry_delay * (2 ** attempt)
                logger.debug(f"Retrying in {delay}s (attempt {attempt + 1})")
                time.sleep(delay)
        
        raise last_error or WigleNetworkError("Unknown error")
    
    def get_profile(self) -> Optional[dict]:
        """Get user profile info (for checking credentials and quota)."""
        if not self.is_configured:
            return None
        
        try:
            client = self._get_client()
            response = client.get("/profile/user")
            
            if response.status_code == 401:
                return None
            
            response.raise_for_status()
            return response.json()
            
        except Exception as e:
            logger.error(f"Failed to get Wigle profile: {e}")
            return None
    
    def close(self):
        """Close HTTP client."""
        if self._client:
            self._client.close()
            self._client = None


# Global instance
wigle_service = WigleService()
