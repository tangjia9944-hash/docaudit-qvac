#!/usr/bin/env node
/**
 * Official Tether @qvac/sdk (v0.24.0) bridge for DocAudit-QVAC.
 * Uses Tether's exact VisionPsy2-850M benchmark-parity configuration:
 *   ctx_size=131072, image-min-tokens=64, image-max-tokens=16384,
 *   image-max-megapixels=1000, image_tile_mode="disabled",
 *   temp=0, repeat_penalty=1, reasoning_budget=0.
 *
 * Usage:
 *   node qvac_sdk_bridge.mjs <image_path> "<prompt>" [--device=cpu|gpu]
 */
import { resolve } from "node:path";

const [, , imageArg, promptArg, deviceFlag] = process.argv;
if (!imageArg || !promptArg) {
  console.error('Usage: node qvac_sdk_bridge.mjs <image_path> "<prompt>" [--device=cpu|gpu]');
  process.exit(1);
}

const device = (deviceFlag || "--device=cpu").replace("--device=", "");
const modelDir = process.env.VISIONPSY_MODEL_DIR || resolve("./models");

const { loadModel, completion, unloadModel, VERBOSITY } = await import("@qvac/sdk");

const modelId = await loadModel({
  modelSrc: resolve(modelDir, "VisionPsy2-850M-q4_k_m-imat.gguf"),
  modelType: "llamacpp-completion",
  modelConfig: {
    projectionModelSrc: resolve(modelDir, "mmproj-VisionPsy2-850M-q8.gguf"),
    device,
    ctx_size: 131072,
    "image-min-tokens": 64,
    "image-max-tokens": 16384,
    "image-max-megapixels": 1000,
    image_tile_mode: "disabled",
    verbosity: VERBOSITY.ERROR,
  },
});

const run = completion({
  modelId,
  history: [
    {
      role: "user",
      content: [
        { type: "media", path: resolve(imageArg) },
        { type: "text", text: promptArg },
      ],
    },
  ],
  stream: true,
  generationParams: {
    temp: 0,
    repeat_penalty: 1,
    predict: 1024,
    reasoning_budget: 0,
  },
});

let out = "";
for await (const event of run.events) {
  if (event.type === "contentDelta") out += event.text;
}
await unloadModel({ modelId });
process.stdout.write(out.trim() + "\n");
