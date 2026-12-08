"""Headless Chromium, used only to turn HTML into PDF."""
import os

from playwright.sync_api import sync_playwright


def html_to_pdf(html_path, pdf_path, **options):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROME") or None)
        page = browser.new_page()
        page.goto(html_path.resolve().as_uri(), wait_until="load")
        page.pdf(path=str(pdf_path), print_background=True, **options)
        browser.close()
