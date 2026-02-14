# WiFi Probe Monitor

Aplikacja do pasywnego monitorowania WiFi Probe Request z interfejsem webowym, mapowaniem lokalizacji i aktualizacjami w czasie rzeczywistym.

## Funkcje

- 📡 **Przechwytywanie Probe Request** - Monitorowanie interfejsu WiFi w trybie monitor mode
- 🔍 **Identyfikacja urządzeń** - Rozpoznawanie producenta na podstawie adresu MAC (OUI lookup)
- 🌍 **Geolokalizacja SSID** - Wyszukiwanie lokalizacji sieci przez Wigle.net API
- 🗺️ **Interaktywne mapy** - Wizualizacja lokalizacji na mapie Leaflet/OpenStreetMap
- ⚡ **Aktualizacje w czasie rzeczywistym** - WebSocket do natychmiastowych aktualizacji UI
- 🔒 **Wykrywanie MAC randomizacji** - Oznaczanie losowych adresów MAC

## Wymagania

- Python 3.10+
- Linux (Ubuntu 22.04+ zalecany)
- Karta WiFi z obsługą trybu monitor
- Uprawnienia root (do przechwytywania pakietów)

## Instalacja

```bash
# Klonowanie lub rozpakowanie projektu
cd wifi-probe-monitor

# Tworzenie środowiska wirtualnego
python3 -m venv venv
source venv/bin/activate

# Instalacja zależności
pip install -r requirements.txt

# Pobieranie bazy OUI (opcjonalne, ale zalecane)
./scripts/update_oui.sh

# Konfiguracja trybu monitor
sudo ./scripts/setup_monitor_mode.sh wlan0
```

## Konfiguracja

Skopiuj `.env.example` do `.env` i dostosuj ustawienia:

```bash
cp .env.example .env
nano .env
```

### Wigle.net API (opcjonalne)

Aby włączyć geolokalizację SSID:

1. Zarejestruj się na [wigle.net](https://wigle.net)
2. Wygeneruj API token w [ustawieniach konta](https://wigle.net/account)
3. Dodaj credentials do `.env`:
   ```
   WIGLE_API_NAME=twoja_nazwa_api
   WIGLE_API_TOKEN=twój_token
   ```

## Uruchomienie

```bash
# Uruchomienie z domyślnymi ustawieniami
sudo ./venv/bin/python run.py

# Z niestandardowym interfejsem i portem
sudo ./venv/bin/python run.py --interface wlan0mon --port 8080

# Nasłuchiwanie na wszystkich interfejsach
sudo ./venv/bin/python run.py --host 0.0.0.0

# Tryb debug
sudo ./venv/bin/python run.py --debug
```

Otwórz przeglądarkę: http://127.0.0.1:8080

## Struktura projektu

```
wifi-probe-monitor/
├── app/
│   ├── main.py              # Główna aplikacja FastAPI
│   ├── config.py            # Konfiguracja
│   ├── core/                # Logika przechwytywania
│   │   ├── sniffer.py       # WiFi sniffer (scapy)
│   │   ├── packet_parser.py # Parser Probe Request
│   │   ├── deduplicator.py  # Deduplikacja pakietów
│   │   └── vendor_lookup.py # OUI lookup
│   ├── services/            # Serwisy zewnętrzne
│   │   ├── wigle_service.py      # Wigle.net API
│   │   ├── geocoding_service.py  # Nominatim geocoding
│   │   └── background_worker.py  # Worker w tle
│   ├── database/            # Warstwa danych
│   │   ├── models.py        # Modele SQLAlchemy
│   │   ├── database.py      # Połączenie z bazą
│   │   └── repository.py    # Operacje CRUD
│   ├── api/                 # REST API
│   │   ├── routes.py        # Endpointy API
│   │   ├── schemas.py       # Schematy Pydantic
│   │   └── websocket.py     # WebSocket manager
│   └── web/                 # Frontend
│       ├── templates/       # Szablony HTML
│       └── static/          # CSS, JavaScript
├── data/                    # Dane (baza, OUI)
├── scripts/                 # Skrypty pomocnicze
├── requirements.txt
├── run.py                   # Skrypt startowy
└── .env.example
```

## API Endpoints

### Probe Requests

- `GET /api/probes` - Lista z filtrami i paginacją
- `GET /api/probes/{id}` - Szczegóły probe
- `DELETE /api/probes` - Usunięcie wszystkich

### Lokalizacje

- `GET /api/locations/{ssid}` - Lokalizacje dla SSID
- `GET /api/locations/{ssid}/filters` - Dostępne filtry
- `POST /api/locations/{ssid}/refresh` - Odświeżenie z Wigle

### System

- `GET /api/stats` - Statystyki
- `GET /api/settings` - Ustawienia
- `PUT /api/settings` - Aktualizacja ustawień
- `GET /api/health` - Status systemu
- `POST /api/sniffer/start` - Start sniffera
- `POST /api/sniffer/stop` - Stop sniffera

### WebSocket

- `/api/ws` - Aktualizacje w czasie rzeczywistym

## Znane ograniczenia

1. **Randomizacja MAC** - Nowoczesne urządzenia używają losowych adresów MAC
2. **Limity Wigle** - 50 zapytań dziennie w darmowym planie
3. **Wymagany root** - scapy wymaga uprawnień root
4. **Tylko Linux** - Tryb monitor dostępny głównie na Linux

## Rozwiązywanie problemów

### Interfejs nie znaleziony

```bash
# Sprawdź dostępne interfejsy
iw dev

# Sprawdź tryb interfejsu
iw dev wlan0 info
```

### Brak pakietów

```bash
# Upewnij się, że interfejs jest w trybie monitor
sudo ./scripts/setup_monitor_mode.sh wlan0

# Sprawdź czy scapy może przechwytywać
sudo tcpdump -i wlan0mon -c 10
```

### Błędy uprawnień

```bash
# Uruchom jako root
sudo python run.py
```

## License

MIT License - see [LICENSE](LICENSE) file for details.

## Author

[Maciej Wierzbowski] - [maciek.wierzbowski@gmail.com]


