"""Synthetic PDF builders (no real licence data is committed)."""
import io

import pymupdf
from PIL import Image, ImageDraw, ImageFont

FACE = """GOVERNMENT OF INDIA DIRECTORATE GENERAL OF FOREIGN TRADE
Duty Free Import Authorisation (DFIA) (Transferable)
Authorisation No: 0310833996 Dated : 17.07.2019
M/s. ACME FOODS PRIVATE LIMITED
File No : 24/21/076/00013/AM19/
CIF In Rs. 9,933,220.00 US Dollars 140,745.00
ARE HEREBY AUTHORIZED TO IMPORT GOODS THE PARTICULARS OF WHICH ARE GIVEN BELOW"""
ITEMS = """DES Import Item List
ITEM LIST TO DES LICENCE NO : 0310833996 Dated:17.07.2019
Import Item Name. Qty UOM
1 17011490 Cane Sugar 101265.000 K.G
2 33000000 Food Flavours 168.000 K.G
3 39020000 Packing Material BOPP 8101.000 K.G"""


def text_pdf(path, pages):
    doc = pymupdf.open()
    for t in pages:
        pg = doc.new_page()
        pg.insert_textbox(pymupdf.Rect(40, 40, 560, 800), t, fontsize=11)
    doc.save(str(path)); doc.close()


def scanned_pdf(path, pages, size=(1500, 1000)):
    """Image-only PDF (no text layer) so OCR must run."""
    doc = pymupdf.open()
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 34) if _has_font() else ImageFont.load_default()
    for t in pages:
        img = Image.new("RGB", size, "white")
        ImageDraw.Draw(img).multiline_text((40, 40), t, fill="black", font=font, spacing=10)
        buf = io.BytesIO(); img.save(buf, "PNG")
        pg = doc.new_page(width=595, height=842)
        pg.insert_image(pg.rect, stream=buf.getvalue())
    doc.save(str(path)); doc.close()


def _has_font():
    import os
    return os.path.exists("/System/Library/Fonts/Supplemental/Arial.ttf")


def encrypted_pdf(path):
    doc = pymupdf.open(); doc.new_page().insert_text((50, 50), "secret")
    doc.save(str(path), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y"); doc.close()
