#!/bin/bash
#
# Download and update the IEEE OUI database
#
# This script downloads the official IEEE OUI database which maps
# MAC address prefixes to vendor names.
#

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_DIR="${SCRIPT_DIR}/../data"
OUI_FILE="${DATA_DIR}/oui.txt"
OUI_URL="http://standards-oui.ieee.org/oui/oui.txt"
BACKUP_URL="https://raw.githubusercontent.com/wireshark/wireshark/master/manuf"

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo "============================================"
echo "IEEE OUI Database Update"
echo "============================================"
echo ""

# Create data directory
mkdir -p "$DATA_DIR"

# Backup existing file
if [ -f "$OUI_FILE" ]; then
    echo "[*] Backing up existing OUI file..."
    cp "$OUI_FILE" "${OUI_FILE}.bak"
fi

# Try primary source (IEEE)
echo "[*] Downloading from IEEE..."
if curl -fsSL "$OUI_URL" -o "${OUI_FILE}.tmp" 2>/dev/null; then
    echo -e "${GREEN}[✓] Downloaded from IEEE${NC}"
    mv "${OUI_FILE}.tmp" "$OUI_FILE"
else
    echo -e "${YELLOW}[!] IEEE download failed, trying backup source...${NC}"
    
    # Try backup source (Wireshark manuf file)
    if curl -fsSL "$BACKUP_URL" -o "${OUI_FILE}.tmp" 2>/dev/null; then
        # Convert Wireshark format to simplified format
        echo "[*] Converting Wireshark format..."
        grep -E "^[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}" "${OUI_FILE}.tmp" | \
            sed 's/:/-/g' | \
            awk -F'\t' '{print $1 "\t(hex)\t\t" $2}' > "$OUI_FILE"
        rm "${OUI_FILE}.tmp"
        echo -e "${GREEN}[✓] Downloaded from Wireshark${NC}"
    else
        echo -e "${RED}[✗] Failed to download OUI database${NC}"
        
        # Restore backup if available
        if [ -f "${OUI_FILE}.bak" ]; then
            mv "${OUI_FILE}.bak" "$OUI_FILE"
            echo "[*] Restored previous OUI file"
        fi
        
        exit 1
    fi
fi

# Count entries
ENTRY_COUNT=$(grep -c "(hex)" "$OUI_FILE" 2>/dev/null || echo "0")

echo ""
echo -e "${GREEN}[✓] OUI database updated${NC}"
echo "    Location: $OUI_FILE"
echo "    Entries: $ENTRY_COUNT"
echo ""

# Remove backup
rm -f "${OUI_FILE}.bak"
