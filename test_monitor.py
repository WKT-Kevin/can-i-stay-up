import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
import monitor as m

begin = m.datetime(2026,12,26,12,tzinfo=m.BJ)
stop = begin + m.timedelta(days=1)
cfg = dict(wake_up="07:30",match_minutes=120,min_sleep_hours=6,teams=[])
row = dict(id=1,competition={"code":"PL"},status="TIMED",utcDate="2026-12-26T17:30:00Z",
           homeTeam={"name":"Hull"},awayTeam={"name":"Liverpool","tla":"LIV"})


def select(old=None, **changes):
    return m.select([{**row,**changes}],begin,stop,begin,cfg,old or {})


class Tests(unittest.TestCase):
    def test_window(self):
        self.assertFalse(select(status="SCHEDULED"))
        self.assertFalse(select(utcDate="2026-12-27T04:00:00Z"))
        self.assertFalse(select(utcDate="2026-12-26T03:59:00Z"))
        self.assertIn("4小时",m.render(select(),{},"",True))
        self.assertIn("已无睡眠时间",m.render(select(utcDate="2026-12-26T22:00:00Z"),{},"",True))

    def test_filter(self):
        self.assertTrue(m.team_match(row,["liv"]))
        self.assertFalse(m.team_match(row,["ARS"]))

    def test_calendar(self):
        day=begin.date()
        self.assertEqual(m.work_label(day,{str(day):False},{}),"调休上班")
        self.assertIn("未知",m.work_label(day,None,{}))
        self.assertEqual(m.work_label(day,None,{str(day):"off"}),"自定休息日")

    @patch("monitor.request")
    def test_send(self,request):
        with TemporaryDirectory() as d:
            path=m.Path(d)/"state.json"
            request.return_value={"code":1}
            with self.assertRaises(RuntimeError):
                m.deliver(select(),{},"","mock",path,"day")
            self.assertFalse(path.exists())
            request.return_value={"code":0}
            self.assertTrue(m.deliver(select(),{},"","mock",path,"day"))
            old=m.json.loads(path.read_text())["events"]
            self.assertFalse(m.deliver(select(),old,"","mock",path,"day"))
            self.assertEqual(request.call_count,2)
            self.assertIn("延期",m.render(select(old,status="POSTPONED"),old,"",False))
            self.assertIn("更新",m.render(select(old,utcDate="2026-12-26T18:00:00Z"),old,"",False))
            self.assertNotIn("Liverpool",path.read_text())

class ChineseLayout(unittest.TestCase):
    def test_chinese(self):
        match = dict(row,awayTeam=dict(id=64,name="Liverpool"))
        self.assertTrue(m.team_match(match, ["利物浦"]))
        events = select(awayTeam=match["awayTeam"])
        body = m.render(events, {}, "", True)
        for term in ("利物浦","次日 01:30","看完睡不够"):
            self.assertIn(term,body)
        self.assertNotIn("Liverpool",body)
        event = next(iter(events.values()))
        self.assertEqual(m.digest(event),m.digest({k:v for k,v in event.items() if k!="view"}))
