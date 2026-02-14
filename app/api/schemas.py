"""
Pydantic schemas for API validation.
"""
from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


# ============ Probe Request Schemas ============

class ProbeRequestBase(BaseModel):
    """Base probe request schema."""
    mac_address: str
    ssid: Optional[str] = None
    rssi: Optional[int] = None
    vendor: Optional[str] = None
    is_randomized: bool = False
    channel: Optional[int] = None


class ProbeRequestResponse(ProbeRequestBase):
    """Probe request response schema."""
    id: int
    timestamp: datetime
    first_seen: datetime
    last_seen: datetime
    count: int
    has_location: bool = False
    
    class Config:
        from_attributes = True


class ProbeListResponse(BaseModel):
    """Response for probe list endpoint."""
    total: int
    limit: int
    offset: int
    data: List[ProbeRequestResponse]


class ProbeDeleteResponse(BaseModel):
    """Response for probe delete endpoint."""
    deleted: int
    message: str


# ============ Location Schemas ============

class LocationBase(BaseModel):
    """Base location schema."""
    latitude: float
    longitude: float
    country: Optional[str] = None
    country_code: Optional[str] = None
    city: Optional[str] = None
    street: Optional[str] = None
    house_number: Optional[str] = None
    accuracy: Optional[str] = None


class LocationResponse(LocationBase):
    """Single location response."""
    id: int
    wigle_netid: Optional[str] = None
    geocoded_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class CountryFilter(BaseModel):
    """Country filter option."""
    name: str
    code: Optional[str] = None
    count: int


class CityFilter(BaseModel):
    """City filter option."""
    name: str
    count: int


class AvailableFilters(BaseModel):
    """Available filter options."""
    countries: List[CountryFilter]
    cities: List[CityFilter] = []  # Cities for current country filter


class LocationListResponse(BaseModel):
    """Response for location list endpoint."""
    ssid: str
    status: str
    total_networks: int
    filtered_count: int
    filters: Dict[str, Optional[str]]
    available_filters: AvailableFilters
    locations: List[LocationResponse]
    queried_at: Optional[datetime] = None


class LocationPendingResponse(BaseModel):
    """Response when location is pending."""
    ssid: str
    status: str = "pending"
    message: str
    queue_position: int


class LocationRefreshResponse(BaseModel):
    """Response for location refresh endpoint."""
    ssid: str
    message: str
    queue_position: int


class FiltersResponse(BaseModel):
    """Response for filters endpoint."""
    ssid: str
    total_networks: int
    countries: List[CountryFilter]
    cities_by_country: Dict[str, List[CityFilter]]


# ============ Statistics Schemas ============

class VendorCount(BaseModel):
    """Vendor with count."""
    vendor: str
    count: int


class SSIDCount(BaseModel):
    """SSID with count."""
    ssid: str
    count: int


class StatsResponse(BaseModel):
    """Response for stats endpoint."""
    total_probes: int
    unique_macs: int
    unique_ssids: int
    randomized_macs_percent: float
    top_vendors: List[VendorCount]
    top_ssids: List[SSIDCount]
    locations_found: int
    locations_pending: int
    wigle_queries_today: int
    wigle_queries_limit: int
    capture_started: Optional[str] = None
    last_packet: Optional[str] = None


# ============ Settings Schemas ============

class SettingsResponse(BaseModel):
    """Response for settings endpoint."""
    interface_name: str
    dedup_window_seconds: int
    wigle_configured: bool
    wigle_queries_remaining: int


class SettingsUpdate(BaseModel):
    """Request for settings update."""
    wigle_api_name: Optional[str] = None
    wigle_api_token: Optional[str] = None
    interface_name: Optional[str] = None
    dedup_window_seconds: Optional[int] = None


class SettingsUpdateResponse(BaseModel):
    """Response for settings update."""
    message: str
    wigle_configured: bool


# ============ Health Check Schemas ============

class HealthResponse(BaseModel):
    """Response for health check endpoint."""
    status: str
    sniffer_running: bool
    worker_running: bool
    database_ok: bool
    interface: str
    interface_mode: Optional[str] = None
    uptime_seconds: Optional[float] = None


# ============ WebSocket Message Schemas ============

class WSNewProbe(BaseModel):
    """WebSocket message for new probe."""
    type: str = "new_probe"
    data: ProbeRequestResponse


class WSUpdateProbe(BaseModel):
    """WebSocket message for probe update."""
    type: str = "update_probe"
    data: Dict[str, Any]


class WSLocationFound(BaseModel):
    """WebSocket message for location found."""
    type: str = "location_found"
    data: Dict[str, Any]


class WSLocationError(BaseModel):
    """WebSocket message for location error."""
    type: str = "location_error"
    data: Dict[str, Any]


class WSStatsUpdate(BaseModel):
    """WebSocket message for stats update."""
    type: str = "stats_update"
    data: Dict[str, Any]


class WSClientMessage(BaseModel):
    """WebSocket message from client."""
    type: str
    ssid: Optional[str] = None
