import os
import json
import time
import requests
from pathlib import Path
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

KEY = unquote(os.environ["DATA_GO_KR_API_KEY"].strip())
URL = "https://apis.data.go.kr/B552845/katOrigin/trades"
MARKET = "370101"
KST = timezone(timedelta(hours=9))
now = datetime.now(KST)

def fetch(day):
    rows = []
    for page in range(1, 501):
        params = {
            "serviceKey": KEY,
            "returnType": "JSON",
            "pageNo": page,
            "numOfRows": 500,
            "cond[whsl_mrkt_cd::EQ]": MARKET,
            "cond[trd_clcln_ymd::EQ]": day
        }
        try:
            r = requests.get(URL, params=params, timeout=45)
            if r.status_code != 200:
                raise RuntimeError("HTTP " + str(r.status_code))
            obj = r.json()
        except requests.RequestException:
            raise RuntimeError("API connection failed") from None
        except ValueError:
            raise RuntimeError("Invalid JSON") from None

        root = obj.get("response", obj)
        code = str(root.get("header", {}).get("resultCode", ""))
        if code not in ("00", "0", "0000", "200"):
            raise RuntimeError("API response error")

        body = root["body"]
        total = int(body["totalCount"])
        items = body.get("items") or []
        if isinstance(items, dict):
            items = items.get("item", [])
        if isinstance(items, dict):
            items = [items]
        if not isinstance(items, list):
            raise RuntimeError("Invalid items")

        for item in items:
            if str(item.get("whsl_mrkt_cd")) != MARKET:
                raise RuntimeError("Market mismatch")
            if "포항" not in str(item.get("whsl_mrkt_nm", "")):
                raise RuntimeError("Market name mismatch")
            if str(item.get("trd_clcln_ymd", ""))[:10] != day:
                raise RuntimeError("Date mismatch")

        rows.extend(items)
        if len(rows) == total:
            return rows
        if not items or len(rows) > total:
            raise RuntimeError("Incomplete data")
        time.sleep(0.2)

    raise RuntimeError("Page limit exceeded")

out = Path("data")
out.mkdir(exist_ok=True)
status = []

for offset in range(7):
    day = (now.date() - timedelta(days=offset)).isoformat()
    try:
        rows = fetch(day)
        path = out / (day + ".json")
        if rows or not path.exists():
            path.write_text(
                json.dumps(rows, ensure_ascii=False),
                encoding="utf-8"
            )
        status.append({
            "date": day,
            "count": len(rows),
            "status": "수집 성공" if rows else "조회 결과 0건"
        })
        print(day, len(rows))
    except Exception:
        status.append({
            "date": day,
            "count": None,
            "status": "조회 실패"
        })
        print(day, "FAILED")

(out / "status.json").write_text(
    json.dumps({
        "updated": now.isoformat(),
        "market": "포항",
        "results": status
    }, ensure_ascii=False, indent=2),
    encoding="utf-8"
)
if all(s["count"] is None for s in status):
    raise SystemExit("All requests failed")
