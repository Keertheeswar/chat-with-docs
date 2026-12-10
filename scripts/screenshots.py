"""Drive the running app in a headless browser and save the screenshots used in the README.

Usage: python scripts/screenshots.py [http://127.0.0.1:8000]   (needs `pip install playwright && playwright install chromium`)
The app must be serving the built UI and have the sample corpus ingested (scripts/make_sample_docs.py, docchat ingest).
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)


def shot(page, name: str) -> None:
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=False)
    print("saved", name)


with sync_playwright() as p:
    try:
        browser = p.chromium.launch()
    except Exception:  # no bundled browser downloaded: use the system Chrome
        browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1480, "height": 920}, color_scheme="light")
    page.goto(BASE)
    page.wait_for_selector(".sidebar")
    page.wait_for_timeout(800)

    # 1. a question with streamed answer, citations and the sources panel
    page.click("text=New chat")
    page.fill("textarea", "I want to take 7 consecutive days off. Whose approval do I need and how far in advance must I apply?")
    page.keyboard.press("Enter")
    page.wait_for_selector(".composer .send.primary", timeout=600_000)  # streaming finished: Stop turned back into Send
    page.wait_for_timeout(500)
    shot(page, "01_chat_answer_with_sources")

    # 2. a follow-up and an unanswerable question (refusal)
    page.fill("textarea", "What is the policy on bringing pets to the office?")
    page.keyboard.press("Enter")
    page.wait_for_selector(".composer .send:not(.primary)", timeout=10_000)  # Stop appeared
    page.wait_for_selector(".composer .send.primary", timeout=600_000)
    page.wait_for_timeout(500)
    shot(page, "02_refusal_not_in_documents")

    # 3. settings panel
    page.click("text=Model & retrieval")
    page.wait_for_timeout(300)
    shot(page, "03_model_and_retrieval_settings")
    page.click("text=Sources & trace")

    # 4. upload dialog
    page.click("text=Upload")
    page.wait_for_selector(".dialog")
    shot(page, "04_upload_dialog_strategy_metadata")
    page.click(".dialog >> text=Cancel")

    # 5. document view with chunks
    page.click(".list-item:has-text('travel')")
    page.wait_for_selector(".chunk")
    page.wait_for_timeout(300)
    shot(page, "05_document_chunks_and_metadata")

    # 6. evaluation view with previous runs
    page.click("text=Evaluation")
    page.wait_for_selector(".page")
    page.wait_for_timeout(800)
    shot(page, "06_evaluation")
    browser.close()
