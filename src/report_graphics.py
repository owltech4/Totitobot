"""Small deterministic exporters for Totitobot's fixed bar chart and PDF table.

The writers only emit generated graphics. They never decode images or PDFs.
"""
import binascii
import json
import struct
import textwrap
import unicodedata
import zlib

# Five columns, seven rows. Glyph data is local and independent of installed fonts.
GLYPHS = {
    "A":"01110 10001 10001 11111 10001 10001 10001",
    "B":"11110 10001 10001 11110 10001 10001 11110",
    "C":"01111 10000 10000 10000 10000 10000 01111",
    "D":"11110 10001 10001 10001 10001 10001 11110",
    "E":"11111 10000 10000 11110 10000 10000 11111",
    "F":"11111 10000 10000 11110 10000 10000 10000",
    "G":"01111 10000 10000 10111 10001 10001 01111",
    "H":"10001 10001 10001 11111 10001 10001 10001",
    "I":"11111 00100 00100 00100 00100 00100 11111",
    "J":"00111 00010 00010 00010 10010 10010 01100",
    "K":"10001 10010 10100 11000 10100 10010 10001",
    "L":"10000 10000 10000 10000 10000 10000 11111",
    "M":"10001 11011 10101 10101 10001 10001 10001",
    "N":"10001 11001 10101 10011 10001 10001 10001",
    "O":"01110 10001 10001 10001 10001 10001 01110",
    "P":"11110 10001 10001 11110 10000 10000 10000",
    "Q":"01110 10001 10001 10001 10101 10010 01101",
    "R":"11110 10001 10001 11110 10100 10010 10001",
    "S":"01111 10000 10000 01110 00001 00001 11110",
    "T":"11111 00100 00100 00100 00100 00100 00100",
    "U":"10001 10001 10001 10001 10001 10001 01110",
    "V":"10001 10001 10001 10001 10001 01010 00100",
    "W":"10001 10001 10001 10101 10101 10101 01010",
    "X":"10001 10001 01010 00100 01010 10001 10001",
    "Y":"10001 10001 01010 00100 00100 00100 00100",
    "Z":"11111 00001 00010 00100 01000 10000 11111",
    "0":"01110 10001 10011 10101 11001 10001 01110",
    "1":"00100 01100 00100 00100 00100 00100 01110",
    "2":"01110 10001 00001 00010 00100 01000 11111",
    "3":"11110 00001 00001 01110 00001 00001 11110",
    "4":"00010 00110 01010 10010 11111 00010 00010",
    "5":"11111 10000 10000 11110 00001 00001 11110",
    "6":"01110 10000 10000 11110 10001 10001 01110",
    "7":"11111 00001 00010 00100 01000 01000 01000",
    "8":"01110 10001 10001 01110 10001 10001 01110",
    "9":"01110 10001 10001 01111 00001 00001 01110",
    "-":"00000 00000 00000 11111 00000 00000 00000",
    "_":"00000 00000 00000 00000 00000 00000 11111",
    ".":"00000 00000 00000 00000 00000 00110 00110",
    ",":"00000 00000 00000 00000 00110 00100 01000",
    "|":"00100 00100 00100 00100 00100 00100 00100",
    "/":"00001 00010 00010 00100 01000 01000 10000",
    "(":"00010 00100 01000 01000 01000 00100 00010",
    ")":"01000 00100 00010 00010 00010 00100 01000",
    "%":"11001 11010 00100 00100 01000 10110 00110",
    ":":"00000 00110 00110 00000 00110 00110 00000",
    " ":"00000 00000 00000 00000 00000 00000 00000",
    "?":"01110 10001 00010 00100 00100 00000 00100",
}


