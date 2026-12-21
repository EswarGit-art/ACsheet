import json
from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parents[2]
ASSET_ROOT = ROOT / "customer-frontend" / "public" / "assets" / "products"
REGISTER = ROOT / "PRODUCT_IMAGE_SOURCES.md"

SEARCHES = {
    "colour-coated": ["colour coated steel roofing sheet", "corrugated metal roofing sheet"],
    "tata-profile": ["corrugated steel profile roof", "metal roofing profile"],
    "indian-tile": ["tile profile metal roofing", "metal roofing tile profile"],
    "linear-profile": ["linear metal roofing panel", "standing seam roofing panel"],
    "upvc": ["UPVC roofing sheet", "PVC corrugated roof sheet"],
    "ms-pipe": ["steel pipe construction", "metal pipe industrial"],
    "puf": ["PUF sandwich roofing panel", "sandwich panel roof"],
    "polycarbonate": ["polycarbonate roofing sheet", "transparent corrugated roof"],
    "ventilator": ["industrial roof ventilator", "roof turbine ventilator"],
    "screws": ["roofing screws", "metal roofing fasteners"],
}

ALLOWED_LICENSES = {
    "Public domain",
    "CC0",
    "Creative Commons Attribution 4.0",
    "Creative Commons Attribution-Share Alike 4.0",
}


def search_commons(query: str) -> list[dict]:
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": 6,
        "gsrlimit": 8,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "format": "json",
        "origin": "*",
    }
    response = httpx.get(
        "https://commons.wikimedia.org/w/api.php",
        params=params,
        timeout=30,
        headers={
            "User-Agent": "ROOFVERSE-AI/1.0 (visual asset research)"
        },
    )
    response.raise_for_status()
    return list(response.json().get("query", {}).get("pages", {}).values())


def safe_license(metadata: dict) -> tuple[str, str]:
    license_name = metadata.get("LicenseShortName", {}).get("value", "")
    usage = metadata.get("UsageTerms", {}).get("value", "")
    if "Public domain" in license_name:
        return "Public domain", usage
    if "CC0" in license_name:
        return "CC0", usage
    if "CC BY-SA 4.0" in license_name:
        return "Creative Commons Attribution-Share Alike 4.0", usage
    if "CC BY 4.0" in license_name:
        return "Creative Commons Attribution 4.0", usage
    return "", usage


def download_asset(category: str, query: str, target: Path) -> dict | None:
    for page in search_commons(query):
        image_info = page.get("imageinfo", [{}])[0]
        metadata = image_info.get("extmetadata", {})
        license_name, usage = safe_license(metadata)
        if not license_name:
            continue
        source_url = image_info.get("descriptionurl") or image_info.get("url")
        download_url = image_info.get("url")
        if not source_url or not download_url:
            continue
        try:
            image_response = httpx.get(download_url, timeout=60, follow_redirects=True)
            image_response.raise_for_status()
            content_type = image_response.headers.get("content-type", "")
            if not content_type.startswith("image/"):
                continue
            target.write_bytes(image_response.content)
        except Exception:
            continue
        return {
            "category": category,
            "title": page.get("title", ""),
            "source_url": source_url,
            "download_url": download_url,
            "owner": metadata.get("Artist", {}).get("value", "Wikimedia Commons contributor"),
            "license": license_name,
            "usage": usage,
            "attribution": metadata.get("Attribution", {}).get("value", ""),
            "local_path": str(target.relative_to(ROOT)).replace("\\", "/"),
            "status": "Illustrative reference - not OMKARA-approved product photography",
        }
    return None


def main() -> int:
    records: list[dict] = []
    for category, queries in SEARCHES.items():
        directory = ASSET_ROOT / category
        directory.mkdir(parents=True, exist_ok=True)
        for index, query in enumerate(queries[:2], start=1):
            target = directory / f"{category}-{index}.jpg"
            record = download_asset(category, query, target)
            if record:
                records.append(record)

    lines = [
        "# ROOFVERSE AI - Product Image Sources",
        "",
        "All downloaded images are illustrative temporary references. They must not be",
        "presented as OMKARA-owned photographs or verified OMKARA stock.",
        "",
    ]
    for record in records:
        lines.extend([
            f"## {record['category']}",
            "",
            f"- Title: {record['title']}",
            f"- Local asset: `{record['local_path']}`",
            f"- Source: {record['source_url']}",
            f"- Download URL: {record['download_url']}",
            f"- Source owner: {record['owner']}",
            f"- License: {record['license']}",
            f"- Attribution: {record['attribution'] or 'Required by source license; verify before publication'}",
            f"- Status: {record['status']}",
            "",
        ])

    REGISTER.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"downloaded": len(records), "register": str(REGISTER)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
