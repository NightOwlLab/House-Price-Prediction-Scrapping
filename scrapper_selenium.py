import argparse
import json
import os
import re
import time
import pandas as pd
from datetime import datetime

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from bs4 import BeautifulSoup


REGION_URLS = {
    "bali": "https://www.rumah123.com/jual/bali/rumah/?certificates%5B%5D=1&sort=posted-desc&view=list&page={page}",
    "jabodetabek": "https://www.rumah123.com/jual/rumah/?certificates%5B%5D=1&place%5B%5D=&place%5B%5D=&placeId%5B%5D=7758d897-d428-44c3-a502-396006bd0231&placeId%5B%5D=9a311282-9c14-45e3-80ff-1b959ebbd09a&sort=posted-desc&view=list&page={page}",
    "bandung": "https://www.rumah123.com/jual/bandung/rumah/?certificates%5B%5D=1&sort=posted-desc&view=list&page={page}",
    "surabaya": "https://www.rumah123.com/jual/surabaya/rumah/?certificates%5B%5D=1&sort=posted-desc&view=list&page={page}",
    "yogyakarta": "https://www.rumah123.com/jual/yogyakarta/rumah/?certificates%5B%5D=1&sort=posted-desc&view=list&page={page}",
}


def create_driver():
    options = Options()
    options.add_argument('--headless')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--disable-gpu')
    options.add_argument('--window-size=1920,1080')
    options.add_argument(
        '--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/120.0.0.0 Safari/537.36'
    )
    driver = webdriver.Chrome(options=options)
    return driver


def parse_listing_from_jsonld(soup):
    listings = {}
    scripts = soup.find_all("script", type="application/ld+json")
    for script in scripts:
        try:
            data = json.loads(script.string)
            if isinstance(data, list):
                for item in data:
                    if item.get("@type") == "SingleFamilyResidence":
                        url = item.get("url", "")
                        listings[url] = {
                            "name": item.get("name"),
                            "bed": item.get("numberOfBedrooms"),
                            "bath": item.get("numberOfBathroomsTotal"),
                            "location": item.get("address", {}).get("addressLocality"),
                            "lb_raw": item.get("floorSize", {}).get("value"),
                        }
            elif isinstance(data, dict) and data.get("@type") == "SingleFamilyResidence":
                url = data.get("url", "")
                listings[url] = {
                    "name": data.get("name"),
                    "bed": data.get("numberOfBedrooms"),
                    "bath": data.get("numberOfBathroomsTotal"),
                    "location": data.get("address", {}).get("addressLocality"),
                    "lb_raw": data.get("floorSize", {}).get("value"),
                }
        except (json.JSONDecodeError, TypeError):
            continue
    return listings


