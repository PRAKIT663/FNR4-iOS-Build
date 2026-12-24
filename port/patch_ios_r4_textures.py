#!/usr/bin/env python3
"""Round 4: smaller textures. Copied into tools/ios by port.py, which also puts r4_shaders.h into the SDK's include/rex/ui/vulkan.

1. r4_astc_textures: DXT1, DXT2_3 and DXT4_5 textures are written as ASTC 4x4 while they are loaded (port/shaders/r4_astc_load.comp), a quarter
   of the RGBA8 they became on iPhones. 3D textures and sizes that are not whole blocks stay as before.
2. r4_texture_idle_seconds: a texture nothing has drawn with for so long is let go even when the budget is not reached; the game's own copy
   stays in its memory, so it is only loaded again if it is needed. At most four at a time."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from patch_engine import find_sdk, run  # noqa: E402

TC = "src/graphics/pipeline/texture/cache.cpp"
TCH = "include/rex/graphics/pipeline/texture/cache.h"
VT = "src/graphics/vulkan/texture_cache.cpp"

ASTC = []
for guest, var, shader in (("k_DXT1", "dxt1", "Dxt1"), ("k_DXT2_3", "dxt2_3", "Dxt3"), ("k_DXT4_5", "dxt4_5", "Dxt5")):
    ASTC.append(f'''      host_format_{var}.format_unsigned.load_shader = kLoadShaderIndexR4Astc{shader};
      host_format_{var}.format_unsigned.format = VK_FORMAT_ASTC_4x4_UNORM_BLOCK;
      host_format_{var}.format_unsigned.block_compressed = true;
      host_formats_[uint32_t(xenos::TextureFormat::{guest}_AS_16_16_16_16)] = host_format_{var};
''')

BLOCKS = [
    (TCH, "three more load shaders",
     '''    kLoadShaderIndexDepthFloat,

    kLoadShaderCount,
''',
     '''    kLoadShaderIndexDepthFloat,
    kLoadShaderIndexR4AstcDxt1,
    kLoadShaderIndexR4AstcDxt3,
    kLoadShaderIndexR4AstcDxt5,

    kLoadShaderCount,
'''),
    (TC, "their sizes",
     '''    // kDepthFloat
    {4, 4, 4, 3},
};
''',
     '''    // kDepthFloat
    {4, 4, 4, 3},
    // LOCAL PATCH - Round 4: kR4AstcDxt1, 3, 5
    {4, 4, 16, 2},
    {4, 4, 16, 1},
    {4, 4, 16, 1},
};
'''),
    (TC, "how long a texture may lie idle",
     '''REXCVAR_DEFINE_BOOL(gpu_3d_to_2d_texture, true, "GPU",
''',
     '''REXCVAR_DEFINE_INT32(r4_texture_idle_seconds, 45, "GPU",
                     "Round 4: let go of a texture unused for this long (0: only over the limit)");

REXCVAR_DEFINE_BOOL(gpu_3d_to_2d_texture, true, "GPU",
'''),
    (TC, "let idle ones go",
     '''    bool limit_hard_exceeded = total_host_memory_usage_mb > limit_hard_mb;
    if (total_host_memory_usage_mb <= limit_soft_mb && !limit_hard_exceeded) {
      break;
    }
    Texture* texture = texture_used_first_;
''',
     '''    bool limit_hard_exceeded = total_host_memory_usage_mb > limit_hard_mb;
    Texture* texture = texture_used_first_;
    if (total_host_memory_usage_mb <= limit_soft_mb && !limit_hard_exceeded) {
      // LOCAL PATCH - Round 4: the list is in the order of the last use, so the first one tells.
      const uint64_t r4_idle = uint64_t(std::max(0, REXCVAR_GET(r4_texture_idle_seconds))) * 1000;
      if (!r4_idle || texture->last_usage_time() + r4_idle > current_time || r4_let_go >= 4) {
        break;
      }
      ++r4_let_go;
    }
'''),
    (TC, "count them",
     '''  bool destroyed_any = false;
  while (texture_used_first_ != nullptr) {
''',
     '''  bool destroyed_any = false;
  uint32_t r4_let_go = 0;
  while (texture_used_first_ != nullptr) {
'''),

    (VT, "the shaders and the setting",
     '''namespace shaders {
''',
     '''REXCVAR_DEFINE_BOOL(r4_astc_textures, true, "GPU",
                    "Round 4: keep DXT textures as ASTC where the GPU has no DXT, not as RGBA8");
#include <rex/ui/vulkan/r4_shaders.h>
namespace shaders {
'''),
    (VT, "use ASTC where there is no DXT",
     '''  HostFormatPair& host_format_dxn = host_formats_[uint32_t(xenos::TextureFormat::k_DXN)];
''',
     '''  // LOCAL PATCH - Round 4.
  if (REXCVAR_GET(r4_astc_textures) && !host_format_dxt1.format_unsigned.block_compressed &&
      !host_format_dxt2_3.format_unsigned.block_compressed &&
      !host_format_dxt4_5.format_unsigned.block_compressed) {
    ifn.vkGetPhysicalDeviceFormatProperties(physical_device, VK_FORMAT_ASTC_4x4_UNORM_BLOCK,
                                            &format_properties);
    if ((format_properties.optimalTilingFeatures & kLinearFilterFeatures) == kLinearFilterFeatures) {
''' + "".join(ASTC) + '''      REXGPU_INFO("[R4-ASTC] DXT1, DXT3 and DXT5 textures are kept as ASTC 4x4: a quarter of the memory");
    } else {
      REXGPU_WARN("[R4-ASTC] this GPU has no ASTC: DXT textures stay uncompressed");
    }
  }
  HostFormatPair& host_format_dxn = host_formats_[uint32_t(xenos::TextureFormat::k_DXN)];
'''),
    (VT, "load shader code",
     '''  load_shader_code[kLoadShaderIndexDXT1ToRGBA8] = std::make_pair(
''',
     '''  load_shader_code[kLoadShaderIndexR4AstcDxt1] = std::make_pair(r4_astc_dxt1_cs, sizeof(r4_astc_dxt1_cs));
  load_shader_code[kLoadShaderIndexR4AstcDxt3] = std::make_pair(r4_astc_dxt3_cs, sizeof(r4_astc_dxt3_cs));
  load_shader_code[kLoadShaderIndexR4AstcDxt5] = std::make_pair(r4_astc_dxt5_cs, sizeof(r4_astc_dxt5_cs));
  load_shader_code[kLoadShaderIndexDXT1ToRGBA8] = std::make_pair(
'''),
    (VT, "3D and odd sizes stay as they were",
     '''  if (!(key.GetWidth() & (format_info->block_width - 1)) &&
      !(key.GetHeight() & (format_info->block_height - 1))) {
    return host_format_pair;
''',
     '''  if (!(key.GetWidth() & (format_info->block_width - 1)) &&
      !(key.GetHeight() & (format_info->block_height - 1)) &&
      !(host_format_pair.format_unsigned.format == VK_FORMAT_ASTC_4x4_UNORM_BLOCK &&
        key.dimension == xenos::DataDimension::k3D)) {
    return host_format_pair;
'''),
]

if __name__ == "__main__":
    # New files next to the changed ones; both patches need the shaders.
    for name in ("R4Framegen.h", "r4_shaders.h"):
        (find_sdk(BLOCKS[0][0]) / "include/rex/ui/vulkan" / name).write_text(pathlib.Path(__file__).with_name(name).read_text(encoding="utf-8"), encoding="utf-8")
    sys.exit(run("r4_textures", BLOCKS))
