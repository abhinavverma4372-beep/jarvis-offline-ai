"""100% Offline Content Generators: PDF, PowerPoint (.pptx), Code Projects & Holographic Images."""

from __future__ import annotations

import datetime
import html
import json
import math
import os
import random
import re
import subprocess
import textwrap
import urllib.request
import zipfile
from typing import Any, Optional

from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GENERATED_DIR = os.path.join(BASE_DIR, "generated")
PDF_DIR = os.path.join(GENERATED_DIR, "pdfs")
PPT_DIR = os.path.join(GENERATED_DIR, "ppts")
IMG_DIR = os.path.join(GENERATED_DIR, "images")
CODE_DIR = os.path.join(GENERATED_DIR, "code")


def _slug(text: str, max_len: int = 32) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return (s or "jarvis_item")[:max_len]


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\calibrib.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf"]
    )
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _ask_ollama_json_or_text(prompt: str, model: Optional[str]) -> Optional[str]:
    if not model:
        return None
    try:
        payload = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode("utf-8")
        req = urllib.request.Request(
            "http://127.0.0.1:11434/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=12.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return str(data.get("response", "")).strip() or None
    except Exception:
        return None


def _synthesize_sections(topic: str, ollama_model: Optional[str] = None) -> list[tuple[str, list[str]]]:
    """Generate structured sections using local Ollama if available, else rich offline templates."""
    llm_txt = _ask_ollama_json_or_text(
        f"Create 4 concise presentation/document sections about '{topic}'. "
        f"Return STRICT JSON array of [section_title, [bullet1, bullet2, bullet3]] with no markdown fences.",
        ollama_model,
    )
    if llm_txt:
        try:
            m = re.search(r"\[.*\]", llm_txt, re.S)
            if m:
                parsed = json.loads(m.group(0))
                sections: list[tuple[str, list[str]]] = []
                for row in parsed:
                    if isinstance(row, list) and len(row) == 2 and isinstance(row[1], list):
                        sections.append((str(row[0]), [str(b) for b in row[1][:4]]))
                if len(sections) >= 2:
                    return sections[:4]
        except Exception:
            pass

    t = topic.strip().title() or "Selected Topic"
    low = topic.lower()
    if "world war" in low:
        return [
            ("1. Historical Overview & Origins", [
                "Global military conflicts (WWI: 1914-1918; WWII: 1939-1945) reshaped modern geopolitics.",
                "Triggered by alliance systems, territorial disputes, nationalism, and treaty breakdowns.",
                "Involved major coalitions across Europe, Asia-Pacific, North Africa, and the Atlantic.",
            ]),
            ("2. Major Turning Points", [
                "1917-1918: Industrialized trench warfare and Armistice ending World War I.",
                "1941-1944: Global escalation across Eastern Front, Pacific theater, and Normandy landings.",
                "Rapid acceleration of radar, cryptography, aviation, and computing technologies.",
            ]),
            ("3. Global & Technological Impact", [
                "Led to creation of the United Nations (1945) to foster international cooperation.",
                "Accelerated breakthroughs in medicine, jet propulsion, and early electronic computers.",
                "Redrew national borders and initiated post-war economic reconstruction frameworks.",
            ]),
            ("4. Key Lessons & Legacy", [
                "Demonstrated the critical role of diplomacy, early deterrence, and global alliances.",
                "Preserved historical archives to educate future generations on peace and resilience.",
                f"Generated offline by J.A.R.V.I.S. V6.5 on {datetime.date.today().isoformat()}.",
            ]),
        ]

    return [
        (f"1. Overview of {t}", [
            f"{t} encompasses core principles, systems, and real-world workflows driving modern innovation.",
            "Combines structured design, reliability, and measurable outcomes across domains.",
            "Rapidly evolving through automation, data-driven insight, and specialized tooling.",
        ]),
        ("2. Core Architecture & Concepts", [
            f"Foundational components of {t} rely on modular building blocks and clear interfaces.",
            "Balances efficiency, scalability, and maintainability under real-world constraints.",
            "Integrates diagnostics and feedback loops for continuous improvement.",
        ]),
        ("3. Practical Applications", [
            f"Widely applied in engineering, education, productivity, and automated systems.",
            "Reduces manual repetition while improving consistency and execution speed.",
            "Empowers teams and individuals to solve complex problems systematically.",
        ]),
        ("4. Future Outlook & Summary", [
            f"Next-generation developments in {t} emphasize offline autonomy and privacy.",
            "Human-in-the-loop oversight ensures safe, reliable real-world deployment.",
            f"Compiled 100% offline by J.A.R.V.I.S. V6.5 ({datetime.date.today().isoformat()}).",
        ]),
    ]


def generate_pdf(topic: str, ollama_model: Optional[str] = None, open_file: bool = True) -> tuple[str, str]:
    """Generate a multi-section formatted PDF report in generated/pdfs/."""
    os.makedirs(PDF_DIR, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"{_slug(topic)}_{ts}.pdf"
    fpath = os.path.join(PDF_DIR, fname)

    sections = _synthesize_sections(topic, ollama_model=ollama_model)
    w, h = 1240, 1754
    img = Image.new("RGB", (w, h), (248, 250, 252))
    draw = ImageDraw.Draw(img)

    # Stark-inspired dark navy header banner
    draw.rectangle((0, 0, w, 240), fill=(6, 16, 36))
    draw.rectangle((0, 234, w, 240), fill=(255, 183, 3))

    f_tag = _load_font(22, bold=True)
    f_title = _load_font(48, bold=True)
    f_sub = _load_font(24)
    f_h2 = _load_font(30, bold=True)
    f_body = _load_font(24)

    draw.text((80, 52), "J.A.R.V.I.S. V6.5 // OFFLINE BRIEFING DOCUMENT", fill=(0, 240, 255), font=f_tag)
    draw.text((80, 98), topic.strip().title()[:42], fill=(255, 255, 255), font=f_title)
    draw.text((80, 174), f"Generated {datetime.datetime.now().strftime('%B %d, %Y at %I:%M %p')}", fill=(148, 163, 184), font=f_sub)

    y = 300
    for heading, bullets in sections:
        draw.rectangle((80, y, 88, y + 36), fill=(255, 183, 3))
        draw.text((106, y), heading, fill=(15, 23, 42), font=f_h2)
        y += 56
        for b in bullets:
            wrapped = textwrap.wrap(b, width=72)
            for idx, line in enumerate(wrapped):
                prefix = "•  " if idx == 0 else "   "
                draw.text((108, y), prefix + line, fill=(51, 65, 85), font=f_body)
                y += 34
            y += 10
        y += 28
        if y > h - 180:
            break

    draw.line((80, h - 90, w - 80, h - 90), fill=(203, 213, 225), width=2)
    draw.text((80, h - 68), "Compiled offline by J.A.R.V.I.S. V6.5 Cognitive OS", fill=(100, 116, 139), font=_load_font(20))

    img.save(fpath, "PDF", resolution=150.0)
    if open_file and os.name == "nt":
        try:
            os.startfile(fpath)
        except Exception:
            pass
    return fname, fpath


def generate_pptx(topic: str, ollama_model: Optional[str] = None, open_file: bool = True) -> tuple[str, str]:
    """Generate a valid OpenXML .pptx presentation deck using Python stdlib zipfile."""
    os.makedirs(PPT_DIR, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"{_slug(topic)}_{ts}.pptx"
    fpath = os.path.join(PPT_DIR, fname)

    sections = _synthesize_sections(topic, ollama_model=ollama_model)
    slides_data: list[tuple[str, list[str]]] = [
        (topic.strip().title(), [
            "Autonomous Briefing Deck",
            f"Prepared Offline by J.A.R.V.I.S. V6.5 · {datetime.date.today().isoformat()}",
        ])
    ] + sections

    n = len(slides_data)

    def slide_xml(title: str, bullets: list[str], is_cover: bool = False) -> str:
        title_esc = html.escape(title)
        paras = []
        for idx, b in enumerate(bullets):
            b_esc = html.escape(b)
            sz = "2400" if is_cover else "2000"
            color = "FFD166" if (is_cover and idx == 0) else "E2E8F0"
            prefix = "" if is_cover else "• "
            paras.append(
                f'<a:p><a:pPr marL="228600" indent="-228600"/><a:r><a:rPr lang="en-US" sz="{sz}" dirty="0">'
                f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill></a:rPr>'
                f"<a:t>{prefix}{b_esc}</a:t></a:r></a:p>"
            )
        body_xml = "".join(paras)
        title_y = "1800000" if is_cover else "450000"
        title_sz = "4400" if is_cover else "3200"
        body_y = "3200000" if is_cover else "1450000"
        return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld>
    <p:bg><p:bgPr><a:solidFill><a:srgbClr val="060B16"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>
    <p:spTree>
      <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
      <p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>
      <p:sp>
        <p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr/></p:nvSpPr>
        <p:spPr><a:xfrm><a:off x="700000" y="{title_y}"/><a:ext cx="7744000" cy="950000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>
        <p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="en-US" sz="{title_sz}" b="1" dirty="0"><a:solidFill><a:srgbClr val="FFB703"/></a:solidFill></a:rPr><a:t>{title_esc}</a:t></a:r></a:p></p:txBody>
      </p:sp>
      <p:sp>
        <p:nvSpPr><p:cNvPr id="3" name="Content"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr/></p:nvSpPr>
        <p:spPr><a:xfrm><a:off x="700000" y="{body_y}"/><a:ext cx="7744000" cy="4500000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>
        <p:txBody><a:bodyPr wrap="square"/><a:lstStyle/>{body_xml}</p:txBody>
      </p:sp>
    </p:spTree>
  </p:cSld>
  <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sld>"""

    content_types_slides = "".join(
        f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        for i in range(1, n + 1)
    )
    content_types = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
  <Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>
  <Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>
  <Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>
  {content_types_slides}
</Types>"""

    root_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>
</Relationships>"""

    sld_ids = "".join(
        f'<p:sldId id="{256 + i}" r:id="rId{i + 1}"/>' for i in range(1, n + 1)
    )
    pres_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>
  <p:sldIdLst>{sld_ids}</p:sldIdLst>
  <p:sldSz cx="9144000" cy="6858000" type="screen4x3"/>
  <p:notesSz cx="6858000" cy="9144000"/>
</p:presentation>"""

    pres_rels_items = "".join(
        f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>'
        for i in range(1, n + 1)
    )
    pres_rels = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>
  {pres_rels_items}
</Relationships>"""

    slide_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
</Relationships>"""

    slide_layout = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">
  <p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld>
  <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sldLayout>"""

    layout_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>
</Relationships>"""

    slide_master = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld>
  <p:clrMap bg1="dk1" tx1="lt1" bg2="dk2" tx2="lt2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>
  <p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>
</p:sldMaster>"""

    master_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>
</Relationships>"""

    theme_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="JarvisTheme">
  <a:themeElements>
    <a:clrScheme name="Jarvis">
      <a:dk1><a:srgbClr val="060B16"/></a:dk1><a:lt1><a:srgbClr val="F8FAFC"/></a:lt1>
      <a:dk2><a:srgbClr val="0F172A"/></a:dk2><a:lt2><a:srgbClr val="CBD5E1"/></a:lt2>
      <a:accent1><a:srgbClr val="FFB703"/></a:accent1><a:accent2><a:srgbClr val="00F0FF"/></a:accent2>
      <a:accent3><a:srgbClr val="FB8500"/></a:accent3><a:accent4><a:srgbClr val="10B981"/></a:accent4>
      <a:accent5><a:srgbClr val="38BDF8"/></a:accent5><a:accent6><a:srgbClr val="F43F5E"/></a:accent6>
      <a:hlink><a:srgbClr val="00F0FF"/></a:hlink><a:folHlink><a:srgbClr val="FFB703"/></a:folHlink>
    </a:clrScheme>
    <a:fontScheme name="Jarvis"><a:majorFont><a:latin typeface="Segoe UI"/></a:majorFont><a:minorFont><a:latin typeface="Segoe UI"/></a:minorFont></a:fontScheme>
    <a:fmtScheme name="Jarvis"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst><a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst><a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme>
  </a:themeElements>
</a:theme>"""

    with zipfile.ZipFile(fpath, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("ppt/presentation.xml", pres_xml)
        zf.writestr("ppt/_rels/presentation.xml.rels", pres_rels)
        zf.writestr("ppt/slideLayouts/slideLayout1.xml", slide_layout)
        zf.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", layout_rels)
        zf.writestr("ppt/slideMasters/slideMaster1.xml", slide_master)
        zf.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", master_rels)
        zf.writestr("ppt/theme/theme1.xml", theme_xml)
        for i, (stitle, sbullets) in enumerate(slides_data, start=1):
            zf.writestr(f"ppt/slides/slide{i}.xml", slide_xml(stitle, sbullets, is_cover=(i == 1)))
            zf.writestr(f"ppt/slides/_rels/slide{i}.xml.rels", slide_rels)

    if open_file and os.name == "nt":
        try:
            os.startfile(fpath)
        except Exception:
            pass
    return fname, fpath


def generate_image(prompt: str, open_file: bool = True) -> tuple[str, str]:
    """Generate a high-res image via local SD WebUI (if running) or offline PIL holographic renderer."""
    os.makedirs(IMG_DIR, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"{_slug(prompt)}_{ts}.png"
    fpath = os.path.join(IMG_DIR, fname)

    # 1. Optional local Stable Diffusion WebUI on 127.0.0.1:7860
    try:
        payload = json.dumps({"prompt": prompt, "steps": 18, "width": 512, "height": 512}).encode("utf-8")
        req = urllib.request.Request(
            "http://127.0.0.1:7860/sdapi/v1/txt2img",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            import base64
            data = json.loads(resp.read().decode("utf-8"))
            imgs = data.get("images") or []
            if imgs:
                with open(fpath, "wb") as f:
                    f.write(base64.b64decode(imgs[0]))
                if open_file and os.name == "nt":
                    os.startfile(fpath)
                return fname, fpath
    except Exception:
        pass

    # 2. Pure-offline Stark Holographic / Cyber Art synthesis
    size = 900
    img = Image.new("RGB", (size, size), (4, 8, 18))
    draw = ImageDraw.Draw(img)
    cx, cy = size // 2, size // 2
    low = prompt.lower()
    is_ironman = any(k in low for k in ("iron man", "ironman", "stark", "tony", "mark"))

    # Background cyber grid
    for g in range(0, size, 45):
        draw.line((g, 0, g, size), fill=(10, 26, 48), width=1)
        draw.line((0, g, size, g), fill=(10, 26, 48), width=1)

    # Radial glow rings
    primary = (255, 183, 3) if is_ironman else (0, 240, 255)
    secondary = (220, 38, 38) if is_ironman else (56, 189, 248)
    for r in range(380, 40, -14):
        alpha_mix = (380 - r) / 380
        col = (
            int(12 + primary[0] * alpha_mix * 0.45),
            int(16 + primary[1] * alpha_mix * 0.40),
            int(28 + primary[2] * alpha_mix * 0.35),
        )
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=2)

    rng = random.Random(prompt)
    for _ in range(180):
        ang = rng.uniform(0, math.tau)
        rad = rng.uniform(110, 410)
        px = int(cx + math.cos(ang) * rad)
        py = int(cy + math.sin(ang) * rad)
        sz = rng.randint(1, 4)
        draw.ellipse((px - sz, py - sz, px + sz, py + sz), fill=primary)

    if is_ironman:
        # Stylized Iron Man helmet & glowing eyes + Arc Reactor chest emblem
        helmet = [(cx - 125, cy - 180), (cx + 125, cy - 180), (cx + 150, cy - 20), (cx + 100, cy + 150), (cx - 100, cy + 150), (cx - 150, cy - 20)]
        draw.polygon(helmet, fill=(138, 24, 24), outline=(255, 209, 102))
        faceplate = [(cx - 95, cy - 130), (cx + 95, cy - 130), (cx + 85, cy + 110), (cx - 85, cy + 110)]
        draw.polygon(faceplate, fill=(217, 155, 38), outline=(255, 243, 176))
        # Glowing white-cyan eyes
        draw.polygon([(cx - 75, cy - 35), (cx - 18, cy - 22), (cx - 24, cy - 4), (cx - 72, cy - 14)], fill=(224, 247, 255))
        draw.polygon([(cx + 75, cy - 35), (cx + 18, cy - 22), (cx + 24, cy - 4), (cx + 72, cy - 14)], fill=(224, 247, 255))
        # Chest arc reactor below
        draw.ellipse((cx - 58, cy + 185, cx + 58, cy + 301), fill=(15, 23, 42), outline=(0, 240, 255), width=5)
        draw.ellipse((cx - 30, cy + 213, cx + 30, cy + 273), fill=(224, 247, 255))
    else:
        # Futuristic holographic emblem
        for r, w_line in ((210, 4), (150, 3), (90, 3)):
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=secondary, width=w_line)
        draw.ellipse((cx - 42, cy - 42, cx + 42, cy + 42), fill=(255, 251, 235), outline=primary, width=4)

    draw.text((36, 28), "J.A.R.V.I.S. // SYNTHETIC VISUAL RENDER", fill=(0, 240, 255), font=_load_font(20, bold=True))
    draw.text((36, size - 52), f"PROMPT: {prompt[:56]}", fill=(255, 209, 102), font=_load_font(20))

    img.save(fpath, "PNG")
    if open_file and os.name == "nt":
        try:
            os.startfile(fpath)
        except Exception:
            pass
    return fname, fpath


def generate_code_project(prompt: str, ollama_model: Optional[str] = None, open_in_vscode: bool = True) -> tuple[str, str]:
    """Generate a real working code file (Java/Python/HTML/JS) and optionally open it in VS Code."""
    os.makedirs(CODE_DIR, exist_ok=True)
    low = prompt.lower()

    if "java" in low:
        fname = "Calculator.java" if "calc" in low else f"{_slug(prompt, 24).title()}.java"
        cls_name = os.path.splitext(fname)[0]
        code = _ask_ollama_json_or_text(f"Write clean runnable Java code for: {prompt}. Return ONLY Java code.", ollama_model)
        if not code or "class " not in code:
            code = f"""import java.util.Scanner;

public class {cls_name} {{
    public static double compute(double a, double b, char op) {{
        return switch (op) {{
            case '+' -> a + b;
            case '-' -> a - b;
            case '*' -> a * b;
            case '/' -> (b != 0) ? a / b : Double.NaN;
            default -> Double.NaN;
        }};
    }}

    public static void main(String[] args) {{
        Scanner sc = new Scanner(System.in);
        System.out.println("=== J.A.R.V.I.S. Java Calculator ===");
        System.out.print("Enter first number: ");
        double a = sc.nextDouble();
        System.out.print("Operator (+, -, *, /): ");
        char op = sc.next().charAt(0);
        System.out.print("Enter second number: ");
        double b = sc.nextDouble();
        System.out.println("Result: " + compute(a, b, op));
        sc.close();
    }}
}}
"""
    elif "html" in low or "website" in low or "web" in low:
        fname = f"{_slug(prompt, 24)}.html"
        code = _ask_ollama_json_or_text(f"Write a single-file HTML/CSS/JS page for: {prompt}. Return ONLY HTML.", ollama_model)
        if not code or "<html" not in code.lower():
            code = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>{html.escape(prompt.title())}</title>
  <style>
    body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; background: #050814; color: #f8fafc; font-family: system-ui; }}
    .card {{ padding: 28px 34px; border-radius: 16px; background: #0c1428; border: 1px solid #ffb703; text-align: center; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>{html.escape(prompt.title())}</h1>
    <p>Generated offline by J.A.R.V.I.S. V6.5</p>
  </div>
</body>
</html>
"""
    else:
        fname = "calculator.py" if "calc" in low else f"{_slug(prompt, 24)}.py"
        code = _ask_ollama_json_or_text(f"Write clean Python 3 code for: {prompt}. Return ONLY Python code.", ollama_model)
        if not code:
            code = f'''"""Generated offline by J.A.R.V.I.S. V6.5: {prompt}"""


def main() -> None:
    print("J.A.R.V.I.S. Generated Script: {prompt}")


if __name__ == "__main__":
    main()
'''

    # Strip accidental markdown code fences if LLM included them
    code = re.sub(r"^```[a-zA-Z]*\n", "", code.strip())
    code = re.sub(r"\n```$", "", code).strip() + "\n"

    fpath = os.path.join(CODE_DIR, fname)
    with open(fpath, "w", encoding="utf-8") as f:
        f.write(code)

    if open_in_vscode:
        try:
            subprocess.Popen(["code", fpath], shell=True)
        except Exception:
            pass
    return fname, fpath
