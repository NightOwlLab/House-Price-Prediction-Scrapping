import requests
from bs4 import BeautifulSoup
import pandas as pd
import numpy as np
import time
from datetime import datetime

start = time.time()

start_page = 1
delay = 5
loc = "yogyakarta"
timestamp = datetime.now().strftime("%d_%m_%Y_%H_%M_%S")
PATH = "./data/"
FILE_NAME = f"house_pricing_{loc}_rumah123_{timestamp}.csv"
total_pages = 0

if(loc == "bali"):
    total_pages = 1334
    url = f"https://www.rumah123.com/jual/bali/rumah/?certificates%5B%5D=1&sort=posted-desc&page={start_page}"
elif(loc == "jabodetabek"):
    total_pages = 2500
    url = f"https://www.rumah123.com/jual/rumah/?certificates%5B%5D=1&place%5B%5D=&place%5B%5D=&placeId%5B%5D=7758d897-d428-44c3-a502-396006bd0231&placeId%5B%5D=9a311282-9c14-45e3-80ff-1b959ebbd09a&sort=posted-desc&view=list&page={start_page}"
elif(loc == "bandung"):
    total_pages = 2500
    url = f"https://www.rumah123.com/jual/bandung/rumah/?certificates%5B%5D=1&sort=posted-desc&page={start_page}"
elif(loc == "surabaya"):
    total_pages = 2500
    url = f"https://www.rumah123.com/jual/surabaya/rumah/?certificates%5B%5D=1&sort=posted-desc&view=list&page={start_page}"
elif(loc == "yogyakarta"):
    total_pages = 199
    url = f"https://www.rumah123.com/jual/yogyakarta/rumah/?certificates%5B%5D=1&sort=posted-desc&view=list&page={start_page}"

data = []

id = 1

try:
    for page in range(total_pages):
        time.sleep(delay)

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        }
        response = requests.get(url, headers=headers)

        soup = BeautifulSoup(response.text, "html.parser")

        print(f"\nMemulai scrapping ${url}\n")

        cards = soup.find_all("div", class_="featured-card-component")

        i = 1

        for card in cards:
            print(f"Melakukan proses scrapping data-{i}...")

            tagArray = []
            tags = ""
            badgeDepths = card.find_all("div", {"data-test-id": "badge-depth"})
            for badgeDepth in badgeDepths:
                tagArray.append(badgeDepth.get_text(strip=True) if badgeDepth else None)

            quickLabelBadges = card.select("div.card-featured__middle-section__header-badge span:not([class])")
            for quickLabelBadge in quickLabelBadges:
                tagArray.append(quickLabelBadge.get_text(strip=True) if quickLabelBadge else None)

            tags = ", ".join(tagArray)

            price = ""
            price = card.find("strong")
            priceText = price.get_text(strip=True) if price else None

            name = ""
            name = card.find("h2")
            nameText = name.get_text(strip=True) if name else None

            location = ""
            location = card.find("div", class_="card-price-section").find_next_sibling("span")
            locationText = location.get_text(strip=True) if location else None

            bed = 0
            bath = 0
            carport = 0
            attributeTexts = card.find_all("span", class_="attribute-text")
            j = 0
            for attributeText in attributeTexts:
                if(j == 0): bed = attributeText.get_text(strip=True) if attributeText else 0
                elif(j == 1): bath = attributeText.get_text(strip=True) if attributeText else 0
                elif(j == 2): carport = attributeText.get_text(strip=True) if attributeText else 0
                j+=1

            lt = 0
            lb = 0
            attributeInfos = card.select("div.card-featured__middle-section__attribute > div.attribute-info > span:not([class])")
            j = 0
            for attributeInfo in attributeInfos:
                if(j == 0): lt = attributeInfo.get_text(strip=True) if attributeInfo else 0
                elif(j == 1): lb = attributeInfo.get_text(strip=True) if attributeInfo else 0
                j+=1

            data.append({
                "id": id,
                "name": nameText,
                "location": locationText,
                "price": priceText,
                "bed": bed,
                "bath": bath,
                "carport": carport,
                "lt": lt,
                "lb": lb,
                "tags": tags
            })

            i+=1
            id += 1

            print("Menyimpan data...")

        nextBtn = soup.find("a", {"aria-label": "Next page"})
        if nextBtn:
            href = nextBtn.get("href")
            url = href
        print(f"\nMenuju halaman {page+2}...\n")

except Exception as e:
    print(f"Program dihentikan karena error: {e}")

finally:
    df = pd.DataFrame(data)
    print(df)

    df.to_csv(PATH + FILE_NAME, index=False, encoding="utf-8-sig")

    print(f"Data tersimpan di {PATH + FILE_NAME}...")

    end = time.time()
    print(f"Waktu eksekusi: {end - start:.4f} detik...")
