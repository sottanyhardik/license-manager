
import base64
import csv
import re
import time
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

# ==========================================
# CONFIGURATION
# ==========================================

START_NUMBER = 434804
END_NUMBER = 500000

BASE_URL = "https://www.dgft.gov.in/CP/"
VERIFY_ENDPOINT = urljoin(
    BASE_URL, "downloadfileservlet/download"
)

OUTPUT = Path("dgft_udin_results")
PDF_DIR = OUTPUT / "pdf"

OUTPUT.mkdir(exist_ok=True)
PDF_DIR.mkdir(exist_ok=True)

CSV_PATH = OUTPUT / "verification_results.csv"

DELAY = 2
TIMEOUT = 40

# ==========================================
# SESSION
# ==========================================

session = requests.Session()

session.headers.update({
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/pdf,*/*",
})

# ==========================================
# UDIN GENERATION
# ==========================================

def generate_udin(number):
    return f"UDIN{number:08d}AM27"


def encode_udin(udin):
    return base64.b64encode(
        udin.encode("utf-8")
    ).decode("ascii")


# ==========================================
# DOWNLOAD LINK EXTRACTION
# ==========================================

def extract_download_link(html, page_url):

    soup = BeautifulSoup(html, "html.parser")

    # Find the exact validity message
    page_text = soup.get_text(" ", strip=True)

    valid = bool(
        re.search(
            r"The\s+document\s+is\s+valid\s*\.?",
            page_text,
            re.IGNORECASE
        )
    )

    if not valid:
        return False, None, "Validity message not found"

    # Find actual Download Document anchor
    for anchor in soup.find_all("a", href=True):

        label = anchor.get_text(" ", strip=True)

        if re.search(
            r"Download\s+Document",
            label,
            re.IGNORECASE
        ):

            download_url = urljoin(
                page_url,
                anchor["href"]
            )

            return True, download_url, "Valid document"

    return True, None, "Valid, but download anchor missing"


# ==========================================
# VERIFY AND DOWNLOAD
# ==========================================

def process_udin(number):

    udin = generate_udin(number)
    encoded = encode_udin(udin)

    verify_url = (
        f"{VERIFY_ENDPOINT}?UDIN={encoded}"
    )

    result = {
        "udin": udin,
        "base64": encoded,
        "verification_url": verify_url,
        "valid": False,
        "download_url": "",
        "status": "",
        "http_status": "",
        "file_path": "",
        "file_size": 0,
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
        "message": "",
    }

    print(f"\nChecking {udin}")

    try:

        # STEP 1: VERIFY DOCUMENT

        response = session.get(
            verify_url,
            timeout=TIMEOUT
        )

        result["http_status"] = response.status_code
        print(response)
        if response.status_code in (403, 429):
            result["status"] = "BLOCKED"
            result["message"] = "DGFT access restricted/rate limited"
            return result, True

        response.raise_for_status()

        if not response.text:
            result["status"] = "ERROR"
            result["message"] = "Empty verification response"
            return result, False

        # STEP 2: CHECK VALIDITY AND EXTRACT HREF

        valid, download_url, message = (
            extract_download_link(
                response.text,
                response.url
            )
        )

        if not valid:

            result["status"] = "INVALID"
            result["message"] = message

            print("INVALID:", udin)

            return result, False

        result["valid"] = True
        print("VALID:", udin)

        if not download_url:

            result["status"] = "LINK_MISSING"
            result["message"] = message

            return result, False

        result["download_url"] = download_url

        print("Download URL:", download_url)

        # STEP 3: FETCH ACTUAL DOCUMENT

        download_response = session.get(
            download_url,
            timeout=TIMEOUT
        )

        if download_response.status_code in (403, 429):
            result["status"] = "BLOCKED"
            result["message"] = "Download access restricted"
            return result, True

        download_response.raise_for_status()

        content = download_response.content

        # STEP 4: VALIDATE PDF

        if not content.startswith(b"%PDF-"):

            result["status"] = "NOT_PDF"
            result["message"] = (
                "Download response was not a PDF"
            )

            return result, False

        # STEP 5: SAVE PDF

        filepath = PDF_DIR / f"{udin}.pdf"

        filepath.write_bytes(content)

        result["status"] = "DOWNLOADED"
        result["file_path"] = str(filepath)
        result["file_size"] = len(content)
        result["message"] = "Verified and downloaded"

        print("SAVED:", filepath)

        return result, False

    except requests.RequestException as error:

        result["status"] = "ERROR"
        result["message"] = str(error)

        print("ERROR:", error)

        return result, False


# ==========================================
# MAIN
# ==========================================

fields = [
    "udin",
    "base64",
    "verification_url",
    "valid",
    "download_url",
    "status",
    "http_status",
    "file_path",
    "file_size",
    "timestamp",
    "message",
]

completed = set()

if CSV_PATH.exists():

    with open(
        CSV_PATH,
        "r",
        encoding="utf-8",
        newline=""
    ) as f:

        for row in csv.DictReader(f):

            if row.get("status") in (
                "DOWNLOADED",
                "INVALID",
                "LINK_MISSING",
                "NOT_PDF",
            ):
                completed.add(row["udin"])


new_file = not CSV_PATH.exists()

success = 0
invalid = 0
errors = 0
skipped = 0

with open(
    CSV_PATH,
    "a",
    encoding="utf-8",
    newline=""
) as f:

    writer = csv.DictWriter(
        f,
        fieldnames=fields
    )

    if new_file:
        writer.writeheader()
        f.flush()

    total = END_NUMBER - START_NUMBER + 1

    print("\nDGFT UDIN VERIFICATION STARTED")
    print("Total candidates:", total)

    try:

        for index, number in enumerate(
            range(START_NUMBER, END_NUMBER + 1),
            1
        ):

            udin = generate_udin(number)

            if udin in completed:
                skipped += 1
                continue

            result, stop = process_udin(number)

            writer.writerow(result)
            f.flush()

            if result["status"] == "DOWNLOADED":
                success += 1

            elif result["status"] == "INVALID":
                invalid += 1

            else:
                errors += 1

            print(
                f"Progress {index}/{total} | "
                f"Downloaded {success} | "
                f"Invalid {invalid} | "
                f"Errors {errors}"
            )

            if stop:
                print("Stopped due to DGFT access restriction.")
                break

            time.sleep(DELAY)

    except KeyboardInterrupt:
        print("\nStopped manually. CSV progress preserved.")

print("\n========== COMPLETE ==========")
print("Downloaded:", success)
print("Invalid:", invalid)
print("Errors:", errors)
print("Skipped:", skipped)
print("PDF directory:", PDF_DIR.resolve())
print("CSV:", CSV_PATH.resolve())

session.close()
