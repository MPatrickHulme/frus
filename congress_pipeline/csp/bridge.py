"""Helpers for moving subscription content from the person's browser into
this pipeline, and for OCR of scanned pages.

Browser side (run in a Chrome tab via javascript_tool):
  * HTML articles (CQ): render document.body.innerText as page text.
  * Scanned PDFs (ProQuest Historical Newspapers, hearing transcripts): the
    docview page embeds pdf.js; render each page to a canvas, grayscale,
    toDataURL('image/jpeg', 0.75), and expose base64 in chunks of 48,000
    chars, each wrapped as CHUNK<k>\\n...\\nENDCHUNK and padded to 49,900
    chars. get_page_text (or a browser_batch of several) then saves the
    output to a file instead of returning it inline.
Container side: `collect_chunks` reassembles the image, `ocr` runs tesseract.
"""
import base64
import glob
import json
import re
import subprocess
from pathlib import Path

CHUNK_RX = re.compile(r"CHUNK(\d+)\n([A-Za-z0-9+/=]+)\nENDCHUNK")


def collect_chunks(result_files: list[str]) -> bytes:
    chunks = {}
    for f in result_files:
        try:
            data = json.load(open(f))
        except Exception:
            continue
        for item in data:
            text = item.get("text", "") if isinstance(item, dict) else ""
            for m in CHUNK_RX.finditer(text):
                chunks[int(m.group(1))] = m.group(2)
    if not chunks or sorted(chunks) != list(range(max(chunks) + 1)):
        raise ValueError(f"missing chunks: have {sorted(chunks)}")
    return base64.b64decode("".join(chunks[k] for k in sorted(chunks)))


def ocr(image_path: Path, out_txt: Path) -> str:
    subprocess.run(["tesseract", str(image_path), str(out_txt.with_suffix("")), "-l", "eng"],
                   check=True, capture_output=True)
    return out_txt.read_text()
