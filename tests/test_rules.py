import copy
import csv
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from collector.core import ROOT, build, gallery_images, price, profile, read, validate_record, write_csv
from collector.workbook import NS, write_workbook

def record():
    return {'model':'DEMO-48X','source_model':'DEMO-48X','short_model':'DEMO-48X','category':'Ethernet Switch',
            'title':'DEMO-48X Ethernet Switch 48x1GbE RJ45 4x10GbE SFP+ Managed Campus Office Network Infrastructure',
            'source_price':'1000','currency':'USD','source_url':'https://example.com/demo','captured_at':'EXAMPLE ONLY',
            'scope_reviewed':True,'specifications_reviewed':True,'gallery_order_verified':True,'price_verified':True,
            'brand':'Example','standalone_brands':['Example'],
            'image_urls':['https://raw.githubusercontent.com/example/images/'+'a'*40+'/demo.jpg'],
            'attributes':{'Port Configuration':'48x1GbE RJ45 + 4x10GbE SFP+'},'fields':{'AX':'48'},'pending':['Actual stock','Packing weight']}

class Rules(unittest.TestCase):
    def test_currency_discount_and_rounding(self):
        r=profile('hpe')
        self.assertEqual(price('1000','USD',r),{'source_usd':'1000','unit_usd':600,'moq':10})
        self.assertEqual(price('502.50','USD',r)['unit_usd'],302)
        self.assertEqual(price('100','EUR',profile('cpu'))['unit_usd'],76)
        for amount in ('499.99','0','-1','NaN','1,000','1e3',''):
            with self.assertRaises(ValueError):price(amount,'USD',r)
    def test_moq_boundaries(self):
        r=copy.deepcopy(profile('cpu'));r['discount_multiplier']='1'
        for unit,quantity in [(50,100),(51,50),(100,50),(101,10),(1000,10),(1001,2)]:
            self.assertEqual(price(str(unit),'USD',r)['moq'],quantity)
        self.assertEqual(price('50.5','USD',r)['unit_usd'],51)
    def test_gallery_order(self):
        self.assertEqual(gallery_images(['1','2','3','4'],profile('gpu_all')),['3','4'])
        self.assertEqual(gallery_images(['1','2'],profile('gpu_all')),['1','2'])
        self.assertEqual(gallery_images(['1','2','3'],profile('gpu_msi')),['3','2','1'])
        self.assertEqual(gallery_images(['1','2'],profile('cpu')),['1'])
        self.assertEqual(gallery_images(['1','1','2','3'],profile('gpu_all')),['2','3'])
    def test_review_and_title_gates(self):
        r=profile('hpe');p=record();self.assertEqual(validate_record(p,r),[])
        for k in ['scope_reviewed','specifications_reviewed','gallery_order_verified','price_verified']:
            bad=copy.deepcopy(p);bad[k]=False;self.assertTrue(validate_record(bad,r))
        for title in ['too short',p['title']+' Wholesale',p['title'].replace('Ethernet Switch','Ethernet | Switch')]:
            bad=copy.deepcopy(p);bad['title']=title;self.assertTrue(validate_record(bad,r))
        bad=copy.deepcopy(p);bad['short_model']='X'*40;self.assertTrue(validate_record(bad,r))
        bad=copy.deepcopy(p);bad['image_urls'][0]=bad['image_urls'][0].replace('a'*40,'main');self.assertTrue(validate_record(bad,r))
    def test_mapping_and_pending(self):
        payload=build([record()],profile('hpe'));row=payload['rows'][0]
        self.assertEqual((row['BY'],row['CD'],row['CA'],row['CC']),(600,600,10,10))
        self.assertEqual(row['BZ'],'DEMO-48X');self.assertNotIn('CE',row)
        p=record();p['fields']['BY']=2
        with self.assertRaises(ValueError):build([p],profile('hpe'))
        p=record();p['attributes']['Long detail']='x'*71
        self.assertTrue(any(x['field']=='Long detail' for x in build([p],profile('hpe'))['pending']))
    def test_all_profiles(self):
        paths=list((ROOT/'profiles').glob('*.json'));self.assertEqual(len(paths),13)
        for path in paths:
            r=read(path);self.assertTrue(r['targets']);self.assertFalse(set(r['columns'].values())&set(r['blank_columns']))
            self.assertEqual(r['rounding'],'ROUND_HALF_UP')
            self.assertNotIn('C:/',path.read_text());self.assertNotIn('last_run',r)
    def test_csv_injection_is_literal(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'x.csv';write_csv(path,[{'title':'=1+1'}])
            with path.open(encoding='utf-8-sig') as f:self.assertEqual(list(csv.DictReader(f))[0]['title'],"'=1+1")

class NativeWorkbook(unittest.TestCase):
    def template(self,path):
        with zipfile.ZipFile(path,'w') as z:
            z.writestr('xl/workbook.xml',f'<workbook xmlns="{NS}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Template" sheetId="1" r:id="rId1"/></sheets></workbook>')
            z.writestr('xl/_rels/workbook.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
            z.writestr('xl/worksheets/sheet1.xml',f'<worksheet xmlns="{NS}"><dimension ref="A1:CW2"/><cols><col min="1" max="101" style="0"/></cols><sheetData><row r="1"/><row r="2"/></sheetData><sheetProtection sheet="1"/><dataValidations count="0"/></worksheet>')
            z.writestr('xl/comments1.xml','preserve this native content')
    def test_preserves_native_parts_and_literal_strings(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/'a.xlsx',Path(d)/'b.xlsx';self.template(a)
            p=build([record()],profile('hpe'));p['template_sha256']=None;p['rows'][0]['R']='=HYPERLINK("bad") & <literal>'
            report=write_workbook(a,b,p);self.assertTrue(report['native_parts_preserved'])
            with zipfile.ZipFile(b) as z:
                root=ET.fromstring(z.read('xl/worksheets/sheet1.xml'));cell=root.find(f'.//{{{NS}}}c[@r="R3"]')
                self.assertIsNone(cell.find('{'+NS+'}f'));self.assertEqual(cell.get('t'),'inlineStr')
                self.assertEqual(z.read('xl/comments1.xml'),b'preserve this native content')
            with self.assertRaises(ValueError):write_workbook(a,a,p)
            with self.assertRaises(ValueError):write_workbook(b,Path(d)/'c.xlsx',p)

class Images(unittest.TestCase):
    def test_white_padding_preserves_complete_exterior(self):
        from PIL import Image
        from collector.images import prepare_images
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);source=d/'source.png';Image.new('RGB',(400,100),'red').save(source)
            products=[{'model':'DEMO','source_images':[{'source_url':'https://example.com/demo.png','source_file':str(source)}]}]
            result=prepare_images(products,profile('cpu'),d/'out','demo/run')
            with Image.open(result[0]['file']) as im:
                self.assertEqual(im.size,(1254,1254));self.assertEqual(im.getpixel((0,0)),(255,255,255))
                self.assertGreater(im.getpixel((0,626))[0],240);self.assertLess(im.getpixel((0,626))[1],20)

if __name__=='__main__':unittest.main()
