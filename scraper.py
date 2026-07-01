import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
import re
import os
import sys

BASE_URL = "https://salons.naturals.in"

STATES = [
    "tamil-nadu",
    "karnataka",
    "telangana",
    "kerala",
    "andhra-pradesh",
    "maharashtra",
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

STATE_DISPLAY = {
    "tamil-nadu": "Tamil Nadu",
    "karnataka": "Karnataka",
    "telangana": "Telangana",
    "kerala": "Kerala",
    "andhra-pradesh": "Andhra Pradesh",
    "maharashtra": "Maharashtra",
}


def get_salon_links_from_state(state: str) -> list[str]:
    url = f"{BASE_URL}/location/{state}"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except Exception as e:
        print(f"  [WARN] Could not fetch state page {url}: {e}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    links = []
    for tag in soup.find_all("a", href=True):
        href = tag["href"]
        if "/naturals-salon" in href or "/naturals-beauty" in href or "/naturals-" in href:
            if href.startswith("http"):
                full = href
            else:
                full = BASE_URL + href if href.startswith("/") else BASE_URL + "/" + href
            if full not in links and BASE_URL in full:
                links.append(full)

    # Fallback: look for any internal salon-like links
    if not links:
        for tag in soup.find_all("a", href=True):
            href = tag["href"]
            # salon pages typically end with /Home or contain salon id
            if "/Home" in href or re.search(r"-\d+/", href):
                if href.startswith("http"):
                    full = href
                else:
                    full = BASE_URL + href if href.startswith("/") else BASE_URL + "/" + href
                if full not in links and BASE_URL in full:
                    links.append(full)

    print(f"  Found {len(links)} salon links in {STATE_DISPLAY.get(state, state)}")
    return links


def _extract_text(soup: BeautifulSoup, *selectors) -> str:
    for sel in selectors:
        el = soup.select_one(sel)
        if el:
            return el.get_text(separator=" ", strip=True)
    return ""


def get_salon_details(salon_url: str, state_slug: str) -> dict | None:
    try:
        resp = requests.get(salon_url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except Exception as e:
        print(f"  [SKIP] {salon_url}: {e}")
        return None

    soup = BeautifulSoup(resp.text, "html.parser")
    page_text = soup.get_text(separator="\n")

    # --- Salon name ---
    name = ""
    for sel in ["h1", ".salon-name", ".branch-name", "title"]:
        el = soup.select_one(sel)
        if el:
            candidate = el.get_text(strip=True)
            if "naturals" in candidate.lower() or "salon" in candidate.lower():
                name = candidate
                break
    if not name:
        title_tag = soup.find("title")
        name = title_tag.get_text(strip=True) if title_tag else "Unknown Salon"
    # Clean up name
    name = re.sub(r"\s*[-|].*$", "", name, flags=re.IGNORECASE).strip()

    # --- Rating ---
    rating = None
    rating_text = ""
    # Pattern: "4.8 out of 5" or "Rated 4.8" or just "4.8"
    rating_patterns = [
        r"(\d+\.\d+)\s*out\s*of\s*5",
        r"[Rr]ated?\s*:?\s*(\d+\.\d+)",
        r"[Gg]oogle\s+[Rr]ating\s*:?\s*(\d+\.\d+)",
        r"(\d+\.\d+)\s*/\s*5",
        r"(\d+\.\d+)\s*★",  # star unicode
    ]
    for pat in rating_patterns:
        m = re.search(pat, page_text)
        if m:
            rating_text = m.group(0).strip()
            try:
                rating = float(m.group(1))
                if 1.0 <= rating <= 5.0:
                    break
                else:
                    rating = None
            except ValueError:
                rating = None

    # Also check meta tags / schema
    if rating is None:
        for meta in soup.find_all("meta"):
            content = meta.get("content", "")
            if re.match(r"^[1-5](\.\d+)?$", content):
                try:
                    candidate = float(content)
                    if 1.0 <= candidate <= 5.0:
                        rating = candidate
                        rating_text = content
                        break
                except ValueError:
                    pass

    # JSON-LD schema
    if rating is None:
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                import json
                data = json.loads(script.string or "")
                if isinstance(data, dict):
                    agg = data.get("aggregateRating", {})
                    rv = agg.get("ratingValue") or data.get("ratingValue")
                    if rv:
                        rating = float(rv)
                        rating_text = f"{rating} out of 5"
                        break
                elif isinstance(data, list):
                    for item in data:
                        agg = item.get("aggregateRating", {})
                        rv = agg.get("ratingValue") or item.get("ratingValue")
                        if rv:
                            rating = float(rv)
                            rating_text = f"{rating} out of 5"
                            break
            except Exception:
                pass

    if rating is None:
        return None  # skip salons with no rating data

    # --- Address ---
    address = ""
    for sel in [
        "[itemprop='address']",
        ".address",
        ".salon-address",
        ".branch-address",
        "[class*='address']",
    ]:
        el = soup.select_one(sel)
        if el:
            address = el.get_text(separator=", ", strip=True)
            break
    if not address:
        m = re.search(r"(?:Address|Location)\s*:?\s*([^\n]{10,120})", page_text)
        if m:
            address = m.group(1).strip()

    # --- Phone ---
    phone = ""
    for sel in ["[itemprop='telephone']", ".phone", ".contact", "[class*='phone']", "[class*='mobile']"]:
        el = soup.select_one(sel)
        if el:
            phone = el.get_text(strip=True)
            break
    if not phone:
        m = re.search(r"(?:\+91[\s-]?)?[6-9]\d{9}", page_text)
        if m:
            phone = m.group(0).strip()

    # --- City & State ---
    state_display = STATE_DISPLAY.get(state_slug, state_slug.replace("-", " ").title())
    city = ""

    # Try to extract city from address or URL
    url_parts = salon_url.rstrip("/").split("/")
    for part in url_parts:
        if "naturals-salon" in part or "naturals-beauty" in part:
            # URL pattern: naturals-salon-beauty-salons-{area}-{city}-{id}
            slug_parts = part.replace("naturals-salon-beauty-salons-", "").split("-")
            if len(slug_parts) >= 2:
                city = slug_parts[-1].replace("-", " ").title()
                area_parts = slug_parts[:-1]
                # remove trailing digits
                area_parts = [p for p in area_parts if not p.isdigit()]
                area = " ".join(area_parts).title()
            break

    # City from address as fallback
    if not city and address:
        parts = [p.strip() for p in address.split(",")]
        if len(parts) >= 2:
            city = parts[-2].strip()

    area = area if "area" in dir() else ""

    return {
        "salon_name": name,
        "area": area,
        "city": city,
        "state": state_display,
        "address": address,
        "phone": phone,
        "rating": rating,
        "rating_text": rating_text,
        "url": salon_url,
    }


def classify_status(rating: float) -> str:
    if rating >= 4.0:
        return "Good"
    elif rating >= 3.0:
        return "Monitor"
    else:
        return "Critical"


def classify_action(status: str) -> str:
    if status == "Critical":
        return "🚨 Immediate action"
    elif status == "Monitor":
        return "⚠️ Keep watching"
    else:
        return "✅ No action needed"


def rating_band(rating: float) -> str:
    band = int(rating)
    band = max(1, min(5, band))
    return f"{band}★"


def scrape_all() -> list[dict]:
    all_salons = []
    total_scraped = 0

    for state in STATES:
        print(f"\n[STATE] Scraping {STATE_DISPLAY.get(state, state)}...")
        links = get_salon_links_from_state(state)
        time.sleep(1)

        for i, link in enumerate(links):
            details = get_salon_details(link, state)
            if details:
                all_salons.append(details)
                total_scraped += 1

            if total_scraped > 0 and total_scraped % 10 == 0:
                print(f"  Scraped {total_scraped} salons so far...")

            time.sleep(0.5)

    return all_salons


def main():
    output_file = "naturals_salons.csv"

    if os.path.exists(output_file):
        answer = input(f"'{output_file}' already exists. Rescrape? (y/n): ").strip().lower()
        if answer != "y":
            print("Exiting without rescraping.")
            sys.exit(0)

    print("=" * 60)
    print("Naturals Salon Scraper")
    print("Target: https://salons.naturals.in")
    print("=" * 60)

    salons = scrape_all()

    if not salons:
        print("\n[ERROR] No salons scraped. The site structure may have changed.")
        sys.exit(1)

    df = pd.DataFrame(salons)

    # Drop duplicates
    df = df.drop_duplicates(subset=["url"])

    # Computed columns
    df["status"] = df["rating"].apply(classify_status)
    df["action"] = df["status"].apply(classify_action)
    df["rating_band"] = df["rating"].apply(rating_band)

    # Ensure correct column order
    cols = ["salon_name", "area", "city", "state", "address", "phone",
            "rating", "rating_text", "status", "action", "rating_band", "url"]
    df = df[[c for c in cols if c in df.columns]]

    df.to_csv(output_file, index=False)
    print(f"\nDone! Scraped {len(df)} salons. Saved to {output_file}")
    print(f"  Good (≥4.0):     {len(df[df['status']=='Good'])}")
    print(f"  Monitor (3-4):   {len(df[df['status']=='Monitor'])}")
    print(f"  Critical (<3.0): {len(df[df['status']=='Critical'])}")


if __name__ == "__main__":
    main()
