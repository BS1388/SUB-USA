import base64
import html
import ipaddress
import json
import os
import random
import re
import socket
import subprocess
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote, unquote, urlparse

import requests

SUBS_FILE = "subs.txt"
OUT_PLAIN = "USA-Vless-[@BS1388].txt"
OUT_B64 = "USA-Vless-[@BS1388]_b64.txt"
SUB_NAME = "USA-Vless-[@BS1388]"

FETCH_WORKERS = 15
TCP_WORKERS = 300
TCP_CHUNK_SIZE = 500
TCP_TIMEOUT = 1.2
MAX_CONFIGS_PER_ENDPOINT = 3

BATCH_SIZE = 100
HTTP_CONNECT_TIMEOUT = 3.5
HTTP_READ_TIMEOUT = 4.0
PRIMARY_TEST_URL = "https://ipinfo.io/json"

GEMINI_TEST_URL = "https://gemini.google.com/app?hl=en"
GEMINI_READ_TIMEOUT = 5.0
GEMINI_MAX_TOTAL_TIME = 8.0
GEMINI_MAX_BYTES = 1024 * 1024
GEMINI_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
GEMINI_BLOCK_PHRASES = (
    "isn't currently supported",
    "is not currently supported",
    "not available in your country",
    "not supported in your country",
    "not currently available in your country",
    "unavailable in your country",
    "region is not supported",
    "unusual traffic from your computer network",
    "g-recaptcha",
    "/sorry/index",
    "در دسترس نیست",
    "پشتیبانی نمی‌شود",
    "не поддерживается",
    "недоступен",
)

CDN_DOMAINS = ("workers.dev", "pages.dev")
CDN_ORG_KEYWORDS = (
    "cloudflare",
    "as13335",
    "fastly",
    "akamai",
    "cloudfront",
    "gcore",
    "g-core",
    "incapsula",
    "imperva",
    "sucuri",
)
CF_NETS = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "173.245.48.0/20",
        "103.21.244.0/22",
        "103.22.200.0/22",
        "103.31.4.0/22",
        "141.101.64.0/18",
        "108.162.192.0/18",
        "190.93.240.0/20",
        "188.114.96.0/20",
        "197.234.240.0/22",
        "198.41.128.0/17",
        "162.158.0.0/15",
        "104.16.0.0/13",
        "104.24.0.0/14",
        "172.64.0.0/13",
        "131.0.72.0/22",
    )
)

HTML_TAG_RE = re.compile(
    r"</?(?:br|p|div|span|a|pre|code|li|ul|ol|tr|td|th|html|body|head|meta|title)\b[^>]*>",
    re.IGNORECASE,
)
UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
HEX_RE = re.compile(r"^[0-9a-fA-F]{0,16}$")

RU_REMARK_RE = re.compile(
    r"(?:white[\s_-]*list|ru[\s_-]*sni|rusni|russia|🇷🇺|белый|рф|(?<![a-zA-Z])(?:wl|rus)(?![a-zA-Z]))",
    re.IGNORECASE,
)
US_HINT_RE = re.compile(
    r"(?:🇺🇸|(?<![a-zA-Z])(?:usa|us)(?![a-zA-Z])|united[\s_-]*states|america|new[\s_-]*york|dallas|miami|seattle|chicago|ashburn|los[\s_-]*angeles|silicon|california|texas|virginia|atlanta|phoenix|denver)",
    re.IGNORECASE,
)

RU_TLDS = (".ru", ".su", ".рф", ".xn--p1ai")
RU_DOMAINS = (
    "vk.com",
    "vk.me",
    "yandex.com",
    "yandex.net",
    "userapi.com",
    "mycdn.me",
    "kaspersky.com",
)

