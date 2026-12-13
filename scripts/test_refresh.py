"""Offline regression checks; no network or API key required."""
import unittest,tempfile,json,re
from pathlib import Path
from unittest.mock import patch
import refresh as app

class RefreshTests(unittest.TestCase):
    def test_track_filters_and_nulls(self):
        configs={c['id']:c for c in app.TRACKS}
        self.assertTrue(app.groups({'title':'Midjourney product photography','text':None},configs['design']['angles']))
        self.assertFalse(app.groups({'title':'AI Excel tutorial'},configs['design']['angles']))
        self.assertTrue(app.groups({'title':'Claude Code debugging workflow'},configs['coding']['angles']))
        self.assertFalse(app.groups({'title':None,'text':None},configs['video']['angles']))

    def test_nonzero_and_unknown_prices_stop(self):
        for price in (1,None):
            app.SCHEMAS.clear()
            with patch.object(app,'cli',return_value={'price':{'type':'PER_CALL','amount':{'value':price}}}):
                with self.assertRaises(app.PolicyError):app.free_schema('/test')

    def test_stale_track_is_preserved_and_labelled(self):
        old={'generated':'2026-12-01T09:00:00+08:00','insights':{'findings':[],'topics':[{'h':'old','p':'evidence'}]},'yt':[],'tt':[],'rd':[],'runs':[]}
        tracks={c['id']:{**old,'id':c['id'],'name':c['name']} for c in app.TRACKS}
        def collect(config,previous):
            if config['id']=='video':raise RuntimeError('provider unavailable')
            return {**previous,'generated':app.NOW.isoformat(),'fresh':True,'notes':[]}
        with tempfile.TemporaryDirectory() as tmp,patch.object(app,'ROOT',Path(tmp)),patch.object(app,'collect_track',side_effect=collect):
            (Path(tmp)/'index.html').write_text('<script>window.DATA='+json.dumps({'tracks':tracks})+';</script>')
            app.build();d=json.loads((Path(tmp)/'status.json').read_text())
            self.assertFalse(d['tracks']['video']['fresh'])
            self.assertEqual(d['tracks']['video']['last_success'],old['generated'])
            self.assertTrue(d['tracks']['design']['fresh'])

    def test_policy_failure_never_writes_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(app,'ROOT',Path(tmp)),patch.object(app,'collect_track',side_effect=app.PolicyError('paid')):
            p=Path(tmp)/'index.html';original='<script>window.DATA={};</script>';p.write_text(original)
            with self.assertRaises(app.PolicyError):app.build()
            self.assertEqual(p.read_text(),original)
            self.assertFalse((Path(tmp)/'status.json').exists())

    def test_bad_links_rejected(self):
        self.assertEqual(app.safe_url('https://youtube.com.evil.example/'),'')
        self.assertEqual(app.safe_url('javascript:alert(1)'),'')

if __name__=='__main__':unittest.main()
