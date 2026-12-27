"""Local helper script for exporting Candy Crush Saga Fandom Wiki pages and icons.

Intended to be executed manually on the user's local machine (NOT in automated CI
or restricted cloud environments). Requires:
    pip install requests beautifulsoup4
"""

from __future__ import annotations

import os
import re
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

URLS = [
    "https://candycrush.fandom.com/wiki/Candies",
    "https://candycrush.fandom.com/wiki/Candy_Crush_Saga",
    "https://candycrush.fandom.com/wiki/Category:Elements",
    "https://candycrush.fandom.com/wiki/Level_Types",
]

OUTPUT_DIR = "wiki_export"
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")


def get_li_text(li_tag) -> str:
    """Prevent duplicate text from nested lists."""
    parts = []
    for child in li_tag.children:
        if getattr(child, "name", None) in ("ul", "ol"):
            continue
        text = child.get_text(" ", strip=True) if hasattr(child, "get_text") else str(child).strip()
        if text:
            parts.append(text)
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def table_to_markdown(table_tag) -> str:
    """Convert an HTML table into clean Markdown syntax."""
    rows = []
    for tr in table_tag.find_all("tr"):
        cells = [
            re.sub(r"\s+", " ", td.get_text(" ", strip=True)).replace("|", "\\|")
            for td in tr.find_all(["th", "td"], recursive=False)
        ]
        if any(cells):
            rows.append(cells)

    if not rows:
        return ""

    max_cols = max(len(r) for r in rows)
    md_rows = []
    for idx, r in enumerate(rows):
        padded = r + [""] * (max_cols - len(r))
        md_rows.append("| " + " | ".join(padded) + " |")
        if idx == 0:
            md_rows.append("| " + " | ".join(["---"] * max_cols) + " |")
    return "\n" + "\n".join(md_rows) + "\n"


def export_wiki() -> None:
    os.makedirs(IMAGES_DIR, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    downloaded_images: dict[str, str] = {}

    for url in URLS:
        raw_slug = url.rstrip("/").split("/")[-1]
        safe_slug = re.sub(r"[^a-zA-Z0-9_-]", "_", raw_slug)
        print(f"\nİşleniyor: {raw_slug} -> {safe_slug}.md")

        res = session.get(url, timeout=15)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")

        content = soup.select_one("#mw-content-text") or soup.select_one(".mw-parser-output")
        if not content:
            print(f"İçerik bulunamadı: {url}")
            continue

        for noise in content.select(
            "script, style, noscript, .toc, .mw-editsection, .navbox, "
            ".category-page__alphabet-shortcuts, .category-page__pagination, .wds-dropdown"
        ):
            noise.decompose()

        img_counter = 0
        for img in content.find_all("img"):
            img_url = img.get("data-src") or img.get("src")
            if not img_url or img_url.startswith("data:"):
                img.decompose()
                continue

            if img_url.startswith("//"):
                img_url = "https:" + img_url

            clean_url = re.sub(r"/revision/latest.*", "/revision/latest", img_url.split("?")[0])
            alt_raw = img.get("alt") or img.get("data-image-name") or f"img_{img_counter}"
            alt_clean = re.sub(r"[^a-zA-Z0-9_-]", "_", alt_raw).strip("_")[:45] or f"img_{img_counter}"

            if clean_url in downloaded_images:
                filename = downloaded_images[clean_url]
            else:
                path_part = urlparse(clean_url.split("/revision")[0]).path
                ext = os.path.splitext(path_part)[1].lower()
                if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"):
                    ext = ".png"

                filename = f"{safe_slug}_{img_counter}_{alt_clean}{ext}"
                filepath = os.path.join(IMAGES_DIR, filename)

                try:
                    img_resp = session.get(clean_url, timeout=10)
                    if img_resp.status_code == 200:
                        with open(filepath, "wb") as f:
                            f.write(img_resp.content)
                        downloaded_images[clean_url] = filename
                        img_counter += 1
                    else:
                        img.decompose()
                        continue
                except Exception as exc:
                    print(f"  Görsel indirilemedi ({clean_url}): {exc}")
                    img.decompose()
                    continue

            img.replace_with(f" ![{alt_clean}](images/{filename}) ")

        md_lines = [f"# {raw_slug.replace('_', ' ')}", f"Kaynak: {url}\n"]

        for infobox in content.select("aside.portable-infobox"):
            md_lines.append("## Bilgi Kutusu")
            for row in infobox.select(".pi-item"):
                text = re.sub(r"\s+", " ", row.get_text(" ", strip=True))
                if text:
                    md_lines.append(f"- {text}")
            md_lines.append("")
            infobox.decompose()

        members = content.select(".category-page__member")
        if members:
            md_lines.append("## Kategori Öğeleri")
            for m in members:
                link = m.select_one("a.category-page__member-link")
                text = re.sub(r"\s+", " ", m.get_text(" ", strip=True))
                if link and link.get("href"):
                    full_link = urljoin("https://candycrush.fandom.com", link["href"])
                    md_lines.append(f"- {text} ({full_link})")
                elif text:
                    md_lines.append(f"- {text}")
            md_lines.append("")
            for m_box in content.select(".category-page__members"):
                m_box.decompose()

        for tag in content.find_all(["h2", "h3", "h4", "p", "li", "table", "figure"]):
            if tag.find_parent(["table", "figure"]):
                continue

            if tag.name == "table":
                md_table = table_to_markdown(tag)
                if md_table:
                    md_lines.append(md_table)
            elif tag.name == "h2":
                text = tag.get_text(" ", strip=True)
                if text:
                    md_lines.append(f"\n## {text}\n")
            elif tag.name == "h3":
                text = tag.get_text(" ", strip=True)
                if text:
                    md_lines.append(f"\n### {text}\n")
            elif tag.name == "h4":
                text = tag.get_text(" ", strip=True)
                if text:
                    md_lines.append(f"\n#### {text}\n")
            elif tag.name == "li":
                text = get_li_text(tag)
                if text:
                    md_lines.append(f"- {text}")
            elif tag.name in ("p", "figure"):
                if tag.find_parent("li"):
                    continue
                text = re.sub(r"\s+", " ", tag.get_text(" ", strip=True))
                if text:
                    md_lines.append(f"{text}\n")

        md_path = os.path.join(OUTPUT_DIR, f"{safe_slug}.md")
        with open(md_path, "w", encoding="utf-8") as f:
            f.write("\n".join(md_lines))
        print(f"  Kaydedildi: {md_path} ({img_counter} yeni görsel)")

    print(f"\nBitti! Toplam {len(downloaded_images)} benzersiz görsel '{IMAGES_DIR}' klasörüne indirildi.")


if __name__ == "__main__":
    export_wiki()
