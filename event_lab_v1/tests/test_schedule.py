import unittest
from pathlib import Path
from schedule import mac_plist
class ScheduleTests(unittest.TestCase):
    def test_schedule(self):
        a=mac_plist(Path('/tmp/my lab/python'),Path('/tmp/my lab/event_lab.py'),Path('/tmp/local state'))
        self.assertEqual(a['ProgramArguments'],['/tmp/my lab/python','/tmp/my lab/event_lab.py','--state','/tmp/local state'])
        self.assertEqual(a['StartCalendarInterval'],[{'Hour':9,'Minute':30},{'Hour':10,'Minute':15}])
        self.assertEqual(a['WorkingDirectory'],'/tmp/my lab')