def png_chart(rows, metadata, destination):
    shown = rows[:25]
    source = unicodedata.normalize("NFKD",metadata["source"]).encode("ascii","ignore").decode()
    caption = textwrap.wrap(source.upper(),95) or [""]
    header = 80 + len(caption)*20
    width, height = 1200, header+len(shown)*36+80
    pixels = bytearray(b"\xff" * (width*height*3))

    def rectangle(x,y,w,h,color):
        left,top,right,bottom = max(0,x),max(0,y),min(width,x+w),min(height,y+h)
        if left >= right or top >= bottom:
            return
        scan = bytes(color)*(right-left)
        for line in range(top,bottom):
            start = (line*width+left)*3
            pixels[start:start+len(scan)] = scan

    def text(x,y,value,color=(16,45,52)):
        for character in str(value).upper():
            for dy,scan in enumerate(GLYPHS.get(character,GLYPHS["?"]).split()):
                for dx,bit in enumerate(scan):
                    if bit == "1":
                        rectangle(x+dx*2,y+dy*2,2,2,color)
            x += 12

    text(24,22,"TOTITOBOT | SCORE DESCRITIVO (0-100)")
    for i,line in enumerate(caption):
        text(24,50+i*20,line)
    text(24,header-8,metadata["as_of"]+" | ATE 25 ATIVOS")
    chart_x, chart_width = 420,700
    for tick in range(0,101,25):
        x = chart_x+round(chart_width*tick/100)
        rectangle(x,header+22,1,len(shown)*36,(224,232,232))
        text(x-10,height-45,tick)
    for i,row in enumerate(shown):
        y = header+26+i*36
        text(24,y,row["ticker"])
        rectangle(chart_x,y,round(chart_width*row["score"]/100),20,(54,101,140))
        text(1125,y,f"{row['score']:.1f}")
    text(24,height-20,"EXPERIMENTAL - SEM RECOMENDACAO")

    def chunk(kind, data):
        return (struct.pack(">I",len(data))+kind+data+
                struct.pack(">I",binascii.crc32(kind+data)&0xffffffff))

    stride = width*3
    scanlines = b"".join(b"\x00"+pixels[i:i+stride] for i in range(0,len(pixels),stride))
    # Preserve the exact Unicode provenance alongside the transliterated PNG caption.
    provenance = b"Totitobot\x00\x00\x00\x00\x00"+json.dumps(metadata,ensure_ascii=False).encode()
    png = (b"\x89PNG\r\n\x1a\n"+
           chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))+
           chunk(b"iTXt",provenance)+chunk(b"IDAT",zlib.compress(scanlines))+chunk(b"IEND",b""))
    destination.write_bytes(png)


def pdf_table(rows, metadata, destination):
    """A4 pages with built-in Helvetica, WinAnsi text and hexadecimal string escaping."""
    pages = []
    for offset in range(0,len(rows),24):
        commands = []

        def text(x,y,size,value):
            encoded = str(value).encode("cp1252",errors="replace").hex()
            commands.append(f"BT /F1 {size} Tf {x} {y} Td <{encoded}> Tj ET")

        text(42,795,22,"Totitobot | Ranking técnico")
        text(42,766,10,metadata["as_of"])
        source = textwrap.wrap(metadata["source"],88)
        for i,line in enumerate(source[:3]):
            text(42,746-i*13,10,line)
        for x,label in ((42,"Pos."),(80,"Ativo"),(300,"Score"),(382,"Momentum"),(475,"Vol. diária")):
            text(x,688,10,label)
        commands.append("0.8 G 42 679 m 552 679 l S")
        for i,row in enumerate(rows[offset:offset+24]):
            values = (row["rank"],row["ticker"],f"{row['score']:.2f}",
                      f"{row['momentum']:.2%}",f"{row['volatility_daily']:.2%}")
            for x,value in zip((42,80,300,382,475),values):
                size = min(9,210/(.95*len(str(value)))) if x == 80 else 9
                text(x,662-i*23,size,value)
        for i,line in enumerate(textwrap.wrap(metadata["notice"],94)[:3]):
            text(42,55-i*12,9,line)
        text(520,28,9,f"{offset//24+1}/{(len(rows)+23)//24}")
        pages.append("\n".join(commands).encode("ascii"))

    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",b"",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    page_ids = []
    for stream in pages:
        page_id = len(objects)+1
        page_ids.append(page_id)
        objects.append((f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                        f"/Resources << /Font << /F1 3 0 R >> >> /Contents {page_id+1} 0 R >>").encode())
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode()+stream+b"\nendstream")
    references = " ".join(f"{index} 0 R" for index in page_ids)
    objects[1] = f"<< /Type /Pages /Count {len(pages)} /Kids [{references}] >>".encode()
    result = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for index,obj in enumerate(objects,1):
        offsets.append(len(result))
        result.extend(f"{index} 0 obj\n".encode()+obj+b"\nendobj\n")
    xref = len(result)
    result.extend(f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode())
    for position in offsets:
        result.extend(f"{position:010d} 00000 n \n".encode())
    result.extend((f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\n"
                   f"startxref\n{xref}\n%%EOF\n").encode())
    destination.write_bytes(result)
