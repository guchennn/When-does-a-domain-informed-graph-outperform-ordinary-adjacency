"""Assemble the exported ArcMap locator and original two-panel artwork without resampling."""
from pathlib import Path
import fitz
import hashlib,json
d=Path(__file__).resolve().parent
a=fitz.open(d/'Locator.pdf')
b=fitz.open(d/'City_terrain.pdf')
assert len(a)==len(b)==1
f=fitz.open()
mm=72/25.4
h=84*b[0].rect.height/b[0].rect.width
page=f.new_page(width=144*mm,height=h*mm)
page.show_pdf_page(fitz.Rect(0,0,60*mm,h*mm),a,0)
page.show_pdf_page(fitz.Rect(60*mm,0,144*mm,h*mm),b,0)
f.save(d/'Study_areas.pdf',garbage=4,deflate=True)
f.close()
with fitz.open(d/'Study_areas.pdf') as check:
    p=check[0]
    p.get_pixmap(dpi=450,alpha=False).save(d/'Study_areas.png')
    def streams(pdf):
        return sorted(hashlib.sha256(pdf.xref_stream_raw(i[0])).hexdigest() for i in pdf[0].get_images() if i[2]>900)
    assert streams(check)==streams(b) and len(streams(b))==2
    assert all(t in p.get_text() for t in ['Beijing','Zhengzhou','Legend','District/county','100'])
    print('Both original terrain rasters retained. Scale factor',84*mm/b[0].rect.width)
