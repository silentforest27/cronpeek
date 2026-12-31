import unittest
from datetime import datetime, timezone

from cronpeek import parse, validate
from cronpeek.cron import explain


class ParseTests(unittest.TestCase):
    def test_basic_fields(self):
        job = parse("*/15 9-17 * * 1-5")
        self.assertTrue(job.matches(datetime(2025, 1, 6, 9, 0)))
        self.assertTrue(job.matches(datetime(2025, 1, 6, 9, 15)))
        self.assertFalse(job.matches(datetime(2025, 1, 6, 9, 7)))
        self.assertFalse(job.matches(datetime(2025, 1, 4, 9, 0)))

    def test_names(self):
        job = parse("0 0 1 jan mon")
        self.assertTrue(job.matches(datetime(2025, 1, 1, 0, 0)))
        # 2025-01-06 is a Monday
        self.assertTrue(job.matches(datetime(2025, 1, 6, 0, 0)))

    def test_weekday_monday_alias(self):
        job = parse("0 0 * * monday")
        # 2025-01-06 is a Monday
        self.assertTrue(job.matches(datetime(2025, 1, 6, 0, 0)))
        # 2025-01-05 is a Sunday
        self.assertFalse(job.matches(datetime(2025, 1, 5, 0, 0)))

    def test_special_strings(self):
        job = parse("@daily")
        self.assertEqual(job.expression, "0 0 * * *")
        self.assertTrue(job.matches(datetime(2025, 3, 4, 0, 0)))

    def test_step_single_value(self):
        job = parse("5/10 * * * *")
        self.assertTrue(job.matches(datetime(2025, 1, 1, 0, 5)))
        self.assertTrue(job.matches(datetime(2025, 1, 1, 0, 15)))
        self.assertTrue(job.matches(datetime(2025, 1, 1, 0, 55)))

    def test_list_and_range(self):
        job = parse("0,30 9,17 * * *")
        self.assertTrue(job.matches(datetime(2025, 1, 1, 9, 0)))
        self.assertTrue(job.matches(datetime(2025, 1, 1, 17, 30)))
        self.assertFalse(job.matches(datetime(2025, 1, 1, 10, 0)))

    def test_question_mark(self):
        job = parse("? * * * *")
        self.assertTrue(job.matches(datetime(2025, 1, 1, 0, 0)))
        self.assertTrue(job.matches(datetime(2025, 1, 1, 0, 59)))

    def test_weekday_sunday_conversion(self):
        job = parse("0 0 * * 0")
        # 2025-01-05 is a Sunday
        self.assertTrue(job.matches(datetime(2025, 1, 5, 0, 0)))
        self.assertFalse(job.matches(datetime(2025, 1, 6, 0, 0)))

    def test_vixie_or_semantics(self):
        job = parse("0 0 1 * 1")
        # day-of-month restricted and day-of-week restricted => OR
        self.assertTrue(job.matches(datetime(2025, 1, 1, 0, 0)))  # dom match
        # 2025-01-06 is Monday
        self.assertTrue(job.matches(datetime(2025, 1, 6, 0, 0)))  # dow match
        self.assertFalse(job.matches(datetime(2025, 1, 7, 0, 0)))

    def test_invalid_field_count(self):
        with self.assertRaises(ValueError):
            parse("* * *")

    def test_invalid_value(self):
        with self.assertRaises(ValueError):
            parse("60 * * * *")

    def test_invalid_step(self):
        with self.assertRaises(ValueError):
            parse("*/0 * * * *")

    def test_invalid_range(self):
        with self.assertRaises(ValueError):
            parse("10-5 * * * *")

    def test_reboot_rejected(self):
        with self.assertRaises(ValueError):
            parse("@reboot")

    def test_validate(self):
        self.assertTrue(validate("0 * * * *"))
        with self.assertRaises(ValueError):
            validate("bad")

    def test_normalized_expression(self):
        job = parse("  */15   9-17 * * 1-5  ")
        self.assertEqual(job.expression, "*/15 9-17 * * 1-5")


