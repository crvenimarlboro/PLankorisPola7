import os
import requests
import concurrent.futures
from urllib.parse import urlparse
from time import sleep

CDX_API = "https://web.archive.org/cdx/search/cdx"

def fetch_cdx(domain, include_subs=False):
    """Fetch timestamp + original URL entries from Wayback Machine for a domain."""
    urls_to_try = [f"https://{domain}/*"]
    if not domain.startswith("www."):
        urls_to_try.append(f"https://www.{domain}/*")

    all_entries = []
    for url_pattern in urls_to_try:
        params = {
            "url": f"*.{domain}/*" if include_subs else url_pattern,
            "output": "json",
            "fl": "timestamp,original,mimetype",
            "filter": "statuscode:200",
            "collapse": "digest"
        }
        print(f"[+] Querying CDX API for: {url_pattern}")
        try:
            r = requests.get(CDX_API, params=params, timeout=30)
            if r.status_code != 200:
                print(f"[!] Failed: {r.status_code}")
                continue
            data = r.json()
            entries = data[1:] if len(data) > 1 else []
            all_entries.extend(entries)
        except Exception as e:
            print(f"[!] Error fetching {url_pattern}: {e}")

    print(f"[+] Got {len(all_entries)} total entries from archive.org")
    return all_entries


def build_snapshot_url(timestamp, original):
    """Return full Wayback snapshot URL."""
    return f"https://web.archive.org/web/{timestamp}/{original}"


def download_one(entry, save_dir):
    """Download a single JS file with retries."""
    timestamp, original = entry[:2]
    snapshot_url = build_snapshot_url(timestamp, original)
    filename = os.path.basename(urlparse(original).path) or f"{timestamp}.js"
    filename = filename.split("?")[0]
    save_path = os.path.join(save_dir, filename)

    if os.path.exists(save_path):
        return f"[✓] Skipped (exists): {filename}"

    for attempt in range(3):
        try:
            r = requests.get(snapshot_url, timeout=15)
            if r.status_code == 200 and r.text.strip():
                with open(save_path, "w", encoding="utf-8", errors="ignore") as f:
                    f.write(r.text)
                return f"[+] Downloaded {filename}"
            else:
                sleep(0.5)
        except Exception as e:
            sleep(1)
    return f"[!] Failed {filename}"


def download_js(entries, threads=20):
    """Download JS files in parallel."""
    js_dir = "js"
    os.makedirs(js_dir, exist_ok=True)

    js_entries = [e for e in entries if e[1].lower().endswith(".js")]
    print(f"[+] Found {len(js_entries)} JS files in archive snapshots")

    if not js_entries:
        print("[-] No .js files found.")
        return

    print(f"[+] Starting parallel downloads with {threads} threads...\n")

    with concurrent.futures.ThreadPoolExecutor(max_workers=threads) as executor:
        futures = [executor.submit(download_one, e, js_dir) for e in js_entries]
        for i, future in enumerate(concurrent.futures.as_completed(futures), start=1):
            print(future.result())

    print(f"\n[+] Done! Files saved in '{js_dir}/'.")


def main():
    domain = input("Enter domain (e.g. bitkubsummit.com): ").strip()
    include_subs = input("Include subdomains? (y/n): ").lower().startswith("y")

    entries = fetch_cdx(domain, include_subs)
    if not entries:
        print("[-] No archive entries found. Try with include_subdomains = yes.")
        return

    download_js(entries, threads=20)


if __name__ == "__main__":
    main()
