"""Open the demo on a running site and exercise every section. Usage: python scripts/smoke.py URL"""
import http.cookiejar
import json
import sys
import time
import urllib.request

base = sys.argv[1].rstrip("/")
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def call(path, body=None, method=None):
    start = time.time()
    request = urllib.request.Request(base + path, None if body is None else json.dumps(body).encode(),
                                     {"Content-Type": "application/json"}, method=method)
    with opener.open(request, timeout=300) as response:
        data = response.read()
    print(f"{time.time() - start:6.1f}s  {path}")
    return data if data[:4] == b"%PDF" else json.loads(data) if data[:1] in b"{[" else data


home = call("/")
assert b'href="/login"' in home and b"udyogmitraai@gmail.com" in home
assert call("/site/style.css") and call("/site/assets/logo.svg")
assert b"Udyog Mitra" in call("/login")
call("/api/auth/demo", {}, "POST")
businesses = call("/api/businesses")["businesses"]
samples = call("/api/samples")["samples"]
assert len(samples) == len(businesses) == 5
for sample in samples:
    full = call(f"/api/samples/{sample['id']}")
    files = full["files"]
    mapping = call("/api/analysis/preview", files["financials"])["suggested_mapping"]
    body = {**files["financials"], "mapping": mapping, "options": full["options"]}
    result = call("/api/analysis/run", body)
    assert result["ok"] and result["health"]["score"] > 0, result["errors"]
    view = {"forecasts": result["forecasts"], "cash": result["cash"], "loan": None, "alerts": result["alerts"]}
    assert len(call("/api/tools/schemes", {"analysis": view, "profile": full["profile"]})["items"]) >= 7
    assert call("/api/tools/customers", files["invoices"])["payments"]["open_count"] > 0
    business = next(b["id"] for b in businesses if b["name"] == sample["name"])
    assert call(f"/api/businesses/{business}/transactions", files["transactions"])["duplicates"] >= 2
assert call("/api/tools/report", {**body, "business": sample["name"]})[:4] == b"%PDF"
assert call("/api/tools/convert", {"files": [files["transactions"]]})["kind"] == "converted"
assert call("/api/ai/chat", {"analysis": result, "question": "What is my total revenue?"})["answer"]
assert "items" in call("/api/tools/reminders")
print("All sections work.")
