import os
import json
import hashlib
import requests
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed

def read_har_file(path):
    """Učitaj HAR fajl i preskoči oštećene dijelove ako ih ima."""
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            data = json.load(f)
        return data.get("log", {}).get("entries", [])
    except json.JSONDecodeError as e:
        print(f"[!] HAR fajl djelomično oštećen (linija {e.lineno}), pokušavam spasiti do greške...")
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read(e.pos)
        try:
            partial = json.loads(text + "]} }")
            return partial.get("log", {}).get("entries", [])
        except Exception:
            print("[!] Nije moguće spasiti neispravan HAR — vraćam prazno.")
            return []

def in_scope(url, scope):
    """Vrati True ako je URL u definisanom scopeu (npr. example.com)."""
    try:
        return scope in urlparse(url).netloc
    except Exception:
        return False

def hash_text(content):
    """Kreiraj SHA256 hash iz sadržaja."""
    return hashlib.sha256(content.encode("utf-8", errors="ignore")).hexdigest()

def download_js(url, js_dir, seen_hashes):
    """Skini JS fajl, dedupliciraj po sadržaju."""
    try:
        r = requests.get(url, timeout=10)
        if r.status_code != 200 or not r.text.strip():
            return None

        content_hash = hash_text(r.text)
        if content_hash in seen_hashes:
            return None
        seen_hashes.add(content_hash)

        name = os.path.basename(urlparse(url).path)
        if not name.endswith(".js"):
            name += ".js"

        save_path = os.path.join(js_dir, name)
        with open(save_path, "w", encoding="utf-8", errors="ignore") as f:
            f.write(r.text)
        return name
    except Exception as e:
        print(f"[!] Greška kod skidanja {url}: {e}")
        return None

def process_har(har_path, scope, max_threads):
    entries = read_har_file(har_path)
    print(f"[+] Učitano {len(entries)} HTTP zahtjeva iz HAR fajla.")

    scoped_entries = [e for e in entries if in_scope(e.get("request", {}).get("url", ""), scope)]
    print(f"[+] Filtrirano {len(scoped_entries)} zahtjeva unutar scopea '{scope}'.")

    base_dir = os.path.splitext(os.path.basename(har_path))[0]
    os.makedirs(base_dir, exist_ok=True)
    js_dir = os.path.join(base_dir, "js")
    os.makedirs(js_dir, exist_ok=True)

    combined_file = os.path.join(base_dir, f"{scope}_requests_responses.txt")
    seen_hashes = set()
    js_urls = []

    # --- Zapisujemo SVE request/response u jedan fajl ---
    with open(combined_file, "w", encoding="utf-8", errors="ignore") as outf:
        for entry in scoped_entries:
            req = entry.get("request", {})
            res = entry.get("response", {})
            url = req.get("url", "")

            outf.write("=" * 100 + "\n")
            outf.write(f"URL: {url}\n")
            outf.write(f"Method: {req.get('method')}\n")

            outf.write("\n-- REQUEST HEADERS --\n")
            for h in req.get("headers", []):
                outf.write(f"{h.get('name')}: {h.get('value')}\n")

            if req.get("cookies"):
                outf.write("\n-- REQUEST COOKIES --\n")
                for c in req["cookies"]:
                    outf.write(f"{c.get('name')}: {c.get('value')}\n")

            if req.get("postData"):
                outf.write("\n-- REQUEST BODY --\n")
                outf.write(req["postData"].get("text", "")[:2000] + "\n")

            outf.write("\n-- RESPONSE --\n")
            outf.write(f"Status: {res.get('status')} {res.get('statusText')}\n")

            outf.write("\n-- RESPONSE HEADERS --\n")
            for h in res.get("headers", []):
                outf.write(f"{h.get('name')}: {h.get('value')}\n")

            if res.get("cookies"):
                outf.write("\n-- RESPONSE COOKIES --\n")
                for c in res["cookies"]:
                    outf.write(f"{c.get('name')}: {c.get('value')}\n")

            if res.get("content"):
                body = res["content"].get("text", "")
                if body:
                    outf.write("\n-- RESPONSE BODY (truncated) --\n")
                    outf.write(body[:2000] + "\n")

            outf.write("\n\n")

            if url.lower().endswith(".js"):
                js_urls.append(url)

    # --- Preuzimanje JS fajlova paralelno ---
    print(f"[+] Pronađeno {len(js_urls)} JS fajlova za preuzimanje ({max_threads} threadova)...")

    with ThreadPoolExecutor(max_workers=max_threads) as executor:
        futures = {executor.submit(download_js, url, js_dir, seen_hashes): url for url in js_urls}
        for i, future in enumerate(as_completed(futures), 1):
            url = futures[future]
            name = future.result()
            if name:
                print(f"[{i}/{len(js_urls)}] Skinut: {name}")

    print(f"\n[✓] Završeno!\n    - Kombinirani log: {combined_file}\n    - JS folder: {js_dir}/")

def main():
    har_path = input("Unesi putanju do .har fajla: ").strip()
    if not os.path.exists(har_path):
        print("[-] HAR fajl ne postoji.")
        return

    scope = input("Unesi scope domenu (npr. example.com): ").strip().lower()
    if not scope:
        print("[-] Scope nije unesen.")
        return

    try:
        max_threads = int(input("Koliko threadova za skidanje JS fajlova (npr. 10): ").strip() or "10")
    except ValueError:
        max_threads = 10

    process_har(har_path, scope, max_threads)

if __name__ == "__main__":
    main()
