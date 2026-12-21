"""Download the PHMSA flagged-incident zip and record checksum metadata.

Official phmsa.dot.gov often returns HTTP 403 from cloud build networks.
When that happens, the Internet Archive snapshot of the same official URL is used.
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
ZIP_NAME = "PHMSA_Pipeline_Safety_Flagged_Incidents.zip"
ZIP_PATH = RAW_DIR / ZIP_NAME
MANIFEST_PATH = RAW_DIR / "phmsa_download_manifest.json"

ORIGINAL_URL = (
    "https://www.phmsa.dot.gov/sites/phmsa.dot.gov/files/"
    "data_statistics/pipeline/PHMSA_Pipeline_Safety_Flagged_Incidents.zip"
)
WAYBACK_TIMESTAMP = "20260508063624"
WAYBACK_URL = f"https://web.archive.org/web/{WAYBACK_TIMESTAMP}id_/{ORIGINAL_URL}"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fetch(url: str, destination: Path) -> None:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "techinco-rbi-maturity5/1.0 (research download)"},
    )
    with urllib.request.urlopen(request, timeout=120) as response, destination.open("wb") as out:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    source_url = ORIGINAL_URL
    retrieval_note = "Downloaded from the official PHMSA URL."
    try:
        _fetch(ORIGINAL_URL, ZIP_PATH)
    except urllib.error.HTTPError as error:
        if error.code != 403:
            raise
        source_url = WAYBACK_URL
        retrieval_note = (
            "phmsa.dot.gov returned HTTP 403 from this network. "
            f"Downloaded the Internet Archive snapshot {WAYBACK_TIMESTAMP} "
            "of the same official file."
        )
        _fetch(WAYBACK_URL, ZIP_PATH)

    now_utc = datetime.now(timezone.utc)
    tehran = now_utc.astimezone(ZoneInfo("Asia/Tehran"))
    checksum = _sha256(ZIP_PATH)
    (RAW_DIR / f"{ZIP_NAME}.sha256").write_text(f"{checksum}  {ZIP_NAME}\n", encoding="utf-8")
    manifest = {
        "file": ZIP_NAME,
        "bytes": ZIP_PATH.stat().st_size,
        "sha256": checksum,
        "license": "U.S. Government work, public domain",
        "original_url": ORIGINAL_URL,
        "retrieved_from": source_url,
        "wayback_timestamp": WAYBACK_TIMESTAMP if source_url == WAYBACK_URL else None,
        "retrieved_on_utc": now_utc.date().isoformat(),
        "retrieved_on_asia_tehran": tehran.date().isoformat(),
        "retrieved_at_utc": now_utc.isoformat(),
        "retrieval_note": retrieval_note,
        "publisher": "Pipeline and Hazardous Materials Safety Administration",
        "dataset": "Pipeline Incident Flagged Files",
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
