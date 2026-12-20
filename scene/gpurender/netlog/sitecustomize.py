# Network audit log for the Fluid job: every HTTP(S) request line + Host and every socket connect made by Python
# (urllib, requests, http.client) is appended to $NETLOG; any request but GET/HEAD raises before it is sent. Loaded automatically when this folder is on PYTHONPATH.
# Not covered: programs that are not Python (curl, uv, micromamba in setup.sh) and GDAL's own C reads (rasterio COGs).
import os, sys, time
_log = os.environ.get("NETLOG")
if _log:
    def _w(s):
        with open(_log, "a") as f: f.write(f"{time.strftime('%H:%M:%S')} pid {os.getpid()} {s}\n")
    def _hook(ev, a):
        if ev == "http.client.send" and isinstance(a[1], (bytes, bytearray)) and a[1].split(b" ", 1)[0] in (b"GET", b"HEAD", b"POST", b"PUT", b"PATCH", b"DELETE"):
            ls = bytes(a[1]).split(b"\r\n"); host = next((l[5:].strip() for l in ls if l[:5].lower() == b"host:"), b"?")
            _w(f"{ls[0].decode(errors='replace')}  host={host.decode(errors='replace')}")
            if not ls[0].startswith((b"GET ", b"HEAD ")):   # downloads only: refuse anything that sends data out, before it is sent
                raise PermissionError(f"netlog: blocked {ls[0][:80]!r} to {host!r} (the job may only download)")
        elif ev == "socket.connect" and isinstance(a[1], tuple):
            _w(f"connect {a[1][0]}:{a[1][1]}")
    sys.addaudithook(_hook)
