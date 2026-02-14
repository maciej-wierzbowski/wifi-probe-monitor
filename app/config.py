"""
Application configuration.
"""
import os
from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings with environment variable support."""
    
    # Project paths
    base_dir: Path = Path(__file__).parent.parent
    data_dir: Path = base_dir / "data"
    
    # WiFi interface
    wifi_interface: str = "wlan0mon"
    
    # Server
    host: str = "127.0.0.1"
    port: int = 8080
    debug: bool = False
    
    # Database
    database_path: str = ""
    
    # Deduplication
    dedup_window_seconds: int = 60
    
    # Wigle API
    wigle_api_name: str = ""
    wigle_api_token: str = ""
    wigle_daily_limit: int = 50
    wigle_max_results_per_ssid: int = 100
    
    # Geocoding (Nominatim)
    geocoding_user_agent: str = "WiFiProbeMonitor/1.0"
    geocoding_rate_limit: float = 1.0  # requests per second
    geocoding_max_per_ssid: int = 50  # max locations to geocode per SSID
    
    # OUI Database
    oui_file_path: str = ""
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Set default paths if not provided
        if not self.database_path:
            self.database_path = str(self.data_dir / "probe_monitor.db")
        if not self.oui_file_path:
            self.oui_file_path = str(self.data_dir / "oui.txt")
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


# Global settings instance
settings = Settings()
