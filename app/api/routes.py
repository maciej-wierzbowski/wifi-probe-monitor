"""
FastAPI REST API routes.
"""
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Query, HTTPException, WebSocket, WebSocketDisconnect

from app.database import (
    db, ProbeRepository, LocationRepository, 
    QueueRepository, WigleRateLimitRepository
)
from app.services import wigle_service, background_worker
from app.core import check_interface
from app.config import settings
from app.api.schemas import (
    ProbeListResponse, ProbeRequestResponse, ProbeDeleteResponse,
    LocationListResponse, LocationPendingResponse, LocationRefreshResponse,
    FiltersResponse, CountryFilter, CityFilter, AvailableFilters, LocationResponse,
    StatsResponse, VendorCount, SSIDCount,
    SettingsResponse, SettingsUpdate, SettingsUpdateResponse,
    HealthResponse
)
from app.api.websocket import connection_manager

router = APIRouter()


# ============ ESP32 BLE Endpoint ============

class BLEDeviceData(BaseModel):
    """Single BLE device from ESP32."""
    mac: str
    name: Optional[str] = None
    rssi: int
    address_type: Optional[str] = None  # "public" or "random"
    adv_type: Optional[str] = None  # ADV_IND, ADV_SCAN_IND, etc.
    tx_power: Optional[int] = None
    appearance: Optional[int] = None
    manufacturer_id: Optional[int] = None
    manufacturer_data: Optional[str] = None  # Hex string
    service_uuids: Optional[str] = None  # Comma-separated
    is_beacon: Optional[bool] = False
    vendor: Optional[str] = None  # Apple, Google, Microsoft
    seen_count: Optional[int] = 1


class ESP32BLEBatchData(BaseModel):
    """Batch of BLE devices from ESP32."""
    device_id: str
    devices: List[BLEDeviceData]


@router.post("/esp32/ble")
async def receive_esp32_ble(batch: ESP32BLEBatchData):
    """Receive BLE device data from ESP32 device."""
    import logging
    logger = logging.getLogger(__name__)
    
    logger.info(f"Received {len(batch.devices)} BLE devices from: {batch.device_id}")
    
    received = 0
    
    for device in batch.devices:
        try:
            # Normalize MAC
            mac = device.mac.upper()
            if len(mac) == 12:
                mac = ':'.join(mac[i:i+2] for i in range(0, 12, 2))
            
            # Log device info
            logger.info(
                f"BLE Device: {mac} "
                f"Name: {device.name or '(none)'} "
                f"RSSI: {device.rssi} "
                f"Type: {device.adv_type} "
                f"Vendor: {device.vendor or 'Unknown'}"
            )
            
            received += 1
            
        except Exception as e:
            logger.error(f"Error processing BLE device {device.mac}: {e}")
    
    return {
        "status": "ok",
        "received": received,
        "device_id": batch.device_id
    }


# ============ ESP32 Endpoint ============

class ESP32ProbeData(BaseModel):
    """Single probe from ESP32."""
    mac: str
    ssid: Optional[str] = None
    rssi: int
    channel: Optional[int] = None
    timestamp: Optional[int] = None  # Unix timestamp from ESP32


class ESP32BatchData(BaseModel):
    """Batch of probes from ESP32."""
    device_id: str
    probes: List[ESP32ProbeData]


@router.post("/esp32/probes")
async def receive_esp32_probes(batch: ESP32BatchData):
    """Receive probe requests from ESP32 device."""
    import logging
    logger = logging.getLogger(__name__)
    
    logger.info(f"Received {len(batch.probes)} probes from ESP32 device: {batch.device_id}")
    
    received = 0
    new_count = 0
    
    with db.get_session() as session:
        probe_repo = ProbeRepository(session)
        
        for probe in batch.probes:
            try:
                # Normalize MAC
                mac = probe.mac.upper()
                if len(mac) == 12:
                    mac = ':'.join(mac[i:i+2] for i in range(0, 12, 2))
                
                # Get vendor info
                vendor = vendor_lookup.lookup(mac)
                is_randomized = vendor_lookup.is_randomized(mac)
                
                probe_data = {
                    'mac_address': mac,
                    'ssid': probe.ssid if probe.ssid else None,
                    'rssi': probe.rssi,
                    'channel': probe.channel,
                    'vendor': vendor,
                    'is_randomized': is_randomized,
                }
                
                saved_probe, is_new = probe_repo.upsert(probe_data)
                received += 1
                if is_new:
                    new_count += 1
                    
                    # Queue SSID for location lookup
                    if probe.ssid:
                        background_worker.add_to_queue(probe.ssid)
                    
                    # Broadcast new probe
                    broadcast_new_probe({
                        'id': saved_probe.id,
                        'timestamp': saved_probe.timestamp.isoformat(),
                        'mac_address': mac,
                        'ssid': probe.ssid,
                        'rssi': probe.rssi,
                        'vendor': vendor,
                        'is_randomized': is_randomized,
                        'count': 1,
                        'has_location': False,
                    })
                    
            except Exception as e:
                logger.error(f"Error processing probe {probe.mac}: {e}")
    
    return {
        "status": "ok",
        "received": received,
        "new": new_count,
        "device_id": batch.device_id
    }


