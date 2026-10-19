import base64
import io
import unittest
import zipfile

from cloud.inquiry_pptx import extract_pptx_slides


P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def make_pptx():
    slide = f'''<?xml version="1.0" encoding="UTF-8"?>
<p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}" xmlns:r="{R_NS}">
  <p:cSld><p:spTree>
    <p:sp><p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr><p:txBody>
      <a:p><a:pPr algn="ctr"/><a:r><a:rPr b="1" i="1"><a:solidFill><a:srgbClr val="123456"/></a:solidFill></a:rPr><a:t>발표 제목</a:t></a:r></a:p>
    </p:txBody></p:sp>
    <p:sp><p:txBody><a:p><a:pPr algn="r"/><a:r><a:rPr/><a:t>핵심 내용</a:t></a:r></a:p></p:txBody></p:sp>
    <p:pic><p:blipFill><a:blip r:embed="rIdImage"/></p:blipFill></p:pic>
  </p:spTree></p:cSld>
</p:sld>'''
    notes = f'''<?xml version="1.0" encoding="UTF-8"?>
<p:notes xmlns:p="{P_NS}" xmlns:a="{A_NS}"><a:t>발표자 노트</a:t></p:notes>'''
    relationships = f'''<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rIdImage" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/pixel.png"/>
</Relationships>'''
    presentation = f'''<?xml version="1.0" encoding="UTF-8"?>
<p:presentation xmlns:p="{P_NS}" xmlns:r="{R_NS}"><p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst></p:presentation>'''
    presentation_rels = '''<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/>
</Relationships>'''
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("ppt/presentation.xml", presentation)
        archive.writestr("ppt/_rels/presentation.xml.rels", presentation_rels)
        archive.writestr("ppt/slides/slide1.xml", slide)
        archive.writestr("ppt/slides/_rels/slide1.xml.rels", relationships)
        archive.writestr("ppt/notesSlides/notesSlide1.xml", notes)
        archive.writestr("ppt/media/pixel.png", b"small-image-data")
    return buffer.getvalue()


class InquiryPptxExtractionTests(unittest.TestCase):
    def test_extracts_slide_text_formatting_notes_and_bounded_image(self):
        slides = extract_pptx_slides(make_pptx())

        self.assertEqual(len(slides), 1)
        slide = slides[0]
        self.assertEqual(slide["index"], 1)
        self.assertEqual(slide["title"], "발표 제목")
        self.assertEqual(slide["paragraphs"], ["핵심 내용"])
        self.assertEqual(slide["formatted_paragraphs"][0]["align"], "right")
        self.assertEqual(slide["formatted_paragraphs"][0]["runs"][0]["text"], "핵심 내용")
        self.assertEqual(slide["notes"], "발표자 노트")
        self.assertEqual(len(slide["images"]), 1)
        self.assertEqual(slide["images"][0]["mime"], "image/png")
        self.assertEqual(
            slide["images"][0]["data_url"],
            "data:image/png;base64," + base64.b64encode(b"small-image-data").decode("ascii"),
        )

    def test_empty_presentation_archive_returns_no_slides(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w"):
            pass
        self.assertEqual(extract_pptx_slides(buffer.getvalue()), [])


if __name__ == "__main__":
    unittest.main()
