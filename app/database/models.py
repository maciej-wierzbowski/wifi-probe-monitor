"""
SQLAlchemy database models.
"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, 
    Text, ForeignKey, UniqueConstraint, Index, create_engine
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class ProbeRequest(Base):
    """Captured WiFi probe request packets."""
    __tablename__ = 'probe_requests'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False)
    mac_address = Column(String(17), nullable=False)
    ssid = Column(String(32), nullable=True)  # NULL for broadcast probes
    rssi = Column(Integer, nullable=True)
    vendor = Column(String(100), nullable=True)
    is_randomized = Column(Boolean, default=False)
    first_seen = Column(DateTime, nullable=False)
    last_seen = Column(DateTime, nullable=False)
    count = Column(Integer, default=1)
    channel = Column(Integer, nullable=True)
    
    __table_args__ = (
        UniqueConstraint('mac_address', 'ssid', name='uix_mac_ssid'),
        Index('idx_probe_timestamp', 'timestamp'),
        Index('idx_probe_mac', 'mac_address'),
        Index('idx_probe_ssid', 'ssid'),
        Index('idx_probe_vendor', 'vendor'),
    )
    
    def to_dict(self):
        return {
            'id': self.id,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
            'mac_address': self.mac_address,
            'ssid': self.ssid,
            'rssi': self.rssi,
            'vendor': self.vendor,
            'is_randomized': self.is_randomized,
            'first_seen': self.first_seen.isoformat() if self.first_seen else None,
            'last_seen': self.last_seen.isoformat() if self.last_seen else None,
            'count': self.count,
            'channel': self.channel,
        }


class SSIDMetadata(Base):
    """Metadata about SSID lookups in Wigle."""
    __tablename__ = 'ssid_metadata'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    ssid = Column(String(32), unique=True, nullable=False)
    total_networks = Column(Integer, default=0)
    wigle_queried_at = Column(DateTime, nullable=True)
    status = Column(String(20), default='pending')  # pending, found, not_found, error
    error_message = Column(Text, nullable=True)
    
    # Relationship to locations
    locations = relationship("SSIDLocation", back_populates="ssid_meta", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index('idx_metadata_ssid', 'ssid'),
        Index('idx_metadata_status', 'status'),
    )
    
    def to_dict(self):
        return {
            'ssid': self.ssid,
            'total_networks': self.total_networks,
            'wigle_queried_at': self.wigle_queried_at.isoformat() if self.wigle_queried_at else None,
            'status': self.status,
            'error_message': self.error_message,
        }


class SSIDLocation(Base):
    """Individual network locations from Wigle."""
    __tablename__ = 'ssid_locations'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    ssid = Column(String(32), ForeignKey('ssid_metadata.ssid'), nullable=False)
    wigle_netid = Column(String(17), unique=True, nullable=True)  # BSSID from Wigle
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    country = Column(String(100), nullable=True)
    country_code = Column(String(3), nullable=True)
    city = Column(String(100), nullable=True)
    street = Column(String(200), nullable=True)
    house_number = Column(String(20), nullable=True)
    accuracy = Column(String(20), nullable=True)  # exact, approximate, city_level
    geocoded_at = Column(DateTime, nullable=True)
    
    # Relationship to ssid_metadata
    ssid_meta = relationship("SSIDMetadata", back_populates="locations")
    
    __table_args__ = (
        Index('idx_location_ssid', 'ssid'),
        Index('idx_location_country', 'country'),
        Index('idx_location_country_code', 'country_code'),
        Index('idx_location_city', 'city'),
        Index('idx_location_coords', 'latitude', 'longitude'),
    )
    
    def to_dict(self):
        return {
            'id': self.id,
            'ssid': self.ssid,
            'wigle_netid': self.wigle_netid,
            'latitude': self.latitude,
            'longitude': self.longitude,
            'country': self.country,
            'country_code': self.country_code,
            'city': self.city,
            'street': self.street,
            'house_number': self.house_number,
            'accuracy': self.accuracy,
            'geocoded_at': self.geocoded_at.isoformat() if self.geocoded_at else None,
        }


class LookupQueue(Base):
    """Queue for background SSID lookups."""
    __tablename__ = 'lookup_queue'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    ssid = Column(String(32), unique=True, nullable=False)
    priority = Column(Integer, default=0)
    attempts = Column(Integer, default=0)
    last_attempt = Column(DateTime, nullable=True)
    status = Column(String(20), default='pending')  # pending, processing, done, failed
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    __table_args__ = (
        Index('idx_queue_status', 'status'),
        Index('idx_queue_priority', 'priority'),
    )


class Setting(Base):
    """Application settings stored in database."""
    __tablename__ = 'settings'
    
    key = Column(String(50), primary_key=True)
    value = Column(Text, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class WigleQueryLog(Base):
    """Log of Wigle API queries for rate limiting."""
    __tablename__ = 'wigle_query_log'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    query_date = Column(String(10), nullable=False)  # YYYY-MM-DD
    query_count = Column(Integer, default=0)
    
    __table_args__ = (
        Index('idx_query_date', 'query_date'),
    )
