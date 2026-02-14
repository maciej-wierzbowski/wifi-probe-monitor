"""
WiFi Probe Monitor - Main Application
"""
import os
import queue
import logging
import threading
from datetime import datetime
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse
from fastapi import Request

from app.config import settings
from app.database import db, ProbeRepository, LocationRepository, QueueRepository
from app.core import (
    WiFiSniffer, ProbeRequestParser, ProbeRequestData,
    Deduplicator, vendor_lookup, check_interface
)
from app.services import wigle_service, background_worker
from app.api import router as api_router
from app.api.websocket import (
    broadcast_new_probe, broadcast_probe_update,
    broadcast_location_found, broadcast_location_error
)

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[
        logging.StreamHandler(),
    ]
)
logger = logging.getLogger(__name__)

# Global application state
app_state = {
    'start_time': None,
    'sniffer': None,
    'sniffer_running': False,
    'packet_queue': None,
    'db_writer_thread': None,
    'deduplicator': None,
}

# Templates
templates_path = Path(__file__).parent / "web" / "templates"
templates = Jinja2Templates(directory=str(templates_path))


def process_probe(probe: ProbeRequestData, is_new: bool, probe_id: int = None):
    """Process a probe request and broadcast updates."""
    if is_new:
        # Get vendor info
        vendor = vendor_lookup.lookup(probe.mac_address)
        is_randomized = vendor_lookup.is_randomized(probe.mac_address)
        
        # Broadcast new probe
        broadcast_new_probe({
            'id': probe_id,
            'timestamp': probe.timestamp.isoformat(),
            'mac_address': probe.mac_address,
            'ssid': probe.ssid,
            'rssi': probe.rssi,
            'vendor': vendor,
            'is_randomized': is_randomized,
            'count': 1,
            'has_location': False,
        })
        
        # Queue SSID for location lookup if it has one
        if probe.ssid:
            background_worker.add_to_queue(probe.ssid)
    else:
        # Broadcast update
        broadcast_probe_update(probe_id, {
            'last_seen': datetime.utcnow().isoformat(),
            'rssi': probe.rssi,
        })


def db_writer_loop():
    """Database writer thread - processes packets from queue."""
    logger.info("DB writer thread started")
    
    packet_queue = app_state['packet_queue']
    deduplicator = app_state['deduplicator']
    
    while app_state['sniffer_running'] or not packet_queue.empty():
        try:
            # Get packet from queue (with timeout to check running state)
            try:
                probe = packet_queue.get(timeout=1.0)
            except queue.Empty:
                continue
            
            # Check deduplication
            is_new, existing = deduplicator.check(probe)
            
            # Get vendor info
            vendor = vendor_lookup.lookup(probe.mac_address)
            is_randomized = vendor_lookup.is_randomized(probe.mac_address)
            
            # Save to database
            with db.get_session() as session:
                probe_repo = ProbeRepository(session)
                
                probe_data = {
                    'mac_address': probe.mac_address,
                    'ssid': probe.ssid,
                    'rssi': probe.rssi,
                    'channel': probe.channel,
                    'timestamp': probe.timestamp,
                    'vendor': vendor,
                    'is_randomized': is_randomized,
                }
                
                saved_probe, was_created = probe_repo.upsert(probe_data)
                probe_id = saved_probe.id
            
            # Process and broadcast
            process_probe(probe, is_new, probe_id)
            
        except Exception as e:
            logger.error(f"DB writer error: {e}")
    
    logger.info("DB writer thread stopped")


def start_sniffer() -> bool:
    """Start the WiFi sniffer."""
    if app_state['sniffer_running']:
        logger.warning("Sniffer already running")
        return True
    
    # Get interface from settings
    interface = db.get_setting('interface_name', settings.wifi_interface)
    
    # Check interface
    iface_info = check_interface(interface)
    if not iface_info['exists']:
        logger.error(f"Interface {interface} not found")
        return False
    
    if not iface_info['is_monitor']:
        logger.warning(f"Interface {interface} may not be in monitor mode")
    
    # Initialize components
    app_state['packet_queue'] = queue.Queue(maxsize=10000)
    app_state['deduplicator'] = Deduplicator(
        window_seconds=int(db.get_setting('dedup_window_seconds', '60'))
    )
    
    # Create and start sniffer
    app_state['sniffer'] = WiFiSniffer(
        interface=interface,
        packet_queue=app_state['packet_queue']
    )
    app_state['sniffer'].start()
    app_state['sniffer_running'] = True
    
    # Start DB writer thread
    app_state['db_writer_thread'] = threading.Thread(
        target=db_writer_loop,
        name="DBWriter",
        daemon=True
    )
    app_state['db_writer_thread'].start()
    
    logger.info(f"Sniffer started on {interface}")
    return True


def stop_sniffer():
    """Stop the WiFi sniffer."""
    if not app_state['sniffer_running']:
        return
    
    logger.info("Stopping sniffer...")
    app_state['sniffer_running'] = False
    
    if app_state['sniffer']:
        app_state['sniffer'].stop()
        app_state['sniffer'] = None
    
    # Wait for DB writer to finish
    if app_state['db_writer_thread']:
        app_state['db_writer_thread'].join(timeout=5.0)
        app_state['db_writer_thread'] = None
    
    logger.info("Sniffer stopped")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info("Starting WiFi Probe Monitor...")
    
    # Record start time
    app_state['start_time'] = datetime.utcnow()
    
    # Initialize database
    db.init()
    logger.info(f"Database initialized: {settings.database_path}")
    
    # Load vendor lookup
    if os.path.exists(settings.oui_file_path):
        vendor_lookup.load(settings.oui_file_path)
    else:
        logger.warning(f"OUI file not found: {settings.oui_file_path}")
    
    # Configure Wigle service
    api_name = db.get_setting('wigle_api_name', '')
    api_token = db.get_setting('wigle_api_token', '')
    if api_name and api_token:
        wigle_service.configure(api_name, api_token)
        logger.info("Wigle API configured")
    else:
        logger.warning("Wigle API not configured")
    
    # Setup background worker callbacks
    background_worker.on_location_found = lambda ssid, data: broadcast_location_found(ssid, data)
    background_worker.on_location_error = lambda ssid, error: broadcast_location_error(ssid, error)
    
    # Start background worker
    background_worker.start()
    
    # Try to start sniffer (may fail if not root or interface not ready)
    try:
        start_sniffer()
    except Exception as e:
        logger.warning(f"Could not auto-start sniffer: {e}")
    
    yield
    
    # Cleanup
    logger.info("Shutting down...")
    stop_sniffer()
    background_worker.stop()
    wigle_service.close()


def create_app() -> FastAPI:
    """Create FastAPI application."""
    app = FastAPI(
        title="WiFi Probe Monitor",
        description="Monitor WiFi Probe Requests and track SSID locations",
        version="1.0.0",
        lifespan=lifespan
    )
    
    # Mount static files
    static_path = Path(__file__).parent / "web" / "static"
    if static_path.exists():
        app.mount("/static", StaticFiles(directory=str(static_path)), name="static")
    
    # Include API routes
    app.include_router(api_router, prefix="/api")
    
    # Main page
    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request):
        return templates.TemplateResponse("index.html", {"request": request})
    
    # Settings page
    @app.get("/settings", response_class=HTMLResponse)
    async def settings_page(request: Request):
        return templates.TemplateResponse("settings.html", {"request": request})
    
    return app


# Create app instance
app = create_app()