VALID_NETS = {"tcp", "raw", "ws", "grpc", "httpupgrade", "xhttp", "splithttp"}
VALID_FPS = {
    "",
    "chrome",
    "firefox",
    "safari",
    "ios",
    "android",
    "edge",
    "360",
    "qq",
    "random",
    "randomized",
}
REALITY_GOOD_FPS = {"chrome", "firefox", "safari", "ios", "edge", "qq", "random", "randomized"}
VALID_FLOWS = {"xtls-rprx-vision", "xtls-rprx-vision-udp443"}
VALID_XHTTP_MODES = {"auto", "packet-up", "stream-up", "stream-one"}
VALID_ALPNS = {"h2", "http/1.1", "h3"}


def get_int_env(name: str, default: int, min_val: int, max_val: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        val = int(float(raw))
    except ValueError:
        return default
    return max(min_val, min(max_val, val))


def b64_decode_bytes(s: str) -> bytes:
    s = re.sub(r"\s+", "", s).replace("-", "+").replace("_", "/")
    s += "=" * (-len(s) % 4)
    return base64.b64decode(s)


def rename_vless_remark(uri: str, remark: str) -> str:
    base = uri.split("#", 1)[0]
    return f"{base}#{quote(remark, safe='')}"


def has_insecure_param(query: str) -> bool:
    if not query:
        return False
    for part in query.split("&"):
        if not part or "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = unquote(k).strip().lower()
        v = unquote(v).strip().lower()
        if k in ("allowinsecure", "insecure", "skip-cert-verify") and v in ("1", "true", "yes"):
            return True
    return False


def parse_query_params(query: str) -> dict[str, str]:
    q = {}
    if not query:
        return q
    for part in query.split("&"):
        if not part or "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = unquote(k).strip().lower()
        v = unquote(v).strip()
        if k and v and k not in q:
            q[k] = v
    return q


def load_sub_urls() -> list[str]:
    urls = []
    if os.path.exists(SUBS_FILE):
        with open(SUBS_FILE, "r", encoding="utf-8") as f:
            urls.extend(f.read().splitlines())
    env_urls = os.environ.get("SUB_URLS", "")
    if env_urls:
        urls.extend(env_urls.splitlines())

    cleaned = []
    seen = set()
    for line in urls:
        u = line.strip()
        if not u or u.startswith("#"):
            continue
        if u.lower().startswith("https://"):
            u = "https://" + u[8:]
        elif u.lower().startswith("http://"):
            u = "http://" + u[7:]
        else:
            continue
        if u not in seen:
            seen.add(u)
            cleaned.append(u)
    return cleaned


def extract_vless_uris(text: str) -> list[str]:
    text = HTML_TAG_RE.sub("\n", html.unescape(text))
    found = []
    for line in text.splitlines():
        if "vless://" not in line:
            continue
        parts = re.split(r"(?=vless://)", line)
        for part in parts:
            if not part.startswith("vless://"):
                continue
            part = part.strip()
            if "#" in part:
                base, frag = part.split("#", 1)
                base = base.strip()
                if any(c.isspace() for c in base):
                    base = base.split()[0]
                    frag = ""
                else:
                    frag = re.split(r"[<>\"'`]", frag, 1)[0].strip()
                uri = f"{base}#{frag}" if frag else base
            else:
                uri = re.split(r"[\s<>\"'`]", part, 1)[0]
            uri = uri.rstrip(",;)")
            if uri.startswith("vless://"):
                found.append(uri)
    return found


def fetch_single_sub(url: str) -> list[str]:
    try:
        with requests.Session() as s:
            s.trust_env = False
            r = s.get(url, timeout=15, headers={"User-Agent": "v2rayNG/1.9.10"})
            r.raise_for_status()
            text = r.text.strip()
            if "vless://" not in text:
                try:
                    decoded = b64_decode_bytes(text).decode("utf-8", errors="ignore")
                    if "vless://" in decoded:
                        text = decoded
                    else:
                        return []
                except Exception:
                    return []
            return extract_vless_uris(text)
    except Exception as e:
        print(f"[sub fail] {url}: {e}")
        return []


def fetch_all_uris() -> list[str]:
    urls = load_sub_urls()
    print(f"Fetching {len(urls)} subscriptions...")
    raw_uris = []
    with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as ex:
        futures = [ex.submit(fetch_single_sub, u) for u in urls]
        for fut in as_completed(futures):
            raw_uris.extend(fut.result())
    print(f"Raw VLESS URIs fetched: {len(raw_uris)}")
    return raw_uris


def is_ru_domain(value: str) -> bool:
    if not value:
        return False
    v = value.strip().lower().rstrip(".")
    if any(v.endswith(tld) for tld in RU_TLDS):
        return True
    for d in RU_DOMAINS:
        if v == d or v.endswith("." + d):
            return True
    return False


def is_cdn_domain(value: str) -> bool:
    if not value:
        return False
    v = value.strip().lower().rstrip(".")
    return any(v == d or v.endswith("." + d) for d in CDN_DOMAINS)


def is_cf_ip(ip_obj: ipaddress.IPv4Address) -> bool:
    return any(ip_obj in net for net in CF_NETS)


def is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip())
        return True
    except ValueError:
        return False


