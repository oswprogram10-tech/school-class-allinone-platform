"""Pure PPTX slide extraction used by the Together Inquiry Lab."""

import base64
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from typing import Any, Dict, List


def extract_pptx_slides(file_bytes: bytes) -> List[Dict[str, Any]]:
    """Return slide text, formatting, speaker notes, and bounded image data."""
    slides_data = []
    with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
        slide_filenames = [
            filename for filename in zf.namelist()
            if re.match(r"^ppt/slides/slide\d+\.xml$", filename)
        ]

        def _slide_sort_key(name):
            match = re.search(r"slide(\d+)\.xml$", name)
            return int(match.group(1)) if match else 999999

        slide_filenames.sort(key=_slide_sort_key)

        try:
            if "ppt/presentation.xml" in zf.namelist() and "ppt/_rels/presentation.xml.rels" in zf.namelist():
                rels_root = ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
                rid_to_target = {}
                for rel in rels_root:
                    rid = rel.attrib.get("Id")
                    target = rel.attrib.get("Target", "")
                    if target.startswith("slides/"):
                        rid_to_target[rid] = f"ppt/{target}"
                    elif target.startswith("/ppt/slides/"):
                        rid_to_target[rid] = target.lstrip("/")

                pres_root = ET.fromstring(zf.read("ppt/presentation.xml"))
                ordered_slides = []
                for elem in pres_root.iter():
                    if elem.tag.endswith("sldId"):
                        rid = elem.attrib.get(
                            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
                        ) or elem.attrib.get("id")
                        if rid in rid_to_target and rid_to_target[rid] in zf.namelist():
                            ordered_slides.append(rid_to_target[rid])
                if ordered_slides:
                    slide_filenames = ordered_slides
        except Exception:
            pass

        for idx, slide_name in enumerate(slide_filenames, start=1):
            slide_root = ET.fromstring(zf.read(slide_name))
            slide_title = ""
            paragraphs = []
            formatted_paragraphs = []

            for shape in slide_root.iter():
                if not shape.tag.endswith("}sp"):
                    continue
                is_title = any(
                    placeholder.attrib.get("type", "") in ("title", "ctrTitle")
                    for placeholder in shape.iter()
                    if placeholder.tag.endswith("}ph")
                )

                shape_paras = []
                shape_rich = []
                for paragraph in shape.iter():
                    if not paragraph.tag.endswith("}p"):
                        continue
                    align = "left"
                    for child in paragraph:
                        if child.tag.endswith("}pPr"):
                            alignment = child.attrib.get("algn", "")
                            if alignment == "ctr":
                                align = "center"
                            elif alignment in ("r", "dist"):
                                align = "right"
                            elif alignment == "l":
                                align = "left"

                    runs = []
                    for run in paragraph:
                        if not run.tag.endswith("}r"):
                            continue
                        run_text = ""
                        bold = False
                        italic = False
                        color = None
                        for elem in run:
                            if elem.tag.endswith("}rPr"):
                                bold = elem.attrib.get("b") in ("1", "true")
                                italic = elem.attrib.get("i") in ("1", "true")
                                for color_elem in elem.iter():
                                    if color_elem.tag.endswith("}srgbClr"):
                                        color = "#" + color_elem.attrib.get("val", "")
                            elif elem.tag.endswith("}t") and elem.text:
                                run_text += elem.text
                        if run_text:
                            runs.append({"text": run_text, "bold": bold, "italic": italic, "color": color})

                    full_line = "".join(run["text"] for run in runs).strip()
                    if full_line:
                        shape_paras.append(full_line)
                        shape_rich.append({"text": full_line, "runs": runs, "align": align})

                if shape_paras:
                    if is_title and not slide_title:
                        slide_title = shape_paras[0]
                        if len(shape_paras) > 1:
                            paragraphs.extend(shape_paras[1:])
                            formatted_paragraphs.extend(shape_rich[1:])
                    else:
                        paragraphs.extend(shape_paras)
                        formatted_paragraphs.extend(shape_rich)

            if not slide_title:
                if paragraphs:
                    slide_title = paragraphs.pop(0)
                    if formatted_paragraphs:
                        formatted_paragraphs.pop(0)
                else:
                    slide_title = f"슬라이드 {idx}"

            image_rels = {}
            notes = ""
            base_name = slide_name.split("/")[-1]
            slide_rels_path = f"ppt/slides/_rels/{base_name}.rels"
            if slide_rels_path in zf.namelist():
                try:
                    srels_root = ET.fromstring(zf.read(slide_rels_path))
                    for rel in srels_root:
                        rel_type = rel.attrib.get("Type", "")
                        target = rel.attrib.get("Target", "")
                        rid = rel.attrib.get("Id", "")
                        if "notesSlide" in rel_type:
                            note_path = f"ppt/{target}" if not target.startswith("ppt/") else target
                            note_path = note_path.replace("slides/../", "")
                            if note_path in zf.namelist():
                                note_root = ET.fromstring(zf.read(note_path))
                                note_lines = [
                                    elem.text for elem in note_root.iter()
                                    if elem.tag.endswith("}t") and elem.text
                                ]
                                notes = " ".join(note_lines).strip()
                        elif "image" in rel_type:
                            image_path = target.replace("../", "ppt/")
                            if not image_path.startswith("ppt/"):
                                image_path = f"ppt/{image_path.lstrip('/')}"
                            if image_path in zf.namelist():
                                image_rels[rid] = image_path
                except Exception:
                    pass

            if not notes:
                direct_note_path = f"ppt/notesSlides/notesSlide{idx}.xml"
                if direct_note_path in zf.namelist():
                    try:
                        note_root = ET.fromstring(zf.read(direct_note_path))
                        note_lines = [
                            elem.text for elem in note_root.iter()
                            if elem.tag.endswith("}t") and elem.text
                        ]
                        notes = " ".join(note_lines).strip()
                    except Exception:
                        pass

            slide_images = []
            used_rids = set()
            for blip in slide_root.iter():
                if blip.tag.endswith("}blip"):
                    for key, value in blip.attrib.items():
                        if key.endswith("}embed") and value in image_rels and value not in used_rids:
                            used_rids.add(value)
                            image_path = image_rels[value]
                            try:
                                image_bytes = zf.read(image_path)
                                if len(image_bytes) <= 4 * 1024 * 1024:
                                    extension = image_path.split(".")[-1].lower()
                                    mime = {
                                        "png": "image/png",
                                        "jpg": "image/jpeg",
                                        "jpeg": "image/jpeg",
                                        "gif": "image/gif",
                                        "webp": "image/webp",
                                        "svg": "image/svg+xml",
                                    }.get(extension, "image/png")
                                    data = base64.b64encode(image_bytes).decode("ascii")
                                    slide_images.append({
                                        "rId": value,
                                        "name": image_path.split("/")[-1],
                                        "mime": mime,
                                        "data_url": f"data:{mime};base64,{data}",
                                    })
                            except Exception:
                                pass

            slides_data.append({
                "index": idx,
                "title": slide_title,
                "paragraphs": paragraphs,
                "formatted_paragraphs": formatted_paragraphs,
                "images": slide_images,
                "notes": notes,
            })

    return slides_data
