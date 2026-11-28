#!/usr/bin/env python3
"""
HTTP print service for a networked Brother QL-820NWB, packaged as a Home
Assistant add-on. POST /print prints a universal fridge label (breast milk +
leftovers) stamped with the current date/time, a day-of-week strip, the
computed Use-By deadlines, a thaw write-in, and a day/night ("sleepy time"
milk) icon. An optional `oz` value (from the M5Dial knob) prints beside the
icon.

The label itself is rendered in label_render.py (kept free of brother_ql so it
can be previewed off the printer). This module is just the printer plumbing:
find the QL on the LAN and send the raster.
"""

import base64
import html
import io
import json
import os
import re
import socket
import subprocess
import time
import urllib.request
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import websocket          # websocket-client
from flask import Flask, Response, jsonify, request, send_from_directory
from brother_ql.conversion import convert
from brother_ql.backends.helpers import send
from brother_ql.raster import BrotherQLRaster

from label_render import build_label_image, build_niimbot_milk_label, build_food_label
import custom_render
import sticker_render

MODEL = "QL-820NWB"
PRINT_PORT = 9100

# The Niimbot B1 is BLE-only and owned by Home Assistant's hass-niimbot
# integration -- the add-on can't share that Bluetooth adapter. So we print to
# it by rendering the design to a PNG and calling HA's `niimbot.print` service
# (as a single full-canvas `dlimg` element, so it's pixel-for-pixel identical to
# the on-screen design) through the Supervisor's Core API proxy. Needs
# `homeassistant_api: true` in config.yaml, which populates SUPERVISOR_TOKEN.
SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN")
CORE_API = "http://supervisor/core/api"
# Service calls that need Home Assistant's real error text go over the websocket
# API: REST answers a failed service with a bare "500 Internal Server Error",
# which hid e.g. "Printer error: PaperOutException" from the add-on.
CORE_WS = "ws://supervisor/core/websocket"


class HAServiceError(Exception):
    """A service call failed; the message is Home Assistant's own error text."""