def is_invalid_host(host: str) -> bool:
    if not host or any(c.isspace() for c in host) or len(host) > 253:
        return True
    h = host.strip().lower().rstrip(".")
    if not h or h in ("localhost", "0.0.0.0", "::", "::1"):
        return True
    try:
        ip = ipaddress.ip_address(h)
        if ip.version == 6:
            return True
        return (
            is_cf_ip(ip)
            or ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        )
    except ValueError:
        if "." not in h or ".." in h or h.startswith(".") or h.startswith("-"):
            return True
        try:
            encoded = h.encode("idna").decode("ascii")
        except Exception:
            return True
        if len(encoded) > 253:
            return True
        labels = encoded.split(".")
        if any(not lbl or len(lbl) > 63 for lbl in labels):
            return True
        return False


def normalize_reality_pbk(pbk: str) -> str | None:
    if not pbk:
        return None
    try:
        raw = b64_decode_bytes(pbk)
        if len(raw) != 32:
            return None
        return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    except Exception:
        return None


def has_control_chars(s: str) -> bool:
    return any(ord(c) < 32 or ord(c) == 127 for c in s)


def parse_and_filter_vless(uri: str):
    try:
        u = urlparse(uri)
        if u.scheme.lower() != "vless":
            return None
        addr = u.hostname
        port = u.port
        user_id = unquote(u.username or "").strip()
        if not addr or not port or not (1 <= port <= 65535) or not user_id:
            return None
        if is_invalid_host(addr):
            return None
        if not UUID_RE.match(user_id):
            raw_id = user_id.encode("utf-8", errors="ignore")
            if (
                not (1 <= len(raw_id) <= 30)
                or not user_id.isascii()
                or has_control_chars(user_id)
                or any(c.isspace() for c in user_id)
            ):
                return None

        if has_insecure_param(u.query):
            return None

        q = parse_query_params(u.query)
        remark = unquote(u.fragment or "")

        net = q.get("type", "raw").lower()
        if net not in VALID_NETS:
            return None
        if net == "tcp":
            net = "raw"
        elif net == "splithttp":
            net = "xhttp"

        sec = q.get("security", "none").lower()
        if sec not in ("none", "tls", "reality"):
            return None

        sni = q.get("sni", "") or q.get("servername", "")
        host = q.get("host", "")
        path = q.get("path", "/") or "/"
        pbk_raw = q.get("pbk", "")
        sid = q.get("sid", "")
        spx = q.get("spx", "/") or "/"
        fp = q.get("fp", "").lower()
        alpn_raw = q.get("alpn", "")
        flow = q.get("flow", "")
        service_name = q.get("servicename", "") or (path.lstrip("/") if net == "grpc" else "")
        header_type = q.get("headertype", "").lower()
        mode = q.get("mode", "").lower()
        enc = q.get("encryption", "none").strip()

        if any(has_control_chars(x) for x in (sni, host, path, spx, service_name)):
            return None

        if not enc or enc.lower() in ("none", "auto"):
            enc = "none"
        elif not enc.startswith("mlkem768x25519plus."):
            return None

        if sec == "none" and enc == "none":
            return None

        if sec == "tls" and not (sni or host) and is_ip_literal(addr):
            return None

        if RU_REMARK_RE.search(remark):
            return None
        if is_ru_domain(sni) or is_ru_domain(host) or is_ru_domain(addr):
            return None
        if is_cdn_domain(sni) or is_cdn_domain(host) or is_cdn_domain(addr):
            return None

        if net in ("ws", "httpupgrade", "xhttp") and not path.startswith("/"):
            path = "/" + path
        if not spx.startswith("/"):
            spx = "/" + spx

        if fp not in VALID_FPS:
            fp = "chrome" if sec == "reality" else ""

        pbk = ""
        if sec == "reality":
            pbk = normalize_reality_pbk(pbk_raw) or ""
            if not sni or not pbk or not HEX_RE.match(sid) or len(sid) % 2 != 0:
                return None
            if fp not in REALITY_GOOD_FPS:
                fp = "chrome"

        if (
            flow not in VALID_FLOWS
            or net != "raw"
            or sec not in ("tls", "reality")
            or header_type == "http"
        ):
            flow = ""

        alpn_list = [
            a.strip().lower()
            for a in alpn_raw.split(",")
            if a.strip().lower() in VALID_ALPNS
        ]

        settings = {
            "address": addr,
            "port": port,
            "id": user_id,
            "encryption": enc,
        }
        if flow:
            settings["flow"] = flow

        stream = {"network": net, "security": sec}
        if net == "ws":
            ws = {"path": path}
            if host:
                ws["host"] = host
            stream["wsSettings"] = ws
        elif net == "grpc":
            grpc = {"serviceName": service_name}
            if mode == "multi":
                grpc["multiMode"] = True
            stream["grpcSettings"] = grpc
        elif net == "httpupgrade":
            hu = {"path": path}
            if host:
                hu["host"] = host
            stream["httpupgradeSettings"] = hu
        elif net == "xhttp":
            xh = {"path": path}
            if host:
                xh["host"] = host
            if mode in VALID_XHTTP_MODES:
                xh["mode"] = mode
            stream["xhttpSettings"] = xh
        elif net == "raw" and header_type == "http":
            req = {"path": [path]}
            if host:
                req["headers"] = {"Host": [host]}
            stream["rawSettings"] = {"header": {"type": "http", "request": req}}

        if sec == "tls":
            tls = {}
            if sni or host:
                tls["serverName"] = sni or host
            if fp:
                tls["fingerprint"] = fp
            if alpn_list:
                tls["alpn"] = alpn_list
            stream["tlsSettings"] = tls
        elif sec == "reality":
            stream["realitySettings"] = {
                "serverName": sni,
                "fingerprint": fp,
                "password": pbk,
                "shortId": sid,
                "spiderX": spx,
            }

        outbound = {
            "protocol": "vless",
            "settings": settings,
            "streamSettings": stream,
        }

        dedup_key = (
            addr.lower(),
            port,
            user_id.lower(),
            net,
            sec,
            sni.lower(),
            host.lower(),
            path,
            pbk,
            sid.lower(),
            flow,
            service_name,
            header_type,
            mode,
            ",".join(alpn_list),
            enc,
        )

        return {
            "uri": uri,
            "addr": addr,
            "port": port,
            "net": net,
            "outbound": outbound,
            "key": dedup_key,
            "us_hint": bool(US_HINT_RE.search(remark)),
        }
    except Exception:
        return None


