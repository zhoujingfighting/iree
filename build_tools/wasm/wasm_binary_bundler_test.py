#!/usr/bin/env python3
# Copyright 2026 The IREE Authors
#
# Licensed under the Apache License v2.0 with LLVM Exceptions.
# See https://llvm.org/LICENSE.txt for license information.
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception

import os
import struct
import tempfile
import unittest

import wasm_binary_bundler


class DecodeLeb128Test(unittest.TestCase):
    def test_single_byte(self):
        result, offset = wasm_binary_bundler.decode_unsigned_leb128(bytes([0x05]), 0)
        self.assertEqual(result, 5)
        self.assertEqual(offset, 1)

    def test_zero(self):
        result, offset = wasm_binary_bundler.decode_unsigned_leb128(bytes([0x00]), 0)
        self.assertEqual(result, 0)
        self.assertEqual(offset, 1)

    def test_max_single_byte(self):
        result, offset = wasm_binary_bundler.decode_unsigned_leb128(bytes([0x7F]), 0)
        self.assertEqual(result, 127)
        self.assertEqual(offset, 1)

    def test_two_bytes(self):
        # 128 = 0x80 0x01
        result, offset = wasm_binary_bundler.decode_unsigned_leb128(
            bytes([0x80, 0x01]), 0
        )
        self.assertEqual(result, 128)
        self.assertEqual(offset, 2)

    def test_larger_value(self):
        # 624485 = 0xE5 0x8E 0x26
        result, offset = wasm_binary_bundler.decode_unsigned_leb128(
            bytes([0xE5, 0x8E, 0x26]), 0
        )
        self.assertEqual(result, 624485)
        self.assertEqual(offset, 3)

    def test_offset_start(self):
        result, offset = wasm_binary_bundler.decode_unsigned_leb128(
            bytes([0xFF, 0x05]), 1
        )
        self.assertEqual(result, 5)
        self.assertEqual(offset, 2)

    def test_truncated_raises(self):
        with self.assertRaises(ValueError):
            wasm_binary_bundler.decode_unsigned_leb128(bytes([0x80]), 0)


class SkipImportDescriptorTest(unittest.TestCase):
    def test_function_descriptor(self):
        # kind=0x00 (function), type_index=3 (LEB128: 0x03)
        data = bytes([0x00, 0x03])
        offset = wasm_binary_bundler.skip_import_descriptor(data, 0)
        self.assertEqual(offset, 2)

    def test_global_descriptor(self):
        # kind=0x03 (global), value_type=0x7F (i32), mutability=0x00
        data = bytes([0x03, 0x7F, 0x00])
        offset = wasm_binary_bundler.skip_import_descriptor(data, 0)
        self.assertEqual(offset, 3)

    def test_memory_descriptor_no_max(self):
        # kind=0x02 (memory), flags=0x00, min=1
        data = bytes([0x02, 0x00, 0x01])
        offset = wasm_binary_bundler.skip_import_descriptor(data, 0)
        self.assertEqual(offset, 3)

    def test_memory_descriptor_with_max(self):
        # kind=0x02 (memory), flags=0x01, min=1, max=10
        data = bytes([0x02, 0x01, 0x01, 0x0A])
        offset = wasm_binary_bundler.skip_import_descriptor(data, 0)
        self.assertEqual(offset, 4)

    def test_unknown_kind_raises(self):
        data = bytes([0xFF])
        with self.assertRaises(ValueError):
            wasm_binary_bundler.skip_import_descriptor(data, 0)


class ParseWasmImportModulesTest(unittest.TestCase):
    def _build_wasm_with_imports(self, imports):
        """Build a minimal wasm binary with the given import entries.

        Args:
            imports: list of (module_name, field_name) tuples.

        Returns:
            Path to the temporary wasm file.
        """
        # Build import section payload.
        payload = bytearray()
        # Number of imports (LEB128).
        payload.append(len(imports))
        for module_name, field_name in imports:
            module_bytes = module_name.encode("utf-8")
            payload.append(len(module_bytes))
            payload.extend(module_bytes)
            field_bytes = field_name.encode("utf-8")
            payload.append(len(field_bytes))
            payload.extend(field_bytes)
            # Function import: kind=0x00, type_index=0
            payload.extend(bytes([0x00, 0x00]))

        # Build wasm binary.
        data = bytearray()
        data.extend(b"\x00asm")  # magic
        data.extend(b"\x01\x00\x00\x00")  # version
        data.append(2)  # import section id
        data.append(len(payload))  # section size (LEB128, single byte)
        data.extend(payload)

        fd, path = tempfile.mkstemp(suffix=".wasm")
        try:
            os.write(fd, bytes(data))
        finally:
            os.close(fd)
        return path

    def test_no_imports(self):
        # Minimal wasm with no sections.
        fd, path = tempfile.mkstemp(suffix=".wasm")
        try:
            os.write(fd, b"\x00asm\x01\x00\x00\x00")
        finally:
            os.close(fd)
        try:
            modules = wasm_binary_bundler.parse_wasm_import_modules(path)
            self.assertEqual(modules, set())
        finally:
            os.unlink(path)

    def test_single_import(self):
        path = self._build_wasm_with_imports([("env", "memory")])
        try:
            modules = wasm_binary_bundler.parse_wasm_import_modules(path)
            self.assertEqual(modules, {"env"})
        finally:
            os.unlink(path)

    def test_multiple_imports_same_module(self):
        path = self._build_wasm_with_imports([("env", "memory"), ("env", "table")])
        try:
            modules = wasm_binary_bundler.parse_wasm_import_modules(path)
            self.assertEqual(modules, {"env"})
        finally:
            os.unlink(path)

    def test_multiple_modules(self):
        path = self._build_wasm_with_imports([("env", "memory"), ("wasi", "fd_write")])
        try:
            modules = wasm_binary_bundler.parse_wasm_import_modules(path)
            self.assertEqual(modules, {"env", "wasi"})
        finally:
            os.unlink(path)

    def test_invalid_magic_raises(self):
        fd, path = tempfile.mkstemp(suffix=".wasm")
        try:
            os.write(fd, b"not_wasm_data_here")
        finally:
            os.close(fd)
        try:
            with self.assertRaises(ValueError):
                wasm_binary_bundler.parse_wasm_import_modules(path)
        finally:
            os.unlink(path)

    def test_too_small_raises(self):
        fd, path = tempfile.mkstemp(suffix=".wasm")
        try:
            os.write(fd, b"\x00as")
        finally:
            os.close(fd)
        try:
            with self.assertRaises(ValueError):
                wasm_binary_bundler.parse_wasm_import_modules(path)
        finally:
            os.unlink(path)


