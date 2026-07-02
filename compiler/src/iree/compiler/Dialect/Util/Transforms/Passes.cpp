// Copyright 2022 The IREE Authors
//
// Licensed under the Apache License v2.0 with LLVM Exceptions.
// See https://llvm.org/LICENSE.txt for license information.
// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception

#include "iree/compiler/Dialect/Util/Transforms/Passes.h"

#include "iree/compiler/Dialect/Util/IR/UtilOps.h"
#include "iree/compiler/Utils/PassUtils.h"
#include "mlir/Dialect/Func/IR/FuncOps.h"
#include "mlir/Transforms/Passes.h"

namespace mlir::iree_compiler::IREE::Util {

using FunctionLikeNest =
    MultiOpNest<func::FuncOp, IREE::Util::InitializerOp, IREE::Util::FuncOp>;

namespace {
#define GEN_PASS_REGISTRATION
#include "iree/compiler/Dialect/Util/Transforms/Passes.h.inc" // IWYU pragma: export
} // namespace

void registerUtilPasses() {
  // Generated.
  registerPasses();
}

void addCleanupPatterns(OpPassManager &passManager,
                        std::function<std::unique_ptr<Pass>()> canonicalizer) {
  if (!canonicalizer) {
    canonicalizer = mlir::createCanonicalizerPass;
  }
  FunctionLikeNest(passManager)
      .addPass(std::move(canonicalizer))
      .addPass(mlir::createCSEPass)
      .addPass(IREE::Util::createSimplifyGlobalAccessesPass)
      .addPass(IREE::Util::createApplyPatternsPass);

  passManager.addPass(IREE::Util::createFoldGlobalsPass());
  passManager.addPass(IREE::Util::createFuseGlobalsPass());
}

} // namespace mlir::iree_compiler::IREE::Util