# ============ Probe Request Endpoints ============

@router.get("/probes", response_model=ProbeListResponse)
async def get_probes(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    sort_by: str = Query("last_seen"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    mac: Optional[str] = None,
    ssid: Optional[str] = None,
    vendor: Optional[str] = None,
    rssi_min: Optional[int] = None,
    rssi_max: Optional[int] = None,
    since: Optional[datetime] = None,
    until: Optional[datetime] = None,
    hide_randomized: bool = False,
    only_with_location: bool = False
):
    """Get probe requests with filtering and sorting."""
    with db.get_session() as session:
        probe_repo = ProbeRepository(session)
        location_repo = LocationRepository(session)
        
        probes, total = probe_repo.get_all(
            limit=limit,
            offset=offset,
            sort_by=sort_by,
            sort_order=sort_order,
            mac=mac,
            ssid=ssid,
            vendor=vendor,
            rssi_min=rssi_min,
            rssi_max=rssi_max,
            since=since,
            until=until,
            hide_randomized=hide_randomized,
            only_with_location=only_with_location
        )
        
        # Check which SSIDs have locations
        data = []
        for probe in probes:
            probe_dict = probe.to_dict()
            
            # Check for location
            if probe.ssid:
                metadata = location_repo.get_metadata(probe.ssid)
                probe_dict['has_location'] = metadata and metadata.status == 'found'
            else:
                probe_dict['has_location'] = False
            
            data.append(ProbeRequestResponse(**probe_dict))
        
        return ProbeListResponse(
            total=total,
            limit=limit,
            offset=offset,
            data=data
        )


@router.get("/probes/{probe_id}", response_model=ProbeRequestResponse)
async def get_probe(probe_id: int):
    """Get single probe request by ID."""
    with db.get_session() as session:
        probe_repo = ProbeRepository(session)
        location_repo = LocationRepository(session)
        
        probe = probe_repo.get_by_id(probe_id)
        if not probe:
            raise HTTPException(status_code=404, detail="Probe not found")
        
        probe_dict = probe.to_dict()
        
        if probe.ssid:
            metadata = location_repo.get_metadata(probe.ssid)
            probe_dict['has_location'] = metadata and metadata.status == 'found'
        else:
            probe_dict['has_location'] = False
        
        return ProbeRequestResponse(**probe_dict)


@router.delete("/probes", response_model=ProbeDeleteResponse)
async def delete_probes():
    """Delete all probe requests."""
    with db.get_session() as session:
        probe_repo = ProbeRepository(session)
        count = probe_repo.delete_all()
        
        return ProbeDeleteResponse(
            deleted=count,
            message="All probe requests deleted"
        )


@router.get("/probes/vendors", response_model=list)
async def get_vendors():
    """Get list of unique vendors for filtering."""
    with db.get_session() as session:
        probe_repo = ProbeRepository(session)
        vendors = probe_repo.get_unique_vendors()
        return vendors


# ============ Location Endpoints ============

@router.get("/locations/{ssid}")
async def get_locations(
    ssid: str,
    country: Optional[str] = None,
    city: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0)
):
    """Get locations for SSID with optional filtering."""
    with db.get_session() as session:
        location_repo = LocationRepository(session)
        queue_repo = QueueRepository(session)
        
        # Get metadata
        metadata = location_repo.get_metadata(ssid)
        
        # If no metadata, it's a new SSID - queue it
        if not metadata:
            position = background_worker.add_to_queue(ssid)
            return LocationPendingResponse(
                ssid=ssid,
                status="pending",
                message="Location lookup queued",
                queue_position=position if position >= 0 else 1
            )
        
        # If pending or processing, return status
        if metadata.status in ('pending', 'processing'):
            position = queue_repo.get_queue_position(ssid)
            return LocationPendingResponse(
                ssid=ssid,
                status=metadata.status,
                message=f"Location lookup {metadata.status}",
                queue_position=position if position >= 0 else 1
            )
        
        # If error, return error status
        if metadata.status == 'error':
            return {
                "ssid": ssid,
                "status": "error",
                "message": metadata.error_message or "Lookup failed",
                "total_networks": 0,
                "locations": []
            }
        
        # If not_found, return empty
        if metadata.status == 'not_found':
            return {
                "ssid": ssid,
                "status": "not_found",
                "message": "SSID not found in Wigle database",
                "total_networks": 0,
                "locations": []
            }
        
        # Get locations with filtering
        locations, filtered_count = location_repo.get_locations(
            ssid=ssid,
            country=country,
            city=city,
            limit=limit,
            offset=offset
        )
        
        # Get available filters
        filters = location_repo.get_available_filters(ssid)
        
        # Get cities for selected country
        cities_list = []
        if country:
            # Find matching country code
            country_code = None
            for c in filters['countries']:
                if c['code'] and c['code'].upper() == country.upper():
                    country_code = c['code']
                    break
                if c['name'] and country.lower() in c['name'].lower():
                    country_code = c['code']
                    break
            
            if country_code and country_code in filters['cities_by_country']:
                cities_list = [
                    CityFilter(**c) 
                    for c in filters['cities_by_country'][country_code]
                ]
        
        return LocationListResponse(
            ssid=ssid,
            status=metadata.status,
            total_networks=metadata.total_networks,
            filtered_count=filtered_count,
            filters={
                "country": country,
                "city": city
            },
            available_filters=AvailableFilters(
                countries=[CountryFilter(**c) for c in filters['countries']],
                cities=cities_list
            ),
            locations=[LocationResponse(**loc.to_dict()) for loc in locations],
            queried_at=metadata.wigle_queried_at
        )