def parse_listings_from_dom(soup, jsonld_data=None):
    results = []

    jsonld = jsonld_data or parse_listing_from_jsonld(soup)

    cards = soup.find_all("div", attrs={"data-test-id": re.compile(r"^srp-listing-card-")})

    if not cards:
        print("  WARNING: Tidak menemukan card dengan data-test-id, fallback ke link /properti/")
        cards = []
        property_links = soup.find_all("a", href=re.compile(r"/properti/"))
        seen = set()
        for link in property_links:
            href = link.get("href", "")
            if href in seen:
                continue
            text = link.get_text(strip=True)
            if text and len(text) > 10:
                seen.add(href)
                container = link.parent
                for _ in range(15):
                    if container is None or container.name == 'body':
                        break
                    test_id = container.get("data-test-id", "")
                    if test_id.startswith("srp-listing-card"):
                        break
                    full_text = container.get_text()
                    if "Rp" in full_text and ("LT" in full_text or "LB" in full_text):
                        break
                    container = container.parent
                if container and container.name != 'body':
                    cards.append(container)

    for card in cards:
        try:
            title_link = card.find("a", href=re.compile(r"/properti/"))
            if not title_link:
                continue

            h2 = title_link.find("h2")
            name = h2.get_text(strip=True) if h2 else title_link.get_text(strip=True)
            if not name or len(name) < 5:
                continue

            href = title_link.get("href", "")
            full_url = "https://www.rumah123.com" + href if href.startswith("/") else href

            jd = jsonld.get(full_url, {})

            price = None
            price_el = card.find("span", attrs={"data-testid": "ldp-text-price"})
            if price_el:
                price = price_el.get_text(strip=True)
            else:
                for el in card.find_all("span"):
                    t = el.get_text(strip=True)
                    if t.startswith("Rp") and ("Juta" in t or "Miliar" in t or "Triliun" in t):
                        if "Tenor" not in t:
                            price = t
                            break

            location = None
            loc_candidates = card.find_all("p")
            for p in loc_candidates:
                classes = p.get("class", [])
                text = p.get_text(strip=True)
                if ("text-greyText" in classes and "text-sm" in classes) or \
                   ("text-greyText" in classes and "," in text):
                    if "," in text and 5 < len(text) < 80:
                        if not any(x in text for x in ["Rp", "LT", "LB", "Tenor", "m²"]):
                            location = text
                            break
            if not location:
                for p in loc_candidates:
                    text = p.get_text(strip=True)
                    if "," in text and 5 < len(text) < 80:
                        if not any(x in text for x in ["Rp", "LT", "LB", "Tenor", "m²", "Diperbarui"]):
                            location = text
                            break
            if not location:
                location = jd.get("location")

            lt = None
            lb = None
            for span in card.find_all("span"):
                span_text = span.get_text(strip=True)
                inner = span.find("span", class_="text-greyText")
                if inner:
                    inner_text = inner.get_text(strip=True)
                    full_text = span.get_text(strip=True)
                    if inner_text.startswith("LT") and not lt:
                        lt_match = re.search(r'(\d+)\s*m²', full_text)
                        if lt_match:
                            lt = lt_match.group(1) + " m²"
                    elif inner_text.startswith("LB") and not lb:
                        lb_match = re.search(r'(\d+)\s*m²', full_text)
                        if lb_match:
                            lb = lb_match.group(1) + " m²"
                if not lt:
                    lt_match = re.search(r'LT\s*:?\s*(\d+)\s*m²', span_text)
                    if lt_match:
                        lt = lt_match.group(1) + " m²"
                if not lb:
                    lb_match = re.search(r'LB\s*:?\s*(\d+)\s*m²', span_text)
                    if lb_match:
                        lb = lb_match.group(1) + " m²"

            if not lb and jd.get("lb_raw"):
                lb = f"{jd['lb_raw']} m²"

            bed = jd.get("bed", 0)
            bath = jd.get("bath", 0)
            carport = 0

            spec_div = card.find("div", class_=re.compile(r"bg-lightBlue"))
            if spec_div:
                numeric_spans = []
                for span in spec_div.find_all("span"):
                    t = span.get_text(strip=True)
                    if re.match(r'^\d+(\s*\+\s*\d+)?$', t) and len(t) <= 7:
                        numeric_spans.append(t)
                if len(numeric_spans) >= 1 and not bed:
                    bed = numeric_spans[0]
                if len(numeric_spans) >= 2 and not bath:
                    bath = numeric_spans[1]
                if len(numeric_spans) >= 3:
                    carport = numeric_spans[2]
                elif len(numeric_spans) >= 1 and bed:
                    if len(numeric_spans) >= 3:
                        carport = numeric_spans[2]
            else:
                numeric_spans = []
                for span in card.find_all("span"):
                    t = span.get_text(strip=True)
                    if re.match(r'^\d+(\s*\+\s*\d+)?$', t) and len(t) <= 7:
                        numeric_spans.append(t)
                if not bed and len(numeric_spans) >= 1:
                    bed = numeric_spans[0]
                if not bath and len(numeric_spans) >= 2:
                    bath = numeric_spans[1]
                if len(numeric_spans) >= 3:
                    carport = numeric_spans[2]

            tags = []
            quick_labels = card.find_all("a", attrs={"data-test-id": re.compile(r"^srp-listing-quick-label")})
            for ql in quick_labels:
                tag_text = ql.get_text(strip=True)
                if tag_text and tag_text not in tags:
                    tags.append(tag_text)

            tag_keywords = {
                "Rumah", "Premier", "Baru Dibangun", "Baru Renov", "Siap Huni",
                "Full Furnished", "Bebas Banjir", "Bisa Nego", "KPR", "Hot Deals",
                "Featured", "Lelang", "ASET BANK", "AYDA", "Over Kredit",
                "Subsidi", "Syariah", "NJOP", "Non-Lelang", "DP 0%",
                "Clean & Clear", "KPR Express", "Komplek Perumahan",
                "Dekat Akses Transportasi", "Dekat Pusat Perbelanjaan",
                "Dekat Fasilitas Kesehatan", "Dekat Sekolah",
                "Dekat Tempat Ibadah", "Dekat Tempat Wisata", "Dekat Landmark",
            }
            for el in card.find_all(["div", "span"]):
                t = el.get_text(strip=True)
                if t in tag_keywords and t not in tags:
                    tags.append(t)

            tags_str = ", ".join(tags) if tags else ""

            results.append({
                "name": name,
                "location": location,
                "price": price,
                "bed": bed,
                "bath": bath,
                "carport": carport,
                "lt": lt,
                "lb": lb,
                "tags": tags_str,
            })

        except Exception as e:
            print(f"  WARNING: Gagal parse listing: {e}")
            continue

    return results


