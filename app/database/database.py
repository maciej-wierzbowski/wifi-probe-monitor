"""
Database connection and session management.
"""
import os
from contextlib import contextmanager
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from app.config import settings
from app.database.models import Base, Setting


class Database:
    """Database connection manager."""
    
    def __init__(self, db_path: str = None):
        self.db_path = db_path or settings.database_path
        self.engine = None
        self.SessionLocal = None
        
    def init(self):
        """Initialize database connection and create tables."""
        # Ensure directory exists
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        
        # Create engine
        self.engine = create_engine(
            f"sqlite:///{self.db_path}",
            connect_args={"check_same_thread": False},
            echo=settings.debug
        )
        
        # Create session factory
        self.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine
        )
        
        # Create all tables
        Base.metadata.create_all(bind=self.engine)
        
        # Initialize default settings
        self._init_default_settings()
        
    def _init_default_settings(self):
        """Initialize default settings in database."""
        defaults = {
            'wigle_api_name': settings.wigle_api_name,
            'wigle_api_token': settings.wigle_api_token,
            'interface_name': settings.wifi_interface,
            'dedup_window_seconds': str(settings.dedup_window_seconds),
            'wigle_rate_limit_per_day': str(settings.wigle_daily_limit),
            'geocoding_rate_limit_per_second': str(settings.geocoding_rate_limit),
            'wigle_max_results_per_ssid': str(settings.wigle_max_results_per_ssid),
        }
        
        with self.get_session() as session:
            for key, value in defaults.items():
                existing = session.query(Setting).filter_by(key=key).first()
                if not existing:
                    session.add(Setting(key=key, value=value))
            session.commit()
    
    @contextmanager
    def get_session(self) -> Session:
        """Get database session with automatic cleanup."""
        session = self.SessionLocal()
        try:
            yield session
        finally:
            session.close()
    
    def get_setting(self, key: str, default: str = None) -> str:
        """Get a setting value from database."""
        if not self.SessionLocal:
            return default
        with self.get_session() as session:
            setting = session.query(Setting).filter_by(key=key).first()
            return setting.value if setting else default
    
    def set_setting(self, key: str, value: str):
        """Set a setting value in database."""
        if not self.SessionLocal:
            raise RuntimeError("Database not initialized")
        with self.get_session() as session:
            setting = session.query(Setting).filter_by(key=key).first()
            if setting:
                setting.value = value
            else:
                setting = Setting(key=key, value=value)
                session.add(setting)
            session.flush()
            session.commit()


# Global database instance
db = Database()