@router.get("/locations/{ssid}/filters", response_model=FiltersResponse)
async def get_location_filters(ssid: str):
    """Get available filter options for SSID."""
    with db.get_session() as session:
        location_repo = LocationRepository(session)
        
        metadata = location_repo.get_metadata(ssid)
        if not metadata:
            raise HTTPException(status_code=404, detail="SSID not found")
        
        filters = location_repo.get_available_filters(ssid)
        
        return FiltersResponse(
            ssid=ssid,
            total_networks=metadata.total_networks,
            countries=[CountryFilter(**c) for c in filters['countries']],
            cities_by_country={
                code: [CityFilter(**c) for c in cities]
                for code, cities in filters['cities_by_country'].items()
            }
        )


@router.post("/locations/{ssid}/refresh", response_model=LocationRefreshResponse)
async def refresh_location(ssid: str):
    """Force refresh location data from Wigle."""
    with db.get_session() as session:
        location_repo = LocationRepository(session)
        
        # Delete existing locations
        location_repo.delete_locations(ssid)
        
        # Reset metadata
        metadata = location_repo.get_metadata(ssid)
        if metadata:
            location_repo.update_metadata(ssid, status='pending')
    
    # Queue for lookup
    position = background_worker.add_to_queue(ssid, priority=10)  # High priority
    
    return LocationRefreshResponse(
        ssid=ssid,
        message="Refresh queued",
        queue_position=position if position >= 0 else 1
    )


# ============ Statistics Endpoints ============

@router.get("/stats", response_model=StatsResponse)
async def get_stats():
    """Get overall statistics."""
    with db.get_session() as session:
        probe_repo = ProbeRepository(session)
        location_repo = LocationRepository(session)
        rate_repo = WigleRateLimitRepository(session)
        queue_repo = QueueRepository(session)
        
        probe_stats = probe_repo.get_stats()
        location_stats = location_repo.get_locations_stats()
        
        wigle_today = rate_repo.get_today_count()
        wigle_limit = settings.wigle_daily_limit
        
        return StatsResponse(
            total_probes=probe_stats['total_probes'],
            unique_macs=probe_stats['unique_macs'],
            unique_ssids=probe_stats['unique_ssids'],
            randomized_macs_percent=probe_stats['randomized_macs_percent'],
            top_vendors=[VendorCount(**v) for v in probe_stats['top_vendors']],
            top_ssids=[SSIDCount(**s) for s in probe_stats['top_ssids']],
            locations_found=location_stats['locations_found'],
            locations_pending=queue_repo.get_pending_count(),
            wigle_queries_today=wigle_today,
            wigle_queries_limit=wigle_limit,
            capture_started=probe_stats['capture_started'],
            last_packet=probe_stats['last_packet']
        )


