"""报告用矢量 UML 绘制器，同时保存 PDF 和可编辑 SVG。"""
from pathlib import Path
import html
import math
from reportlab.pdfgen import canvas


class UML:
    def __init__(self,directory,name,width,height):
        self.directory,self.name,self.width,self.height = Path(directory),name,width,height
        self.directory.mkdir(parents=True,exist_ok=True)
        self.pdf = canvas.Canvas(str(self.directory/(name+'.pdf')),pagesize=(width,height))
        self.pdf.setTitle(name)
        self.pdf.setAuthor('连牛 2026214251')
        self.svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
                    '<rect width="100%" height="100%" fill="white"/>']

    def text(self,x,y,value,size=18,center=False,bold=False):
        self.pdf.setFillColorRGB(.05,.05,.05)
        self.pdf.setFont('Helvetica-Bold' if bold else 'Helvetica',size)
        (self.pdf.drawCentredString if center else self.pdf.drawString)(x,self.height-y,value)
        self.svg.append(f'<text x="{x}" y="{y}" font-family="Arial,sans-serif" font-size="{size}" text-anchor="{"middle" if center else "start"}" font-weight="{"bold" if bold else "normal"}">{html.escape(value)}</text>')

    def line(self,points,end=None,dashed=False):
        self.pdf.setStrokeColorRGB(.1,.1,.1)
        self.pdf.setLineWidth(1.5)
        self.pdf.setDash([7,5] if dashed else [])
        p = self.pdf.beginPath()
        p.moveTo(points[0][0],self.height-points[0][1])
        for x,y in points[1:]:
            p.lineTo(x,self.height-y)
        self.pdf.drawPath(p)
        self.pdf.setDash([])
        self.svg.append('<polyline points="'+' '.join(f'{x},{y}' for x,y in points)+'" fill="none" stroke="#222" stroke-width="1.5"'+(' stroke-dasharray="7 5"' if dashed else '')+'/>')
        if end:
            a,b = points[-2:]
            length = math.hypot(b[0]-a[0],b[1]-a[1])
            ux,uy = (b[0]-a[0])/length,(b[1]-a[1])/length
            size = 18 if end == 'triangle' else 12
            vertices = [(b[0]-size*ux-7*uy,b[1]-size*uy+7*ux),b,(b[0]-size*ux+7*uy,b[1]-size*uy-7*ux)]
            p = self.pdf.beginPath()
            p.moveTo(vertices[0][0],self.height-vertices[0][1])
            for x,y in vertices[1:]:
                p.lineTo(x,self.height-y)
            if end == 'triangle':
                p.close()
            self.pdf.setFillColorRGB(1,1,1)
            self.pdf.drawPath(p,fill=int(end == 'triangle'),stroke=1)
            tag = 'polygon' if end == 'triangle' else 'polyline'
            self.svg.append(f'<{tag} points="'+' '.join(f'{x},{y}' for x,y in vertices)+'" fill="'+('white' if end == 'triangle' else 'none')+'" stroke="#222" stroke-width="1.5"/>')

    def box(self,x,y,width,title,attrs,methods):
        ah = max(20,len(attrs)*24+8)
        height = 38+ah+len(methods)*24+12
        self.pdf.setStrokeColorRGB(.1,.1,.1)
        self.pdf.setLineWidth(1.6)
        self.pdf.rect(x,self.height-y-height,width,height)
        self.svg.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="white" stroke="#222" stroke-width="1.6"/>')
        for ly in (y+38,y+38+ah):
            self.line([(x,ly),(x+width,ly)])
        self.text(x+width/2,y+26,title,19,True,True)
        for i,value in enumerate(attrs):
            self.text(x+10,y+60+i*24,value,17)
        for i,value in enumerate(methods):
            self.text(x+10,y+38+ah+25+i*24,value,17)
        return height

    def save(self):
        self.pdf.showPage()
        self.pdf.save()
        (self.directory/(self.name+'.svg')).write_text('\n'.join(self.svg+['</svg>']),encoding='utf-8')
