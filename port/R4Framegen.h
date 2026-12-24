// A made picture between each two the game draws, for games held back by the processor: the graphics chip has time left, so it draws the
// halfway picture by itself. After the PES 2018 iOS port by JPCPhone (github.com/jamesmith97/pes2018-ios, runtime/gpu/vulkan/framegen.cpp,
// GPL-3.0; PES 2017 Recomp by PaulCombal and GuruMachanica); rewritten for the ReXGlue presenter, without the football parts.
//
// The device functions are a template parameter so that port/shaders/framegen_test.cpp can run the same code on a computer.
#pragma once
#include <cstdint>
#include <functional>
#include <initializer_list>
#include <utility>
#include <vulkan/vulkan.h>
#include "r4_shaders.h"

template <typename Functions>
class R4Framegen {
 public:
  static constexpr VkFormat kColor = VK_FORMAT_A2B10G10R10_UNORM_PACK32;  // the presenter's guest output
  // Makes a device local image with its own memory.
  using CreateImage = std::function<bool(const VkImageCreateInfo&, VkImage&, VkDeviceMemory&)>;

  // Records the copy of `source` (a kColor image in SHADER_READ_ONLY_OPTIMAL, left so) into the history and, when `pair` and there is a
  // picture before it, the picture halfway between the two into `made` (kColor, STORAGE; left in SHADER_READ_ONLY_OPTIMAL). Returns
  // whether `made` was written. `wait_idle` is called before images still in use could be destroyed.
  bool Record(const Functions& f, VkDevice device, VkCommandBuffer commands, const CreateImage& create_image,
              const std::function<void()>& wait_idle, VkImage source, uint32_t width, uint32_t height, VkImage made, VkImageView made_view,
              bool pair, bool menu) {
    if (failed_) return false;
    if (!layout_ && !Setup(f, device)) return Fail();
    if (width != width_ || height != height_) {
      wait_idle();
      if (!Resize(f, device, create_image, width, height)) return Fail();
    }
    if (made_view != made_view_) {
      wait_idle();
      made_view_ = made_view;
      for (uint32_t p = 0; p < 2; ++p)
        Write(f, device, warp_set_[p], {history_[p ^ 1].view, history_[p].view, levels_[0].field.view, levels_[1].field.view}, made_view);
    }
    pair = pair && have_previous_;
    parity_ ^= 1;
    const uint32_t p = parity_;
    Image& current = history_[p];

    Barrier(f, commands, source, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    Discard(f, commands, current);
    VkImageCopy copy = {};
    copy.srcSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
    copy.dstSubresource = copy.srcSubresource;
    copy.extent = {width, height, 1};
    f.vkCmdCopyImage(commands, source, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, current.image, VK_IMAGE_LAYOUT_GENERAL, 1, &copy);
    Barrier(f, commands, source, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    Between(f, commands);

    uint32_t above_width = width, above_height = height;
    for (uint32_t i = 0; i < 2; ++i) {
      Level& level = levels_[i];
      Discard(f, commands, level.luma[p]);
      const struct { int32_t size[2]; float texel[2]; int32_t luma_input; } down = {
          {int32_t(level.width), int32_t(level.height)}, {1.0f / float(above_width), 1.0f / float(above_height)}, int32_t(i)};
      Dispatch(f, commands, kDownsample, level.downsample_set[p], &down, sizeof(down), level.width, level.height);
      Between(f, commands);
      above_width = level.width;
      above_height = level.height;
    }
    have_previous_ = true;
    if (!pair) {
      field_valid_ = false;
      return false;
    }

    // Coarse first: its field is where the fine search starts.
    const Level& coarse = levels_[1];
    for (int i = 1; i >= 0; --i) {
      Level& level = levels_[i];
      if (!field_valid_) {
        Discard(f, commands, level.field);
        const VkClearColorValue zero = {};
        const VkImageSubresourceRange range = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
        f.vkCmdClearColorImage(commands, level.field.image, VK_IMAGE_LAYOUT_GENERAL, &zero, 1, &range);
        Between(f, commands);
      }
      Discard(f, commands, level.raw);
      const struct { int32_t grid[2]; float texel[2]; float smooth, range, coarse_scale, pad; float coarse_texel[2]; } search = {
          {int32_t(level.grid_width), int32_t(level.grid_height)},
          {1.0f / float(level.width), 1.0f / float(level.height)},
          0.02f, i ? 8.0f : 2.0f, i ? 0.0f : float(kDivisor), 0.0f,
          {1.0f / float(coarse.grid_width * kBlock * kDivisor), 1.0f / float(coarse.grid_height * kBlock * kDivisor)}};
      Dispatch(f, commands, kSearch, level.search_set[p], &search, sizeof(search), level.grid_width, level.grid_height);
      Between(f, commands);
      const int32_t grid[2] = {int32_t(level.grid_width), int32_t(level.grid_height)};
      Dispatch(f, commands, kSmooth, level.smooth_set, grid, sizeof(grid), level.grid_width, level.grid_height);
      Between(f, commands);
    }
    field_valid_ = true;

    Barrier(f, commands, made, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_GENERAL);
    const Level& fine = levels_[0];
    const uint32_t coarse_pixels = kDivisor * kDivisor;
    const struct {
      int32_t size[2]; float texel[2]; int32_t grid[2]; float block_pixels, luma_scale; float coarse_texel[2]; float coarse_scale, menu;
    } warp = {{int32_t(width), int32_t(height)},
              {1.0f / float(width), 1.0f / float(height)},
              {int32_t(fine.grid_width), int32_t(fine.grid_height)},
              float(kBlock * kDivisor), float(kDivisor),
              {1.0f / float(coarse.grid_width * kBlock * coarse_pixels), 1.0f / float(coarse.grid_height * kBlock * coarse_pixels)},
              float(coarse_pixels), menu ? 1.0f : 0.0f};
    Dispatch(f, commands, kWarp, warp_set_[p], &warp, sizeof(warp), width, height);
    Barrier(f, commands, made, VK_IMAGE_LAYOUT_GENERAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    return true;
  }

  // The next picture has nothing to pair with.
  void Reset() { have_previous_ = field_valid_ = false; }
  bool failed() const { return failed_; }

  // The device must be done with everything recorded.
  void Destroy(const Functions& f, VkDevice device) {
    DestroyImages(f, device);
    for (uint32_t i = 0; i < kPasses; ++i)
      if (pipelines_[i]) f.vkDestroyPipeline(device, pipelines_[i], nullptr);
    if (layout_) f.vkDestroyPipelineLayout(device, layout_, nullptr);
    if (pool_) f.vkDestroyDescriptorPool(device, pool_, nullptr);
    if (set_layout_) f.vkDestroyDescriptorSetLayout(device, set_layout_, nullptr);
    if (sampler_) f.vkDestroySampler(device, sampler_, nullptr);
    *this = R4Framegen();
  }

 private:
  static constexpr VkFormat kLuma = VK_FORMAT_R8G8B8A8_UNORM, kField = VK_FORMAT_R16G16B16A16_SFLOAT;
  static constexpr uint32_t kDivisor = 4;  // each luma level is a quarter of the one above, each way
  static constexpr uint32_t kBlock = 4;    // a block is 4x4 pixels of its level
  static constexpr uint32_t kPushBytes = 80, kSets = 12;
  enum Pass : uint32_t { kDownsample, kSearch, kSmooth, kWarp, kPasses };
  struct Image {
    VkImage image = VK_NULL_HANDLE;
    VkDeviceMemory memory = VK_NULL_HANDLE;
    VkImageView view = VK_NULL_HANDLE;
  };
  struct Level {
    uint32_t width = 0, height = 0, grid_width = 0, grid_height = 0;
    Image luma[2], raw, field;
    VkDescriptorSet downsample_set[2] = {}, search_set[2] = {}, smooth_set = VK_NULL_HANDLE;
  };

  bool Fail() {
    failed_ = true;
    return false;
  }

  // Everything before against everything after: few passes, one queue.
  static void Barrier(const Functions& f, VkCommandBuffer commands, VkImage image, VkImageLayout from, VkImageLayout to) {
    VkImageMemoryBarrier barrier = {VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
    barrier.srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT;
    barrier.dstAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT;
    barrier.oldLayout = from;
    barrier.newLayout = to;
    barrier.srcQueueFamilyIndex = barrier.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
    barrier.image = image;
    barrier.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
    f.vkCmdPipelineBarrier(commands, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 0, nullptr, 0, nullptr, 1,
                           &barrier);
  }
  static void Discard(const Functions& f, VkCommandBuffer commands, const Image& image) {
    Barrier(f, commands, image.image, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_GENERAL);
  }
  static void Between(const Functions& f, VkCommandBuffer commands) {
    VkMemoryBarrier barrier = {VK_STRUCTURE_TYPE_MEMORY_BARRIER};
    barrier.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT | VK_ACCESS_TRANSFER_WRITE_BIT;
    barrier.dstAccessMask = VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_SHADER_WRITE_BIT;
    const VkPipelineStageFlags stages = VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT | VK_PIPELINE_STAGE_TRANSFER_BIT;
    f.vkCmdPipelineBarrier(commands, stages, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 1, &barrier, 0, nullptr, 0, nullptr);
  }

  bool Setup(const Functions& f, VkDevice device) {
    VkSamplerCreateInfo sampler = {VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
    sampler.magFilter = sampler.minFilter = VK_FILTER_LINEAR;
    sampler.addressModeU = sampler.addressModeV = sampler.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    if (f.vkCreateSampler(device, &sampler, nullptr, &sampler_) != VK_SUCCESS) return false;
    VkDescriptorSetLayoutBinding bindings[5] = {};
    for (uint32_t i = 0; i < 4; ++i)
      bindings[i] = {i, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, VK_SHADER_STAGE_COMPUTE_BIT, nullptr};
    bindings[4] = {4, VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, 1, VK_SHADER_STAGE_COMPUTE_BIT, nullptr};
    VkDescriptorSetLayoutCreateInfo set_layout = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    set_layout.bindingCount = 5;
    set_layout.pBindings = bindings;
    if (f.vkCreateDescriptorSetLayout(device, &set_layout, nullptr, &set_layout_) != VK_SUCCESS) return false;
    const VkDescriptorPoolSize sizes[2] = {{VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, kSets * 4}, {VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, kSets}};
    VkDescriptorPoolCreateInfo pool = {VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    pool.maxSets = kSets;
    pool.poolSizeCount = 2;
    pool.pPoolSizes = sizes;
    if (f.vkCreateDescriptorPool(device, &pool, nullptr, &pool_) != VK_SUCCESS) return false;
    VkDescriptorSetLayout layouts[kSets];
    for (auto& l : layouts) l = set_layout_;
    VkDescriptorSet sets[kSets];
    VkDescriptorSetAllocateInfo allocate = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
    allocate.descriptorPool = pool_;
    allocate.descriptorSetCount = kSets;
    allocate.pSetLayouts = layouts;
    if (f.vkAllocateDescriptorSets(device, &allocate, sets) != VK_SUCCESS) return false;
    uint32_t next = 0;
    for (Level& level : levels_) {
      for (auto& set : level.downsample_set) set = sets[next++];
      for (auto& set : level.search_set) set = sets[next++];
      level.smooth_set = sets[next++];
    }
    for (auto& set : warp_set_) set = sets[next++];

    const VkPushConstantRange range = {VK_SHADER_STAGE_COMPUTE_BIT, 0, kPushBytes};
    VkPipelineLayoutCreateInfo layout = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    layout.setLayoutCount = 1;
    layout.pSetLayouts = &set_layout_;
    layout.pushConstantRangeCount = 1;
    layout.pPushConstantRanges = &range;
    if (f.vkCreatePipelineLayout(device, &layout, nullptr, &layout_) != VK_SUCCESS) return false;
    const std::pair<const uint32_t*, size_t> code[kPasses] = {{r4_framegen_downsample, sizeof(r4_framegen_downsample)},
                                                              {r4_framegen_search, sizeof(r4_framegen_search)},
                                                              {r4_framegen_smooth, sizeof(r4_framegen_smooth)},
                                                              {r4_framegen_warp, sizeof(r4_framegen_warp)}};
    for (uint32_t i = 0; i < kPasses; ++i) {
      VkShaderModuleCreateInfo module_info = {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
      module_info.codeSize = code[i].second;
      module_info.pCode = code[i].first;
      VkShaderModule shader = VK_NULL_HANDLE;
      if (f.vkCreateShaderModule(device, &module_info, nullptr, &shader) != VK_SUCCESS) return false;
      VkComputePipelineCreateInfo pipeline = {VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
      pipeline.stage = {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, nullptr, 0, VK_SHADER_STAGE_COMPUTE_BIT, shader, "main", nullptr};
      pipeline.layout = layout_;
      const VkResult result = f.vkCreateComputePipelines(device, VK_NULL_HANDLE, 1, &pipeline, nullptr, &pipelines_[i]);
      f.vkDestroyShaderModule(device, shader, nullptr);
      if (result != VK_SUCCESS) return false;
    }
    return true;
  }

  static void DestroyImage(const Functions& f, VkDevice device, Image& image) {
    if (image.view) f.vkDestroyImageView(device, image.view, nullptr);
    if (image.image) f.vkDestroyImage(device, image.image, nullptr);
    if (image.memory) f.vkFreeMemory(device, image.memory, nullptr);
    image = Image();
  }
  void DestroyImages(const Functions& f, VkDevice device) {
    for (Image& image : history_) DestroyImage(f, device, image);
    for (Level& level : levels_)
      for (Image* image : {&level.luma[0], &level.luma[1], &level.raw, &level.field}) DestroyImage(f, device, *image);
    width_ = height_ = 0;
    made_view_ = VK_NULL_HANDLE;
    Reset();
  }
  static bool Make(const Functions& f, VkDevice device, const CreateImage& create_image, Image& out, VkFormat format, uint32_t width,
                   uint32_t height, VkImageUsageFlags usage) {
    VkImageCreateInfo info = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
    info.imageType = VK_IMAGE_TYPE_2D;
    info.format = format;
    info.extent = {width, height, 1};
    info.mipLevels = info.arrayLayers = 1;
    info.samples = VK_SAMPLE_COUNT_1_BIT;
    info.tiling = VK_IMAGE_TILING_OPTIMAL;
    info.usage = usage | VK_IMAGE_USAGE_SAMPLED_BIT;
    if (!create_image(info, out.image, out.memory)) return false;
    VkImageViewCreateInfo view = {VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
    view.image = out.image;
    view.viewType = VK_IMAGE_VIEW_TYPE_2D;
    view.format = format;
    view.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
    return f.vkCreateImageView(device, &view, nullptr, &out.view) == VK_SUCCESS;
  }
  // Sampled images at bindings 0.., the output at 4, all in GENERAL.
  void Write(const Functions& f, VkDevice device, VkDescriptorSet set, std::initializer_list<VkImageView> sampled, VkImageView output) {
    VkDescriptorImageInfo infos[5] = {};
    VkWriteDescriptorSet writes[5] = {};
    uint32_t n = 0;
    const auto add = [&](uint32_t binding, VkDescriptorType type, VkImageView view) {
      infos[n] = {sampler_, view, VK_IMAGE_LAYOUT_GENERAL};
      writes[n] = {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, nullptr, set, binding, 0, 1, type, &infos[n], nullptr, nullptr};
      ++n;
    };
    // Every binding is filled, also those a pass does not read.
    for (uint32_t i = 0; i < 4; ++i)
      add(i, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, sampled.begin()[i < sampled.size() ? i : 0]);
    add(4, VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, output);
    f.vkUpdateDescriptorSets(device, n, writes, 0, nullptr);
  }
  bool Resize(const Functions& f, VkDevice device, const CreateImage& create_image, uint32_t width, uint32_t height) {
    DestroyImages(f, device);
    for (Image& image : history_)
      if (!Make(f, device, create_image, image, kColor, width, height, VK_IMAGE_USAGE_TRANSFER_DST_BIT)) return false;
    uint32_t above_width = width, above_height = height;
    for (Level& level : levels_) {
      level.width = (above_width + kDivisor - 1) / kDivisor;
      level.height = (above_height + kDivisor - 1) / kDivisor;
      level.grid_width = (level.width + kBlock - 1) / kBlock;
      level.grid_height = (level.height + kBlock - 1) / kBlock;
      above_width = level.width;
      above_height = level.height;
      for (Image& image : level.luma)
        if (!Make(f, device, create_image, image, kLuma, level.width, level.height, VK_IMAGE_USAGE_STORAGE_BIT)) return false;
      for (Image* image : {&level.raw, &level.field})
        if (!Make(f, device, create_image, *image, kField, level.grid_width, level.grid_height,
                  VK_IMAGE_USAGE_STORAGE_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT))
          return false;
    }
    Level& fine = levels_[0];
    Level& coarse = levels_[1];
    for (uint32_t p = 0; p < 2; ++p) {
      Write(f, device, fine.downsample_set[p], {history_[p].view}, fine.luma[p].view);
      Write(f, device, coarse.downsample_set[p], {fine.luma[p].view}, coarse.luma[p].view);
      Write(f, device, coarse.search_set[p], {coarse.luma[p ^ 1].view, coarse.luma[p].view, coarse.field.view, coarse.field.view}, coarse.raw.view);
      Write(f, device, fine.search_set[p], {fine.luma[p ^ 1].view, fine.luma[p].view, fine.field.view, coarse.field.view}, fine.raw.view);
    }
    for (Level& level : levels_) Write(f, device, level.smooth_set, {level.raw.view}, level.field.view);
    width_ = width;
    height_ = height;
    return true;
  }
  void Dispatch(const Functions& f, VkCommandBuffer commands, Pass pass, VkDescriptorSet set, const void* constants, uint32_t bytes,
                uint32_t width, uint32_t height) {
    f.vkCmdBindPipeline(commands, VK_PIPELINE_BIND_POINT_COMPUTE, pipelines_[pass]);
    f.vkCmdBindDescriptorSets(commands, VK_PIPELINE_BIND_POINT_COMPUTE, layout_, 0, 1, &set, 0, nullptr);
    f.vkCmdPushConstants(commands, layout_, VK_SHADER_STAGE_COMPUTE_BIT, 0, bytes, constants);
    f.vkCmdDispatch(commands, (width + 7) / 8, (height + 7) / 8, 1);
  }

  bool failed_ = false, have_previous_ = false, field_valid_ = false;
  VkSampler sampler_ = VK_NULL_HANDLE;
  VkDescriptorSetLayout set_layout_ = VK_NULL_HANDLE;
  VkDescriptorPool pool_ = VK_NULL_HANDLE;
  VkPipelineLayout layout_ = VK_NULL_HANDLE;
  VkPipeline pipelines_[kPasses] = {};
  uint32_t width_ = 0, height_ = 0, parity_ = 0;
  Image history_[2];  // [parity] the newest picture, [parity ^ 1] the one before
  Level levels_[2];
  VkDescriptorSet warp_set_[2] = {};
  VkImageView made_view_ = VK_NULL_HANDLE;
};
