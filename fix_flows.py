# fix_flows.py — 기존 product_flows.json 정리 (unknown → 사이트명 추정, 키 재정렬)
# 한 번 실행 후 삭제 가능

import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
path = os.path.join(BASE, "product_flows.json")

if not os.path.exists(path):
    print("파일 없음:", path)
    exit()

with open(path, "r", encoding="utf-8") as f:
    flows = json.load(f)

def detect_site_from_urls(urls):
    if not urls:
        return ""
    for u in (urls if isinstance(urls, list) else [urls]):
        u = (u or "").lower()
        if "gmarket" in u or "g-market" in u:
            return "G마켓"
        if "coupang" in u:
            return "쿠팡"
        if "11st" in u or "11street" in u:
            return "11번가"
        if "auction" in u:
            return "옥션"
        if "ssg" in u or "shinsegae" in u:
            return "SSG"
        if "naver" in u and "shopping" in u:
            return "네이버쇼핑"
    return "G마켓"  # 기본값

fixed = {}
for key, val in flows.items():
    site = val.get("site", "")
    product = val.get("product", "")

    if not site or site.lower() in ("unknown", "기타", ""):
        urls = list(val.get("urls", []) or []) + [val.get("start_url", ""), val.get("end_url", "")]
        urls = [u for u in urls if u]
        site = detect_site_from_urls(urls)
        val["site"] = site

    new_key = f"{site}:{product}" if product else key
    if new_key in fixed:
        old_price = fixed[new_key].get("price_info", {})
        new_price = val.get("price_info", {})
        if (old_price.get("total_price", 0) or 0) > 0 and (new_price.get("total_price", 0) or 0) == 0:
            val["price_info"] = old_price
    fixed[new_key] = val

with open(path, "w", encoding="utf-8") as f:
    json.dump(fixed, f, ensure_ascii=False, indent=2)

print("정리 완료:", list(fixed.keys()))
