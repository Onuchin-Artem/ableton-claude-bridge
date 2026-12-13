"""Talk to the ClaudeBridge Remote Script inside Live: one JSON line out, one JSON line back."""
import json, socket
PORT = 19847

class BridgeUnavailable(Exception):
    pass

def send(command, params=None, port=PORT, timeout=20):
    try: s = socket.create_connection(("127.0.0.1", port), timeout=3)
    except OSError:
        raise BridgeUnavailable("Cannot reach Ableton Live. Is Live running, and is ClaudeBridge chosen as a Control Surface in Settings > Link, Tempo & MIDI?")
    try:
        s.settimeout(timeout); s.sendall((json.dumps({"command": command, "params": params or {}}) + "\n").encode("utf-8")); buf = b""
        while b"\n" not in buf:
            data = s.recv(1 << 20)
            if not data: raise BridgeUnavailable("Live closed the connection")
            buf += data
    finally: s.close()
    msg = json.loads(buf.split(b"\n", 1)[0].decode("utf-8"))
    if not msg.get("ok"): raise RuntimeError(msg.get("error", "unknown error from Live"))
    return msg["result"]
