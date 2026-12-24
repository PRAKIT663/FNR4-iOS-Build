#!/usr/bin/env python3
"""Round 4: the 3D scene drawn below 720p (cvar r4_scene_sixteenths: 16 = 1280x720, 12 = 960x540, 10 = 800x450, 8 = 640x360, 6 = 480x270).
With r4_auto_size the size also goes down while the phone is hot and comes back, a step every 10 s, once it is cooler; it changes only between
pictures. It also goes down while the graphics chip is what the picture waits for (ring walks, round breaks: 45 ms in fnc.log of 0.11.0, a fight
needs under 17) and back to the chosen size 3 s after it no longer is. The thermal rule (a share of the way from the chosen size to the smallest) is that of the PES 2018 port by JPCPhone
(github.com/jamesmith97/pes2018-ios, GPL-3.0), runtime/gpu/vulkan/dynamic_scale.h.

Copied into tools/ios by port.py and applied last.

The engine's own draw resolution scale is a whole number >= 1. Here only the scene is made smaller: the passes the game draws with 4x MSAA
at a pitch of 1280, in bands of 1280x256, 256 and 208 rows. Their viewport and scissor are multiplied, so a band lands in the top left part
of its render target, and when the band is resolved the copy out of the render target ("dump") stretches it back over the full size: the
colour with bilinear filtering, depth and stencil from the nearest pixel. Guest memory, textures, the later passes, the menus and the text
stay as they were. A pixel shader that reads its own position gets the full-size one."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from patch_engine import run  # noqa: E402

CP = "src/graphics/command_processor.cpp"
VK = "src/graphics/vulkan/command_processor.cpp"
RT = "src/graphics/vulkan/render_target_cache.cpp"
RTH = "include/rex/graphics/vulkan/render_target_cache.h"
SP = "src/graphics/pipeline/shader/spirv_translator.cpp"

BLOCKS = [
    (CP, "remember the MSAA the game asked for",
     '''  if (index == XE_GPU_REG_RB_SURFACE_INFO) {
    const int32_t muestras =''',
     '''  if (index == XE_GPU_REG_RB_SURFACE_INFO) {
    r4_guest_msaa = (value >> 16) & 3u;
    const int32_t muestras ='''),
    (CP, "the variable for it",
     '''REXCVAR_DEFINE_BOOL(gpu_sin_msaa, false, "GPU",''',
     '''extern "C" uint32_t r4_guest_msaa = 0;  // command processor only

REXCVAR_DEFINE_BOOL(gpu_sin_msaa, false, "GPU",'''),

    (RTH, "a dump that stretches: key",
     '''      // it at most once. Depth buffers have an additional stencil SRV.
      uint32_t is_depth : 1;
    };

    DumpPipelineKey()''',
     '''      // it at most once. Depth buffers have an additional stencil SRV.
      uint32_t is_depth : 1;
      uint32_t r4_sixteenths : 5;  // 0: not stretched
    };

    DumpPipelineKey()'''),
    (RTH, "a dump that stretches: rows of the source",
     '''      uint32_t source_pitch : xenos::kEdramPitchTilesBits;
    };
    DumpPitches()''',
     '''      uint32_t source_pitch : xenos::kEdramPitchTilesBits;
      uint32_t r4_source_rows : 12;
    };
    DumpPitches()'''),

    (RT, "headers", "#include <algorithm>\n", "#include <algorithm>\n#include <atomic>\n#include <chrono>\n"),
    (RT, "when the scene is small",
     '''namespace rex::graphics::vulkan {
''',
     '''REXCVAR_DEFINE_INT32(r4_scene_sixteenths, 16, "GPU",
                     "Round 4: size of the 3D scene in sixteenths of 1280x720 (16, 12, 10, 8 or 6)");
REXCVAR_DEFINE_BOOL(r4_auto_size, true, "GPU",
                    "Round 4: a smaller 3D scene while the phone is hot or the GPU too slow, the chosen size again afterwards");
std::atomic<uint64_t> r4_gpu_wait_ns{0};  // time the command processor stood waiting for the GPU, added up
extern "C" uint32_t r4_guest_msaa;  // src/graphics/command_processor.cpp
#if REX_PLATFORM_IOS
extern std::atomic<int> r4_thermal_state;  // vulkan_presenter.cpp; 0 nominal to 3 critical, set by the app
#else
static std::atomic<int> r4_thermal_state{0};
#endif
static uint32_t r4_live_size = 0;  // command processor only

// Between two pictures: the size the next one is drawn at.
void R4SceneSizeAtSwap() {
  static auto next_step_up = std::chrono::steady_clock::now();
  static auto idle_since = std::chrono::steady_clock::now(), last_change = idle_since, last_raise = idle_since;
  static auto hold = std::chrono::milliseconds(3000);
  static double wait_ms = 0;  // per picture, smoothed over about ten
  static int drop = 0;
  const int chosen = std::clamp(REXCVAR_GET(r4_scene_sixteenths), 6, 16);
  int target = chosen;
  const int heat = REXCVAR_GET(r4_auto_size) ? std::clamp(r4_thermal_state.load(std::memory_order_relaxed), 0, 3) : 0;
  if (heat >= 2) target = chosen - ((chosen - 6) * (heat == 2 ? 2 : 4) + 3) / 4;
  const int live = r4_live_size ? int(r4_live_size) : chosen;
  const auto now = std::chrono::steady_clock::now();
  wait_ms += (double(r4_gpu_wait_ns.exchange(0, std::memory_order_relaxed)) * 1e-6 - wait_ms) * 0.12;
  if (wait_ms > 1.5) idle_since = now;
  const int drop_before = drop;
  if (!REXCVAR_GET(r4_auto_size)) {
    drop = 0;
  } else if (wait_ms > 7.0 && now - last_change > std::chrono::milliseconds(500)) {
    const int more = wait_ms > 14.0 ? 10 : drop + 2;
    if (std::min(more, chosen - 6) > drop) {
      // Too slow again right after the size came back: wait longer the next time.
      hold = now - last_raise < std::chrono::seconds(6) ? std::min(hold * 2, std::chrono::milliseconds(24000))
                                                        : std::chrono::milliseconds(3000);
      drop = std::min(more, chosen - 6);
    }
  } else if (drop && now - idle_since > hold) {
    drop = 0;
    last_raise = now;
  }
  if (drop != drop_before) {
    last_change = now;
    next_step_up = now;
    REXGPU_INFO("[R4-LOAD] scene {} (chosen {}x{}), {:.1f} ms a picture waiting for the GPU",
                drop ? "smaller" : "as chosen", chosen * 80, chosen * 45, wait_ms);
  }
  const int heat_target = target;
  target = std::min(target, chosen - drop);
  int next = live;
  if (live > target) {
    next = target;
  } else if (live < target && now >= next_step_up) {
    next = drop_before ? target : live + 1;
  }
  if (next != live && heat_target != chosen) {
    next_step_up = now + std::chrono::seconds(10);
    REXGPU_INFO("[R4-HEAT] scene {}x{} (chosen {}x{}), thermal state {}", next * 80, next * 45, chosen * 80,
                chosen * 45, heat);
  }
  r4_live_size = uint32_t(next);
}

// Sixteenths for the pass the registers describe: less than 16 only for the scene.
uint32_t R4SceneSixteenths(const rex::graphics::RegisterFile& regs) {
  const uint32_t size = r4_live_size;
  if (size < 6 || size >= 16 || r4_guest_msaa != 2) return 16;
  const auto surface = regs.Get<rex::graphics::reg::RB_SURFACE_INFO>();
  return surface.surface_pitch == 1280 && surface.msaa_samples == rex::graphics::xenos::MsaaSamples::k1X
             ? size
             : 16;
}

namespace rex::graphics::vulkan {
'''),
    (RT, "read the source at the small coordinates",
     '''  // Load the source, and pack the value into one or two 32-bit integers.
  spv::Id packed[2] = {};
''',
     '''  // LOCAL PATCH - Round 4: the scene is in the top left part of the source.
  spv::Id r4_last_x = spv::NoResult, r4_last_y = spv::NoResult;
  spv::Id r4_full_x = source_pixel_x, r4_full_y = source_pixel_y;
  const uint32_t r4_sixteenths = key.r4_sixteenths;
  if (key.r4_sixteenths) {
    const auto r4_nearest = [&](spv::Id full, spv::Id last) {
      return builder.createBinBuiltinCall(
          type_uint, ext_inst_glsl_std_450, GLSLstd450UMin,
          builder.createBinOp(
              spv::OpShiftRightLogical, type_uint,
              builder.createBinOp(
                  spv::OpIMul, type_uint,
                  builder.createBinOp(spv::OpIAdd, type_uint,
                                      builder.createBinOp(spv::OpIAdd, type_uint, full, full),
                                      builder.makeUintConstant(1)),
                  builder.makeUintConstant(r4_sixteenths)),
              builder.makeUintConstant(5)),
          last);
    };
    r4_last_x = builder.createBinOp(
        spv::OpISub, type_uint,
        builder.createBinOp(spv::OpShiftRightLogical, type_uint,
                            builder.createBinOp(spv::OpIMul, type_uint, source_pitch_tiles,
                                                builder.makeUintConstant(tile_width * r4_sixteenths)),
                            builder.makeUintConstant(4)),
        builder.makeUintConstant(1));
    r4_last_y = builder.createBinOp(
        spv::OpISub, type_uint,
        builder.createTriOp(spv::OpBitFieldUExtract, type_uint, pitches_constant,
                            builder.makeUintConstant(xenos::kEdramPitchTilesBits * 2),
                            builder.makeUintConstant(12)),
        builder.makeUintConstant(1));
    source_pixel_x = r4_nearest(r4_full_x, r4_last_x);
    source_pixel_y = r4_nearest(r4_full_y, r4_last_y);
  }

  // Load the source, and pack the value into one or two 32-bit integers.
  spv::Id packed[2] = {};
'''),
    (RT, "bilinear for the colour",
     '''  const bool source_color_16_is_float =
      !key.is_depth && IsColor16FormatFloatLike(key.GetColorFormat());
''',
     '''  if (key.r4_sixteenths && !key.is_depth && !source_is_uint) {
    // LOCAL PATCH - Round 4: four fetches around the small coordinate.
    const spv::Id r4_float4 = builder.makeVectorType(type_float, 4);
    spv::Id r4_low[2], r4_high[2], r4_weight[2];
    for (uint32_t axis = 0; axis < 2; ++axis) {
      const spv::Id full = axis ? r4_full_y : r4_full_x, last = axis ? r4_last_y : r4_last_x;
      const spv::Id at = builder.createBinBuiltinCall(
          type_float, ext_inst_glsl_std_450, GLSLstd450FMax,
          builder.createBinOp(
              spv::OpFSub, type_float,
              builder.createBinOp(
                  spv::OpFMul, type_float,
                  builder.createBinOp(spv::OpFAdd, type_float,
                                      builder.createUnaryOp(spv::OpConvertUToF, type_float, full),
                                      builder.makeFloatConstant(0.5f)),
                  builder.makeFloatConstant(float(r4_sixteenths) / 16.0f)),
              builder.makeFloatConstant(0.5f)),
          builder.makeFloatConstant(0.0f));
      const spv::Id floor =
          builder.createUnaryBuiltinCall(type_float, ext_inst_glsl_std_450, GLSLstd450Floor, at);
      r4_weight[axis] = builder.createBinOp(spv::OpFSub, type_float, at, floor);
      const spv::Id low = builder.createUnaryOp(spv::OpConvertFToU, type_uint, floor);
      r4_low[axis] = builder.createBinBuiltinCall(type_uint, ext_inst_glsl_std_450, GLSLstd450UMin,
                                                  low, last);
      r4_high[axis] = builder.createBinBuiltinCall(
          type_uint, ext_inst_glsl_std_450, GLSLstd450UMin,
          builder.createBinOp(spv::OpIAdd, type_uint, low, builder.makeUintConstant(1)), last);
    }
    const auto r4_fetch = [&](spv::Id x, spv::Id y) {
      std::vector<spv::Id> at = {builder.createUnaryOp(spv::OpBitcast, type_int, x),
                                 builder.createUnaryOp(spv::OpBitcast, type_int, y)};
      source_texture_parameters.coords = builder.createCompositeConstruct(type_int2, at);
      return builder.createTextureCall(spv::NoPrecision, r4_float4, false, true, false, false, false,
                                       source_texture_parameters, spv::ImageOperandsMaskNone);
    };
    const auto r4_mix = [&](spv::Id a, spv::Id b, spv::Id weight) {
      return builder.createBinOp(
          spv::OpFAdd, r4_float4, a,
          builder.createBinOp(spv::OpVectorTimesScalar, r4_float4,
                              builder.createBinOp(spv::OpFSub, r4_float4, b, a), weight));
    };
    const spv::Id r4_top = r4_mix(r4_fetch(r4_low[0], r4_low[1]), r4_fetch(r4_high[0], r4_low[1]), r4_weight[0]);
    const spv::Id r4_bottom =
        r4_mix(r4_fetch(r4_low[0], r4_high[1]), r4_fetch(r4_high[0], r4_high[1]), r4_weight[0]);
    source_vec4 = r4_mix(r4_top, r4_bottom, r4_weight[1]);
  }
  const bool source_color_16_is_float =
      !key.is_depth && IsColor16FormatFloatLike(key.GetColorFormat());
'''),
    (RT, "choose the stretching dump",
     '''    pipeline_key.is_depth = rt_key.is_depth;
    dump_invocations_.emplace_back(rectangle, pipeline_key);
''',
     '''    pipeline_key.is_depth = rt_key.is_depth;
    const uint32_t r4_size = R4SceneSixteenths(register_file());
    pipeline_key.r4_sixteenths =
        rt_key.msaa_samples == xenos::MsaaSamples::k1X && !IsDrawResolutionScaled() && r4_size < 16 ? r4_size : 0;
    dump_invocations_.emplace_back(rectangle, pipeline_key);
'''),
    (RT, "tell it how many rows there are",
     '''    pitches.source_pitch = rt_key.GetPitchTiles();
''',
     '''    pitches.source_pitch = rt_key.GetPitchTiles();
    if (pipeline_key.r4_sixteenths) {
      const uint32_t skipped = dump_base > rt_key.base_tiles
                                   ? (dump_base - rt_key.base_tiles) / std::max(1u, uint32_t(rt_key.GetPitchTiles()))
                                   : 0;
      const uint32_t rows = (skipped + dump_rows) * xenos::kEdramTileHeightSamples;
      pitches.r4_source_rows = std::clamp(rows * R4SceneSixteenths(register_file()) / 16, 1u, 4095u);
    }
'''),

    (VK, "how long it waits for the GPU (watcher)",
     '''      nfsmw_vigia.EsperarHasta(await_submission - nfsmw_vigia_base);
''', '''      nfsmw_vigia.EsperarHasta(await_submission - nfsmw_vigia_base);
      r4_gpu_wait_ns.fetch_add(uint64_t(std::chrono::duration_cast<std::chrono::nanoseconds>(
                                            std::chrono::steady_clock::now() - nfsmw_gpu_desde).count()),
                               std::memory_order_relaxed);
'''),
    (VK, "declare",
     '''namespace rex::graphics::vulkan {

namespace {

// glslang default''',
     '''uint32_t R4SceneSixteenths(const rex::graphics::RegisterFile& regs);  // render_target_cache.cpp
void R4SceneSizeAtSwap();
extern std::atomic<uint64_t> r4_gpu_wait_ns;

namespace rex::graphics::vulkan {

namespace {

// glslang default'''),
    (VK, "between two pictures",
     '''                                       uint32_t frontbuffer_height) {
  SCOPE_profile_cpu_f("gpu");
''',
     '''                                       uint32_t frontbuffer_height) {
  SCOPE_profile_cpu_f("gpu");
  R4SceneSizeAtSwap();
'''),
    (VK, "smaller viewport",
     '''    viewport.height = float(viewport_info.xy_extent[1]);
  } else {
''',
     '''    viewport.height = float(viewport_info.xy_extent[1]);
    if (r4_sixteenths < 16) {
      const float r4_scale = float(r4_sixteenths) / 16.0f;
      viewport.x *= r4_scale;
      viewport.y *= r4_scale;
      viewport.width *= r4_scale;
      viewport.height *= r4_scale;
    }
  } else {
'''),
    (VK, "the size for this draw",
     '''  // Viewport.
  VkViewport viewport;
  if (viewport_info.xy_extent[0] && viewport_info.xy_extent[1]) {
''',
     '''  const uint32_t r4_sixteenths =
      draw_resolution_scale_x == 1 && draw_resolution_scale_y == 1 &&
              render_target_cache_->GetPath() == RenderTargetCache::Path::kHostRenderTargets
          ? R4SceneSixteenths(regs)
          : 16;

  // Viewport.
  VkViewport viewport;
  if (viewport_info.xy_extent[0] && viewport_info.xy_extent[1]) {
'''),
    (VK, "smaller scissor",
     '''  VkRect2D scissor_rect;
  scissor_rect.offset.x = int32_t(scissor.offset[0]);
''',
     '''  if (r4_sixteenths < 16) {
    for (uint32_t axis = 0; axis < 2; ++axis) {
      const uint32_t end = (scissor.offset[axis] + scissor.extent[axis]) * r4_sixteenths;
      scissor.offset[axis] = scissor.offset[axis] * r4_sixteenths / 16;
      scissor.extent[axis] = (end + 15) / 16 - scissor.offset[axis];
    }
  }
  VkRect2D scissor_rect;
  scissor_rect.offset.x = int32_t(scissor.offset[0]);
'''),
    (VK, "the pixel position for the shaders",
     '''  // Alpha test.
  dirty |= system_constants_.alpha_test_reference != rb_alpha_ref;
''',
     '''  // LOCAL PATCH - Round 4: small to full pixel position (the member is used only with the interlock path).
  if (!edram_fragment_shader_interlock) {
    const float r4_position = draw_resolution_scale_x == 1 && draw_resolution_scale_y == 1
                                  ? 16.0f / float(R4SceneSixteenths(regs))
                                  : 1.0f;
    dirty |= system_constants_.edram_blend_constant[0] != r4_position;
    system_constants_.edram_blend_constant[0] = r4_position;
  }

  // Alpha test.
  dirty |= system_constants_.alpha_test_reference != rb_alpha_ref;
'''),
]
for axis, index in (("x", "const_int_0_"), ("y", "builder_->makeIntConstant(1)")):
    old = f'''    id_vector_temp_.push_back({index});
    spv::Id param_gen_{axis} = builder_->createUnaryBuiltinCall(
        type_float_, ext_inst_glsl_std_450_, GLSLstd450Floor,
        builder_->createLoad(
            builder_->createAccessChain(spv::StorageClassInput, input_fragment_coordinates_,
                                        id_vector_temp_),
            spv::NoPrecision));
'''
    new = f'''    id_vector_temp_.push_back({index});
    spv::Id r4_coordinate_{axis} = builder_->createLoad(
        builder_->createAccessChain(spv::StorageClassInput, input_fragment_coordinates_,
                                    id_vector_temp_),
        spv::NoPrecision);
    if (!edram_fragment_shader_interlock_) {{
      // LOCAL PATCH - Round 4: the scene may be drawn smaller than the game thinks.
      id_vector_temp_.clear();
      id_vector_temp_.push_back(builder_->makeIntConstant(kSystemConstantEdramBlendConstant));
      id_vector_temp_.push_back(const_int_0_);
      r4_coordinate_{axis} = builder_->createNoContractionBinOp(
          spv::OpFMul, type_float_, r4_coordinate_{axis},
          builder_->createLoad(builder_->createAccessChain(spv::StorageClassUniform,
                                                           uniform_system_constants_, id_vector_temp_),
                               spv::NoPrecision));
    }}
    spv::Id param_gen_{axis} = builder_->createUnaryBuiltinCall(
        type_float_, ext_inst_glsl_std_450_, GLSLstd450Floor, r4_coordinate_{axis});
'''
    BLOCKS.append((SP, f"pixel position {axis}", old, new))

if __name__ == "__main__":
    sys.exit(run("r4_scene_scale", BLOCKS))
