"""Loopback port allocation and collision prevention for game modules."""
import socket
import threading

DEFAULT_MIN_PORT = 8100
DEFAULT_MAX_PORT = 8900

# Legacy fixed ports for backward compatibility
LEGACY_FIXED_PORTS = {
    "alley8": 8080,
    "donut": 3000,
    "pico": 5000,
}


def is_port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    """Checks if a TCP port is currently accepting connections on host."""
    try:
        with socket.create_connection((host, port), timeout=0.15):
            return True
    except OSError:
        return False


def can_bind_port(port: int, host: str = "127.0.0.1") -> bool:
    """Checks if a port can be bound exclusively on loopback."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
            s.bind((host, port))
            return True
        except OSError:
            return False


def find_available_loopback_port(min_port: int = DEFAULT_MIN_PORT,
                                 max_port: int = DEFAULT_MAX_PORT,
                                 exclude: set = None) -> int:
    """Finds an unused, bindable loopback port in [min_port, max_port]."""
    if exclude is None:
        exclude = set()

    for port in range(min_port, max_port + 1):
        if port in exclude:
            continue
        if not is_port_in_use(port) and can_bind_port(port):
            return port

    raise OSError(f"가용한 루프백 포트를 찾을 수 없습니다 (범위: {min_port}~{max_port}).")


class PortPool:
    """Thread-safe lease manager for module loopback ports."""

    def __init__(self, min_port: int = DEFAULT_MIN_PORT, max_port: int = DEFAULT_MAX_PORT):
        self.min_port = min_port
        self.max_port = max_port
        self.leases = {}  # game_id -> port
        self.lock = threading.Lock()

    def get_port(self, game_id: str, *, legacy: bool = True) -> int:
        """Returns the assigned port for game_id, allocating dynamically if not fixed or leased."""
        with self.lock:
            # Check legacy fixed port first
            if legacy and game_id in LEGACY_FIXED_PORTS:
                return LEGACY_FIXED_PORTS[game_id]

            # Check existing active lease
            if game_id in self.leases:
                return self.leases[game_id]

            # Allocate new port
            used = set(self.leases.values()) | set(LEGACY_FIXED_PORTS.values())
            port = find_available_loopback_port(self.min_port, self.max_port, exclude=used)
            self.leases[game_id] = port
            return port

    def release(self, game_id: str):
        """Releases the dynamic port lease for game_id."""
        with self.lock:
            self.leases.pop(game_id, None)