def scrape_page(driver, url):
    driver.get(url)

    try:
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, 'div[data-test-id^="srp-listing-card"]'))
        )
        time.sleep(2)
    except Exception:
        try:
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, 'a[href*="/properti/"]'))
            )
            time.sleep(2)
        except Exception:
            print("  WARNING: Timeout menunggu listing muncul")
            return []

    soup = BeautifulSoup(driver.page_source, "html.parser")

    jsonld_data = parse_listing_from_jsonld(soup)

    listings = parse_listings_from_dom(soup, jsonld_data)

    return listings


def run_scrapper(loc, total_pages, start_page, delay, output_dir):
    if loc not in REGION_URLS:
        print(f"ERROR: Wilayah '{loc}' tidak dikenal. Pilihan: {list(REGION_URLS.keys())}")
        return

    timestamp = datetime.now().strftime("%d_%m_%Y_%H_%M_%S")
    filename = f"house_pricing_{loc}_rumah123_{timestamp}.csv"
    filepath = os.path.join(output_dir, filename)
    os.makedirs(output_dir, exist_ok=True)

    print(f"\n=== Scrapper Rumah123 ===")
    print(f"Wilayah    : {loc}")
    print(f"Halaman    : {start_page} - {start_page + total_pages - 1}")
    print(f"Delay      : {delay} detik")
    print(f"Output     : {filepath}")

    print("\nMemulai Chrome headless...")
    driver = create_driver()

    all_data = []
    current_id = 1
    start_time = time.time()

    try:
        for page_num in range(start_page, start_page + total_pages):
            url = REGION_URLS[loc].format(page=page_num)
            print(f"\n[Halaman {page_num}/{start_page + total_pages - 1}] {url}")

            listings = scrape_page(driver, url)
            print(f"  Ditemukan {len(listings)} listing")

            for listing in listings:
                listing["id"] = current_id
                current_id += 1
                all_data.append(listing)

            if all_data:
                df = pd.DataFrame(all_data)
                cols = ["id", "name", "location", "price", "bed", "bath", "carport", "lt", "lb", "tags"]
                df = df[[c for c in cols if c in df.columns]]
                df.to_csv(filepath, index=False, encoding="utf-8-sig")

            if page_num < start_page + total_pages - 1:
                print(f"  Menunggu {delay} detik...")
                time.sleep(delay)

    except KeyboardInterrupt:
        print("\n\nDihentikan oleh user (Ctrl+C)")
    except Exception as e:
        print(f"\nERROR: {e}")
    finally:
        driver.quit()

        elapsed = time.time() - start_time
        print(f"\n=== Selesai ===")
        print(f"Total data : {len(all_data)}")
        print(f"Waktu      : {elapsed:.1f} detik")
        print(f"File       : {filepath}")


def main():
    parser = argparse.ArgumentParser(description='Scrapper rumah123.com (Selenium)')
    parser.add_argument('--loc', type=str, required=True,
                        choices=list(REGION_URLS.keys()),
                        help='Wilayah: bali, jabodetabek, bandung, surabaya, yogyakarta')
    parser.add_argument('--pages', type=int, default=10,
                        help='Jumlah halaman yang di-scrape (default: 10)')
    parser.add_argument('--start-page', type=int, default=1,
                        help='Halaman awal (default: 1)')
    parser.add_argument('--delay', type=int, default=5,
                        help='Delay antar halaman dalam detik (default: 5)')
    parser.add_argument('--output', type=str, default='./data/',
                        help='Folder output CSV (default: ./data/)')
    args = parser.parse_args()

    run_scrapper(args.loc, args.pages, args.start_page, args.delay, args.output)


if __name__ == '__main__':
    main()