class SchedulingTests(unittest.TestCase):
    def test_next(self):
        job = parse("0 * * * *")
        runs = job.next(datetime(2025, 1, 1, 0, 30), count=3)
        self.assertEqual(
            runs,
            [
                datetime(2025, 1, 1, 1, 0),
                datetime(2025, 1, 1, 2, 0),
                datetime(2025, 1, 1, 3, 0),
            ],
        )

    def test_next_zero(self):
        job = parse("* * * * *")
        self.assertEqual(job.next(datetime(2025, 1, 1, 0, 0), count=0), [])

    def test_next_multiple_leap_days(self):
        job = parse("0 0 29 2 *")
        self.assertEqual(
            job.next(datetime(2020, 3, 1, 0, 0), count=3),
            [
                datetime(2024, 2, 29, 0, 0),
                datetime(2028, 2, 29, 0, 0),
                datetime(2032, 2, 29, 0, 0),
            ],
        )

    def test_next_century_leap_day(self):
        job = parse("0 0 29 2 *")
        self.assertEqual(
            job.next(datetime(2096, 3, 1, 0, 0), count=2),
            [
                datetime(2104, 2, 29, 0, 0),
                datetime(2108, 2, 29, 0, 0),
            ],
        )

    def test_next_no_occurrence_terminates(self):
        job = parse("0 0 30 2 *")
        self.assertEqual(job.next(datetime(2025, 1, 1, 0, 0), count=1), [])

    def test_previous(self):
        job = parse("0 * * * *")
        runs = job.previous(datetime(2025, 1, 1, 2, 30), count=3)
        self.assertEqual(
            runs,
            [
                datetime(2025, 1, 1, 2, 0),
                datetime(2025, 1, 1, 1, 0),
                datetime(2025, 1, 1, 0, 0),
            ],
        )

    def test_previous_strict(self):
        job = parse("0 * * * *")
        runs = job.previous(datetime(2025, 1, 1, 2, 0), count=1)
        self.assertEqual(runs, [datetime(2025, 1, 1, 1, 0)])

    def test_previous_multiple_leap_days(self):
        job = parse("0 0 29 2 *")
        self.assertEqual(
            job.previous(datetime(2032, 3, 1, 0, 0), count=2),
            [
                datetime(2032, 2, 29, 0, 0),
                datetime(2028, 2, 29, 0, 0),
            ],
        )

    def test_previous_century_leap_day(self):
        job = parse("0 0 29 2 *")
        self.assertEqual(
            job.previous(datetime(2105, 3, 1, 0, 0), count=2),
            [
                datetime(2104, 2, 29, 0, 0),
                datetime(2096, 2, 29, 0, 0),
            ],
        )

    def test_negative_count(self):
        job = parse("* * * * *")
        with self.assertRaises(ValueError):
            job.next(count=-1)
        with self.assertRaises(ValueError):
            job.previous(count=-1)


class BetweenTests(unittest.TestCase):
    def test_inclusive_default(self):
        job = parse("0 * * * *")
        runs = job.between(datetime(2025, 1, 1, 0, 30), datetime(2025, 1, 1, 3, 0))
        self.assertEqual(
            runs,
            [
                datetime(2025, 1, 1, 1, 0),
                datetime(2025, 1, 1, 2, 0),
                datetime(2025, 1, 1, 3, 0),
            ],
        )

    def test_exclusive_upper(self):
        job = parse("0 * * * *")
        runs = job.between(
            datetime(2025, 1, 1, 0, 30),
            datetime(2025, 1, 1, 3, 0),
            inclusive=False,
        )
        self.assertEqual(
            runs,
            [
                datetime(2025, 1, 1, 1, 0),
                datetime(2025, 1, 1, 2, 0),
            ],
        )

    def test_invalid_range(self):
        job = parse("* * * * *")
        with self.assertRaises(ValueError):
            job.between(datetime(2025, 1, 2), datetime(2025, 1, 1))


class ExplainTests(unittest.TestCase):
    def test_explain(self):
        job = parse("*/15 9-17 * * 1-5")
        text = explain(job)
        self.assertIn("minute: */15", text)
        self.assertIn("hour: 9-17", text)

    def test_explain_exported(self):
        from cronpeek import explain as exported_explain

        job = parse("0 * * * *")
        self.assertIn("expression:", exported_explain(job))


class CliTests(unittest.TestCase):
    def test_validate_cli(self):
        from cronpeek.cli import main

        self.assertEqual(main(["0 * * * *", "--validate"]), 0)
        self.assertEqual(main(["bad", "--validate"]), 2)

    def test_next_cli(self):
        from cronpeek.cli import main
        import io
        import contextlib

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["0 * * * *", "--count", "2", "--from", "2025-01-01T00:30"])
        self.assertEqual(rc, 0)
        self.assertEqual(
            buf.getvalue().strip().splitlines(),
            ["2025-01-01T01:00:00", "2025-01-01T02:00:00"],
        )

    def test_range_cli(self):
        from cronpeek.cli import main
        import io
        import contextlib

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(
                [
                    "0 * * * *",
                    "--from",
                    "2025-01-01T00:30",
                    "--to",
                    "2025-01-01T03:00",
                ]
            )
        self.assertEqual(rc, 0)
        self.assertEqual(
            buf.getvalue().strip().splitlines(),
            [
                "2025-01-01T01:00:00",
                "2025-01-01T02:00:00",
                "2025-01-01T03:00:00",
            ],
        )

    def test_range_cli_exclusive(self):
        from cronpeek.cli import main
        import io
        import contextlib

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(
                [
                    "0 * * * *",
                    "--from",
                    "2025-01-01T00:30",
                    "--to",
                    "2025-01-01T03:00",
                    "--exclusive",
                ]
            )
        self.assertEqual(rc, 0)
        self.assertEqual(
            buf.getvalue().strip().splitlines(),
            ["2025-01-01T01:00:00", "2025-01-01T02:00:00"],
        )

    def test_explain_cli(self):
        from cronpeek.cli import main
        import io
        import contextlib

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["0 9 * * 1-5", "--explain"])
        self.assertEqual(rc, 0)
        self.assertIn("minute: 0", buf.getvalue())


