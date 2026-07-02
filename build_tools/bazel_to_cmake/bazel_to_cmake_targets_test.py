#!/usr/bin/env python3
# Copyright 2026 The IREE Authors
#
# Licensed under the Apache License v2.0 with LLVM Exceptions.
# See https://llvm.org/LICENSE.txt for license information.
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception

import unittest

import bazel_to_cmake_targets


class TargetConverterTest(unittest.TestCase):
    def setUp(self):
        self.converter = bazel_to_cmake_targets.TargetConverter(
            repo_map={"@iree_core": "@iree_core"}
        )

    def test_convert_llvm_target(self):
        result = self.converter.convert_target("@llvm-project//llvm:AsmParser")
        self.assertEqual(result, ["LLVMAsmParser"])

    def test_convert_llvm_core(self):
        result = self.converter.convert_target("@llvm-project//llvm:Core")
        self.assertEqual(result, ["LLVMCore"])

    def test_convert_mlir_target_ir(self):
        result = self.converter.convert_target("@llvm-project//mlir:IR")
        self.assertEqual(result, ["MLIRIR"])

    def test_convert_mlir_target_pass(self):
        result = self.converter.convert_target("@llvm-project//mlir:Pass")
        self.assertEqual(result, ["MLIRPass"])

    def test_convert_mlir_capi_headers(self):
        result = self.converter.convert_target("@llvm-project//mlir:CAPIIRHeaders")
        self.assertEqual(result, ["IREELLVMIncludeSetup"])

    def test_convert_explicit_mapping(self):
        result = self.converter.convert_target("@com_google_benchmark//:benchmark")
        self.assertEqual(result, ["benchmark"])

    def test_convert_pip_dependency_empty(self):
        result = self.converter.convert_target("@pip//numpy")
        self.assertEqual(result, [])

    def test_convert_iree_cuda_target(self):
        result = self.converter.convert_target("@iree_cuda//:libdevice_embedded")
        self.assertEqual(result, ["iree_cuda::libdevice_embedded"])

    def test_convert_package_relative_target(self):
        result = self.converter.convert_target(":my_target")
        self.assertEqual(result, ["::my_target"])

    def test_convert_filename_target(self):
        result = self.converter.convert_target("file_name.txt")
        self.assertEqual(result, ["file_name.txt"])

    def test_convert_unknown_external_raises(self):
        with self.assertRaises(KeyError):
            self.converter.convert_target("@unknown_repo//:target")

    def test_convert_iree_compiler_src_target(self):
        result = self.converter.convert_target(
            "@iree_core//compiler/src/iree/compiler/Dialect:IR"
        )
        self.assertEqual(result, ["iree::compiler::Dialect::IR"])

    def test_convert_iree_runtime_src_target(self):
        result = self.converter.convert_target("@iree_core//runtime/src/iree/base:base")
        self.assertEqual(result, ["iree::base::base"])

    def test_convert_stablehlo_target(self):
        result = self.converter.convert_target("@stablehlo//:chlo_ops")
        self.assertEqual(result, ["ChloOps"])


class ConvertToCmakePathTest(unittest.TestCase):
    def setUp(self):
        self.converter = bazel_to_cmake_targets.TargetConverter(
            repo_map={"@iree_core": "@iree_core"}
        )

    def test_double_slash_prefix(self):
        result = self.converter._convert_to_cmake_path("//iree/base")
        self.assertEqual(result, "iree::base")

    def test_colon_separator(self):
        result = self.converter._convert_to_cmake_path("//iree/base:foo")
        self.assertEqual(result, "iree::base::foo")

    def test_colon_only(self):
        result = self.converter._convert_to_cmake_path(":foo")
        self.assertEqual(result, "::foo")

    def test_no_prefix(self):
        result = self.converter._convert_to_cmake_path("iree/base/internal")
        self.assertEqual(result, "iree::base::internal")


class RepoAliasTest(unittest.TestCase):
    def test_known_alias(self):
        converter = bazel_to_cmake_targets.TargetConverter(
            repo_map={"@iree_core": "@my_alias"}
        )
        self.assertEqual(converter._repo_alias("@iree_core"), "@my_alias")

    def test_unknown_alias_passthrough(self):
        converter = bazel_to_cmake_targets.TargetConverter(
            repo_map={"@iree_core": "@iree_core"}
        )
        self.assertEqual(converter._repo_alias("@unknown"), "@unknown")


if __name__ == "__main__":
    unittest.main()
