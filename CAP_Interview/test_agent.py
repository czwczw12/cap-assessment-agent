import unittest
from unittest.mock import patch
from app import app
from agent import run,urgent,choices,SLOTS
class Interview(unittest.TestCase):
 def setUp(self):
    p=patch('agent.call',side_effect=OSError('offline'));p.start();self.addCleanup(p.stop)
    self.c=app.test_client()
 def turn(self,s='',prev=None,skip=False):
    state={k:prev[k] for k in ('records','asked','active')} if prev else {}
    return self.c.post('/turn',json=dict(text=s,skip=skip,**state)).get_json()
 def test_complete(self):
    d=self.turn('干咳三天，没测体温。');self.assertEqual(d['active'],'breath')
    d=self.turn('没有气短，没有胸痛',d)
    self.assertEqual(d['active'],'trend');self.assertIn('三天',d['records']['onset'])
    d=self.turn('今天好转了，最高38.2度',d)
    self.assertIn('三天',d['records']['onset']);self.assertEqual(d['records']['temp'],'最高38.2度')
    d=self.turn('更正，最高体温37.8度',d)
    self.assertEqual(d['records']['temp'],'最高体温37.8度')
    self.assertNotIn(d['active'],d['asked'])
 def test_one_part(self):
    d=self.turn('胸痛两天，没咳嗽')
    self.assertEqual(d['active'],'breath')
    self.assertNotIn('sputum',choices(d['records'],d['asked']))
    d=self.turn('没有',d);self.assertNotIn(d['active'],['breath','chest'])
 def test_omit(self):
    d=self.turn('我发热');seen=set()
    while d['active']:
        self.assertNotIn(d['active'],seen);seen.add(d['active'])
        d=self.turn(prev=d,skip=True)
    self.assertNotIn('breath',d['records']);self.assertNotIn('temp',seen)
 def test_negative(self):
    self.assertFalse(urgent('没有咯血，也没有胸痛'))
    self.assertTrue(urgent('没有胸痛，但喘不上气'))
    self.assertTrue(self.turn('嘴唇发紫')['urgent'])
 def test_service_error(self):
    d=self.turn('咳嗽两天');self.assertEqual((d['mode'],d['kb']),('rules','offline'))
 def test_skip_then_correct(self):
    d=self.turn('干咳');d=self.turn(prev=d,skip=True)
    d=self.turn('补充，走路时有点气短',d)
    self.assertIn('气短',d['records']['breath']);self.assertNotEqual(d['active'],'breath')
 def test_no_leak(self):
    self.turn('我发热');self.assertNotIn('temp',self.turn('干咳')['records'])
 def test_checked(self):
    self.assertEqual(self.c.post('/turn',json={'text':'x','active':'ABC'}).status_code,400)
    self.assertEqual(self.c.post('/turn',json={'text':' '}).status_code,400)
 def test_neg_cough(self):
    self.assertNotIn('sputum',choices({'cough':'没有'},[]))
 def test_edited(self):
    d=self.turn('三天前开始干咳')
    d['records']['onset']='四天前';d=self.turn('没有气短',d)
    self.assertEqual(d['records']['onset'],'四天前')
if __name__=='__main__':unittest.main()
