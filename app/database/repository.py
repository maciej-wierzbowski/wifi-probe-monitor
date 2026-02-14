"""
Database repository with CRUD operations.
"""
from datetime import datetime, date
from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy import func, or_, and_, desc, asc
from sqlalchemy.orm import Session

from app.database.models import (
    ProbeRequest, SSIDMetadata, SSIDLocation, 
    LookupQueue, Setting, WigleQueryLog
)


class ProbeRepository:
    """Repository for probe request operations."""
    
    def __init__(self, session: Session):
        self.session = session
    
    def get_all(
        self,
        limit: int = 100,
        offset: int = 0,
        sort_by: str = "last_seen",
        sort_order: str = "desc",
        mac: str = None,
        ssid: str = None,
        vendor: str = None,
        rssi_min: int = None,
        rssi_max: int = None,
        since: datetime = None,
        until: datetime = None,
        hide_randomized: bool = False,
        only_with_location: bool = False
    ) -> Tuple[List[ProbeRequest], int]:
        """Get probe requests with filtering and sorting."""
        query = self.session.query(ProbeRequest)
        
        # Apply filters
        if mac:
            query = query.filter(ProbeRequest.mac_address.ilike(f"%{mac}%"))
        if ssid:
            query = query.filter(ProbeRequest.ssid.ilike(f"%{ssid}%"))
        if vendor:
            query = query.filter(ProbeRequest.vendor.ilike(f"%{vendor}%"))
        if rssi_min is not None:
            query = query.filter(ProbeRequest.rssi >= rssi_min)
        if rssi_max is not None:
            query = query.filter(ProbeRequest.rssi <= rssi_max)
        if since:
            query = query.filter(ProbeRequest.last_seen >= since)
        if until:
            query = query.filter(ProbeRequest.last_seen <= until)
        if hide_randomized:
            query = query.filter(ProbeRequest.is_randomized == False)
        if only_with_location:
            # Join with ssid_metadata to check if location exists
            query = query.join(
                SSIDMetadata, 
                ProbeRequest.ssid == SSIDMetadata.ssid
            ).filter(SSIDMetadata.status == 'found')
        
        # Get total count before pagination
        total = query.count()
        
        # Apply sorting
        sort_column = getattr(ProbeRequest, sort_by, ProbeRequest.last_seen)
        if sort_order == "desc":
            query = query.order_by(desc(sort_column))
        else:
            query = query.order_by(asc(sort_column))
        
        # Apply pagination
        probes = query.offset(offset).limit(limit).all()
        
        return probes, total
    
    def get_by_id(self, probe_id: int) -> Optional[ProbeRequest]:
        """Get probe request by ID."""
        return self.session.query(ProbeRequest).filter_by(id=probe_id).first()
    
    def get_by_mac_ssid(self, mac: str, ssid: str) -> Optional[ProbeRequest]:
        """Get probe request by MAC and SSID combination."""
        return self.session.query(ProbeRequest).filter_by(
            mac_address=mac, ssid=ssid
        ).first()
    
    def create(self, probe_data: Dict[str, Any]) -> ProbeRequest:
        """Create new probe request."""
        probe = ProbeRequest(**probe_data)
        self.session.add(probe)
        self.session.commit()
        self.session.refresh(probe)
        return probe
    
    def update(self, probe: ProbeRequest, data: Dict[str, Any]) -> ProbeRequest:
        """Update existing probe request."""
        for key, value in data.items():
            setattr(probe, key, value)
        self.session.commit()
        self.session.refresh(probe)
        return probe
    
    def upsert(self, probe_data: Dict[str, Any]) -> Tuple[ProbeRequest, bool]:
        """Insert or update probe request. Returns (probe, is_new)."""
        existing = self.get_by_mac_ssid(
            probe_data['mac_address'], 
            probe_data.get('ssid')
        )
        
        if existing:
            # Update existing record
            existing.last_seen = probe_data.get('last_seen', datetime.utcnow())
            existing.count += 1
            if probe_data.get('rssi'):
                existing.rssi = probe_data['rssi']
            self.session.commit()
            self.session.refresh(existing)
            return existing, False
        else:
            # Create new record
            now = datetime.utcnow()
            probe_data['first_seen'] = probe_data.get('first_seen', now)
            probe_data['last_seen'] = probe_data.get('last_seen', now)
            probe_data['timestamp'] = probe_data.get('timestamp', now)
            probe_data['count'] = 1
            return self.create(probe_data), True
    
    def delete_all(self) -> int:
        """Delete all probe requests."""
        count = self.session.query(ProbeRequest).delete()
        self.session.commit()
        return count
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about probe requests."""
        total = self.session.query(ProbeRequest).count()
        unique_macs = self.session.query(
            func.count(func.distinct(ProbeRequest.mac_address))
        ).scalar()
        unique_ssids = self.session.query(
            func.count(func.distinct(ProbeRequest.ssid))
        ).filter(ProbeRequest.ssid != None).scalar()
        
        # Randomized MAC percentage
        randomized_count = self.session.query(ProbeRequest).filter(
            ProbeRequest.is_randomized == True
        ).count()
        randomized_percent = (randomized_count / total * 100) if total > 0 else 0
        
        # Top vendors
        top_vendors = self.session.query(
            ProbeRequest.vendor,
            func.count(ProbeRequest.id).label('count')
        ).filter(
            ProbeRequest.vendor != None
        ).group_by(
            ProbeRequest.vendor
        ).order_by(
            desc('count')
        ).limit(10).all()
        
        # Top SSIDs
        top_ssids = self.session.query(
            ProbeRequest.ssid,
            func.count(ProbeRequest.id).label('count')
        ).filter(
            ProbeRequest.ssid != None
        ).group_by(
            ProbeRequest.ssid
        ).order_by(
            desc('count')
        ).limit(10).all()
        
        # First and last packet times
        first_packet = self.session.query(
            func.min(ProbeRequest.first_seen)
        ).scalar()
        last_packet = self.session.query(
            func.max(ProbeRequest.last_seen)
        ).scalar()
        
        return {
            'total_probes': total,
            'unique_macs': unique_macs or 0,
            'unique_ssids': unique_ssids or 0,
            'randomized_macs_percent': round(randomized_percent, 1),
            'top_vendors': [{'vendor': v, 'count': c} for v, c in top_vendors],
            'top_ssids': [{'ssid': s, 'count': c} for s, c in top_ssids],
            'capture_started': first_packet.isoformat() if first_packet else None,
            'last_packet': last_packet.isoformat() if last_packet else None,
        }
    
    def get_unique_vendors(self) -> List[str]:
        """Get list of unique vendors."""
        vendors = self.session.query(
            func.distinct(ProbeRequest.vendor)
        ).filter(
            ProbeRequest.vendor != None
        ).all()
        return [v[0] for v in vendors]


class LocationRepository:
    """Repository for SSID location operations."""
    
    def __init__(self, session: Session):
        self.session = session
    
    def get_metadata(self, ssid: str) -> Optional[SSIDMetadata]:
        """Get SSID metadata."""
        return self.session.query(SSIDMetadata).filter_by(ssid=ssid).first()
    
    def create_metadata(self, ssid: str, status: str = 'pending') -> SSIDMetadata:
        """Create SSID metadata."""
        metadata = SSIDMetadata(ssid=ssid, status=status)
        self.session.add(metadata)
        self.session.commit()
        self.session.refresh(metadata)
        return metadata
    
    def get_or_create_metadata(self, ssid: str) -> Tuple[SSIDMetadata, bool]:
        """Get or create SSID metadata."""
        metadata = self.get_metadata(ssid)
        if metadata:
            return metadata, False
        return self.create_metadata(ssid), True
    
    def update_metadata(
        self, 
        ssid: str, 
        status: str = None,
        total_networks: int = None,
        error_message: str = None
    ) -> Optional[SSIDMetadata]:
        """Update SSID metadata."""
        metadata = self.get_metadata(ssid)
        if not metadata:
            return None
        
        if status:
            metadata.status = status
        if total_networks is not None:
            metadata.total_networks = total_networks
        if error_message is not None:
            metadata.error_message = error_message
        metadata.wigle_queried_at = datetime.utcnow()
        
        self.session.commit()
        self.session.refresh(metadata)
        return metadata
    
    def get_locations(
        self,
        ssid: str,
        country: str = None,
        city: str = None,
        limit: int = 100,
        offset: int = 0
    ) -> Tuple[List[SSIDLocation], int]:
        """Get locations for SSID with filtering."""
        query = self.session.query(SSIDLocation).filter_by(ssid=ssid)
        
        if country:
            # Try both country name and code
            query = query.filter(
                or_(
                    SSIDLocation.country.ilike(f"%{country}%"),
                    SSIDLocation.country_code.ilike(country)
                )
            )
        if city:
            query = query.filter(SSIDLocation.city.ilike(f"%{city}%"))
        
        total = query.count()
        locations = query.offset(offset).limit(limit).all()
        
        return locations, total
    
    def get_available_filters(self, ssid: str) -> Dict[str, Any]:
        """Get available filter options for SSID."""
        # Get countries with counts
        countries = self.session.query(
            SSIDLocation.country,
            SSIDLocation.country_code,
            func.count(SSIDLocation.id).label('count')
        ).filter(
            SSIDLocation.ssid == ssid,
            SSIDLocation.country != None
        ).group_by(
            SSIDLocation.country,
            SSIDLocation.country_code
        ).order_by(
            desc('count')
        ).all()
        
        # Get cities with counts grouped by country
        cities = self.session.query(
            SSIDLocation.city,
            SSIDLocation.country_code,
            func.count(SSIDLocation.id).label('count')
        ).filter(
            SSIDLocation.ssid == ssid,
            SSIDLocation.city != None
        ).group_by(
            SSIDLocation.city,
            SSIDLocation.country_code
        ).order_by(
            desc('count')
        ).all()
        
        # Organize cities by country
        cities_by_country = {}
        for city, country_code, count in cities:
            if country_code not in cities_by_country:
                cities_by_country[country_code] = []
            cities_by_country[country_code].append({
                'name': city,
                'count': count
            })
        
        return {
            'countries': [
                {'name': c, 'code': cc, 'count': cnt} 
                for c, cc, cnt in countries
            ],
            'cities_by_country': cities_by_country
        }
    
    def add_location(self, location_data: Dict[str, Any]) -> SSIDLocation:
        """Add new location."""
        location = SSIDLocation(**location_data)
        self.session.add(location)
        self.session.commit()
        self.session.refresh(location)
        return location
    
    def add_locations_batch(self, locations: List[Dict[str, Any]]) -> int:
        """Add multiple locations at once."""
        count = 0
        for loc_data in locations:
            # Check if location already exists (by wigle_netid)
            if loc_data.get('wigle_netid'):
                existing = self.session.query(SSIDLocation).filter_by(
                    wigle_netid=loc_data['wigle_netid']
                ).first()
                if existing:
                    continue
            
            location = SSIDLocation(**loc_data)
            self.session.add(location)
            count += 1
        
        self.session.commit()
        return count
    
    def update_location_geocoding(
        self, 
        location_id: int, 
        geocode_data: Dict[str, Any]
    ) -> Optional[SSIDLocation]:
        """Update location with geocoding data."""
        location = self.session.query(SSIDLocation).filter_by(id=location_id).first()
        if not location:
            return None
        
        location.country = geocode_data.get('country', location.country)
        location.country_code = geocode_data.get('country_code', location.country_code)
        location.city = geocode_data.get('city', location.city)
        location.street = geocode_data.get('street')
        location.house_number = geocode_data.get('house_number')
        location.accuracy = geocode_data.get('accuracy', 'approximate')
        location.geocoded_at = datetime.utcnow()
        
        self.session.commit()
        self.session.refresh(location)
        return location
    
    def delete_locations(self, ssid: str) -> int:
        """Delete all locations for SSID."""
        count = self.session.query(SSIDLocation).filter_by(ssid=ssid).delete()
        self.session.commit()
        return count
    
    def get_locations_stats(self) -> Dict[str, Any]:
        """Get statistics about locations."""
        found = self.session.query(SSIDMetadata).filter_by(status='found').count()
        pending = self.session.query(SSIDMetadata).filter_by(status='pending').count()
        
        return {
            'locations_found': found,
            'locations_pending': pending,
        }


class QueueRepository:
    """Repository for lookup queue operations."""
    
    def __init__(self, session: Session):
        self.session = session
    
    def add_to_queue(self, ssid: str, priority: int = 0) -> Tuple[LookupQueue, bool]:
        """Add SSID to lookup queue. Returns (queue_item, is_new)."""
        existing = self.session.query(LookupQueue).filter_by(ssid=ssid).first()
        if existing:
            return existing, False
        
        queue_item = LookupQueue(ssid=ssid, priority=priority)
        self.session.add(queue_item)
        self.session.commit()
        self.session.refresh(queue_item)
        return queue_item, True
    
    def get_next_pending(self) -> Optional[LookupQueue]:
        """Get next pending item from queue."""
        return self.session.query(LookupQueue).filter_by(
            status='pending'
        ).order_by(
            desc(LookupQueue.priority),
            asc(LookupQueue.created_at)
        ).first()
    
    def update_status(
        self, 
        ssid: str, 
        status: str, 
        error_message: str = None
    ) -> Optional[LookupQueue]:
        """Update queue item status."""
        item = self.session.query(LookupQueue).filter_by(ssid=ssid).first()
        if not item:
            return None
        
        item.status = status
        item.last_attempt = datetime.utcnow()
        if status == 'failed' or status == 'processing':
            item.attempts += 1
        if error_message:
            item.error_message = error_message
        
        self.session.commit()
        self.session.refresh(item)
        return item
    
    def get_queue_position(self, ssid: str) -> int:
        """Get position in queue for SSID."""
        item = self.session.query(LookupQueue).filter_by(ssid=ssid).first()
        if not item or item.status != 'pending':
            return -1
        
        position = self.session.query(LookupQueue).filter(
            LookupQueue.status == 'pending',
            or_(
                LookupQueue.priority > item.priority,
                and_(
                    LookupQueue.priority == item.priority,
                    LookupQueue.created_at < item.created_at
                )
            )
        ).count()
        
        return position + 1
    
    def get_pending_count(self) -> int:
        """Get count of pending items."""
        return self.session.query(LookupQueue).filter_by(status='pending').count()
    
    def reset_stale_processing(self, max_age_minutes: int = 10):
        """Reset items stuck in processing state."""
        from datetime import timedelta
        cutoff = datetime.utcnow() - timedelta(minutes=max_age_minutes)
        
        self.session.query(LookupQueue).filter(
            LookupQueue.status == 'processing',
            LookupQueue.last_attempt < cutoff
        ).update({
            'status': 'pending'
        })
        self.session.commit()


class WigleRateLimitRepository:
    """Repository for Wigle rate limit tracking."""
    
    def __init__(self, session: Session):
        self.session = session
    
    def get_today_count(self) -> int:
        """Get query count for today."""
        today = date.today().isoformat()
        log = self.session.query(WigleQueryLog).filter_by(query_date=today).first()
        return log.query_count if log else 0
    
    def increment_count(self) -> int:
        """Increment today's query count. Returns new count."""
        today = date.today().isoformat()
        log = self.session.query(WigleQueryLog).filter_by(query_date=today).first()
        
        if log:
            log.query_count += 1
        else:
            log = WigleQueryLog(query_date=today, query_count=1)
            self.session.add(log)
        
        self.session.commit()
        return log.query_count
    
    def get_remaining(self, daily_limit: int) -> int:
        """Get remaining queries for today."""
        return max(0, daily_limit - self.get_today_count())
