#!/usr/bin/env python3
# Copyright 2026 The IREE Authors
#
# Licensed under the Apache License v2.0 with LLVM Exceptions.
# See https://llvm.org/LICENSE.txt for license information.
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception

import decimal
import json
import os
import tempfile
import unittest

from common import (
    UINT32_MAX,
    DeviceClockMapper,
    build_device_clock_mappers,
    event_annotations,
    normalized_time_range,
    parse_integer,
    parse_ordinal,
    queue_key,
    round_ratio,
    submission_key,
    timestamp_midpoint,
)


class ParseIntegerTest(unittest.TestCase):
    def test_none_returns_default(self):
        self.assertEqual(parse_integer(None), 0)
        self.assertEqual(parse_integer(None, 42), 42)

    def test_int_passthrough(self):
        self.assertEqual(parse_integer(5), 5)
        self.assertEqual(parse_integer(-3), -3)

    def test_decimal_rounds(self):
        self.assertEqual(parse_integer(decimal.Decimal("3.5")), 4)
        self.assertEqual(parse_integer(decimal.Decimal("2.4")), 2)
        self.assertEqual(parse_integer(decimal.Decimal("2.5")), 3)  # ROUND_HALF_UP

    def test_string_int(self):
        self.assertEqual(parse_integer("7"), 7)

    def test_zero(self):
        self.assertEqual(parse_integer(0), 0)


class ParseOrdinalTest(unittest.TestCase):
    def test_normal_value(self):
        self.assertEqual(parse_ordinal(5), 5)

    def test_none_returns_default(self):
        self.assertEqual(parse_ordinal(None), -1)
        self.assertEqual(parse_ordinal(None, 99), 99)

    def test_uint32_max_returns_default(self):
        self.assertEqual(parse_ordinal(UINT32_MAX), -1)
        self.assertEqual(parse_ordinal(UINT32_MAX, 42), 42)

    def test_zero(self):
        self.assertEqual(parse_ordinal(0), 0)


class RoundRatioTest(unittest.TestCase):
    def test_exact_division(self):
        self.assertEqual(round_ratio(10, 5), 2)

    def test_rounds_up(self):
        self.assertEqual(round_ratio(7, 2), 4)

    def test_rounds_down(self):
        self.assertEqual(round_ratio(5, 4), 1)

    def test_negative_numerator(self):
        self.assertEqual(round_ratio(-10, 5), -2)
        self.assertEqual(round_ratio(-7, 2), -4)

    def test_zero_numerator(self):
        self.assertEqual(round_ratio(0, 5), 0)

    def test_invalid_denominator(self):
        with self.assertRaises(ValueError):
            round_ratio(10, 0)
        with self.assertRaises(ValueError):
            round_ratio(10, -1)

    def test_large_values(self):
        self.assertEqual(round_ratio(1000000000, 3), 333333333)


class TimestampMidpointTest(unittest.TestCase):
    def test_begin_end(self):
        record = {"host_time_begin_ns": 100, "host_time_end_ns": 200}
        self.assertEqual(timestamp_midpoint(record), 150)

    def test_host_time_ns(self):
        record = {"host_time_ns": 500}
        self.assertEqual(timestamp_midpoint(record), 500)

    def test_prefers_begin_end(self):
        record = {
            "host_time_begin_ns": 100,
            "host_time_end_ns": 200,
            "host_time_ns": 999,
        }
        self.assertEqual(timestamp_midpoint(record), 150)

    def test_empty_record(self):
        self.assertIsNone(timestamp_midpoint({}))

    def test_partial_begin_only(self):
        record = {"host_time_begin_ns": 100}
        self.assertIsNone(timestamp_midpoint(record))


class NormalizedTimeRangeTest(unittest.TestCase):
    def test_normal_range(self):
        self.assertEqual(normalized_time_range(100, 200), (100, 200))

    def test_equal_times_adds_one(self):
        self.assertEqual(normalized_time_range(100, 100), (100, 101))

    def test_reversed_returns_none(self):
        self.assertIsNone(normalized_time_range(200, 100))


class EventAnnotationsTest(unittest.TestCase):
    def test_skips_known_keys(self):
        record = {
            "schema_version": 15,
            "record_type": "dispatch",
            "key": "k",
            "name": "n",
            "custom_field": "value",
        }
        result = event_annotations(record)
        self.assertNotIn("schema_version", result)
        self.assertNotIn("record_type", result)
        self.assertNotIn("key", result)
        self.assertNotIn("name", result)
        self.assertIn("custom_field", result)

    def test_filters_by_type(self):
        record = {
            "int_field": 42,
            "str_field": "hello",
            "bool_field": True,
            "float_field": 3.14,
            "list_field": [1, 2],
            "dict_field": {"nested": True},
        }
        result = event_annotations(record)
        self.assertEqual(result["int_field"], 42)
        self.assertEqual(result["str_field"], "hello")
        self.assertEqual(result["bool_field"], True)
        self.assertEqual(result["float_field"], 3.14)
        self.assertEqual(result["list_field"], [1, 2])
        # dict should not be included
        self.assertNotIn("dict_field", result)

    def test_empty_record(self):
        self.assertEqual(event_annotations({}), {})


class QueueKeyTest(unittest.TestCase):
    def test_both_present(self):
        record = {"physical_device_ordinal": 1, "queue_ordinal": 2}
        self.assertEqual(queue_key(record), (1, 2))

    def test_defaults(self):
        self.assertEqual(queue_key({}), (0, -1))

    def test_uint32_max_ordinal(self):
        record = {"physical_device_ordinal": 1, "queue_ordinal": UINT32_MAX}
        self.assertEqual(queue_key(record), (1, -1))