# ============ Settings Endpoints ============

@router.get("/settings", response_model=SettingsResponse)
async def get_settings():
    """Get application settings."""
    with db.get_session() as session:
        rate_repo = WigleRateLimitRepository(session)
        
        interface = db.get_setting('interface_name', settings.wifi_interface)
        dedup = int(db.get_setting('dedup_window_seconds', str(settings.dedup_window_seconds)))
        wigle_configured = wigle_service.is_configured
        wigle_remaining = rate_repo.get_remaining(settings.wigle_daily_limit)
        
        return SettingsResponse(
            interface_name=interface,
            dedup_window_seconds=dedup,
            wigle_configured=wigle_configured,
            wigle_queries_remaining=wigle_remaining
        )


@router.put("/settings", response_model=SettingsUpdateResponse)
async def update_settings(update: SettingsUpdate):
    """Update application settings."""
    import logging
    logger = logging.getLogger(__name__)
    
    logger.info(f"Received settings update: {update}")
    
    if update.wigle_api_name is not None:
        logger.info(f"Saving wigle_api_name: {update.wigle_api_name[:4]}***" if update.wigle_api_name else "Saving empty wigle_api_name")
        db.set_setting('wigle_api_name', update.wigle_api_name)
    
    if update.wigle_api_token is not None:
        logger.info(f"Saving wigle_api_token: ***{update.wigle_api_token[-4:]}" if update.wigle_api_token else "Saving empty wigle_api_token")
        db.set_setting('wigle_api_token', update.wigle_api_token)
    
    if update.interface_name is not None:
        db.set_setting('interface_name', update.interface_name)
    
    if update.dedup_window_seconds is not None:
        db.set_setting('dedup_window_seconds', str(update.dedup_window_seconds))
    
    # Update Wigle service credentials
    api_name = db.get_setting('wigle_api_name', '')
    api_token = db.get_setting('wigle_api_token', '')
    logger.info(f"Configuring Wigle: api_name={bool(api_name)}, api_token={bool(api_token)}")
    
    if api_name and api_token:
        wigle_service.configure(api_name, api_token)
        logger.info(f"Wigle configured: {wigle_service.is_configured}")
    
    return SettingsUpdateResponse(
        message="Settings updated",
        wigle_configured=wigle_service.is_configured
    )


# ============ Health Check Endpoints ============

@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    from app.main import app_state
    
    # Check interface
    interface = db.get_setting('interface_name', settings.wifi_interface)
    interface_info = check_interface(interface)
    
    # Check database
    db_ok = True
    try:
        from sqlalchemy import text
        with db.get_session() as session:
            session.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    
    # Get uptime
    uptime = None
    if app_state.get('start_time'):
        uptime = (datetime.utcnow() - app_state['start_time']).total_seconds()
    
    return HealthResponse(
        status="healthy" if db_ok else "degraded",
        sniffer_running=app_state.get('sniffer_running', False),
        worker_running=background_worker.is_running,
        database_ok=db_ok,
        interface=interface,
        interface_mode=interface_info.get('mode'),
        uptime_seconds=uptime
    )


# ============ Sniffer Control Endpoints ============

@router.post("/sniffer/start")
async def start_sniffer():
    """Start the WiFi sniffer."""
    from app.main import start_sniffer as do_start
    
    success = do_start()
    if success:
        return {"status": "started", "message": "Sniffer started"}
    else:
        raise HTTPException(status_code=500, detail="Failed to start sniffer")


@router.post("/sniffer/stop")
async def stop_sniffer():
    """Stop the WiFi sniffer."""
    from app.main import stop_sniffer as do_stop
    
    do_stop()
    return {"status": "stopped", "message": "Sniffer stopped"}


# ============ WebSocket Endpoint ============

@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time updates."""
    await connection_manager.connect(websocket)
    
    try:
        while True:
            data = await websocket.receive_text()
            await connection_manager.handle_client_message(websocket, data)
    except WebSocketDisconnect:
        await connection_manager.disconnect(websocket)
    except Exception as e:
        await connection_manager.disconnect(websocket)
