import json
import os
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

import collect
from providers import chernivtsi

URL = chernivtsi.URL
TODAY = date(2026, 11, 21)


def page(day, rows=None, next_link=False):
    rows = rows or {str(g): "<u>з</u>" * 48 for g in range(1, 13)}
    body = "".join(f'<div id="inf{g}" data-id="{g}">{cells}</div>' for g, cells in rows.items())
    link = '<a href="/shutdowns/?next">Завтра</a>' if next_link else ""
    return f'{link}<div id="gsv"><ul><p>{day:%d.%m.%Y}</p>{body}'


class Collect(unittest.TestCase):
    def test_today_and_tomorrow(self):
        pages = {URL: page(TODAY, next_link=True), URL + "?next": page(date(2026, 11, 22))}
        self.assertEqual(sorted(chernivtsi.collect(pages.__getitem__, TODAY)), ["2026-11-21", "2026-11-22"])

    def test_tomorrow_still_dated_today_keeps_today(self):
        # 21.11 22:19-23:04 the link to tomorrow was up while its page still showed today's date
        pages = {URL: page(TODAY, next_link=True), URL + "?next": page(TODAY)}
        self.assertEqual(list(chernivtsi.collect(pages.__getitem__, TODAY)), ["2026-11-21"])

    def test_broken_tomorrow_still_fails(self):
        broken = {str(g): "<u>з</u>" * 47 for g in range(1, 13)}
        pages = {URL: page(TODAY, next_link=True), URL + "?next": page(date(2026, 11, 22), broken)}
        with self.assertRaises(ValueError):
            chernivtsi.collect(pages.__getitem__, TODAY)

    def test_outdated_today_fails(self):
        with self.assertRaises(ValueError):
            chernivtsi.collect({URL: page(date(2026, 11, 20))}.__getitem__, TODAY)

    def test_a_page_already_showing_tomorrow_gives_tomorrow_alone(self):
        # 19.12 from 19:34 both addresses showed only the next day
        pages = {URL: page(date(2026, 11, 22)), URL + "?next": page(date(2026, 11, 22))}
        self.assertEqual(list(chernivtsi.collect(pages.__getitem__, TODAY)), ["2026-11-22"])


class Update(unittest.TestCase):
    OLD = {str(g): "0" * 48 for g in range(1, 13)}
    NEXT = {str(g): "1" * 48 for g in range(1, 13)}

    def run_update(self, stored_day):
        start = Path.cwd()
        self.addCleanup(os.chdir, start)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        os.chdir(folder.name)
        Path("data").mkdir()
        target = Path("data/chernivtsi.json")
        target.write_text(json.dumps({"region": "chernivtsi", "updated": "2026-11-21T10:34:02+02:00",
                                      "checked": "2026-11-21T18:34:02+02:00", "days": {stored_day: self.OLD}}))
        now = datetime(2026, 11, 21, 19, 34, tzinfo=ZoneInfo("Europe/Kyiv"))
        with mock.patch.object(collect, "datetime", wraps=datetime) as clock, \
                mock.patch.object(collect, "fetch", lambda url: page(date(2026, 11, 22))):
            clock.now.return_value = now
            collect.update("chernivtsi")
        return json.loads(target.read_text())

    def test_tomorrow_joins_the_stored_today(self):
        saved = self.run_update("2026-11-21")
        self.assertEqual(saved["days"], {"2026-11-21": self.OLD, "2026-11-22": self.NEXT})
        self.assertEqual(saved["checked"], "2026-11-21T19:34:00+02:00")
        self.assertEqual(saved["updated"], "2026-11-21T19:34:00+02:00")

    def test_without_a_stored_today_tomorrow_alone_is_refused(self):
        with self.assertRaises(ValueError):
            self.run_update("2026-11-20")


if __name__ == "__main__":
    unittest.main()
