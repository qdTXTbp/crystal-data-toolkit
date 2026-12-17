"""Editable OOXML three-line tables for an existing publication record."""
from html import escape
from io import BytesIO
import re
from zipfile import ZipFile, ZIP_DEFLATED

from .result_tables import display

_TYPES = """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
_RELS = """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""


def paragraph(value, bold=False):
    text = escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", str(value)))
    text = text.replace("\n", '</w:t><w:br/><w:t xml:space="preserve">')
    weight = "<w:b/>" if bold else ""
    return (f'<w:p><w:r><w:rPr>{weight}<w:sz w:val="18"/></w:rPr>'
            f'<w:t xml:space="preserve">{text}</w:t></w:r></w:p>')


def document(title, tables, caption, cfg):
    width = round(cfg["width"] * 1440 / 25.4)
    landscape = width > 9638
    page = ('<w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>' if landscape
            else '<w:pgSz w:w="11906" w:h="16838"/>')
    body = ['<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>',
            paragraph(title, True)]
    for head, rows in tables:
        if not head:
            continue
        if len(head) > 63:
            raise ValueError("Word 表格最多 63 列，请取消 Word 附件或精简列。")
        body.append(f'<w:tbl><w:tblPr><w:tblW w:w="{width}" w:type="dxa"/>'
                    '<w:tblBorders><w:top w:val="single" w:sz="12"/>'
                    '<w:bottom w:val="single" w:sz="12"/></w:tblBorders></w:tblPr>'
                    '<w:tblGrid>' + f'<w:gridCol w:w="{width//len(head)}"/>'*len(head) + '</w:tblGrid>')
        for i, row in enumerate([head, *rows]):
            body.append('<w:tr>')
            if i == 0:
                body.append('<w:trPr><w:tblHeader/></w:trPr>')
            for value in row:
                body.append('<w:tc>')
                if i == 0:
                    body.append('<w:tcPr><w:tcBorders><w:bottom w:val="single" w:sz="6"/></w:tcBorders></w:tcPr>')
                body.append(paragraph(display(value, cfg["decimals"]), i == 0))
                body.append('</w:tc>')
            body.append('</w:tr>')
        body.append('</w:tbl><w:p/>')
    body.extend([paragraph(caption), '<w:sectPr>', page,
                 '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" '
                 'w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>'])
    stream = BytesIO()
    with ZipFile(stream,"w",ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml",_TYPES)
        package.writestr("_rels/.rels",_RELS)
        package.writestr("word/document.xml","".join(body))
    return stream.getvalue()
