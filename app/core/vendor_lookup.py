"""
MAC address vendor lookup using local OUI database.
"""
import os
import re
import logging
from typing import Optional, Dict

logger = logging.getLogger(__name__)


class VendorLookup:
    """
    Local OUI database for MAC address vendor identification.
    Uses IEEE OUI database file.
    """
    
    def __init__(self, oui_file_path: str = None):
        self.oui_file_path = oui_file_path
        self.oui_db: Dict[str, str] = {}
        self._loaded = False
    
    def load(self, oui_file_path: str = None) -> bool:
        """
        Load OUI database from file.
        
        Args:
            oui_file_path: Path to OUI file (IEEE format)
            
        Returns:
            True if loaded successfully
        """
        if oui_file_path:
            self.oui_file_path = oui_file_path
            
        if not self.oui_file_path or not os.path.exists(self.oui_file_path):
            logger.warning(f"OUI file not found: {self.oui_file_path}")
            return False
        
        try:
            self.oui_db = {}
            
            with open(self.oui_file_path, 'r', encoding='utf-8', errors='ignore') as f:
                for line in f:
                    # Parse IEEE OUI format: "XX-XX-XX   (hex)		Vendor Name"
                    # or simplified format: "XXXXXX	Vendor Name"
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    
                    # Try IEEE format first
                    match = re.match(
                        r'^([0-9A-Fa-f]{2})-([0-9A-Fa-f]{2})-([0-9A-Fa-f]{2})\s+\(hex\)\s+(.+)$',
                        line
                    )
                    if match:
                        oui = f"{match.group(1)}{match.group(2)}{match.group(3)}".upper()
                        vendor = match.group(4).strip()
                        self.oui_db[oui] = vendor
                        continue
                    
                    # Try simplified format: "XXXXXX\tVendor"
                    match = re.match(r'^([0-9A-Fa-f]{6})\s+(.+)$', line)
                    if match:
                        oui = match.group(1).upper()
                        vendor = match.group(2).strip()
                        self.oui_db[oui] = vendor
            
            self._loaded = True
            logger.info(f"Loaded {len(self.oui_db)} OUI entries")
            return True
            
        except Exception as e:
            logger.error(f"Failed to load OUI file: {e}")
            return False
    
    def lookup(self, mac_address: str) -> Optional[str]:
        """
        Look up vendor for MAC address.
        
        Args:
            mac_address: MAC address in any format (AA:BB:CC:DD:EE:FF, AA-BB-CC-DD-EE-FF, etc.)
            
        Returns:
            Vendor name or None if not found
        """
        if not self._loaded:
            return None
        
        # Normalize MAC address - extract first 6 hex chars (OUI)
        mac_clean = re.sub(r'[^0-9A-Fa-f]', '', mac_address)
        if len(mac_clean) < 6:
            return None
        
        oui = mac_clean[:6].upper()
        return self.oui_db.get(oui)
    
    @staticmethod
    def is_randomized(mac_address: str) -> bool:
        """
        Check if MAC address is randomized (locally administered).
        
        Locally administered addresses have the second-least-significant bit
        of the first octet set to 1. In hex, this means the second character
        is 2, 6, A, or E.
        
        Args:
            mac_address: MAC address in any format
            
        Returns:
            True if MAC is randomized/locally administered
        """
        mac_clean = re.sub(r'[^0-9A-Fa-f]', '', mac_address)
        if len(mac_clean) < 2:
            return False
        
        second_char = mac_clean[1].upper()
        return second_char in ['2', '6', 'A', 'E']
    
    @staticmethod
    def normalize_mac(mac_address: str) -> str:
        """
        Normalize MAC address to standard format (AA:BB:CC:DD:EE:FF).
        
        Args:
            mac_address: MAC address in any format
            
        Returns:
            Normalized MAC address
        """
        mac_clean = re.sub(r'[^0-9A-Fa-f]', '', mac_address)
        if len(mac_clean) != 12:
            return mac_address  # Return original if invalid
        
        mac_upper = mac_clean.upper()
        return ':'.join(mac_upper[i:i+2] for i in range(0, 12, 2))
    
    @property
    def is_loaded(self) -> bool:
        """Check if OUI database is loaded."""
        return self._loaded
    
    @property
    def entry_count(self) -> int:
        """Get number of OUI entries."""
        return len(self.oui_db)


# Try to use mac-vendor-lookup library as fallback
class MacVendorLookupWrapper:
    """
    Wrapper that uses mac-vendor-lookup library as primary source
    and falls back to local OUI file.
    """
    
    def __init__(self, oui_file_path: str = None):
        self.local_lookup = VendorLookup(oui_file_path)
        self.mac_lookup = None
        
        # Try to import mac-vendor-lookup
        try:
            from mac_vendor_lookup import MacLookup
            self.mac_lookup = MacLookup()
            self.mac_lookup.update_vendors()  # Update on first use
            logger.info("Using mac-vendor-lookup library")
        except ImportError:
            logger.info("mac-vendor-lookup not available, using local OUI")
        except Exception as e:
            logger.warning(f"Failed to initialize mac-vendor-lookup: {e}")
    
    def load(self, oui_file_path: str = None) -> bool:
        """Load local OUI database as fallback."""
        return self.local_lookup.load(oui_file_path)
    
    def lookup(self, mac_address: str) -> Optional[str]:
        """Look up vendor for MAC address."""
        # Try mac-vendor-lookup first
        if self.mac_lookup:
            try:
                vendor = self.mac_lookup.lookup(mac_address)
                if vendor:
                    return vendor
            except Exception:
                pass
        
        # Fall back to local lookup
        return self.local_lookup.lookup(mac_address)
    
    @staticmethod
    def is_randomized(mac_address: str) -> bool:
        """Check if MAC is randomized."""
        return VendorLookup.is_randomized(mac_address)
    
    @staticmethod
    def normalize_mac(mac_address: str) -> str:
        """Normalize MAC address."""
        return VendorLookup.normalize_mac(mac_address)


# Global instance
vendor_lookup = MacVendorLookupWrapper()
