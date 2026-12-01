#!/usr/bin/env python3
"""One-off PSA Public API probe: is the saved token accepted today? Prints HTTP status and response shape only.
Never prints the token, and downloads no images."""
import json, os, urllib.request, urllib.error, urllib.parse
T = os.environ.get("PSA_TOKEN", "")
CERT = "47178561"   # the example cert number used in public API docs
print("token present:", bool(T))
def shape(v, d=0):
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}: {shape(x, d + 1)}" for k, x in list(v.items())[:40]) + "}"
    if isinstance(v, list):
        return f"[{len(v)} x " + (shape(v[0], d + 1) if v else "empty") + "]"
    if isinstance(v, str) and v.startswith("http"):
        u = urllib.parse.urlparse(v)
        return f"url({u.netloc}, ...{u.path[-5:]})"
    return type(v).__name__
def call(label, path):
    req = urllib.request.Request("https://api.psacard.com/publicapi" + path,
                                 headers={"Authorization": "Bearer " + T, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            body = r.read().decode("utf-8", "replace")
            try: print(label, r.status, shape(json.loads(body)))
            except Exception: print(label, r.status, "non-JSON body,", len(body), "chars")
    except urllib.error.HTTPError as e:
        body = e.read()[:300].decode("utf-8", "replace")
        if T: body = body.replace(T, "<token>")
        print(label, "HTTP", e.code, body)
    except Exception as e:
        print(label, "error", type(e).__name__)
if T:
    call("cert lookup:", f"/cert/GetByCertNumber/{CERT}")
    call("cert images:", f"/cert/GetImagesByCertNumber/{CERT}")
