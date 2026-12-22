"""For you (taste.py): the line fitted on your own star ratings, and where it is left out."""

import unittest

from harbinger import taste

CFG = {"taste": {"min_rated": 4, "weights": {"mc": 1.0, "us": 0.0, "rating": 0.0}, "hours_cap": 40}}


def row(mc=None, stars=None, hours=None, **kw):
    return {"mc": mc, "stars": stars, "hours": hours, **kw}


class Taste(unittest.TestCase):
    def test_higher_review_scores_predict_more_stars_when_you_rate_that_way(self):
        rows = [row(60, 2, 10), row(70, 3, 10), row(80, 4, 10), row(90, 5, 10), row(85), row(65)]
        info = taste.attach(rows, CFG)
        self.assertEqual(info, {"rated": 4})
        self.assertAlmostEqual(rows[4]["taste"], 4.5)
        self.assertAlmostEqual(rows[5]["taste"], 2.5)

    def test_your_stars_never_reach_the_page(self):
        rows = [row(60, 2, 10), row(70, 3, 10), row(80, 4, 10), row(90, 5, 10)]
        taste.attach(rows, CFG)
        self.assertFalse(any("stars" in r for r in rows))


if __name__ == "__main__":
    unittest.main()
