"""视频由本人上传后，补填可编辑PDF并另存，不修改原文档。需pypdf。"""
import argparse
from pathlib import Path
from urllib.parse import urlsplit
from pypdf import PdfReader,PdfWriter
from pypdf.annotations import Link
from pypdf.generic import NameObject,NumberObject,DictionaryObject

ROOT = Path(__file__).resolve().parents[1]


def fill(video,repository,output):
    for value in [video,repository]:
        parsed = urlsplit(value)
        if parsed.scheme != 'https' or not parsed.netloc or any(ord(c)<32 for c in value):
            raise ValueError('链接必须为不含控制字符的HTTPS地址')
    source = ROOT/'docs/设计文档.pdf'
    if output.resolve() == source.resolve():
        raise ValueError('请另存提交版，保留原始PDF')
    writer = PdfWriter()
    writer.clone_document_from_reader(PdfReader(source))
    values = {'repositoryurl':repository,'videourl':video}
    if set(values)-set(writer.get_fields() or {}):
        raise ValueError('PDF表单字段不完整')
    for page in writer.pages:
        for reference in page.get('/Annots',[]):
            widget = reference.get_object()
            if widget.get('/Subtype') == '/Widget':
                widget[NameObject('/BS')] = DictionaryObject({NameObject('/W'):NumberObject(0)})
    writer.update_page_form_field_values(None,values,auto_regenerate=False)
    for page_index,page in enumerate(writer.pages):
        for reference in list(page.get('/Annots',[])):
            widget = reference.get_object()
            name = widget.get('/T')
            if name in values:
                rect = tuple(widget['/Rect'])
                for existing in list(page.get('/Annots',[])):
                    annotation = existing.get_object()
                    if annotation.get('/Subtype') == '/Link' and tuple(annotation.get('/Rect',[])) == rect:
                        page['/Annots'].remove(existing)
                writer.add_annotation(page_index,Link(rect=rect,url=values[name]))
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('wb') as stream:
        writer.write(stream)
    final = PdfReader(output)
    final_fields = final.get_fields()
    for name,value in values.items():
        assert final_fields[name]['/V'] == value
    for page in final.pages:
        for reference in page.get('/Annots',[]):
            widget = reference.get_object()
            if widget.get('/T') in values:
                assert widget['/V'] == values[widget['/T']]
                assert widget.get('/AP',{}).get('/N')
    print(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--video',required=True)
    parser.add_argument('--repository',default='https://github.com/EliSpectre/oop-board-platform-stage2')
    parser.add_argument('--output',type=Path,default=ROOT/'docs/设计文档_提交版.pdf')
    args = parser.parse_args()
    fill(args.video,args.repository,args.output)
