#!/usr/bin/env python3
"""
WiFi Probe Monitor - Startup Script

Run with:
    sudo python run.py
    sudo python run.py --interface wlan0mon --port 8080
"""
import argparse
import sys
import os
import subprocess


def check_root():
    """Check if running as root."""
    if os.geteuid() != 0:
        print("=" * 60)
        print("ERROR: This script requires root privileges for WiFi capture.")
        print("Run with: sudo python run.py")
        print("=" * 60)
        return False
    return True


def check_interface(interface: str) -> dict:
    """Check WiFi interface status."""
    result = {
        'exists': False,
        'mode': None,
        'is_monitor': False,
        'error': None,
    }
    
    try:
        output = subprocess.run(
            ['iw', 'dev', interface, 'info'],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if output.returncode != 0:
            result['error'] = f"Interface {interface} not found"
            return result
        
        result['exists'] = True
        
        for line in output.stdout.split('\n'):
            if 'type' in line.lower():
                if 'monitor' in line.lower():
                    result['mode'] = 'monitor'
                    result['is_monitor'] = True
                elif 'managed' in line.lower():
                    result['mode'] = 'managed'
                break
        
        return result
        
    except FileNotFoundError:
        result['error'] = "'iw' command not found. Install with: apt install iw"
        return result
    except Exception as e:
        result['error'] = str(e)
        return result


def check_dependencies():
    """Check if required dependencies are installed."""
    missing = []
    
    # Check Python packages
    try:
        import fastapi
    except ImportError:
        missing.append("fastapi")
    
    try:
        import uvicorn
    except ImportError:
        missing.append("uvicorn")
    
    try:
        import scapy
    except ImportError:
        missing.append("scapy")
    
    try:
        import sqlalchemy
    except ImportError:
        missing.append("sqlalchemy")
    
    try:
        import httpx
    except ImportError:
        missing.append("httpx")
    
    if missing:
        print("Missing Python packages:", ", ".join(missing))
        print("Install with: pip install -r requirements.txt")
        return False
    
    return True


def setup_data_directory():
    """Create data directory if needed."""
    data_dir = os.path.join(os.path.dirname(__file__), 'data')
    os.makedirs(data_dir, exist_ok=True)
    return data_dir


def main():
    parser = argparse.ArgumentParser(
        description='WiFi Probe Monitor - Capture and analyze WiFi probe requests',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    sudo python run.py                          # Default settings
    sudo python run.py -i wlan0mon -p 8080      # Custom interface and port
    sudo python run.py --host 0.0.0.0           # Listen on all interfaces
    sudo python run.py --debug                   # Enable debug mode
        """
    )
    
    parser.add_argument(
        '--interface', '-i',
        default='wlan0mon',
        help='WiFi interface in monitor mode (default: wlan0mon)'
    )
    parser.add_argument(
        '--host',
        default='127.0.0.1',
        help='Host to bind (default: 127.0.0.1, use 0.0.0.0 for all)'
    )
    parser.add_argument(
        '--port', '-p',
        type=int,
        default=8080,
        help='Port to bind (default: 8080)'
    )
    parser.add_argument(
        '--debug',
        action='store_true',
        help='Enable debug mode'
    )
    parser.add_argument(
        '--no-root-check',
        action='store_true',
        help='Skip root privilege check (for testing)'
    )
    parser.add_argument(
        '--skip-interface-check',
        action='store_true',
        help='Skip interface check (start anyway)'
    )
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("WiFi Probe Monitor")
    print("=" * 60)
    
    # Check root
    if not args.no_root_check:
        if not check_root():
            sys.exit(1)
    
    # Check dependencies
    print("\n[*] Checking dependencies...")
    if not check_dependencies():
        sys.exit(1)
    print("    Dependencies OK")
    
    # Setup data directory
    print("[*] Setting up data directory...")
    data_dir = setup_data_directory()
    print(f"    Data directory: {data_dir}")
    
    # Check interface
    print(f"\n[*] Checking interface: {args.interface}")
    iface_info = check_interface(args.interface)
    
    if iface_info['error']:
        print(f"    WARNING: {iface_info['error']}")
        if not args.skip_interface_check:
            print("\n    To set up monitor mode, run:")
            print(f"    sudo ./scripts/setup_monitor_mode.sh {args.interface.replace('mon', '')}")
            print("\n    Or use --skip-interface-check to start anyway")
    elif not iface_info['is_monitor']:
        print(f"    WARNING: Interface {args.interface} is in {iface_info['mode']} mode, not monitor mode")
        print("\n    To set up monitor mode, run:")
        print(f"    sudo ./scripts/setup_monitor_mode.sh {args.interface.replace('mon', '')}")
    else:
        print(f"    Interface OK (mode: {iface_info['mode']})")
    
    # Set environment variables
    os.environ['WIFI_INTERFACE'] = args.interface
    os.environ['HOST'] = args.host
    os.environ['PORT'] = str(args.port)
    os.environ['DEBUG'] = str(args.debug).lower()
    
    print(f"\n[*] Starting server on http://{args.host}:{args.port}")
    print("[*] Press Ctrl+C to stop")
    print("=" * 60 + "\n")
    
    # Import and run
    try:
        import uvicorn
        from app.main import app
        
        uvicorn.run(
            app,
            host=args.host,
            port=args.port,
            log_level='debug' if args.debug else 'info',
            access_log=args.debug
        )
        
    except KeyboardInterrupt:
        print("\n\n[*] Shutting down...")
    except Exception as e:
        print(f"\n[!] Error: {e}")
        if args.debug:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
