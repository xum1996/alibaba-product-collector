"""Append literal upload cells while preserving the native XLSX package."""
import copy
import hashlib
import math
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from .core import colnum, colname

NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
RNS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PNS = 'http://schemas.openxmlformats.org/package/2006/relationships'

def q(name): return '{'+NS+'}'+name

def write_workbook(template, output, payload, allow_template_change=False):
    template, output = Path(template), Path(output)
    if template.resolve() == output.resolve():
        raise ValueError('Output must differ from the source template')
    expected = payload.get('template_sha256')
    if expected and hashlib.sha256(template.read_bytes()).hexdigest() != expected and not allow_template_change:
        raise ValueError('Template differs from saved mapping; inspect headers first, then explicitly allow the reviewed template')
    with zipfile.ZipFile(template) as z:
        workbook = ET.fromstring(z.read('xl/workbook.xml'))
        sheets = workbook.find(q('sheets'))
        sheet = next((s for s in sheets if s.get('name')=='Template'), None)
        if sheet is None: raise ValueError('Expected native Template worksheet')
        rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
        target = next(r.get('Target') for r in rels if r.get('Id')==sheet.get('{'+RNS+'}id'))
        path = target.lstrip('/') if target.startswith('/') else 'xl/'+target
        if '..' in path.split('/'): raise ValueError('Unexpected sheet relationship')
        original = z.read(path).decode('utf8')
        root = ET.fromstring(original)
        data = root.find(q('sheetData'))
        if data is None or any(int(r.get('r','0')) > 2 for r in data):
            raise ValueError('Use a blank category template containing only its first two rows')
        styles = {}
        cols = root.find(q('cols'))
        if cols is not None:
            for c in cols:
                for n in range(int(c.get('min')),int(c.get('max'))+1): styles[n]=c.get('style','0')
        added = []
        for rownum, values in enumerate(payload['rows'],3):
            cells = []
            for col,value in sorted(values.items(),key=lambda item:colnum(item[0])):
                n=colnum(col)
                if n < 5 or n > payload['column_count']: raise ValueError('Column outside mapped product range')
                if value is None or value == '': continue
                cell=ET.Element(q('c'),{'r':col+str(rownum),'s':styles.get(n,'0')})
                if isinstance(value,(int,float)) and not isinstance(value,bool):
                    if not math.isfinite(value): raise ValueError('Non-finite cell value')
                    ET.SubElement(cell,q('v')).text=str(value)
                else:
                    text=str(value)
                    if any(ord(c)<32 and c not in '\t\n\r' for c in text): raise ValueError('Invalid XML control character')
                    if len(text)>32767: raise ValueError('Cell exceeds Excel character limit')
                    cell.set('t','inlineStr')
                    node=ET.SubElement(ET.SubElement(cell,q('is')),q('t'))
                    node.set('{http://www.w3.org/XML/1998/namespace}space','preserve')
                    node.text=text
                # Prefix-free fragment under the native default namespace. Escape is handled by ET.
                xml=ET.tostring(cell,encoding='unicode').replace('ns0:','').replace(':ns0','')
                xml=re.sub(r' xmlns="[^"]+"','',xml,count=1)
                cells.append(xml)
            added.append('<row r="'+str(rownum)+'">'+''.join(cells)+'</row>')
        if '</sheetData>' not in original: raise ValueError('Unsupported template XML namespace prefix')
        changed=original.replace('</sheetData>',''.join(added)+'</sheetData>',1)
        changed=re.sub(r'<dimension\b[^>]*/>', '<dimension ref="A1:'+colname(payload['column_count'])+str(len(payload['rows'])+2)+'"/>', changed,count=1)
        ET.fromstring(changed)
        output.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as out:
            for info in z.infolist(): out.writestr(copy.copy(info),changed.encode('utf8') if info.filename==path else z.read(info.filename))
        with zipfile.ZipFile(output) as saved:
            if saved.testzip() is not None: raise ValueError('Corrupt saved workbook')
            assert set(saved.namelist())==set(z.namelist())
            assert all(z.read(n)==saved.read(n) for n in z.namelist() if n!=path)
            tree=ET.fromstring(saved.read(path))
            assert len(tree.find(q('sheetData')))==len(data)+len(payload['rows'])
            for tag in ('sheetProtection','dataValidations','mergeCells','cols'):
                before,after=root.find(q(tag)),tree.find(q(tag))
                assert (ET.tostring(before) if before is not None else None)==(ET.tostring(after) if after is not None else None)
    return {'rows':len(payload['rows']),'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'native_parts_preserved':True}