class SubmissionKeyTest(unittest.TestCase):
    def test_valid_submission(self):
        record = {
            "submission_id": 5,
            "physical_device_ordinal": 1,
            "queue_ordinal": 2,
            "stream_id": 3,
        }
        self.assertEqual(submission_key(record), (1, 2, 3, 5))

    def test_zero_submission_id_returns_none(self):
        record = {"submission_id": 0}
        self.assertIsNone(submission_key(record))

    def test_missing_submission_id_returns_none(self):
        self.assertIsNone(submission_key({}))


class DeviceClockMapperTest(unittest.TestCase):
    def test_linear_mapping(self):
        mapper = DeviceClockMapper(
            first_device_tick=0,
            first_host_time_ns=1000,
            last_device_tick=100,
            last_host_time_ns=2000,
        )
        self.assertEqual(mapper.host_time_from_device_tick(0), 1000)
        self.assertEqual(mapper.host_time_from_device_tick(100), 2000)
        self.assertEqual(mapper.host_time_from_device_tick(50), 1500)

    def test_zero_tick_delta(self):
        mapper = DeviceClockMapper(
            first_device_tick=100,
            first_host_time_ns=5000,
            last_device_tick=100,
            last_host_time_ns=5000,
        )
        self.assertEqual(mapper.host_time_from_device_tick(100), 5000)
        self.assertEqual(mapper.host_time_from_device_tick(110), 5010)


class BuildDeviceClockMappersTest(unittest.TestCase):
    def test_single_device(self):
        records = [
            {
                "record_type": "clock_correlation",
                "physical_device_ordinal": 0,
                "device_tick": 100,
                "host_time_begin_ns": 1000,
                "host_time_end_ns": 1000,
            },
            {
                "record_type": "clock_correlation",
                "physical_device_ordinal": 0,
                "device_tick": 200,
                "host_time_begin_ns": 2000,
                "host_time_end_ns": 2000,
            },
        ]
        mappers = build_device_clock_mappers(records)
        self.assertIn(0, mappers)
        mapper = mappers[0]
        self.assertEqual(mapper.first_device_tick, 100)
        self.assertEqual(mapper.last_device_tick, 200)

    def test_skips_non_clock_records(self):
        records = [
            {"record_type": "dispatch", "physical_device_ordinal": 0},
        ]
        mappers = build_device_clock_mappers(records)
        self.assertEqual(mappers, {})

    def test_multiple_devices(self):
        records = [
            {
                "record_type": "clock_correlation",
                "physical_device_ordinal": 0,
                "device_tick": 100,
                "host_time_ns": 1000,
            },
            {
                "record_type": "clock_correlation",
                "physical_device_ordinal": 1,
                "device_tick": 200,
                "host_time_ns": 2000,
            },
        ]
        mappers = build_device_clock_mappers(records)
        self.assertIn(0, mappers)
        self.assertIn(1, mappers)


class ReadJsonlTest(unittest.TestCase):
    def test_read_valid_jsonl(self):
        from common import read_jsonl

        fd, path = tempfile.mkstemp(suffix=".jsonl")
        try:
            os.write(fd, b'{"a": 1}\n{"b": 2}\n')
        finally:
            os.close(fd)
        try:
            records = read_jsonl(path)
            self.assertEqual(len(records), 2)
            self.assertEqual(records[0]["a"], 1)
            self.assertEqual(records[1]["b"], 2)
        finally:
            os.unlink(path)

    def test_skips_empty_lines(self):
        from common import read_jsonl

        fd, path = tempfile.mkstemp(suffix=".jsonl")
        try:
            os.write(fd, b'{"a": 1}\n\n{"b": 2}\n\n')
        finally:
            os.close(fd)
        try:
            records = read_jsonl(path)
            self.assertEqual(len(records), 2)
        finally:
            os.unlink(path)

    def test_invalid_json_raises(self):
        from common import read_jsonl

        fd, path = tempfile.mkstemp(suffix=".jsonl")
        try:
            os.write(fd, b"not json\n")
        finally:
            os.close(fd)
        try:
            with self.assertRaises(SystemExit):
                read_jsonl(path)
        finally:
            os.unlink(path)


class ValidateSchemaTest(unittest.TestCase):
    def test_valid_schema(self):
        from common import SCHEMA_VERSION, validate_schema

        records = [
            {
                "record_type": "schema",
                "format": "ireeperf-jsonl",
                "schema_version": SCHEMA_VERSION,
            }
        ]
        validate_schema(records)

    def test_missing_schema_raises(self):
        from common import validate_schema

        with self.assertRaises(SystemExit):
            validate_schema([{"record_type": "dispatch"}])

    def test_wrong_format_raises(self):
        from common import validate_schema

        records = [
            {
                "record_type": "schema",
                "format": "unknown",
                "schema_version": 1,
            }
        ]
        with self.assertRaises(SystemExit):
            validate_schema(records)

    def test_wrong_version_raises(self):
        from common import validate_schema

        records = [
            {
                "record_type": "schema",
                "format": "ireeperf-jsonl",
                "schema_version": 999,
            }
        ]
        with self.assertRaises(SystemExit):
            validate_schema(records)


if __name__ == "__main__":
    unittest.main()
