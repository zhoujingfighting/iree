#!/usr/bin/env python3
# Copyright 2026 The IREE Authors
#
# Licensed under the Apache License v2.0 with LLVM Exceptions.
# See https://llvm.org/LICENSE.txt for license information.
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception

import unittest

import utils


class CreateMarkdownTableTest(unittest.TestCase):
    def test_simple_table(self):
        rows = [
            ["Header1", "Header2"],
            ["---", "---"],
            ["a", "b"],
        ]
        result = utils.create_markdown_table(rows)
        lines = result.split("\n")
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0], "Header1 | Header2")
        self.assertEqual(lines[1], "--- | ---")
        self.assertEqual(lines[2], "a | b")

    def test_single_column(self):
        rows = [["Col1"], ["val1"], ["val2"]]
        result = utils.create_markdown_table(rows)
        lines = result.split("\n")
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0], "Col1")

    def test_empty_rows(self):
        result = utils.create_markdown_table([])
        self.assertEqual(result, "")

    def test_single_row(self):
        result = utils.create_markdown_table([["a", "b", "c"]])
        self.assertEqual(result, "a | b | c")

    def test_three_columns(self):
        rows = [
            ["Name", "Status", "Score"],
            ["---", "---", "---"],
            ["test1", "pass", "100"],
            ["test2", "fail", "50"],
        ]
        result = utils.create_markdown_table(rows)
        lines = result.split("\n")
        self.assertEqual(len(lines), 4)
        self.assertIn("Name", lines[0])
        self.assertIn("test1", lines[2])


if __name__ == "__main__":
    unittest.main()