def tcp_check_endpoint(endpoint: tuple[str, int]) -> tuple[tuple[str, int], bool]:
    addr, port = endpoint
    try:
        infos = socket.getaddrinfo(addr, port, socket.AF_INET, socket.SOCK_STREAM)
        if not infos:
            return endpoint, False
        target_ip = None
        for info in infos:
            ip_str = info[4][0]
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                is_cf_ip(ip_obj)
                or ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
                or ip_obj.is_unspecified
            ):
                return endpoint, False
            if target_ip is None:
                target_ip = ip_str
        with socket.create_connection((target_ip, port), timeout=TCP_TIMEOUT):
            return endpoint, True
    except Exception:
        return endpoint, False


def filter_tcp_alive(
    items: list[dict], max_tcp_seconds: float, max_alive_configs: int
) -> list[dict]:
    us_hinted = [x for x in items if x["us_hint"]]
    others = [x for x in items if not x["us_hint"]]
    random.shuffle(us_hinted)
    random.shuffle(others)
    ordered = us_hinted + others

    endpoint_groups: dict[tuple[str, int], list[dict]] = {}
    for item in ordered:
        ep = (item["addr"], item["port"])
        grp = endpoint_groups.setdefault(ep, [])
        if len(grp) < MAX_CONFIGS_PER_ENDPOINT:
            grp.append(item)

    ordered_endpoints = list(endpoint_groups.keys())
    print(
        f"Prioritized {len(us_hinted)} US-hinted configs. "
        f"TCP pre-checking from {len(ordered_endpoints)} unique endpoints "
        f"(max {MAX_CONFIGS_PER_ENDPOINT}/ep, budget {int(max_tcp_seconds)}s, cap {max_alive_configs})..."
    )

    alive = []
    alive_eps = 0
    tcp_start = time.monotonic()
    checked = 0

    with ThreadPoolExecutor(max_workers=TCP_WORKERS) as ex:
        for i in range(0, len(ordered_endpoints), TCP_CHUNK_SIZE):
            if len(alive) >= max_alive_configs:
                print(f"Collected {len(alive)} alive configs across {alive_eps} endpoints.")
                break
            if time.monotonic() - tcp_start >= max_tcp_seconds:
                print(
                    f"TCP time budget reached after checking {checked} endpoints "
                    f"({alive_eps} alive)."
                )
                break

            chunk = ordered_endpoints[i : i + TCP_CHUNK_SIZE]
            checked += len(chunk)
            futures = [ex.submit(tcp_check_endpoint, ep) for ep in chunk]
            for fut in as_completed(futures):
                ep, ok = fut.result()
                if ok:
                    alive_eps += 1
                    alive.extend(endpoint_groups[ep])

    alive = alive[:max_alive_configs]
    print(f"Alive candidates ready for Xray: {len(alive)} (from {alive_eps} TCP endpoints)")
    return alive


