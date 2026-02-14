# WiFi Probe Monitor

![Python Version](https://img.shields.io/badge/python-3.10+-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![Platform](https://img.shields.io/badge/platform-linux-lightgrey.svg)

A passive WiFi probe request monitoring tool with real-time web interface, device identification, and geographic visualization.

> **📖 Documentation:** [English](#) | [Polski](README.pl.md)

## ⚠️ LEGAL & PRIVACY NOTICE

**CRITICAL: READ BEFORE USE**

This software is designed for **educational and authorized security research purposes ONLY**.

- ⚖️ **Legal Compliance**: WiFi monitoring may be **illegal** in your jurisdiction without proper authorization
- 🔒 **Authorization Required**: Always obtain **explicit written permission** before monitoring any network
- 🌍 **Respect Privacy Laws**: Comply with GDPR, CCPA, and local data protection regulations
- 🚫 **Prohibited Uses**: Never use for stalking, unauthorized surveillance, or malicious purposes
- ⚡ **Your Responsibility**: You are **solely responsible** for ensuring legal compliance

**By using this software, you acknowledge that you:**
1. Have read and understood applicable laws in your jurisdiction
2. Will only use this tool on networks/devices you own or have explicit permission to monitor
3. Accept full legal responsibility for your use of this software
4. Understand the authors provide no warranty and accept no liability

**When in doubt, consult legal counsel before deployment.**

---

## Features

- 📡 **Probe Request Capture** - Monitor WiFi interface in monitor mode
- 🔍 **Device Identification** - Identify manufacturers using MAC address (OUI lookup)
- 🌍 **SSID Geolocation** - Search network locations via Wigle.net API
- 🗺️ **Interactive Maps** - Visualize locations on Leaflet/OpenStreetMap
- ⚡ **Real-time Updates** - WebSocket for instant UI updates
- 🎲 **MAC Randomization Detection** - Flag randomized MAC addresses
- 📊 **Statistics Dashboard** - Track probe patterns and device activity
- 💾 **Persistent Storage** - SQLite database for historical analysis

## Use Cases

✅ **Legitimate Uses:**
- Network security research and penetration testing (with authorization)
- WiFi coverage planning and optimization
- Privacy research studying MAC randomization effectiveness
- Educational purposes learning 802.11 frame structures
- Analyzing your own network's client behavior

❌ **Prohibited Uses:**
- Unauthorized network monitoring
- Stalking or tracking individuals
- Commercial surveillance without consent
- Any illegal activity

## Architecture

```
┌─────────────┐      ┌──────────────┐      ┌─────────────┐
│   Browser   │◄────►│  FastAPI     │◄────►│   Scapy     │
│  (Leaflet)  │ WS   │  + WebSocket │      │   Sniffer   │
└─────────────┘      └──────┬───────┘      └─────────────┘
                            │
                     ┌──────▼───────┐
                     │   SQLite     │
                     │   Database   │
                     └──────┬───────┘
                            │
                     ┌──────▼───────┐
                     │  Wigle.net   │
                     │  API Client  │
                     └──────────────┘
```

## Requirements

### System Requirements
- **OS**: Linux (Ubuntu 22.04+ recommended, Kali Linux also works)
- **Python**: 3.10 or higher
- **WiFi Card**: Must support monitor mode
  - ✅ Tested: Atheros AR9271, Intel AX200/210, Realtek RTL8812AU
  - ❌ Most built-in laptop cards need external adapter
- **Privileges**: Root access required for packet capture

### Software Dependencies
- Python 3.10+
- iw (wireless tools)
- aircrack-ng (optional, for monitor mode setup)

## Installation

### 1. Install System Dependencies

```bash
# Update package list
sudo apt update

# Install required packages
sudo apt install -y python3 python3-pip python3-venv iw

# Optional: Install aircrack-ng for easier monitor mode setup
sudo apt install -y aircrack-ng
```

### 2. Clone Repository

```bash
git clone https://github.com/maciej-wierzbowski/wifi-probe-monitor.git
cd wifi-probe-monitor
```

### 3. Setup Python Environment

```bash
# Create virtual environment
python3 -m venv venv

# Activate virtual environment
source venv/bin/activate

# Install Python dependencies
pip install -r requirements.txt
```

### 4. Verify Installation

```bash
# Check WiFi interfaces
iw dev

# Should output something like:
# phy#0
#     Interface wlan0
#         ifindex 3
#         wdev 0x1
#         addr XX:XX:XX:XX:XX:XX
#         type managed
```

### 5. Configure Environment

```bash
# Copy example configuration
cp .env.example .env

# Edit configuration (optional)
nano .env
```

## Configuration

### Basic Configuration (.env)

```bash
# WiFi Interface (will be set to monitor mode)
WIFI_INTERFACE=wlan0mon

# Web Server
HOST=127.0.0.1      # Use 0.0.0.0 to allow external access
PORT=8080
DEBUG=false

# Database
DATABASE_URL=sqlite:///data/probes.db

# Capture Settings
DEDUP_WINDOW_SECONDS=300      # Ignore duplicate probes within 5 min
MAX_STORED_PROBES=100000      # Auto-cleanup threshold
```

### Wigle.net API Setup (Optional)

For SSID geolocation features:

1. Register at [wigle.net](https://wigle.net)
2. Generate API token at [Account Settings](https://wigle.net/account)
3. Add credentials to `.env`:

```bash
WIGLE_API_NAME=your_api_name
WIGLE_API_TOKEN=your_token_here
WIGLE_RATE_LIMIT=50  # Free tier: 50 requests/day
```

## Setting Up Monitor Mode

### Automatic Setup (Recommended)

If you have a script for this, or use:

```bash
# Find your WiFi interface
iw dev

# Enable monitor mode (replace wlan0 with your interface)
sudo ip link set wlan0 down
sudo iw dev wlan0 set type monitor
sudo ip link set wlan0 up

# Verify monitor mode
iw dev wlan0 info
# Should show: type monitor
```

### Manual Setup

```bash
# Disable interface
sudo ifconfig wlan0 down

# Kill processes that might interfere
sudo airmon-ng check kill

# Enable monitor mode
sudo iwconfig wlan0 mode monitor

# Bring interface up
sudo ifconfig wlan0 up

# Verify
iwconfig wlan0
```

### Troubleshooting Monitor Mode

**Interface not found:**
```bash
# List all wireless interfaces
iw dev

# List all network interfaces
ip link show
```

**Monitor mode not working:**
```bash
# Try using airmon-ng (if installed)
sudo airmon-ng start wlan0
# This creates wlan0mon interface

# Or check if card supports monitor mode
iw list | grep monitor
```

## Usage

### Starting the Application

```bash
# Basic start (default settings)
sudo ./venv/bin/python run.py

# Custom interface and port
sudo ./venv/bin/python run.py --interface wlan0mon --port 8080

# Listen on all network interfaces (allow remote access)
sudo ./venv/bin/python run.py --host 0.0.0.0

# Enable debug mode
sudo ./venv/bin/python run.py --debug

# Skip interface check (for testing)
sudo ./venv/bin/python run.py --skip-interface-check
```

### Accessing Web Interface

Open your browser and navigate to:
```
http://127.0.0.1:8080
```

For remote access (if using `--host 0.0.0.0`):
```
http://<your-ip-address>:8080
```

### Command Line Options

```
Options:
  --interface, -i   WiFi interface in monitor mode (default: wlan0mon)
  --host           Host to bind (default: 127.0.0.1)
  --port, -p       Port to bind (default: 8080)
  --debug          Enable debug mode
  --no-root-check  Skip root privilege check (testing only)
  --skip-interface-check  Skip interface validation
  -h, --help       Show help message
```

## Project Structure

```
wifi-probe-monitor/
├── app/
│   ├── main.py                  # Main FastAPI application
│   ├── config.py                # Configuration management
│   ├── core/                    # Core capture logic
│   │   ├── sniffer.py          # WiFi packet sniffer (scapy)
│   │   ├── packet_parser.py    # Probe request parser
│   │   ├── deduplicator.py     # Packet deduplication
│   │   └── vendor_lookup.py    # OUI/MAC vendor lookup
│   ├── services/                # External services
│   │   ├── wigle_service.py    # Wigle.net API integration
│   │   ├── geocoding_service.py # Nominatim geocoding
│   │   └── background_worker.py # Background task worker
│   ├── database/                # Data persistence layer
│   │   ├── models.py           # SQLAlchemy models
│   │   ├── database.py         # Database connection
│   │   └── repository.py       # CRUD operations
│   ├── api/                     # REST API
│   │   ├── routes.py           # API endpoints
│   │   ├── schemas.py          # Pydantic schemas
│   │   └── websocket.py        # WebSocket manager
│   └── web/                     # Frontend
│       ├── templates/          # HTML templates (Jinja2)
│       └── static/             # CSS, JavaScript, images
├── data/                        # Data storage
│   ├── probes.db               # SQLite database (auto-created)
│   └── oui.txt                 # OUI database (optional)
├── scripts/                     # Utility scripts
├── tests/                       # Unit tests (if any)
├── requirements.txt             # Python dependencies
├── run.py                       # Startup script
├── .env.example                 # Example configuration
├── .gitignore
├── LICENSE
├── CONTRIBUTING.md
└── README.md
```

## API Documentation

### Probe Requests

**GET** `/api/probes` - List probe requests with filters
```bash
# Get all probes
curl http://localhost:8080/api/probes

# Filter by MAC address
curl http://localhost:8080/api/probes?mac=XX:XX:XX:XX:XX:XX

# Pagination
curl http://localhost:8080/api/probes?skip=0&limit=50
```

**GET** `/api/probes/{id}` - Get probe request details
```bash
curl http://localhost:8080/api/probes/123
```

**DELETE** `/api/probes` - Delete all probe requests
```bash
curl -X DELETE http://localhost:8080/api/probes
```

### Locations

**GET** `/api/locations/{ssid}` - Get locations for SSID
```bash
curl http://localhost:8080/api/locations/MyNetwork
```

**POST** `/api/locations/{ssid}/refresh` - Refresh from Wigle
```bash
curl -X POST http://localhost:8080/api/locations/MyNetwork/refresh
```

### System

**GET** `/api/stats` - Get system statistics
```bash
curl http://localhost:8080/api/stats
```

**GET** `/api/health` - Health check
```bash
curl http://localhost:8080/api/health
```

**POST** `/api/sniffer/start` - Start packet capture
```bash
curl -X POST http://localhost:8080/api/sniffer/start
```

**POST** `/api/sniffer/stop` - Stop packet capture
```bash
curl -X POST http://localhost:8080/api/sniffer/stop
```

### WebSocket

**WS** `/api/ws` - Real-time updates
```javascript
const ws = new WebSocket('ws://localhost:8080/api/ws');
ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    console.log('New probe:', data);
};
```

## Features Explained

### MAC Randomization Detection

Modern devices (iOS 14+, Android 10+) use random MAC addresses for privacy. The tool detects these by:
- Checking locally administered bit (bit 1 of first octet)
- Analyzing MAC patterns
- Flagging as "randomized" in UI

### OUI Lookup

Identifies device manufacturer from MAC address using IEEE OUI database:
- `AA:BB:CC:*` → First 3 octets identify manufacturer
- Updates available from IEEE or Wireshark
- Cached for performance

### Geolocation

Uses Wigle.net API to find physical locations of WiFi networks:
- Free tier: 50 queries/day
- Returns GPS coordinates, address, last seen
- Plotted on interactive map

## Performance

### Resource Usage
- **CPU**: 5-15% on modern CPU (single core)
- **Memory**: 50-100MB base + ~10MB per 10k probes
- **Storage**: ~1MB per 10k probe requests
- **Network**: Minimal (only API calls)

### Scaling Recommendations
- Enable auto-cleanup for long-term deployment
- Consider external database for >1M probes
- Use systemd service for production

### Optimization Tips
```python
# In .env, adjust deduplication window
DEDUP_WINDOW_SECONDS=600  # Longer = less duplicates, more memory

# Set auto-cleanup threshold
MAX_STORED_PROBES=50000   # Lower = less storage, more frequent cleanups
```

## Security Best Practices

### Deployment Security

1. **Network Isolation**: Run on isolated network segment
2. **Access Control**: Don't expose web interface to public internet
3. **Firewall Rules**: Restrict access to trusted IPs only
4. **HTTPS**: Use reverse proxy (nginx) with SSL for remote access
5. **Authentication**: Add authentication layer (not included by default)

### Data Privacy

```bash
# Enable MAC address anonymization in .env
ANONYMIZE_MACS=true  # Hash MAC addresses before storage

# Regular cleanup
curl -X DELETE http://localhost:8080/api/probes

# Or set retention period
MAX_PROBE_AGE_DAYS=7  # Auto-delete after 7 days
```

### Legal Compliance

- **Document authorization** before monitoring
- **Implement data retention** policies
- **Provide data access** to monitored individuals if required
- **Encrypt database** if storing sensitive data
- **Regular audits** of captured data

## Known Limitations

### Technical Limitations

1. **MAC Randomization**: Modern devices use random MACs, limiting tracking
2. **5GHz Support**: Requires WiFi card with 5GHz monitor mode support
3. **Channel Hopping**: Single channel monitoring (no hopping implemented yet)
4. **Hidden SSIDs**: Cannot geolocate networks with hidden/empty SSID
5. **Performance**: High-density environments may cause packet loss

### API Limitations

- **Wigle Free Tier**: 50 queries/day
- **Nominatim**: 1 request/second rate limit
- **OUI Database**: Requires periodic updates

### Platform Limitations

- **Linux Only**: Monitor mode primarily available on Linux
- **Root Required**: scapy needs root for raw packet capture
- **WiFi Card**: Not all cards support monitor mode

## Troubleshooting

### Common Issues

**"Interface not found"**
```bash
# Check available interfaces
iw dev

# Verify interface name matches configuration
nano .env  # Check WIFI_INTERFACE
```

**"No packets captured"**
```bash
# Verify monitor mode is active
iw dev wlan0mon info | grep monitor

# Test with tcpdump
sudo tcpdump -i wlan0mon -c 10

# Check if interface is on correct channel
sudo iw dev wlan0mon set channel 6
```

**"Permission denied"**
```bash
# Must run as root
sudo python run.py

# Or configure capabilities (advanced)
sudo setcap cap_net_raw,cap_net_admin=eip /usr/bin/python3
```

**"Port already in use"**
```bash
# Use different port
sudo python run.py --port 8081

# Or kill existing process
sudo lsof -ti:8080 | xargs kill -9
```

**"Wigle API not working"**
```bash
# Verify credentials in .env
cat .env | grep WIGLE

# Test API manually
curl -u "API_NAME:API_TOKEN" "https://api.wigle.net/api/v2/network/search?ssid=test"

# Check rate limit (50/day free tier)
```

### Debug Mode

Enable verbose logging:
```bash
sudo python run.py --debug
```

Check logs:
```bash
# Application logs
tail -f logs/app.log

# System logs
journalctl -f
```

## FAQ

**Q: Is this tool legal to use?**  
A: It depends on your jurisdiction and usage. Passive monitoring of your own network is generally legal, but monitoring others' networks without permission is typically illegal. Always consult local laws and obtain proper authorization.

**Q: Why do I see so many "randomized" MAC addresses?**  
A: Modern smartphones (iOS 14+, Android 10+) use random MAC addresses for privacy when scanning WiFi networks. This is a privacy feature and expected behavior.

**Q: Can I monitor 5GHz networks?**  
A: Yes, if your WiFi card supports 5GHz in monitor mode. Check with `iw list | grep -A 10 "Frequencies:"`.

**Q: Why is Wigle showing limited results?**  
A: The free tier is limited to 50 queries per day. Consider upgrading to a paid plan or implementing caching/throttling.

**Q: Can this track individual people?**  
A: Due to MAC randomization on modern devices, tracking individuals is very difficult and unreliable. This is primarily useful for network analysis, not individual tracking.

**Q: Does this work on Windows or macOS?**  
A: Monitor mode support on Windows/macOS is limited. Linux is strongly recommended. WSL2 on Windows may work with USB WiFi adapters.

**Q: How much storage does this use?**  
A: Approximately 1MB per 10,000 probe requests. Enable auto-cleanup to manage storage.

**Q: Can I export the captured data?**  
A: Currently, data is stored in SQLite. You can query the database directly or contribute export functionality (see CONTRIBUTING.md).

## Contributing

We welcome contributions! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

### Areas We Need Help

- ✅ Unit tests and integration tests
- ✅ Support for additional WiFi cards
- ✅ Channel hopping implementation
- ✅ Export functionality (CSV, JSON, PCAP)
- ✅ Docker container support
- ✅ Authentication system
- ✅ Historical trend analysis

## Roadmap

### Version 1.1 (Planned)
- [ ] Channel hopping support
- [ ] Export to CSV/JSON/PCAP
- [ ] Authentication system
- [ ] Docker container

### Version 1.2 (Future)
- [ ] Multi-interface support
- [ ] Historical analysis dashboard
- [ ] Alert system for specific devices
- [ ] Integration with Kismet/Wireshark

## Credits

- Built with [FastAPI](https://fastapi.tiangolo.com/)
- Packet capture via [Scapy](https://scapy.net/)
- Maps powered by [Leaflet](https://leafletjs.com/) and [OpenStreetMap](https://www.openstreetmap.org/)
- Geolocation data from [Wigle.net](https://wigle.net/)
- OUI database from [IEEE](https://standards.ieee.org/develop/regauth/oui/)

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

**Important**: The MIT License applies to the software code. Users are solely responsible for ensuring their use of this software complies with all applicable laws and regulations.

## Disclaimer

This software is provided "as is" without warranty of any kind. The authors:
- Make no guarantees about functionality or fitness for any purpose
- Are not responsible for any misuse or legal consequences
- Do not endorse or encourage any illegal activity
- Recommend consulting legal counsel before deployment

Use at your own risk and responsibility.

---

**Created with assistance from Claude AI**

## Support

- 🐛 **Bug Reports**: [GitHub Issues](https://github.com/maciej-wierzbowski/wifi-probe-monitor/issues)
- 💡 **Feature Requests**: [GitHub Discussions](https://github.com/maciej-wierzbowski/wifi-probe-monitor/discussions)
- 📖 **Documentation**: [Wiki](https://github.com/maciej-wierzbowski/wifi-probe-monitor/wiki)

## Acknowledgments

Thank you to all contributors and the open-source community for making this project possible.