def _ws_call_service(domain, service, data, target, timeout=60):
    """Call a HA service over the Core websocket API and return its result.

    Raises HAServiceError carrying HA's message on failure, RuntimeError if the
    websocket auth is rejected (configuration, not transient).
    """
    ws = websocket.create_connection(CORE_WS, timeout=timeout)
    try:
        json.loads(ws.recv())                                   # auth_required
        ws.send(json.dumps({"type": "auth", "access_token": SUPERVISOR_TOKEN}))
        msg = json.loads(ws.recv())
        if msg.get("type") != "auth_ok":
            raise RuntimeError(f"Core websocket auth failed: {msg}")
        ws.send(json.dumps({"id": 1, "type": "call_service", "domain": domain,
                            "service": service, "service_data": data,
                            "target": target}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("id") == 1 and msg.get("type") == "result":
                break
    finally:
        ws.close()
    if not msg.get("success"):
        err = msg.get("error") or {}
        raise HAServiceError(err.get("message") or json.dumps(err))
    return msg.get("result")

# Tuned hass-niimbot options. The stock defaults (600 / 50 / 1) make a 240-line
# label take ~30 s; these cut it to ~6 s. Kept here because the options-flow
# schema only reports factory defaults, so the keep-alive toggle has to re-assert
# them on every write (see /niimbot_keepalive).
NIIMBOT_SCAN_INTERVAL = 60      # seconds between polls
NIIMBOT_LINE_WAIT_MS = 10       # ms pause between print lines
NIIMBOT_CONFIRM_EVERY = 8       # confirm reception every N lines
WATCHDOG_INTERVAL = 90          # seconds between orphaned-link checks
WATCHDOG_STREAK = 2             # consecutive positives before acting (hysteresis)
WATCHDOG_BACKOFF_MAX = 1800     # cap the retry gap when BlueZ is unreachable

# Deferred printing. The B1 stops advertising when idle and Home Assistant
# cannot wake it -- that needs a physical tap. Without this, pressing the button
# while the printer is asleep fails within seconds and the label is silently
# lost, which is exactly when you least want to lose it. So a failed Niimbot
# print is PARKED instead of dropped, and reprinted the moment the printer comes
# back. Press the button, walk over, tap the printer, and it prints.
#
# One slot, not a queue: a second press replaces the first, because two
# identical milk labels is a papercut and a growing backlog spitting out five
# labels at once is worse.
NIIMBOT_PENDING_TTL = 1800      # drop a parked label after 30 min unprinted
NIIMBOT_PENDING_POLL = 10       # seconds between "is it back yet?" checks
NIIMBOT_PENDING_RETRY_GAP = 30  # min seconds between actual reprint attempts
NIIMBOT_POLL_FRESH = 90         # conn sensor changed this recently = polls working

# Where we remember a freshly-discovered IP between runs (HA add-on data dir).
IP_CACHE = "/data/last_ip.txt"

# Static designer UI (served from the add-on's own folder).
WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


# ----------------------------------------------------------------------
# Config (HA writes the add-on options to /data/options.json)
# ----------------------------------------------------------------------

def load_config():
    cfg = {"printer_ip": "192.168.10.120", "label": "62",
           "niimbot_device_id": "18e876934ab0f9f57f0593b24044ae1b"}
    try:
        with open("/data/options.json") as f:
            cfg.update({k: v for k, v in json.load(f).items() if v})
    except FileNotFoundError:
        pass
    # Env vars override -- handy when testing outside Home Assistant.
    cfg["printer_ip"] = os.environ.get("PRINTER_IP", cfg["printer_ip"])
    cfg["label"] = os.environ.get("LABEL", cfg["label"])
    cfg["niimbot_device_id"] = os.environ.get("NIIMBOT_DEVICE_ID", cfg["niimbot_device_id"])
    return cfg


# ----------------------------------------------------------------------
# Find the printer: saved IP first, else rescan the LAN for the QL printer
# ----------------------------------------------------------------------

def port_open(ip, port=PRINT_PORT, timeout=0.7):
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


def _fetch(url, n=12000):
    try:
        with urllib.request.urlopen(url, timeout=4) as resp:
            return resp.read(n).decode("latin-1", "ignore")
    except Exception:
        return ""


def is_ql_printer(ip):
    """True only if the device identifies as a Brother QL label printer.

    Several Brother devices (e.g. an MFC inkjet all-in-one) also run the same
    'debut' web server with TCP 9100 open, so a bare port check isn't enough --
    we must positively match the QL model or we risk printing label raster to
    the wrong printer. The root path 301-redirects to a status page (urllib
    follows it); we also probe the status pages directly as a fallback.
    """
    for path in ("/", "/general/status.html", "/general/information.html"):
        if re.search(r"QL-\d", _fetch(f"http://{ip}{path}"), re.IGNORECASE):
            return True
    return False


def local_subnet():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0].rsplit(".", 1)[0]
    finally:
        s.close()


def scan_for_printer(seed_ip=None):
    # Scan the /24 of the printer's last-known IP: when DHCP moves the printer
    # it stays on the same subnet, and this avoids local_subnet() picking the
    # container's Docker bridge subnet (the default route goes via Supervisor,
    # not the LAN, even with host networking).
    base = seed_ip.rsplit(".", 1)[0] if seed_ip else local_subnet()
    hosts = [f"{base}.{i}" for i in range(1, 255)]
    with ThreadPoolExecutor(max_workers=64) as ex:
        # 1.5s tolerates a power-saving printer waking up without making the
        # full /24 sweep too slow.
        open_hosts = [h for h, ok in
                      zip(hosts, ex.map(lambda h: port_open(h, timeout=1.5), hosts))
                      if ok]
    print(f"Scan of {base}.0/24: :9100 open on {open_hosts or 'no hosts'}", flush=True)
    for h in open_hosts:
        ok = is_ql_printer(h)
        print(f"  {h}: {'QL printer' if ok else 'not a QL'}", flush=True)
        if ok:
            return h
    # Don't guess: never fall back to an arbitrary :9100 host -- it could be a
    # different Brother printer (an inkjet), and we'd print labels to it.
    return None


def read_cached_ip():
    try:
        with open(IP_CACHE) as f:
            return f.read().strip()
    except OSError:
        return None


def write_cached_ip(ip):
    try:
        with open(IP_CACHE, "w") as f:
            f.write(ip)
    except OSError:
        pass


def resolve_printer_ip(configured_ip):
    # Prefer the last IP we discovered, then the configured one. Use a generous
    # timeout: a QL on WiFi power-save can take a couple seconds to answer the
    # first packet (the actual print wakes it fine, but a short probe would give
    # up and wrongly trigger a network rescan).
    cached = read_cached_ip()
    for candidate in (cached, configured_ip):
        if candidate and port_open(candidate, timeout=3.0):
            return candidate
    print("Printer not reachable at known IP -- scanning the network...", flush=True)
    found = scan_for_printer(configured_ip or cached)
    if not found:
        raise RuntimeError("Could not find the QL printer on the network.")
    print(f"Found printer at {found}.", flush=True)
    write_cached_ip(found)
    return found


# ----------------------------------------------------------------------
# Flask app
# ----------------------------------------------------------------------

app = Flask(__name__)


@app.get("/health")
def health():
    return jsonify(status="ok")


@app.get("/ql_status")
def ql_status_route():
    """What the Brother QL reports right now, and whether a print would go."""
    try:
        ip = resolve_printer_ip(load_config()["printer_ip"])
    except RuntimeError as e:
        return jsonify(status="error", error=str(e)), 503
    st = ql_status(ip)
    return jsonify(status="ok", printer_ip=ip, ql=st,
                   problem=ql_problem(st, expect_label=load_config()["label"]))


# ----------------------------------------------------------------------
# Niimbot "keep BLE connection" toggle
# ----------------------------------------------------------------------
# keep_connection is a config-ENTRY OPTION of the hass-niimbot integration, not
# an entity, so there's no switch to put on a dashboard. This drives the
# integration's options flow through the Supervisor's Core-API proxy, which
# gives Home Assistant a real toggle (input_boolean -> automation -> here).

def _core_req(path, method="GET", body=None, timeout=25):
    req = urllib.request.Request(
        f"{CORE_API}{path}",
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={"Authorization": f"Bearer {SUPERVISOR_TOKEN}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return json.loads(raw) if raw else None


def _niimbot_entry():
    for e in _core_req("/config/config_entries/entry") or []:
        if e.get("domain") == "niimbot":
            return e
    raise RuntimeError("niimbot config entry not found")


def _flow_current_options(flow):
    """Current option values, read out of the options-flow's schema.

    HA's /config/config_entries API deliberately does NOT return an entry's
    options, but starting the options flow hands back a schema whose defaults /
    suggested values ARE the current settings -- so we read them from there and
    resubmit them untouched, which is what keeps a toggle from clobbering the
    other options.
    """
    out = {}
    for fld in (flow or {}).get("data_schema") or []:
        name = fld.get("name")
        if not name:
            continue
        if "default" in fld:
            out[name] = fld["default"]
        elif isinstance(fld.get("description"), dict) and \
                "suggested_value" in fld["description"]:
            out[name] = fld["description"]["suggested_value"]
    return out


def _start_options_flow():
    entry = _niimbot_entry()
    flow = _core_req("/config/config_entries/options/flow", "POST",
                     {"handler": entry["entry_id"]})
    return flow


@app.get("/niimbot_keepalive")
def niimbot_keepalive_get():
    """Read the live keep_connection value (opens a flow, reads it, closes it)."""
    if not SUPERVISOR_TOKEN:
        return jsonify(status="error", error="no SUPERVISOR_TOKEN"), 503
    try:
        flow = _start_options_flow()
        cur = _flow_current_options(flow)
        try:                                   # don't leave the flow dangling
            _core_req(f"/config/config_entries/options/flow/{flow['flow_id']}",
                      "DELETE")
        except Exception:
            pass
    except Exception as e:
        return jsonify(status="error", error=str(e)), 502
    return jsonify(status="ok", keep_connection=bool(cur.get("keep_connection")),
                   options=cur)


@app.post("/niimbot_keepalive")
def niimbot_keepalive_set():
    """Re-assert the integration's tuned options (silent, fast print, 60 s poll).

    Keep-BLE-Connection is pinned OFF. hass-niimbot 2.2.1 gates every poll AND
    every print on bluetooth.async_ble_device_from_address(), i.e. on having
    heard a recent advertisement -- and a B1 holding a connection stops
    advertising. So with the link held, HA eventually decides the printer is
    gone and every print fails while the connection sensor still says "on".
    (Tried 2026-09 and 2026-10-05; both times prints silently died within hours.)
    'enable=1' is therefore refused rather than honoured.
    """
    want = str(request.values.get("enable", "0")).strip().lower() in (
        "1", "true", "on", "yes")
    if want:
        return jsonify(status="error", error=(
            "keep_connection=true is not supported: hass-niimbot 2.2.1 needs the "
            "B1 to be advertising to print, and a held connection stops it "
            "advertising. Left off.")), 409
    if not SUPERVISOR_TOKEN:
        return jsonify(status="error",
                       error="no SUPERVISOR_TOKEN (needs homeassistant_api)"), 503
    try:
        flow = _start_options_flow()
        opts = _flow_current_options(flow)
        # CAREFUL: that schema hands back the integration's FACTORY defaults
        # (scan 600 / wait 50 / confirm 1), not the live settings -- submitting
        # them would silently undo the print-speed tuning. So pin the tuned
        # values explicitly; only keep_connection is actually being toggled.
        opts.update({
            # Always silent: the B1 otherwise beeps on every BLE connect /
            # disconnect (rising / falling tone), i.e. once a minute.
            "use_sound": False,
            "scan_interval": NIIMBOT_SCAN_INTERVAL,
            "wait_between_each_print_line": NIIMBOT_LINE_WAIT_MS,
            "confirm_every_nth_print_line": NIIMBOT_CONFIRM_EVERY,
            "keep_connection": want,
        })
        res = _core_req(f"/config/config_entries/options/flow/{flow['flow_id']}",
                        "POST", opts)
    except Exception as e:
        return jsonify(status="error", error=str(e)), 502
    print(f"Niimbot keep_connection -> {want}", flush=True)
    return jsonify(status="ok", keep_connection=want,
                   flow=(res or {}).get("type"))


def _parse_oz():
    """Read an optional `oz` amount from the query string, form, or JSON body.

    Absent/blank means the M5Dial knob was never turned (screen shows '-.- oz')
    or the trigger was a plain button press -- the label omits the amount.
    """
    raw = request.values.get("oz")
    if raw is None and request.is_json:
        raw = (request.get_json(silent=True) or {}).get("oz")
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


# ----------------------------------------------------------------------
# QL status. brother_ql's network backend is write-only (send() returns
# 'outcome': 'sent' without reading anything back), so a QL that silently
# discards a job -- wrong command mode, out of labels, cover open -- still
# looked like a successful print. The QL's own status page is readable without
# logging in, so we check it before and after every job.
# ----------------------------------------------------------------------

class PrinterNotReady(Exception):
    """The QL is reachable but reports it can't (or didn't) print."""


# Device Status values that mean "fine" (case-insensitive prefix match).
_QL_OK_STATES = ("ready", "sleep", "printing", "busy", "waiting", "cooling")
QL_POSTCHECK_S = 8          # how long to watch the printer after a job
QL_POSTCHECK_POLL = 1.0


def _strip_tags(s):
    # The QL's pages encode spaces as "&#32;" ("Device&#32;Status").
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def ql_status(ip):
    """Read the QL's status page. Returns a dict, or None if it didn't answer.

    {"device": "READY", "level": "ok"|"warning"|"error", "emulation": "Raster",
     "media": "Not Empty", "media_type": "62mm / 2.4\""}
    """
    page = _fetch(f"http://{ip}/general/status.html", n=40000)
    if not page:
        return None
    fields = {}
    for dt, dd in re.findall(r"<dt[^>]*>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>", page,
                             re.DOTALL | re.IGNORECASE):
        fields[_strip_tags(dt).lower()] = dd
    dev_html = fields.get("device status", "")
    m = re.search(r'class="[^"]*moni(Ok|Warning|Warn|Error|Err)[^"]*"', dev_html, re.I)
    level = {"ok": "ok", "warning": "warning", "warn": "warning",
             "error": "error", "err": "error"}.get((m.group(1) if m else "").lower(), "")
    return {
        "device": _strip_tags(dev_html),
        "level": level,
        "emulation": _strip_tags(fields.get("emulation", "")),
        "media": _strip_tags(fields.get("media status", "")),
        "media_type": _strip_tags(fields.get("media type", "")),
    }


def ql_problem(st, expect_label=None):
    """Human-readable reason the QL can't print, or None if it looks fine."""
    if st is None:
        return None              # status page didn't answer -- don't block on it
    if st["emulation"] and st["emulation"].lower() != "raster":
        return (f"printer is in '{st['emulation']}' command mode, not Raster "
                "-- it will silently ignore jobs")
    if st["media"] and st["media"].lower() != "not empty":
        return f"printer reports media: {st['media']} (out of labels?)"
    dev = st["device"]
    if st["level"] == "error" or (dev and not dev.lower().startswith(_QL_OK_STATES)):
        return f"printer status: {dev or 'unknown error'}"
    # Only for continuous rolls ("62"), whose page text is "62mm / 2.4\"";
    # die-cut codes ("62x29") are formatted differently, so skip those.
    if (expect_label and str(expect_label).isdigit() and st["media_type"]
            and not st["media_type"].startswith(f"{expect_label}mm")):
        return (f"wrong roll loaded: printer has {st['media_type']}, "
                f"job is for {expect_label}mm")
    return None


def print_image(img, label_code):
    """Send a PIL image to the QL on the given brother_ql media code.

    Checks the printer's status page before sending (refuses if it's in the
    wrong mode, out of labels, cover open, wrong roll...) and watches it for a
    few seconds afterwards for an error. Returns the printer IP on success;
    raises RuntimeError if the printer can't be found, PrinterNotReady if it
    reports a problem, and propagates send() errors.
    """
    cfg = load_config()
    ip = resolve_printer_ip(cfg["printer_ip"])

    problem = ql_problem(ql_status(ip), expect_label=label_code)
    if problem:
        raise PrinterNotReady(f"Not printed: {problem}")

    qlr = BrotherQLRaster(MODEL)
    qlr.exception_on_warning = True
    instructions = convert(
        qlr=qlr, images=[img], label=label_code, rotate="0",
        threshold=70.0, dither=False, compress=False, red=False,
        dpi_600=False, hq=True, cut=True,
    )
    send(instructions=instructions, printer_identifier=f"tcp://{ip}",
         backend_identifier="network", blocking=True)

    # Post-check: an empty roll, jam or open cover shows up within a second or
    # two of the job. Stop early once we've seen it settle back to READY.
    deadline = time.time() + QL_POSTCHECK_S
    seen_ready_after = False
    time.sleep(1.5)
    while time.time() < deadline:
        st = ql_status(ip)
        problem = ql_problem(st)
        if problem:
            raise PrinterNotReady(f"Print may have failed: {problem}")
        if st and st["device"].lower().startswith("ready"):
            if seen_ready_after:
                break
            seen_ready_after = True
        time.sleep(QL_POSTCHECK_POLL)
    return ip


def notify_print_failed(printer, error, oz=None, source=None):
    """Fire a `label_printer_failed` event in HA so an automation can alert.

    Every caller (M5Dial, Zigbee buttons, voice, designer) goes through here,
    so one automation covers them all. Best-effort: never raises.
    """
    if not SUPERVISOR_TOKEN:
        return
    body = json.dumps({"printer": printer, "error": error, "oz": oz,
                       "source": source}).encode()
    req = urllib.request.Request(
        f"{CORE_API}/events/label_printer_failed", data=body, method="POST",
        headers={"Authorization": f"Bearer {SUPERVISOR_TOKEN}",
                 "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=5).read()
    except Exception as e:
        print(f"Couldn't fire label_printer_failed event: {e}", flush=True)


def ble_disconnect(mac):
    """Drop an orphaned BlueZ link to the printer.

    The B1 accepts exactly ONE BLE connection. When the hass-niimbot
    integration reloads (options change, Core restart, add-on update) the old
    connection can survive at the BlueZ level and keep holding that slot, so the
    new instance can never connect and every print fails instantly with "BLE
    device not available" -- while the printer sits there showing a solid blue
    (connected) LED. Disconnecting the orphan frees it immediately.
    """
    if not mac:
        return "no mac configured"
    try:
        r = subprocess.run(["bluetoothctl", "disconnect", mac],
                           capture_output=True, text=True, timeout=20)
        out = (r.stdout or "").strip().splitlines()
        return out[-1] if out else f"rc={r.returncode}"
    except Exception as e:                      # bluez missing / no dbus access
        return f"disconnect failed: {e}"


class BlueZUnavailable(Exception):
    """bluetoothctl could not reach BlueZ at all (daemon dead, no host_dbus)."""


# Things bluetoothctl says when bluetoothd is not answering on the system bus.
_BLUEZ_DOWN = ("waiting to connect to bluetoothd",
               "failed to connect", "no default controller",
               "connection is closed", "org.bluez was not provided")


def ble_connected(mac):
    """True if BlueZ currently holds a link to `mac`.

    Raises BlueZUnavailable when bluetoothctl cannot reach BlueZ, so callers can
    tell "there is no link" apart from "I could not ask". Collapsing those two
    into False is what let the watchdog keep spawning bluetoothctl every 90 s
    after bluetoothd died on 2026-09-09 -- and every bluetoothctl invocation
    opens a fresh peer on the HOST system bus (this add-on sets host_dbus:true).
    That loop helped exhaust dbus-broker's per-UID pool, which killed bluetoothd
    and systemd-logind and left the host unable to start containers or reboot.
    """
    if not mac:
        return False
    try:
        r = subprocess.run(["bluetoothctl", "info", mac],
                           capture_output=True, text=True, timeout=15)
    except FileNotFoundError as e:
        raise BlueZUnavailable("bluetoothctl not installed") from e
    except subprocess.TimeoutExpired as e:
        # The usual shape when bluetoothd is gone: bluetoothctl blocks on
        # "Waiting to connect to bluetoothd..." until we time it out.
        raise BlueZUnavailable("bluetoothctl timed out (bluetoothd not answering)") from e
    except Exception as e:
        raise BlueZUnavailable(str(e)) from e
    blob = ((r.stdout or "") + (r.stderr or "")).lower()
    if any(s in blob for s in _BLUEZ_DOWN):
        raise BlueZUnavailable("BlueZ not available on the system bus")
    return "Connected: yes" in (r.stdout or "")


# ----------------------------------------------------------------------
# Experimental raw BLE -- auto-shutdown write + fast-heartbeat keep-awake
# ----------------------------------------------------------------------
# The B1's auto-power-off is a firmware setting the hass-niimbot integration can
# READ (GET_INFO key 7) but not WRITE. The Niimbot V4 protocol documents opcode
# 0x27 (SetAutoShutdownTime, value 1-4; on some models 4 = "never") and a 0xDC
# heartbeat meant to be sent every ~2s as a keep-alive. Both need raw GATT access
# to the printer's single BLE slot, so the caller MUST first free it -- disable
# the hass-niimbot integration -- or bleak can't connect. Framing/UUIDs are taken
# verbatim from the integration's own niimprint (packet.py, printer.py).
NIIMBOT_CHAR = "bef8d6c9-9c21-4c9e-b632-bd58c1009f9f"   # write + notify
_keepawake = {"running": False}


def _nb_pkt(cmd, data):
    """NiimbotPacket: 0x55 0x55 cmd len *data checksum 0xAA 0xAA."""
    chk = cmd ^ len(data)
    for b in data:
        chk ^= b
    return bytes((0x55, 0x55, cmd, len(data), *data, chk, 0xAA, 0xAA))


def _nb_parse(raw):
    """(type, list(data)) from a response frame, else None."""
    if len(raw) >= 7 and raw[0] == 0x55 and raw[1] == 0x55 and raw[-2:] == b"\xaa\xaa":
        return raw[2], list(raw[4:4 + raw[3]])
    return None


async def _nb_autoshutdown(mac, set_value):
    """GET_INFO(7) -> [optional SET 0x27 <val>] -> GET_INFO(7). Returns raw hex
    of every notification plus the parsed before/after value."""
    import asyncio
    from bleak import BleakClient
    got = []
    out = {"before": None, "after": None, "steps": []}

    def _nh(_, d):
        got.append(bytes(d))

    async def _q(label, pkt, wait=1.5):
        got.clear()
        await c.write_gatt_char(NIIMBOT_CHAR, pkt, response=True)
        await asyncio.sleep(wait)
        frames = [g.hex() for g in got]
        parsed = [p for p in (_nb_parse(g) for g in got) if p]
        out["steps"].append({label: frames})
        return parsed

    async with BleakClient(mac, timeout=25) as c:
        await c.start_notify(NIIMBOT_CHAR, _nh)
        p = await _q("get_before", _nb_pkt(0x40, b"\x07"))
        # the GET_INFO(7) reply carries the current value in its data field
        for _t, d in p:
            if d:
                out["before"] = d[0] if len(d) == 1 else d
        if set_value is not None:
            await _q("set_0x27", _nb_pkt(0x27, bytes([set_value])))
            p = await _q("get_after", _nb_pkt(0x40, b"\x07"))
            for _t, d in p:
                if d:
                    out["after"] = d[0] if len(d) == 1 else d
        await c.stop_notify(NIIMBOT_CHAR)
    return out


def _nb_keepawake_worker(mac, duration, interval):
    """Hold the BLE link and heartbeat every `interval`s for up to `duration`s.
    If the printer sleeps, the link drops and we record when -- so a full-duration
    hold past the normal auto-off proves fast heartbeat resets the idle timer."""
    import asyncio
    from bleak import BleakClient

    async def run():
        hb = _nb_pkt(0xDC, b"\x01")
        st = _keepawake
        st.update({"running": True, "beats": 0, "notifications": 0,
                   "start": time.time(), "held_s": 0, "dropped_at_s": None,
                   "error": None})

        def _nh(_, d):
            st["notifications"] += 1

        try:
            async with BleakClient(mac, timeout=25) as c:
                await c.start_notify(NIIMBOT_CHAR, _nh)
                end = time.time() + duration
                while time.time() < end and _keepawake.get("running"):
                    if not c.is_connected:
                        st["dropped_at_s"] = round(time.time() - st["start"])
                        break
                    try:
                        await c.write_gatt_char(NIIMBOT_CHAR, hb, response=True)
                        st["beats"] += 1
                    except Exception as e:
                        st["dropped_at_s"] = round(time.time() - st["start"])
                        st["error"] = f"write failed: {e}"
                        break
                    st["held_s"] = round(time.time() - st["start"])
                    await asyncio.sleep(interval)
        except Exception as e:
            st["error"] = str(e)
        finally:
            st["held_s"] = round(time.time() - st["start"])
            st["running"] = False

    asyncio.run(run())


@app.post("/niimbot_autoshutdown")
def niimbot_autoshutdown():
    """Read (and optionally set) the B1's auto-shutdown parameter over raw BLE.
    ?set=1..4 writes opcode 0x27 (4 may mean 'never'). The hass-niimbot
    integration MUST be disabled first, or the single BLE slot is taken."""
    import asyncio
    mac = load_config().get("niimbot_mac")
    if not mac:
        return jsonify(status="error", error="no niimbot_mac"), 400
    sv = request.values.get("set")
    set_value = int(sv) if sv not in (None, "") else None
    if set_value is not None and set_value not in (1, 2, 3, 4):
        return jsonify(status="error", error="set must be 1-4"), 400
    try:
        res = asyncio.run(_nb_autoshutdown(mac, set_value))
        return jsonify(status="ok", mac=mac, set_requested=set_value, **res)
    except Exception as e:
        return jsonify(status="error", error=str(e)), 502


@app.post("/niimbot_keepawake")
def niimbot_keepawake():
    """Start a background fast-heartbeat hold. ?duration=2700&interval=2.
    Integration must be disabled first. Poll /niimbot_keepawake for status."""
    if _keepawake.get("running"):
        return jsonify(status="ok", already_running=True, **_keepawake)
    mac = load_config().get("niimbot_mac")
    if not mac:
        return jsonify(status="error", error="no niimbot_mac"), 400
    duration = int(request.values.get("duration", 2700))
    interval = float(request.values.get("interval", 2))
    threading.Thread(target=_nb_keepawake_worker,
                     args=(mac, duration, interval), daemon=True).start()
    time.sleep(1)
    return jsonify(status="ok", started=True, duration=duration,
                   interval=interval, **_keepawake)


@app.get("/niimbot_keepawake")
def niimbot_keepawake_status():
    return jsonify(status="ok", **_keepawake)


@app.post("/niimbot_keepawake_stop")
def niimbot_keepawake_stop():
    _keepawake["running"] = False
    return jsonify(status="ok", **_keepawake)


def _entity_state(entity_id):
    """Current state string of an entity (None if unavailable)."""
    try:
        return (_core_req(f"/states/{entity_id}") or {}).get("state")
    except Exception:
        return None


def _entity_changed_age(entity_id):
    """Seconds since an entity's state last changed (None if unknown)."""
    try:
        lc = (_core_req(f"/states/{entity_id}") or {}).get("last_changed")
        if not lc:
            return None
        return (datetime.now(timezone.utc)
                - datetime.fromisoformat(lc)).total_seconds()
    except Exception:
        return None


def niimbot_diagnose():
    """Is a stale BlueZ link holding the printer hostage?

    Orphan signature = BlueZ reports a CONNECTED link while the hass-niimbot
    integration reports NOT connected. That is precisely "a link exists that the
    integration isn't using", which is what an orphan is.

    (An earlier version compared the battery sensor's `last_updated` age instead.
    That was wrong: `last_updated` only moves when the *value* changes, so a
    steady battery reading looked permanently stale and the watchdog cut healthy
    links every 90 s. `last_reported` would work but isn't exposed here.)
    """
    cfg = load_config()
    mac = cfg.get("niimbot_mac")
    ent = cfg.get("niimbot_conn_entity") or "binary_sensor.breast_milk_printer_niimbot_connection"
    try:
        connected = ble_connected(mac)
        bluez_ok = True
    except BlueZUnavailable:
        # ble_connected is None, NOT False: we do not know. `orphan` below stays
        # False either way, so we never cut a link on the strength of a failed
        # probe -- but the watchdog can now see the difference and back off.
        connected, bluez_ok = None, False
    ha_conn = _entity_state(ent)
    orphan = bool(connected and ha_conn == "off")
    return {"mac": mac, "ble_connected": connected, "ha_connected": ha_conn,
            "conn_entity": ent, "orphaned": orphan, "bluez_available": bluez_ok}


@app.get("/niimbot_diag")
def niimbot_diag():
    return jsonify(status="ok", **niimbot_diagnose())


def _watchdog():
    """Clear orphaned links proactively so the printer is ready before use.

    Requires the orphan condition on WATCHDOG_STREAK consecutive checks before
    acting, so a momentary blip in the connection sensor can never cause us to
    cut a healthy link (that mistake caused constant connect/disconnect churn).
    """
    streak = 0
    delay = WATCHDOG_INTERVAL
    while True:
        time.sleep(delay)
        try:
            d = niimbot_diagnose()
            if not d.get("bluez_available", True):
                # BlueZ is down and cannot recover on its own. Probing it on a
                # fixed 90 s cycle burns a host D-Bus peer per tick forever, so
                # widen the gap instead (90s -> 3m -> 6m ... capped). One probe
                # per cycle is still enough to notice when BlueZ comes back.
                delay = min(delay * 2, WATCHDOG_BACKOFF_MAX)
                streak = 0
                print(f"[watchdog] BlueZ unavailable - next check in {delay}s",
                      flush=True)
                continue
            if delay != WATCHDOG_INTERVAL:
                print("[watchdog] BlueZ is back - resuming normal interval",
                      flush=True)
                delay = WATCHDOG_INTERVAL
            if not d["orphaned"]:
                streak = 0
                continue
            streak += 1
            if streak < WATCHDOG_STREAK:
                print(f"[watchdog] possible orphan ({streak}/{WATCHDOG_STREAK}) "
                      f"- ble={d['ble_connected']} ha={d['ha_connected']}", flush=True)
                continue
            res = ble_disconnect(d["mac"])
            print(f"[watchdog] orphaned BLE link cleared (ble=connected, "
                  f"ha={d['ha_connected']}): {res}", flush=True)
            streak = 0
        except Exception as e:
            print(f"[watchdog] {e}", flush=True)


# ----------------------------------------------------------------------
# Deferred ("parked") Niimbot print -- see NIIMBOT_PENDING_TTL above
# ----------------------------------------------------------------------

_pending_lock = threading.Lock()
_pending = None          # {"img", "spec", "text", "oz", "created", "attempts"}


def _is_paper_out(e):
    """True if an exception is the printer reporting no paper loaded."""
    s = str(e).lower()
    return "paperout" in s or "paper out" in s or "paper_out" in s


def _park_pending(img, spec, text, oz, reason="unreachable"):
    """Hold a label that couldn't print, replacing any previous one.

    `reason` is "paper_out" (the B1 reported no labels) or "unreachable"
    (asleep / out of range / BLE wedged); it is surfaced on /niimbot_pending so
    a notification can say which.
    """
    global _pending
    with _pending_lock:
        replaced = _pending["text"] if _pending else None
        _pending = {"img": img, "spec": spec, "text": text, "oz": oz,
                    "created": time.time(), "attempts": 1, "reason": reason}
    if reason == "paper_out":
        print(f"[pending] parked '{text}' -- B1 is OUT OF PAPER; will print once "
              f"a roll is loaded (expires in {NIIMBOT_PENDING_TTL // 60} min)",
              flush=True)
    elif replaced:
        print(f"[pending] replaced parked label '{replaced}' with '{text}'", flush=True)
    else:
        print(f"[pending] parked '{text}' -- will print when the B1 reconnects "
              f"(expires in {NIIMBOT_PENDING_TTL // 60} min)", flush=True)


def _pending_snapshot():
    with _pending_lock:
        if not _pending:
            return None
        return {"text": _pending["text"], "oz": _pending["oz"],
                "age_s": int(time.time() - _pending["created"]),
                "attempts": _pending["attempts"],
                "reason": _pending.get("reason", "unreachable")}


def _pending_flusher():
    """Reprint a parked label as soon as the printer is actually reachable.

    Gated on the hass-niimbot connection entity rather than just retrying
    blindly: an unreachable B1 fails fast, so a blind retry loop would just
    churn the log and the BLE stack every few seconds for half an hour.
    """
    global _pending
    last_try = 0.0
    while True:
        time.sleep(NIIMBOT_PENDING_POLL)
        try:
            snap = _pending_snapshot()
            if not snap:
                continue

            if snap["age_s"] > NIIMBOT_PENDING_TTL:
                with _pending_lock:
                    _pending = None
                print(f"[pending] dropped '{snap['text']}' unprinted after "
                      f"{snap['age_s']}s -- printer never came back", flush=True)
                continue

            cfg = load_config()
            ent = (cfg.get("niimbot_conn_entity")
                   or "binary_sensor.breast_milk_printer_niimbot_connection")
            # With keep_connection off the connection sensor flips on->off once
            # per successful 60 s poll and reads "on" for only 1-3 s, so waiting
            # to SEE "on" from a 10 s loop mostly missed it (labels sat parked
            # until they expired). A recent flip means polls are reaching the
            # B1, which is all a print needs -- it opens its own connection.
            age = _entity_changed_age(ent)
            if age is None or age > NIIMBOT_POLL_FRESH:
                continue
            if time.time() - last_try < NIIMBOT_PENDING_RETRY_GAP:
                continue
            last_try = time.time()

            with _pending_lock:
                job = _pending
            if not job:
                continue
            print_niimbot(job["img"], job["spec"])
            with _pending_lock:
                # Only clear if it's still the same job (a newer press wins).
                if _pending is job:
                    _pending = None
            print(f"[pending] printed '{job['text']}' after waiting "
                  f"{snap['age_s']}s", flush=True)
        except Exception as e:
            with _pending_lock:
                if _pending:
                    _pending["attempts"] += 1
            print(f"[pending] retry failed: {e}", flush=True)


@app.get("/niimbot_pending")
def niimbot_pending():
    """Is a label waiting for the printer to wake up?"""
    snap = _pending_snapshot()
    return jsonify(status="ok", pending=bool(snap), ttl_s=NIIMBOT_PENDING_TTL,
                   **(snap or {}))


@app.post("/niimbot_pending_clear")
def niimbot_pending_clear():
    """Bin a parked label (dashboard button) -- e.g. it's no longer wanted."""
    global _pending
    snap = _pending_snapshot()
    with _pending_lock:
        _pending = None
    if snap:
        print(f"[pending] cleared '{snap['text']}' by request", flush=True)
    return jsonify(status="ok", cleared=bool(snap), **(snap or {}))


@app.post("/niimbot_unstick")
def niimbot_unstick():
    """Manually clear a stale BLE link (dashboard button / troubleshooting)."""
    mac = load_config().get("niimbot_mac")
    res = ble_disconnect(mac)
    print(f"Unstick {mac}: {res}", flush=True)
    return jsonify(status="ok", mac=mac, result=res)


def print_niimbot(img, spec, _retry=True):
    """Print a PIL image on the Niimbot B1 via HA's niimbot.print service.

    The whole rendered label is sent as ONE full-canvas `dlimg` element (a
    base64 PNG data-URI), so what prints is pixel-identical to the designer --
    imagespec just blits it. Requires the add-on's SUPERVISOR_TOKEN (granted by
    homeassistant_api) and a configured niimbot_device_id. Returns a label for
    logging; raises RuntimeError on missing config / websocket auth, and
    HAServiceError with HA's own message when the print itself fails.
    """
    cfg = load_config()
    device_id = cfg.get("niimbot_device_id")
    if not device_id:
        raise RuntimeError("No niimbot_device_id set in the add-on options.")
    if not SUPERVISOR_TOKEN:
        raise RuntimeError(
            "Add-on lacks Home Assistant API access (SUPERVISOR_TOKEN missing) "
            "-- set 'homeassistant_api: true' in config.yaml.")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    W, H = img.width, img.height
    data = {
        "width": W,
        "height": H,
        "density": int(spec.get("density", 3)),
        "dither": False,                              # image is already 1-bit
        "payload": [{
            "type": "dlimg", "x": 0, "y": 0, "xsize": W, "ysize": H,
            "mode": "stretch", "dither": False,
            "url": f"data:image/png;base64,{b64}",
        }],
    }
    # BLE connect + print can take several seconds; the service call blocks until
    # the print finishes, so allow a generous timeout.
    try:
        _ws_call_service("niimbot", "print", data, {"device_id": device_id},
                         timeout=60)
    except RuntimeError:
        raise                    # websocket auth / config problem -- not transient
    except Exception as e:
        # Out of labels: a BLE reconnect can't fix that, so don't churn the
        # link -- surface it so the caller parks with a clear "paper_out" reason.
        if _is_paper_out(e):
            print(f"Niimbot print failed: OUT OF PAPER ({e})", flush=True)
            raise
        if not _retry:
            raise
        if "could not find printer" in str(e).lower():
            # HA hasn't heard it advertise: asleep or out of range. There is
            # no link to clear; one quick retry in case an advert was just late.
            note = "printer not advertising (asleep / out of range)"
        else:
            # Possibly an orphaned BlueZ link holding the printer's only
            # connection slot: clear it and try once more, so this self-heals
            # instead of needing a human with an SSH session.
            note = f"cleared BLE link: {ble_disconnect(cfg.get('niimbot_mac'))}"
        print(f"Print failed ({e}); {note}; retrying", flush=True)
        time.sleep(3)
        return print_niimbot(img, spec, _retry=False)
    return f"Niimbot B1 ({device_id[:8]}…)"


# ----------------------------------------------------------------------
# Toddler sticker button: random truck/animal sticker on the Brother.
# A toddler will press it forty times in a row, so presses inside the
# cooldown are acknowledged (HTTP 429, no alert) but don't print.
# ----------------------------------------------------------------------

STICKER_COOLDOWN_S = 30
_sticker_lock = threading.Lock()
_sticker_last = 0.0


@app.post("/sticker")
def do_sticker():
    global _sticker_last
    cooldown = request.values.get("cooldown", type=float)
    cooldown = STICKER_COOLDOWN_S if cooldown is None else max(0.0, cooldown)
    with _sticker_lock:
        wait = _sticker_last + cooldown - time.time()
        if wait > 0:
            return jsonify(status="cooldown", retry_in_s=round(wait, 1)), 429
        _sticker_last = time.time()
    try:
        img, key, caption = sticker_render.build_sticker(request.values.get("key"))
        dest = print_image(img, load_config()["label"])
    except PrinterNotReady as e:
        with _sticker_lock:
            _sticker_last = 0.0          # didn't print: let the next press try
        print(f"Sticker: {e}", flush=True)
        notify_print_failed("brother", str(e), None, "sticker button")
        return jsonify(status="error", error=str(e)), 409
    except Exception as e:
        with _sticker_lock:
            _sticker_last = 0.0
        print(f"Sticker failed: {e}", flush=True)
        notify_print_failed("brother", str(e), None, "sticker button")
        return jsonify(status="error", error=str(e)), 503
    print(f"Sticker '{caption}' ({key}) to {dest}", flush=True)
    return jsonify(status="ok", sticker=key, caption=caption, printer_ip=dest)


@app.get("/stickers")
def list_stickers():
    return jsonify(sticker_render.catalog())


@app.post("/print")
def do_print():
    now = datetime.now()
    oz = _parse_oz()
    # ?printer=niimbot prints the compact B1 milk label via HA's niimbot.print;
    # default (Brother) prints the full 62mm fridge label as before.
    printer = request.values.get("printer", "brother")
    try:
        if printer == "niimbot":
            img, header_text = build_niimbot_milk_label(now, oz)
            spec = {"density": 3}
            try:
                dest = print_niimbot(img, spec)
            except RuntimeError:
                raise            # misconfiguration -- parking would never succeed
            except Exception as e:
                # Out of paper, asleep, or out of range. Keep the label (rendered
                # NOW, so it carries the time you actually pressed the button) and
                # print it when the B1 can -- surfacing why it is waiting.
                reason = "paper_out" if _is_paper_out(e) else "unreachable"
                _park_pending(img, spec, header_text, oz, reason=reason)
                return jsonify(status="pending", printed=header_text, oz=oz,
                               printer=printer, reason=reason, detail=str(e),
                               ttl_s=NIIMBOT_PENDING_TTL), 202
        elif request.values.get("type") == "food":
            img, header_text = build_food_label(now)
            dest = print_image(img, load_config()["label"])
        else:
            img, header_text = build_label_image(now, oz)
            dest = print_image(img, load_config()["label"])
    except PrinterNotReady as e:
        print(f"Brother QL: {e}", flush=True)
        notify_print_failed(printer, str(e), oz, request.remote_addr)
        return jsonify(status="error", error=str(e)), 409
    except RuntimeError as e:
        print(f"Print failed: {e}", flush=True)
        notify_print_failed(printer, str(e), oz, request.remote_addr)
        return jsonify(status="error", error=str(e)), 503
    except Exception as e:
        print(f"Print failed: {e}", flush=True)
        notify_print_failed(printer, str(e), oz, request.remote_addr)
        return jsonify(status="error", error=str(e)), 502

    print(f"Printed '{header_text}'{f' ({oz:.1f} oz)' if oz is not None else ''} "
          f"to {dest} [{printer}]", flush=True)
    return jsonify(status="ok", printed=header_text, oz=oz, printer=printer, printer_ip=dest)


# ----------------------------------------------------------------------
# Custom-label designer: static UI, fonts, media, preview, print
# ----------------------------------------------------------------------

@app.get("/")
@app.get("/designer")
def designer():
    return send_from_directory(WEB_DIR, "designer.html")


@app.get("/api/printers")
def api_printers():
    return jsonify([{"id": pid, "name": p["name"], "px_per_mm": p["px_per_mm"]}
                    for pid, p in custom_render.PRINTERS.items()])


@app.get("/api/media")
def api_media():
    printer = request.args.get("printer", "brother")
    return jsonify(custom_render.media_table(printer))


@app.get("/api/fonts")
def api_fonts():
    return jsonify(list(custom_render.FONTS.keys()))


@app.get("/fonts.css")
def fonts_css():
    """@font-face rules so the browser renders text with the SAME TTFs as PIL."""
    rules = []
    for family in custom_render.FONTS:
        for style, weight, fstyle in (("regular", "normal", "normal"),
                                      ("bold", "bold", "normal"),
                                      ("italic", "normal", "italic"),
                                      ("bolditalic", "bold", "italic")):
            bold, ital = "bold" in style, "italic" in style
            if custom_render.font_file(family, bold, ital):
                # Relative URL (no leading slash) so it resolves under HA's
                # ingress sub-path as well as on the direct :8099 port.
                rules.append(
                    f"@font-face{{font-family:'{family}';"
                    f"src:url('fonts/{family}/{style}');"
                    f"font-weight:{weight};font-style:{fstyle};font-display:block;}}")
    return Response("\n".join(rules), mimetype="text/css")


@app.get("/fonts/<family>/<style>")
def font_file_route(family, style):
    bold, ital = "bold" in style, "italic" in style
    path = custom_render.font_file(family, bold, ital)
    if not path or not os.path.exists(path):
        return Response("not found", status=404)
    with open(path, "rb") as f:
        return Response(f.read(), mimetype="font/ttf")


def _spec_from_request():
    spec = request.get_json(silent=True)
    if not isinstance(spec, dict):
        raise ValueError("expected a JSON design spec object")
    return spec


@app.post("/preview")
def preview():
    try:
        img = custom_render.render_spec(_spec_from_request())
    except Exception as e:
        return jsonify(status="error", error=str(e)), 400
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(buf.getvalue(), mimetype="image/png")


@app.post("/print_custom")
def print_custom():
    try:
        spec = _spec_from_request()
        img = custom_render.render_spec(spec)
    except Exception as e:
        return jsonify(status="error", error=str(e)), 400

    printer = spec.get("printer", "brother")
    media = spec.get("media", custom_render.DEFAULT_MEDIA.get(printer, "62"))
    copies = max(1, int(spec.get("copies", 1)))
    send_one = (lambda: print_niimbot(img, spec)) if printer == "niimbot" \
        else (lambda: print_image(img, media))

    try:
        dest = send_one()                            # first copy
        for _ in range(copies - 1):
            send_one()
    except PrinterNotReady as e:
        print(f"Brother QL: {e}", flush=True)
        return jsonify(status="error", error=str(e)), 409
    except RuntimeError as e:
        return jsonify(status="error", error=str(e)), 503
    except Exception as e:
        return jsonify(status="error", error=str(e)), 502

    print(f"Printed custom label ({img.width}x{img.height}, {printer}/{media}, "
          f"{copies}x) to {dest}", flush=True)
    return jsonify(status="ok", printer=printer, printer_ip=dest, copies=copies,
                   size=[img.width, img.height])


if __name__ == "__main__":
    # Proactively keep the Niimbot's single BLE slot free, so a button press
    # prints immediately instead of paying for a failure + retry.
    threading.Thread(target=_watchdog, daemon=True).start()
    # Reprint any label that was parked because the B1 was asleep.
    threading.Thread(target=_pending_flusher, daemon=True).start()
    app.run(host="0.0.0.0", port=8099)
