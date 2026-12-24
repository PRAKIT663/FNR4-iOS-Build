// Runs ../R4Framegen.h on a computer (any Vulkan driver, SwiftShader too): a panning textured picture with a still bar over it and a glove
// moving against the pan. Prints how far the made picture is from the true halfway one, against just repeating the previous picture.
#include "vkh.h"
#include <algorithm>
#include <cmath>
#include "../R4Framegen.h"
static const int W = 1280, H = 720;
static float noise(int x, int y) { unsigned n = x * 374761393u + y * 668265263u; n = (n ^ (n >> 13)) * 1274126177u; return ((n ^ (n >> 16)) & 255) / 255.f; }
static float smooth(float x, float y) { int X = floorf(x), Y = floorf(y); float a = x - X, b = y - Y; a = a * a * (3 - 2 * a); b = b * b * (3 - 2 * b);
  return (noise(X, Y) * (1 - a) + noise(X + 1, Y) * a) * (1 - b) + (noise(X, Y + 1) * (1 - a) + noise(X + 1, Y + 1) * a) * b; }
static void draw(std::vector<float>& o, float t) {   // t in game pictures
  o.resize(W * H * 3);
  for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) {
    float u = x + 22 * t, v = y + 6 * t, s = .5f * smooth(u / 40, v / 40) + .3f * smooth(u / 11, v / 11) + .2f * smooth(u / 4, v / 4);
    float c[3] = {s, s * .8f, s * .6f};
    float dx = x - (400 + 60 * t), dy = y - (380 - 14 * t); if (dx * dx + dy * dy < 70 * 70) { c[0] = .8f; c[1] = .1f + .2f * smooth(dx / 9 + 50, dy / 9 + 50); c[2] = .1f; }
    if (y > 40 && y < 80 && x > 100 && x < 600) { c[0] = c[1] = .9f; c[2] = (x / 10) % 2 ? .1f : .9f; }
    for (int k = 0; k < 3; k++) o[(y * W + x) * 3 + k] = c[k]; } }
int main() {
  Vk v; v.init(); auto& f = v.f; uint32_t *up, *down; VkBuffer bu = v.buf(W * H * 4, (void**)&up), bd = v.buf(W * H * 4, (void**)&down);
  auto create = [&](const VkImageCreateInfo& i, VkImage& im, VkDeviceMemory& m) { if (f.vkCreateImage(v.dev, &i, 0, &im)) return false; VkMemoryRequirements r; f.vkGetImageMemoryRequirements(v.dev, im, &r); VkMemoryAllocateInfo a{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; a.allocationSize = r.size; a.memoryTypeIndex = v.mem(r.memoryTypeBits, 1); return !f.vkAllocateMemory(v.dev, &a, 0, &m) && !f.vkBindImageMemory(v.dev, im, m, 0); };
  VkImage im[2]; VkDeviceMemory m; VkImageView view[2];
  for (int i = 0; i < 2; i++) { VkImageCreateInfo c{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO}; c.imageType = VK_IMAGE_TYPE_2D; c.format = R4Framegen<Dfn>::kColor; c.extent = {W, H, 1}; c.mipLevels = c.arrayLayers = 1; c.samples = VK_SAMPLE_COUNT_1_BIT; c.usage = 1 | 2 | 4 | 8; create(c, im[i], m);
    VkImageViewCreateInfo w{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO}; w.image = im[i]; w.viewType = VK_IMAGE_VIEW_TYPE_2D; w.format = c.format; w.subresourceRange = {1, 0, 1, 0, 1}; f.vkCreateImageView(v.dev, &w, 0, &view[i]); }
  auto bar = [&](VkImage i, VkImageLayout a, VkImageLayout b) { VkImageMemoryBarrier k{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER}; k.srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT; k.dstAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT; k.oldLayout = a; k.newLayout = b; k.image = i; k.subresourceRange = {1, 0, 1, 0, 1}; f.vkCmdPipelineBarrier(v.cb, 65536, 65536, 0, 0, 0, 0, 0, 1, &k); };
  R4Framegen<Dfn> fg; std::vector<float> now, half, prev; VkBufferImageCopy bc{}; bc.imageSubresource = {1, 0, 0, 1}; bc.imageExtent = {W, H, 1};
  auto q = [](float x) { return uint32_t(std::clamp(x, 0.f, 1.f) * 1023 + .5f); };
  for (int n = 0; n < 5; n++) {
    prev = now; draw(now, n); draw(half, n - .5f);
    for (int i = 0; i < W * H; i++) up[i] = q(now[i * 3]) | q(now[i * 3 + 1]) << 10 | q(now[i * 3 + 2]) << 20 | 3u << 30;
    v.begin(); bar(im[0], VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL); f.vkCmdCopyBufferToImage(v.cb, bu, im[0], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &bc); bar(im[0], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    bool made = fg.Record(f, v.dev, v.cb, create, [&] { f.vkDeviceWaitIdle(v.dev); }, im[0], W, H, im[1], view[1], true, false);
    if (made) { bar(im[1], VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL); f.vkCmdCopyImageToBuffer(v.cb, im[1], VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, bd, 1, &bc); }
    v.submit(); printf("picture %d made %d failed %d", n, made, fg.failed());
    if (made) { double e = 0, r = 0, bare = 0; for (int i = 0; i < W * H; i++) for (int k = 0; k < 3; k++) { float g = ((down[i] >> (10 * k)) & 1023) / 1023.f; e += fabs(g - half[i * 3 + k]); r += fabs(prev[i * 3 + k] - half[i * 3 + k]); int y = i / W, x = i % W; if (y > 44 && y < 76 && x > 104 && x < 596) bare = std::max(bare, (double)fabs(g - half[i * 3 + k])); }
      printf("  error %.4f, repeating the old picture %.4f, worst in the still bar %.3f", e / (W * H * 3), r / (W * H * 3), bare); }
    puts("");
    if (n == 4) { FILE* o = fopen("made.ppm", "wb"); fprintf(o, "P6 %d %d 255\n", W, H); for (int i = 0; i < W * H; i++) for (int k = 0; k < 3; k++) fputc(((down[i] >> (10 * k)) & 1023) >> 2, o); fclose(o); }
  }
  f.vkDeviceWaitIdle(v.dev); fg.Destroy(f, v.dev); }
