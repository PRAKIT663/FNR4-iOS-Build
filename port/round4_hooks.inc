
// ---------------------------------------------------------------------------
// The venue's PostFX module (one object, pointer at 0x83029738) is built by sub_823DF530 when its files have
// loaded. On iOS the game's logic can ask for its values before that: "copy the PostFX values into the scene"
// (sub_8230BC68, and sub_8230ADE0 to blend them) then gets a null object + 0x20 and reads address 0x20.
// Such a request is left out, and made once the module exists.
// ---------------------------------------------------------------------------
#include <atomic>
#include <cstring>
#include <string>

namespace {
constexpr uint32_t kPostFx = 0x83029738, kScene = 0x830BCEB4, kNoValue = 0x830C1590;
std::atomic<bool> g_postfx_wanted{false};
std::atomic<int> g_postfx_logged{0};

uint32_t Load32(const uint8_t* base, uint32_t address) {
  uint32_t v;
  std::memcpy(&v, base + address, 4);
  return __builtin_bswap32(v);
}

std::string GuestStack(const PPCContext& ctx, uint8_t* base) {
  std::string chain;
  uint32_t sp = ctx.r1.u32;
  for (int i = 0; i < 14 && sp >= 0x70000000u && sp < 0x80000000u && (sp & 3) == 0; ++i) {
    const uint32_t up = Load32(base, sp);
    if (up <= sp || up - sp > 0x40000 || up >= 0x80000000u) break;
    chain += fmt::format(" <- 0x{:08X}", Load32(base, up - 8));
    sp = up;
  }
  return chain;
}
void LogEarly(const char* what, const PPCContext& ctx, uint8_t* base) {
  if (g_postfx_logged.fetch_add(1) < 6)
    REXLOG_WARN("[R4-POSTFX] {} before the module exists: lr=0x{:08X}{}", what, uint32_t(ctx.lr), GuestStack(ctx, base));
}
}  // namespace

extern "C" void __imp__sub_8230BC68(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void sub_8230BC68(PPCContext& __restrict ctx, uint8_t* base) {
  if (ctx.r4.u32 < 0x10000) {
    LogEarly("copy", ctx, base);
    g_postfx_wanted = true;
    return;
  }
  __imp__sub_8230BC68(ctx, base);
}

extern "C" void __imp__sub_8230ADE0(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void sub_8230ADE0(PPCContext& __restrict ctx, uint8_t* base) {
  if (ctx.r4.u32 < 0x10000) {
    LogEarly("blend", ctx, base);
    g_postfx_wanted = true;
    return;
  }
  __imp__sub_8230ADE0(ctx, base);
}

// Reads one value; answers with the game's own "no value" address, as the original does for an empty object.
extern "C" void __imp__sub_8230A408(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void sub_8230A408(PPCContext& __restrict ctx, uint8_t* base) {
  if (ctx.r3.u32 < 0x10000) {
    LogEarly("read", ctx, base);
    ctx.r3.u64 = kNoValue;
    return;
  }
  __imp__sub_8230A408(ctx, base);
}

extern "C" void __imp__sub_823DF530(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void sub_823DF530(PPCContext& __restrict ctx, uint8_t* base) {
  __imp__sub_823DF530(ctx, base);
  const uint32_t module = Load32(base, kPostFx), scene = Load32(base, kScene);
  const bool wanted = g_postfx_wanted.exchange(false);
  REXLOG_INFO("[R4-POSTFX] module ready: 0x{:08X}, scene 0x{:08X}, a request was waiting: {}", module, scene, wanted);
  if (wanted && module && scene && Load32(base, scene + 4)) {
    const uint64_t r3 = ctx.r3.u64;
    ctx.r3.u64 = scene;
    ctx.r4.u64 = module + 32;
    __imp__sub_8230BC68(ctx, base);
    ctx.r3.u64 = r3;
  }
}

extern "C" void __imp__sub_823DF320(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void sub_823DF320(PPCContext& __restrict ctx, uint8_t* base) {
  REXLOG_INFO("[R4-POSTFX] module closed");
  __imp__sub_823DF320(ctx, base);
}
