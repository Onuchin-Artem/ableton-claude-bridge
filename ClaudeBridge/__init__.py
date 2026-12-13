"""ClaudeBridge: a Remote Script that lets a local program (the MCP server in this repository, or any script) read and edit the Live Set.
It listens on 127.0.0.1 only, accepts a fixed list of commands (see commands.py) and never runs code sent to it.
Install: copy this folder to  ~/Music/Ableton/User Library/Remote Scripts/ClaudeBridge  and choose "ClaudeBridge" as a
Control Surface in Live's Settings > Link, Tempo & MIDI (Input and Output: None)."""
import json, socket, threading
try:
    import queue
except ImportError:                                            # very old Live
    import Queue as queue

PORT = 19847

def create_instance(c_instance):
    import Live
    from _Framework.ControlSurface import ControlSurface
    from . import commands

    class ClaudeBridge(ControlSurface):
        def __init__(self, c_instance):
            ControlSurface.__init__(self, c_instance)
            self._running = True
            self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._server.bind(("127.0.0.1", PORT)); self._server.listen(2); self._server.settimeout(1.0)
            self._thread = threading.Thread(target=self._serve); self._thread.daemon = True; self._thread.start()
            self.log_message("ClaudeBridge listening on 127.0.0.1:%d" % PORT)
            self.show_message("ClaudeBridge ready (port %d)" % PORT)

        def disconnect(self):
            self._running = False
            try: self._server.close()
            except Exception: pass
            ControlSurface.disconnect(self)

        def _serve(self):
            while self._running:
                try: conn, _ = self._server.accept()
                except socket.timeout: continue
                except Exception: break
                t = threading.Thread(target=self._client, args=(conn,)); t.daemon = True; t.start()

        def _client(self, conn):
            conn.settimeout(None); buf = b""
            try:
                while self._running:
                    data = conn.recv(65536)
                    if not data: break
                    buf += data
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        if line.strip(): conn.sendall((json.dumps(self._handle(line)) + "\n").encode("utf-8"))
            except Exception as e:
                self.log_message("ClaudeBridge client error: %s" % e)
            finally:
                try: conn.close()
                except Exception: pass

        def _handle(self, line):
            try: msg = json.loads(line.decode("utf-8")); name = msg["command"]; params = msg.get("params", {})
            except Exception as e: return {"ok": False, "error": "bad request: %s" % e}
            if name == "reload":                                  # pick up an edited commands.py without restarting Live
                try:
                    import importlib; importlib.reload(commands); return {"ok": True, "result": {"reloaded": True, "commands": sorted(list(commands.READ) + list(commands.WRITE))}}
                except Exception as e: return {"ok": False, "error": "reload failed: %s" % e}
            box = queue.Queue()
            def task():                                         # the Live API may only be touched on Live's main thread
                try: box.put({"ok": True, "result": commands.run(self.song(), Live, name, params)})
                except commands.BridgeError as e: box.put({"ok": False, "error": str(e)})
                except Exception as e: box.put({"ok": False, "error": "%s: %s" % (type(e).__name__, e)})
            self.schedule_message(1, task)
            try: return box.get(timeout=15)
            except queue.Empty: return {"ok": False, "error": "Live did not answer within 15 seconds"}

    return ClaudeBridge(c_instance)