class TransformCompanionTest(unittest.TestCase):
    def test_basic_transform(self):
        source = (
            "export function createImports(context) {\n"
            "  return { foo() {} };\n"
            "}\n"
        )
        result = wasm_binary_bundler.transform_companion(
            source, "my_module", "path/to/file.js"
        )
        self.assertIn("_iree_mod_my_module", result)
        self.assertIn("function createImports", result)
        self.assertNotIn("export function", result)
        self.assertIn("return typeof createImports", result)

    def test_strips_esm_imports(self):
        source = (
            "import { something } from 'other';\n"
            "export function createImports(ctx) { return {}; }\n"
        )
        result = wasm_binary_bundler.transform_companion(source, "mod", "f.js")
        self.assertNotIn("import { something }", result)

    def test_strips_export_const(self):
        source = (
            "export const FOO = 42;\n"
            "export function createImports(ctx) { return {}; }\n"
        )
        result = wasm_binary_bundler.transform_companion(source, "mod", "f.js")
        self.assertIn("const FOO = 42;", result)
        self.assertNotIn("export const", result)

    def test_sanitizes_module_name(self):
        source = "export function createImports(ctx) { return {}; }\n"
        result = wasm_binary_bundler.transform_companion(
            source, "my-module.name", "f.js"
        )
        self.assertIn("_iree_mod_my_module_name", result)


class GenerateMergerTest(unittest.TestCase):
    def test_single_module(self):
        result = wasm_binary_bundler.generate_merger(["env"])
        self.assertIn("export function createWasmImports(context)", result)
        self.assertIn('"env": _iree_mod_env(context)', result)

    def test_multiple_modules(self):
        result = wasm_binary_bundler.generate_merger(["env", "wasi"])
        self.assertIn('"env": _iree_mod_env(context)', result)
        self.assertIn('"wasi": _iree_mod_wasi(context)', result)

    def test_empty_modules(self):
        result = wasm_binary_bundler.generate_merger([])
        self.assertIn("createWasmImports", result)


class IsRelativeImportTest(unittest.TestCase):
    def test_relative_import(self):
        result = wasm_binary_bundler._is_relative_import(
            "import { foo } from './bar.mjs';"
        )
        self.assertEqual(result, "./bar.mjs")

    def test_non_relative_import(self):
        result = wasm_binary_bundler._is_relative_import(
            "import { foo } from 'node:fs';"
        )
        self.assertIsNone(result)

    def test_not_import(self):
        result = wasm_binary_bundler._is_relative_import("const x = 42;")
        self.assertIsNone(result)

    def test_parent_relative_import(self):
        result = wasm_binary_bundler._is_relative_import(
            "import { bar } from '../utils.mjs';"
        )
        self.assertEqual(result, "../utils.mjs")


class StripExportsTest(unittest.TestCase):
    def test_strips_export_function(self):
        source = "export function foo() {}\n"
        result = wasm_binary_bundler._strip_exports(source)
        self.assertIn("function foo() {}", result)
        self.assertNotIn("export", result)

    def test_strips_export_const(self):
        source = "export const X = 1;\n"
        result = wasm_binary_bundler._strip_exports(source)
        self.assertIn("const X = 1;", result)
        self.assertNotIn("export", result)

    def test_strips_export_class(self):
        source = "export class Foo {}\n"
        result = wasm_binary_bundler._strip_exports(source)
        self.assertIn("class Foo {}", result)
        self.assertNotIn("export", result)

    def test_removes_export_block(self):
        source = "export { foo, bar };\n"
        result = wasm_binary_bundler._strip_exports(source)
        self.assertNotIn("export", result)

    def test_preserves_non_export_lines(self):
        source = "const x = 1;\nfunction bar() {}\n"
        result = wasm_binary_bundler._strip_exports(source)
        self.assertIn("const x = 1;", result)
        self.assertIn("function bar() {}", result)


if __name__ == "__main__":
    unittest.main()
