# Contributing to WiFi Probe Monitor

First off, thank you for considering contributing to WiFi Probe Monitor! It's people like you that make this tool better for everyone.

## Code of Conduct

This project is intended for educational and research purposes. By participating, you agree to:

- Use the software ethically and legally
- Respect privacy and security considerations
- Be respectful and constructive in discussions
- Help maintain a welcoming environment for all contributors

## How Can I Contribute?

### Reporting Bugs

Before creating bug reports, please check existing issues to avoid duplicates. When creating a bug report, include:

- **Clear title and description**
- **Steps to reproduce** the problem
- **Expected vs actual behavior**
- **Environment details**: OS, Python version, WiFi card model
- **Logs/screenshots** if applicable

**Example:**
```
Title: Sniffer crashes on certain probe requests

Environment:
- OS: Ubuntu 22.04
- Python: 3.10.12
- WiFi Card: Intel AX200

Steps to reproduce:
1. Start monitor with `sudo python run.py -i wlan0mon`
2. Wait for probe requests from iOS devices
3. Application crashes with error: [paste error]

Expected: Should capture probe requests without crashing
Actual: Application terminates with exception
```

### Suggesting Enhancements

Enhancement suggestions are welcome! Please provide:

- **Clear use case**: Why is this needed?
- **Expected behavior**: What should happen?
- **Alternatives considered**: Other ways to solve it?
- **Implementation ideas**: How might it work?

### Pull Requests

1. **Fork** the repository
2. **Create a branch** from `main`:
   ```bash
   git checkout -b feature/amazing-feature
   ```
3. **Make your changes**:
   - Follow code style guidelines (see below)
   - Add/update tests if applicable
   - Update documentation
4. **Test your changes**:
   ```bash
   # Run locally
   sudo python run.py --debug
   
   # Check code style
   flake8 app/
   black --check app/
   ```
5. **Commit** with clear messages:
   ```bash
   git commit -m "Add: Support for 5GHz channel monitoring"
   ```
6. **Push** to your fork:
   ```bash
   git push origin feature/amazing-feature
   ```
7. **Open a Pull Request** with:
   - Description of changes
   - Related issue numbers
   - Testing performed
   - Screenshots/logs if applicable

## Development Guidelines

### Code Style

- **Follow PEP 8** for Python code
- **Use type hints** for function signatures
- **Add docstrings** to all public functions/classes
- **Keep functions focused** - single responsibility principle
- **Use meaningful names** - descriptive variable/function names

**Example:**
```python
from typing import Optional, Dict, List

def parse_probe_request(packet: bytes) -> Optional[Dict[str, str]]:
    """
    Parse a WiFi probe request packet.
    
    Args:
        packet: Raw packet bytes from scapy
        
    Returns:
        Dictionary with MAC, SSID, signal strength, or None if invalid
        
    Raises:
        ValueError: If packet format is invalid
    """
    # Implementation
    pass
```

### Project Structure

When adding new features, follow the existing structure:

```
app/
├── api/          # REST endpoints and WebSocket
├── core/         # Core functionality (sniffer, parser)
├── database/     # Database models and operations
├── services/     # External API integrations
└── web/          # Frontend templates and static files
```

### Testing

- Write tests for new features
- Ensure existing tests pass
- Test on real hardware when possible
- Document any hardware-specific quirks

### Documentation

- Update README.md for user-facing changes
- Add docstrings to new code
- Update API documentation if endpoints change
- Include examples for complex features

## Areas We Need Help With

### High Priority
- [ ] Unit tests for core components
- [ ] Support for additional WiFi cards
- [ ] Performance optimization for high packet rates
- [ ] Better MAC randomization detection algorithms
- [ ] Docker container support

### Medium Priority
- [ ] Export functionality (CSV, JSON, PCAP)
- [ ] Advanced filtering and search
- [ ] Historical trend analysis
- [ ] Integration with other tools (Kismet, Wireshark)

### Low Priority
- [ ] Mobile-responsive UI improvements
- [ ] Dark mode for web interface
- [ ] Localization (translations)
- [ ] Plugin system for custom analyzers

## Security Considerations

When contributing, please consider:

- **Never commit API keys** or credentials
- **Sanitize user input** in web interface
- **Validate all external data** (Wigle API responses, etc.)
- **Consider privacy** - add options to anonymize data
- **Document security implications** of new features

## Questions?

Feel free to:
- Open an issue for discussion
- Ask in pull request comments
- Check existing issues/PRs for similar questions

## Recognition

Contributors will be:
- Listed in the project README
- Credited in release notes
- Appreciated forever! 🙏

---

Thank you for contributing to WiFi Probe Monitor!