class HardeningTests(unittest.TestCase):
    def test_parse_datetime_rejects_non_string(self):
        from cronpeek.cli import _parse_datetime

        with self.assertRaises(ValueError):
            _parse_datetime(123)

    def test_next_rejects_non_datetime_start(self):
        job = parse("* * * * *")
        with self.assertRaises(ValueError):
            job.next("2025-01-01T00:00:00")

    def test_previous_rejects_non_datetime_start(self):
        job = parse("* * * * *")
        with self.assertRaises(ValueError):
            job.previous("2025-01-01T00:00:00")

    def test_between_rejects_non_datetime_bounds(self):
        job = parse("* * * * *")
        with self.assertRaises(ValueError):
            job.between("2025-01-01T00:00:00", datetime(2025, 1, 1, 0, 1))

    def test_between_rejects_mixed_timezone_awareness(self):
        job = parse("* * * * *")
        with self.assertRaises(ValueError):
            job.between(
                datetime(2025, 1, 1, tzinfo=timezone.utc),
                datetime(2025, 1, 1, 0, 1),
            )

    def test_matches_rejects_non_datetime(self):
        job = parse("* * * * *")
        with self.assertRaises(ValueError):
            job.matches("2025-01-01T00:00:00")

    def test_count_rejects_bool(self):
        job = parse("* * * * *")
        with self.assertRaises(ValueError):
            job.next(count=True)
        with self.assertRaises(ValueError):
            job.previous(count=True)

    def test_explain_rejects_non_cron(self):
        with self.assertRaises(ValueError):
            explain("0 * * * *")

    def test_cronfield_accepts_arbitrary_iterable(self):
        from cronpeek.cron import CronField

        field = CronField((value for value in (1, 2, 3)), "1,2,3", True)
        self.assertEqual(field.values, {1, 2, 3})

    def test_cronfield_rejects_string_values(self):
        from cronpeek.cron import CronField

        with self.assertRaises(ValueError):
            CronField("123", "123", True)

    def test_cron_accepts_arbitrary_iterable_fields(self):
        from cronpeek.cron import Cron, CronField

        fields = (CronField({0}, "0", False) for _ in range(5))
        cron = Cron("0 * * * *", fields)
        self.assertEqual(len(cron.fields), 5)

    def test_cron_rejects_non_iterable_fields(self):
        from cronpeek.cron import Cron

        with self.assertRaises(ValueError):
            Cron("0 * * * *", 123)


class HelperTests(unittest.TestCase):
    def test_cron_contains_datetime(self):
        job = parse("0 * * * *")
        self.assertIn(datetime(2025, 1, 1, 1, 0), job)
        self.assertNotIn(datetime(2025, 1, 1, 1, 30), job)

    def test_cron_possible(self):
        self.assertTrue(parse("0 * * * *").possible)
        self.assertFalse(parse("0 0 31 2 *").possible)

    def test_cronfield_contains_and_iterate(self):
        from cronpeek.cron import CronField

        field = CronField({1, 2, 3}, "1,2,3", True)
        self.assertIn(2, field)
        self.assertNotIn(4, field)
        self.assertEqual(sorted(field), [1, 2, 3])
        self.assertEqual(len(field), 3)

    def test_cronfield_equality_and_hash(self):
        from cronpeek.cron import CronField

        left = CronField({1, 2}, "1,2", True)
        right = CronField({1, 2}, "1,2", True)
        self.assertEqual(left, right)
        self.assertEqual(hash(left), hash(right))

    def test_cron_equality_and_hash(self):
        left = parse("0 * * * *")
        right = parse("0 * * * *")
        self.assertEqual(left, right)
        self.assertEqual(hash(left), hash(right))

    def test_cron_iter_and_len(self):
        job = parse("0 * * * *")
        self.assertEqual(len(job), 5)
        self.assertEqual(len(list(job)), 5)


if __name__ == "__main__":
    unittest.main()
