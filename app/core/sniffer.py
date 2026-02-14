"""
WiFi packet sniffer using scapy.
"""
import threading
import queue
import logging
import subprocess
from typing import Callable, Optional
from datetime import datetime

from app.core.packet_parser import ProbeRequestParser, ProbeRequestData

logger = logging.getLogger(__name__)


class WiFiSniffer:
    """
    WiFi packet sniffer running in a separate thread.
    
    Captures Probe Request packets from a monitor mode interface
    and puts parsed data into a queue for processing.
    """
    
    def __init__(
        self, 
        interface: str,
        packet_queue: queue.Queue,
        on_packet: Callable[[ProbeRequestData], None] = None
    ):
        """
        Initialize sniffer.
        
        Args:
            interface: WiFi interface name (must be in monitor mode)
            packet_queue: Queue to put parsed packets
            on_packet: Optional callback for each packet
        """
        self.interface = interface
        self.packet_queue = packet_queue
        self.on_packet = on_packet
        
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        
        # Statistics
        self.stats = {
            'packets_captured': 0,
            'probe_requests': 0,
            'parse_errors': 0,
            'started_at': None,
        }
    
    def start(self):
        """Start sniffing in background thread."""
        if self._running:
            logger.warning("Sniffer already running")
            return
        
        self._stop_event.clear()
        self._running = True
        self.stats['started_at'] = datetime.utcnow()
        
        self._thread = threading.Thread(
            target=self._sniff_loop,
            name="WiFiSniffer",
            daemon=True
        )
        self._thread.start()
        logger.info(f"Sniffer started on {self.interface}")
    
    def stop(self):
        """Stop sniffing."""
        if not self._running:
            return
        
        logger.info("Stopping sniffer...")
        self._running = False
        self._stop_event.set()
        
        if self._thread:
            self._thread.join(timeout=5.0)
            self._thread = None
        
        logger.info("Sniffer stopped")
    
    def _sniff_loop(self):
        """Main sniffing loop."""
        try:
            from scapy.all import sniff, conf
            from scapy.layers.dot11 import Dot11
            
            # Ensure interface is up
            import subprocess
            logger.info(f"Bringing interface {self.interface} up...")
            subprocess.run(['ip', 'link', 'set', self.interface, 'up'], 
                          capture_output=True, timeout=5)
            
            # Small delay to let interface settle
            import time
            time.sleep(0.5)
            
            logger.info(f"Starting capture on {self.interface}")
            
            # Use scapy's sniff with stop filter
            sniff(
                iface=self.interface,
                prn=self._packet_handler,
                store=False,
                stop_filter=lambda x: self._stop_event.is_set(),
                # Filter for management frames (type 0)
                # Probe requests are subtype 4
                lfilter=lambda p: p.haslayer(Dot11) and p.type == 0 and p.subtype == 4,
                monitor=True  # Explicitly enable monitor mode handling
            )
            
        except PermissionError:
            logger.error("Permission denied. Run as root for packet capture.")
            self._running = False
        except OSError as e:
            if "Network is down" in str(e) or e.errno == 100:
                logger.error(f"Interface {self.interface} is down. Trying to bring it up...")
                try:
                    import subprocess
                    subprocess.run(['ip', 'link', 'set', self.interface, 'up'], 
                                  capture_output=True, timeout=5)
                    logger.info("Interface brought up, please restart the sniffer")
                except Exception as up_err:
                    logger.error(f"Failed to bring interface up: {up_err}")
            elif "No such device" in str(e):
                logger.error(f"Interface {self.interface} not found")
            else:
                logger.error(f"OS error: {e}")
            self._running = False
        except Exception as e:
            logger.error(f"Sniffer error: {e}")
            self._running = False
    
    def _packet_handler(self, packet):
        """Handle captured packet."""
        self.stats['packets_captured'] += 1
        
        # Parse probe request
        probe_data = ProbeRequestParser.parse(packet)
        
        if probe_data:
            self.stats['probe_requests'] += 1
            
            # Put in queue
            try:
                self.packet_queue.put_nowait(probe_data)
            except queue.Full:
                logger.warning("Packet queue full, dropping packet")
            
            # Call callback if provided
            if self.on_packet:
                try:
                    self.on_packet(probe_data)
                except Exception as e:
                    logger.error(f"Packet callback error: {e}")
        else:
            self.stats['parse_errors'] += 1
    
    @property
    def is_running(self) -> bool:
        """Check if sniffer is running."""
        return self._running
    
    def get_stats(self) -> dict:
        """Get sniffer statistics."""
        stats = self.stats.copy()
        if stats['started_at']:
            stats['uptime_seconds'] = (
                datetime.utcnow() - stats['started_at']
            ).total_seconds()
            stats['started_at'] = stats['started_at'].isoformat()
        return stats


def check_interface(interface: str) -> dict:
    """
    Check WiFi interface status.
    
    Args:
        interface: Interface name
        
    Returns:
        Dict with interface status
    """
    result = {
        'exists': False,
        'mode': None,
        'is_monitor': False,
        'error': None,
    }
    
    try:
        # Check if interface exists
        output = subprocess.run(
            ['iw', 'dev', interface, 'info'],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if output.returncode != 0:
            result['error'] = f"Interface {interface} not found"
            return result
        
        result['exists'] = True
        
        # Parse output for mode
        for line in output.stdout.split('\n'):
            if 'type' in line.lower():
                if 'monitor' in line.lower():
                    result['mode'] = 'monitor'
                    result['is_monitor'] = True
                elif 'managed' in line.lower():
                    result['mode'] = 'managed'
                elif 'ap' in line.lower():
                    result['mode'] = 'ap'
                else:
                    result['mode'] = 'unknown'
                break
        
        return result
        
    except subprocess.TimeoutExpired:
        result['error'] = "Timeout checking interface"
        return result
    except FileNotFoundError:
        result['error'] = "iw command not found"
        return result
    except Exception as e:
        result['error'] = str(e)
        return result


def set_monitor_mode(interface: str) -> bool:
    """
    Attempt to set interface to monitor mode.
    
    Args:
        interface: Interface name (without 'mon' suffix)
        
    Returns:
        True if successful
    """
    try:
        commands = [
            ['ip', 'link', 'set', interface, 'down'],
            ['iw', 'dev', interface, 'set', 'type', 'monitor'],
            ['ip', 'link', 'set', interface, 'up'],
        ]
        
        for cmd in commands:
            result = subprocess.run(cmd, capture_output=True, timeout=10)
            if result.returncode != 0:
                logger.error(f"Command failed: {' '.join(cmd)}")
                return False
        
        logger.info(f"Interface {interface} set to monitor mode")
        return True
        
    except Exception as e:
        logger.error(f"Failed to set monitor mode: {e}")
        return False
