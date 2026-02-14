"""
WiFi Probe Request packet parser using scapy.
"""
import logging
from datetime import datetime
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class ProbeRequestData:
    """Parsed probe request data."""
    mac_address: str
    ssid: Optional[str]
    rssi: Optional[int]
    channel: Optional[int]
    timestamp: datetime
    
    def to_dict(self) -> dict:
        return {
            'mac_address': self.mac_address,
            'ssid': self.ssid,
            'rssi': self.rssi,
            'channel': self.channel,
            'timestamp': self.timestamp,
        }


class ProbeRequestParser:
    """
    Parser for WiFi Probe Request packets.
    
    Extracts MAC address, SSID, RSSI, and channel from scapy packets.
    """
    
    # Probe Request frame: type=0 (Management), subtype=4 (Probe Request)
    PROBE_REQUEST_TYPE = 0
    PROBE_REQUEST_SUBTYPE = 4
    
    @classmethod
    def is_probe_request(cls, packet) -> bool:
        """
        Check if packet is a Probe Request.
        
        Args:
            packet: Scapy packet
            
        Returns:
            True if packet is Probe Request
        """
        try:
            from scapy.layers.dot11 import Dot11
            
            if not packet.haslayer(Dot11):
                return False
            
            dot11 = packet.getlayer(Dot11)
            return (
                dot11.type == cls.PROBE_REQUEST_TYPE and 
                dot11.subtype == cls.PROBE_REQUEST_SUBTYPE
            )
        except Exception:
            return False
    
    @classmethod
    def parse(cls, packet) -> Optional[ProbeRequestData]:
        """
        Parse Probe Request packet.
        
        Args:
            packet: Scapy packet (should be Probe Request)
            
        Returns:
            ProbeRequestData or None if parsing fails
        """
        try:
            from scapy.layers.dot11 import Dot11, Dot11Elt, RadioTap
            
            if not cls.is_probe_request(packet):
                return None
            
            dot11 = packet.getlayer(Dot11)
            
            # Get MAC address (addr2 is the source/transmitter address)
            mac_address = dot11.addr2
            if not mac_address:
                return None
            
            # Normalize MAC address
            mac_address = mac_address.upper()
            
            # Get SSID from Dot11Elt (Element ID 0 is SSID)
            ssid = None
            elt = packet.getlayer(Dot11Elt)
            while elt:
                if elt.ID == 0:  # SSID element
                    try:
                        ssid_bytes = elt.info
                        if ssid_bytes and len(ssid_bytes) > 0:
                            # Try to decode as UTF-8
                            ssid = ssid_bytes.decode('utf-8', errors='replace')
                            # Empty string means broadcast probe
                            if ssid == '' or ssid == '\x00' * len(ssid):
                                ssid = None
                    except Exception:
                        ssid = None
                    break
                elt = elt.payload.getlayer(Dot11Elt)
            
            # Get RSSI from RadioTap header
            rssi = None
            if packet.haslayer(RadioTap):
                radiotap = packet.getlayer(RadioTap)
                # Try different fields for signal strength
                if hasattr(radiotap, 'dBm_AntSignal'):
                    rssi = radiotap.dBm_AntSignal
                elif hasattr(radiotap, 'dbm_antsignal'):
                    rssi = radiotap.dbm_antsignal
            
            # Get channel from RadioTap
            channel = None
            if packet.haslayer(RadioTap):
                radiotap = packet.getlayer(RadioTap)
                if hasattr(radiotap, 'Channel'):
                    # Convert frequency to channel
                    freq = radiotap.Channel
                    channel = cls._freq_to_channel(freq)
                elif hasattr(radiotap, 'ChannelFrequency'):
                    freq = radiotap.ChannelFrequency
                    channel = cls._freq_to_channel(freq)
            
            return ProbeRequestData(
                mac_address=mac_address,
                ssid=ssid,
                rssi=rssi,
                channel=channel,
                timestamp=datetime.utcnow()
            )
            
        except Exception as e:
            logger.debug(f"Failed to parse packet: {e}")
            return None
    
    @staticmethod
    def _freq_to_channel(freq: int) -> Optional[int]:
        """Convert WiFi frequency to channel number."""
        if freq is None:
            return None
        
        # 2.4 GHz band
        if 2412 <= freq <= 2484:
            if freq == 2484:
                return 14
            return (freq - 2407) // 5
        
        # 5 GHz band
        if 5170 <= freq <= 5825:
            return (freq - 5000) // 5
        
        return None


def create_test_packet(mac: str, ssid: str = None, rssi: int = -50):
    """
    Create a test probe request packet for testing.
    
    Args:
        mac: MAC address
        ssid: SSID (None for broadcast)
        rssi: Signal strength
        
    Returns:
        Scapy packet
    """
    try:
        from scapy.layers.dot11 import RadioTap, Dot11, Dot11ProbeReq, Dot11Elt
        
        # Build packet layers
        radiotap = RadioTap(dBm_AntSignal=rssi)
        dot11 = Dot11(
            type=0,
            subtype=4,
            addr1="ff:ff:ff:ff:ff:ff",  # Destination (broadcast)
            addr2=mac,  # Source
            addr3="ff:ff:ff:ff:ff:ff"   # BSSID
        )
        probe_req = Dot11ProbeReq()
        ssid_elt = Dot11Elt(ID=0, info=ssid.encode() if ssid else b"")
        
        return radiotap / dot11 / probe_req / ssid_elt
        
    except ImportError:
        logger.error("scapy not installed")
        return None
