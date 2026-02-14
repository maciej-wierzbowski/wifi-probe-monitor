#!/bin/bash
#
# Setup WiFi interface in monitor mode
#
# Usage: sudo ./setup_monitor_mode.sh wlan0
#

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    echo -e "${RED}Error: This script must be run as root${NC}"
    echo "Usage: sudo $0 <interface>"
    exit 1
fi

# Check arguments
if [ -z "$1" ]; then
    echo -e "${YELLOW}Usage: $0 <interface>${NC}"
    echo ""
    echo "Available wireless interfaces:"
    iw dev | grep Interface | awk '{print "  " $2}'
    exit 1
fi

INTERFACE=$1
MONITOR_INTERFACE="${INTERFACE}mon"

echo "============================================"
echo "WiFi Monitor Mode Setup"
echo "============================================"
echo ""
echo "Interface: $INTERFACE"
echo "Monitor interface: $MONITOR_INTERFACE"
echo ""

# Check if interface exists
if ! iw dev "$INTERFACE" info &>/dev/null; then
    echo -e "${RED}Error: Interface $INTERFACE not found${NC}"
    echo ""
    echo "Available wireless interfaces:"
    iw dev | grep Interface | awk '{print "  " $2}'
    exit 1
fi

# Check if already in monitor mode
CURRENT_MODE=$(iw dev "$INTERFACE" info | grep type | awk '{print $2}')
if [ "$CURRENT_MODE" == "monitor" ]; then
    echo -e "${GREEN}Interface $INTERFACE is already in monitor mode${NC}"
    exit 0
fi

# Check if monitor interface already exists
if iw dev "$MONITOR_INTERFACE" info &>/dev/null; then
    echo -e "${YELLOW}Monitor interface $MONITOR_INTERFACE already exists${NC}"
    echo "Removing existing monitor interface..."
    iw dev "$MONITOR_INTERFACE" del
fi

# Kill processes that might interfere
echo "[1/5] Killing interfering processes..."
airmon-ng check kill 2>/dev/null || true

# Stop NetworkManager for this interface
echo "[2/5] Stopping NetworkManager for $INTERFACE..."
nmcli device set "$INTERFACE" managed no 2>/dev/null || true

# Method 1: Try airmon-ng first (if available)
if command -v airmon-ng &>/dev/null; then
    echo "[3/5] Using airmon-ng to create monitor interface..."
    airmon-ng start "$INTERFACE" 2>/dev/null
    
    # Check if successful
    if iw dev "${MONITOR_INTERFACE}" info &>/dev/null || iw dev "${INTERFACE}mon" info &>/dev/null; then
        echo -e "${GREEN}[✓] Monitor mode enabled using airmon-ng${NC}"
        
        # Determine actual interface name
        if iw dev "${MONITOR_INTERFACE}" info &>/dev/null; then
            ACTUAL_IFACE="${MONITOR_INTERFACE}"
        else
            ACTUAL_IFACE="${INTERFACE}mon"
        fi
        
        echo ""
        echo "Monitor interface: $ACTUAL_IFACE"
        echo ""
        echo "To start the WiFi Probe Monitor, run:"
        echo "  sudo python run.py --interface $ACTUAL_IFACE"
        exit 0
    fi
fi

# Method 2: Manual setup using iw
echo "[3/5] Creating monitor interface manually..."

# Bring interface down
ip link set "$INTERFACE" down

# Set monitor mode
echo "[4/5] Setting monitor mode..."
iw dev "$INTERFACE" set type monitor

# Bring interface up
echo "[5/5] Bringing interface up..."
ip link set "$INTERFACE" up

# Verify
FINAL_MODE=$(iw dev "$INTERFACE" info | grep type | awk '{print $2}')
if [ "$FINAL_MODE" == "monitor" ]; then
    echo ""
    echo -e "${GREEN}[✓] Monitor mode enabled successfully${NC}"
    echo ""
    echo "Monitor interface: $INTERFACE"
    echo ""
    echo "To start the WiFi Probe Monitor, run:"
    echo "  sudo python run.py --interface $INTERFACE"
else
    echo ""
    echo -e "${RED}[✗] Failed to enable monitor mode${NC}"
    echo ""
    echo "Your WiFi adapter may not support monitor mode."
    echo "Try these alternatives:"
    echo "  1. Use a different WiFi adapter that supports monitor mode"
    echo "  2. Check if your driver supports monitor mode"
    echo "  3. Install aircrack-ng: apt install aircrack-ng"
    exit 1
fi