def wait_batch_ready(ports: list[int], proc: subprocess.Popen, timeout: float = 4.0) -> bool:
    if len(ports) == 1:
        check_ports = [ports[0]]
    else:
        check_ports = [ports[0], ports[len(ports) // 2], ports[-1]]

    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if proc.poll() is not None:
            return False
        ready = True
        for p in check_ports:
            try:
                with socket.create_connection(("127.0.0.1", p), timeout=0.15):
                    pass
            except OSError:
                ready = False
                break
        if ready:
            time.sleep(0.05)
            return True
        time.sleep(0.05)
    return False


def check_gemini_access(s: requests.Session, proxies: dict[str, str]) -> tuple[bool, str, int]:
    headers = {
        "User-Agent": GEMINI_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        t0 = time.monotonic()
        with s.get(
            GEMINI_TEST_URL,
            proxies=proxies,
            headers=headers,
            timeout=(HTTP_CONNECT_TIMEOUT, GEMINI_READ_TIMEOUT),
            allow_redirects=True,
            stream=True,
        ) as r:
            if r.status_code != 200:
                return False, f"gemini_http_{r.status_code}", 0

            final_u = urlparse(r.url)
            final_host = (final_u.hostname or "").lower()
            final_path = (final_u.path or "").lower()

            if "sorry" in final_host or "/sorry" in final_path:
                return False, "gemini_sorry", 0
            if "consent.google" in final_host:
                return False, "gemini_consent", 0
            if final_host != "gemini.google.com":
                return False, "gemini_redirect", 0
            if any(bad in final_path for bad in ("/faq", "/unsupported", "/unavailable", "/error")):
                return False, "gemini_geo_redir", 0

            chunks = []
            total_bytes = 0
            for chunk in r.iter_content(chunk_size=16384):
                if chunk:
                    chunks.append(chunk)
                    total_bytes += len(chunk)
                if total_bytes >= GEMINI_MAX_BYTES:
                    break
                if time.monotonic() - t0 >= GEMINI_MAX_TOTAL_TIME:
                    return False, "gemini_slow", 0

            g_ping = int((time.monotonic() - t0) * 1000)
            raw_html = b"".join(chunks).decode("utf-8", errors="ignore")

        body = (
            html.unescape(raw_html)
            .replace("\\u0027", "'")
            .replace("\\x27", "'")
            .replace("\\'", "'")
            .replace("\u2019", "'")
            .lower()
        )
        if any(phrase in body for phrase in GEMINI_BLOCK_PHRASES):
            return False, "gemini_geo_block", 0

        if "wiz_global_data" not in body or "gemini" not in body:
            return False, "gemini_invalid_page", 0

        return True, "ok", g_ping
    except requests.exceptions.Timeout:
        return False, "gemini_timeout", 0
    except Exception:
        return False, "gemini_err", 0


def probe_port(port: int, uri: str):
    proxy = f"http://127.0.0.1:{port}"
    proxies = {"http": proxy, "https": proxy}
    headers = {"User-Agent": "curl/8.5.0"}
    timeout = (HTTP_CONNECT_TIMEOUT, HTTP_READ_TIMEOUT)
    try:
        with requests.Session() as s:
            s.trust_env = False
            t0 = time.monotonic()
            r = s.get(
                PRIMARY_TEST_URL,
                proxies=proxies,
                headers=headers,
                timeout=timeout,
                allow_redirects=False,
            )
            ping = int((time.monotonic() - t0) * 1000)
            if r.status_code != 200:
                return ("fail", f"http_{r.status_code}", 0, uri)

            try:
                data = r.json()
            except Exception:
                return ("fail", "bad_json", 0, uri)

            if data.get("bogon") is True:
                return ("fail", "bogon", 0, uri)
            if data.get("anycast") is True:
                return ("fail", "anycast_exit", 0, uri)

            loc = str(data.get("country", "")).strip().upper()
            org = str(data.get("org", "")).strip().lower()

            if len(loc) != 2 or not loc.isalpha():
                return ("fail", "bad_loc", 0, uri)
            if loc != "US":
                return ("ok", loc, ping, uri)
            if not org:
                return ("fail", "no_org", 0, uri)
            if any(k in org for k in CDN_ORG_KEYWORDS):
                return ("fail", "cdn_exit", 0, uri)

            ok_gem, gem_reason, g_ping = check_gemini_access(s, proxies)
            if ok_gem:
                return ("ok_us_gemini", "US", g_ping, uri)
            return ("fail_gemini", gem_reason, 0, uri)

    except requests.exceptions.Timeout:
        return ("fail", "timeout", 0, uri)
    except Exception as e:
        return ("fail", type(e).__name__, 0, uri)


def merge_stats(a: dict, b: dict) -> dict:
    a["alive"] += b["alive"]
    a["splits"] += b["splits"]
    a["locs"].update(b["locs"])
    a["fails"].update(b["fails"])
    a["gemini_fails"].update(b["gemini_fails"])
    if not a["xray_err"] and b["xray_err"]:
        a["xray_err"] = b["xray_err"]
    return a


def extract_xray_err(raw_text: str) -> str:
    lines = []
    for line in raw_text.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("Xray ") or s.startswith("A unified platform"):
            continue
        lines.append(s)
    return " | ".join(lines)[:280]


def test_batch(
    batch: list[dict], base_port: int, deadline: float
) -> tuple[list[tuple[int, str]], dict]:
    stats = {
        "alive": 0,
        "locs": Counter(),
        "fails": Counter(),
        "gemini_fails": Counter(),
        "splits": 0,
        "xray_err": "",
    }
    if not batch or time.monotonic() >= deadline:
        return [], stats

    inbounds = []
    outbounds = []
    rules = []
    ports = []

    for i, item in enumerate(batch):
        port = base_port + i
        ports.append(port)
        in_tag = f"in-{i}"
        out_tag = f"out-{i}"
        inbounds.append(
            {
                "tag": in_tag,
                "listen": "127.0.0.1",
                "port": port,
                "protocol": "http",
                "settings": {},
            }
        )
        ob = dict(item["outbound"])
        ob["tag"] = out_tag
        outbounds.append(ob)
        rules.append({"type": "field", "inboundTag": [in_tag], "outboundTag": out_tag})

    cfg = {
        "log": {"loglevel": "error"},
        "inbounds": inbounds,
        "outbounds": outbounds,
        "routing": {"rules": rules},
    }

    cfg_path = None
    proc = None
    out_file = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(cfg, f)
            cfg_path = f.name

        out_file = tempfile.TemporaryFile("w+b")
        proc = subprocess.Popen(
            ["./xray", "run", "-c", cfg_path],
            stdout=out_file,
            stderr=subprocess.STDOUT,
        )

        if not wait_batch_ready(ports, proc):
            proc.kill()
            proc.wait()
            proc = None
            out_file.seek(0)
            raw_out = out_file.read(2000).decode("utf-8", errors="ignore")
            err_line = extract_xray_err(raw_out)
            out_file.close()
            out_file = None
            os.remove(cfg_path)
            cfg_path = None

            stats["splits"] += 1
            if err_line:
                stats["xray_err"] = err_line

            if len(batch) == 1 or time.monotonic() >= deadline:
                stats["fails"]["xray_start_fail"] += len(batch)
                return [], stats

            mid = len(batch) // 2
            left_res, left_st = test_batch(batch[:mid], base_port, deadline)
            right_res, right_st = test_batch(batch[mid:], base_port + mid, deadline)
            merge_stats(stats, left_st)
            merge_stats(stats, right_st)
            return left_res + right_res, stats

        us_found = []
        with ThreadPoolExecutor(max_workers=len(batch)) as ex:
            futures = [
                ex.submit(probe_port, ports[i], batch[i]["uri"]) for i in range(len(batch))
            ]
            for fut in as_completed(futures):
                kind, detail, ping, uri = fut.result()
                if kind == "ok_us_gemini":
                    stats["alive"] += 1
                    stats["locs"]["US"] += 1
                    us_found.append((ping, uri))
                elif kind == "fail_gemini":
                    stats["alive"] += 1
                    stats["locs"]["US"] += 1
                    stats["gemini_fails"][detail] += 1
                elif kind == "ok":
                    stats["alive"] += 1
                    stats["locs"][detail] += 1
                else:
                    stats["fails"][detail] += 1
        return us_found, stats
    finally:
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        if out_file:
            out_file.close()
        if cfg_path and os.path.exists(cfg_path):
            os.remove(cfg_path)


def print_xray_version():
    try:
        res = subprocess.run(["./xray", "version"], capture_output=True, text=True, timeout=5)
        first = (res.stdout or res.stderr).strip().splitlines()[0]
        print(f"Core: {first}")
    except Exception as e:
        print(f"Core version check failed: {e}")


def main():
    start_time = time.monotonic()
    print_xray_version()

    max_minutes = get_int_env("MAX_RUNTIME_MINUTES", default=15, min_val=1, max_val=80)
    target_us = get_int_env("TARGET_US_CONFIGS", default=0, min_val=0, max_val=10000)

    max_runtime_seconds = max_minutes * 60
    deadline = start_time + max_runtime_seconds
    max_tcp_seconds = min(180.0, max(20.0, max_runtime_seconds * 0.25))
    max_alive_configs = max(2000, min(25000, max_minutes * 1000))

    print(
        f"Config -> max_minutes={max_minutes}, "
        f"target_us={'unlimited' if target_us == 0 else target_us}"
    )

    raw_uris = fetch_all_uris()

    seen_keys = set()
    clean_items = []
    for uri in raw_uris:
        parsed = parse_and_filter_vless(uri)
        if not parsed:
            continue
        if parsed["key"] in seen_keys:
            continue
        seen_keys.add(parsed["key"])
        clean_items.append(parsed)

    print(f"Unique valid non-RU VLESS configs: {len(clean_items)}")
    if not clean_items:
        print("No valid configs found, keeping existing output if present.")
        return

    remaining_before_tcp = max(15.0, deadline - time.monotonic() - 25.0)
    alive_items = filter_tcp_alive(
        clean_items,
        max_tcp_seconds=min(max_tcp_seconds, remaining_before_tcp),
        max_alive_configs=max_alive_configs,
    )

    us_results = []
    printed_xray_err = False
    total_batches = (len(alive_items) + BATCH_SIZE - 1) // BATCH_SIZE
    for idx in range(0, len(alive_items), BATCH_SIZE):
        if target_us > 0 and len(us_results) >= target_us:
            print(f"Reached target of {target_us} US+Gemini configs, stopping early.")
            break
        if time.monotonic() >= deadline:
            print(f"Reached {max_minutes}m time budget, stopping early to save results.")
            break
        batch = alive_items[idx : idx + BATCH_SIZE]
        batch_num = idx // BATCH_SIZE + 1
        base_port = 20000 + (batch_num % 10) * 200
        found, st = test_batch(batch, base_port, deadline)
        us_results.extend(found)
        elapsed = int(time.monotonic() - start_time)

        top_locs = " ".join(f"{k}:{v}" for k, v in st["locs"].most_common(4)) or "none"
        top_fails = " ".join(f"{k}:{v}" for k, v in st["fails"].most_common(3)) or "none"
        g_drop_str = ""
        if st["gemini_fails"]:
            top_g = " ".join(f"{k}:{v}" for k, v in st["gemini_fails"].most_common(3))
            g_drop_str = f" | g_drop=[{top_g}]"

        print(
            f"Batch {batch_num}/{total_batches} ({elapsed}s): +{len(found)} US+Gem (total {len(us_results)}) "
            f"| alive={st['alive']} [{top_locs}] | fail=[{top_fails}]{g_drop_str} | splits={st['splits']}"
        )
        if st["xray_err"] and not printed_xray_err:
            print(f"[xray error sample] {st['xray_err']}")
            printed_xray_err = True

    us_results.sort(key=lambda x: x[0])
    final_uris = [
        rename_vless_remark(uri, f"🇺🇸 {SUB_NAME} #{i}")
        for i, (_, uri) in enumerate(us_results, start=1)
    ]
    print(f"Final healthy US+Gemini VLESS configs: {len(final_uris)}")

    if not final_uris:
        if os.path.exists(OUT_PLAIN) and os.path.getsize(OUT_PLAIN) > 0:
            print("Zero healthy US+Gemini configs this run, preserving previous files.")
        else:
            print("Zero healthy US+Gemini configs this run, skipping write.")
        return

    title_b64 = base64.b64encode(SUB_NAME.encode("utf-8")).decode("ascii")
    sub_header = [
        f"#profile-title: base64:{title_b64}",
        "#profile-update-interval: 1",
    ]
    plain_with_header = "\n".join(sub_header + final_uris)
    with open(OUT_PLAIN, "w", encoding="utf-8") as f:
        f.write(plain_with_header)

    raw_uris_only = "\n".join(final_uris)
    with open(OUT_B64, "w", encoding="utf-8") as f:
        f.write(base64.b64encode(raw_uris_only.encode("utf-8")).decode("utf-8"))


if __name__ == "__main__":
    main()
