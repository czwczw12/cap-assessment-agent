import unittest,io
from docx import Document
from app import app

class Report(unittest.TestCase):
 def setUp(self):
    self.c=app.test_client()
 def both(self,data):
    r=self.c.post('/report',json=data)
    self.assertEqual(r.status_code,200)
    q=self.c.post('/report.docx',json={**data,'timestamp':r.json['timestamp']})
    self.assertEqual(q.status_code,200)
    self.assertIn('attachment',q.headers['Content-Disposition'])
    self.assertIn('no-store',q.headers['Cache-Control'])
    doc=Document(io.BytesIO(q.data))
    self.assertEqual([[list(c.text for c in row.cells) for row in t.rows] for t in doc.tables],[g['rows'] for g in r.json['groups']])
    self.assertEqual(sum(len(t.rows) for t in doc.tables),11)
    return r.json,doc
 def test_latest(self):
    v,d=self.both({'records':{'chief':'最初没测体温','temp':'更正为37.8度','chest':'没有胸痛'},'skipped':['meds','temp']})
    self.assertEqual(d.tables[1].cell(0,1).text,'更正为37.8度')
    self.assertEqual(d.tables[2].cell(1,1).text,'已跳过')
    self.assertEqual(d.tables[0].cell(1,1).text,'未提供')
 def test_urgent(self):
    v,d=self.both({'records':{},'trigger':'喘不上气','halt':True})
    self.assertTrue(v['warning'])
    self.assertIn('喘不上气',''.join(p.text for p in d.paragraphs))
 def test_edit_safety(self):
    self.assertTrue(self.both({'records':{'chief':'嘴唇发紫'}})[0]['warning'])
 def test_text(self):
    self.both({'records':{'chief':'测试 <&> 38.2℃','onset':'四天前','trend':'加重'*300}})
 def test_reject(self):
    for x in [{}, {'records':{'other':'a'}},{'records':{'chief':'a\0'}},{'records':{'chief':'x'*601}}]:
        self.assertEqual(self.c.post('/report.docx',json=x).status_code,400)

