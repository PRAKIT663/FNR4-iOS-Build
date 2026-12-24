
// ---------------------------------------------------------------------------
// The venue's PostFX module (one object, pointer at 0x83029738) is built by sub_823DF530 when its files have
// loaded. On iOS the game's logic can ask for its values before that: "copy the PostFX values into the scene"
// (sub_8230BC68, and sub_8230ADE0 to blend them) then gets a null object + 0x20 and reads address 0x20.
// Such a request is left out, and made once the module exists.
// ---------------------------------------------------------------------------
#include <atomic>
#include <chrono>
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

// ---------------------------------------------------------------------------
// The XMA source of the game's mixer. Where decoded sound is missing it sets the byte at +84 and plays silence to the end of the block (up to a
// whole loop): the crowd or a song that is suddenly gone. Counted and logged, with what was there to decode.
// ---------------------------------------------------------------------------
extern "C" void __imp__sub_826A7148(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void sub_826A7148(PPCContext& __restrict ctx, uint8_t* base) {
  const uint32_t voice = ctx.r3.u32, wanted = ctx.r5.u32;
  const bool silent = base[voice + 84] != 0;
  __imp__sub_826A7148(ctx, base);
  if (!silent && base[voice + 84] != 0) {
    static std::atomic<uint32_t> count{0};
    const uint32_t n = ++count;
    if (n <= 60 || (n & (n - 1)) == 0)
      REXLOG_WARN("[R4-VOICE] a sound fell silent ({} so far): voice {:08X}, {} channels, {} samples wanted, {} left in the block", n, voice,
                  uint32_t(base[voice + 46]), wanted, Load32(base, voice + 72));
  }
}

// ---------------------------------------------------------------------------
// Pause and the music. A pause (0) or its end (2) goes to sub_8231E298, which sends the sound mix its new state (sub_82321510, a function
// call through the game's own registry). When play goes on, the music system (sub_8232BCF8, once a picture) stops the pause song only after
// the mix has turned it down to nothing; seen on the phone: it never did, the song went on in the fight, the crowd stayed silent, and as a song
// was still "playing" no other could start in the round break. So the state is sent twice more, and a song still waiting for its end after
// 2.5 s is stopped the way the game itself stops one at once (sub_8232BC40 with 0).
// ---------------------------------------------------------------------------
extern "C" void sub_82321510(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void sub_8232BC40(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_8231E298(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_8232BCF8(PPCContext& __restrict ctx, uint8_t* base);
namespace {
constexpr uint32_t kGameState = 0x830BD118;
int g_r4_resend = 0;  // game thread only
std::chrono::steady_clock::time_point g_r4_pause_at;

float LoadFloat(const uint8_t* base, uint32_t address) {
  const uint32_t v = Load32(base, address);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}
}  // namespace

extern "C" void sub_8231E298(PPCContext& __restrict ctx, uint8_t* base) {
  const uint32_t message = ctx.r4.u32;
  const uint32_t what = Load32(base, message + 16);
  __imp__sub_8231E298(ctx, base);
  g_r4_pause_at = std::chrono::steady_clock::now();
  g_r4_resend = 2;
  const uint32_t state = Load32(base, kGameState);
  REXLOG_INFO("[R4-PAUSE] {} reasons {:04X}, state {:08X} {:08X}", (what >> 16) == 0 ? "pause," : (what >> 16) == 2 ? "play goes on," : "message",
              what & 0xFFFF, state ? Load32(base, state + 20) : 0, state ? Load32(base, state + 24) : 0);
}

extern "C" void sub_8232BCF8(PPCContext& __restrict ctx, uint8_t* base) {
  using std::chrono::milliseconds;
  const uint32_t music = ctx.r3.u32;
  const auto now = std::chrono::steady_clock::now();
  if (g_r4_resend && now - g_r4_pause_at > milliseconds(g_r4_resend == 2 ? 300 : 1200)) {
    --g_r4_resend;
    if (const uint32_t state = Load32(base, kGameState)) {
      ctx.r3.u64 = state;
      sub_82321510(ctx, base);
    }
    ctx.r3.u64 = music;
  }
  const uint32_t mix = Load32(base, music + 32);
  const uint32_t level_at = mix ? Load32(base, mix + 12) : 0;
  const float level = level_at ? LoadFloat(base, level_at + 4) : -1.0f;
  static std::chrono::steady_clock::time_point waiting_since, next_line;
  static bool waiting = false;
  const bool wants_stop = base[music + 36] != 0;
  if (wants_stop && !waiting) waiting_since = now;
  waiting = wants_stop;
  static uint32_t last = 0xFFFFFFFFu;
  const uint32_t flags = uint32_t(base[music]) | uint32_t(base[music + 1]) << 4 | uint32_t(base[music + 2]) << 8 |
                         uint32_t(base[music + 36]) << 12 | uint32_t(base[music + 37]) << 16;
  if (flags != last || now >= next_line) {
    last = flags;
    next_line = now + std::chrono::seconds(10);
    REXLOG_INFO("[R4-SONG] wanted {}, allowed {}, started {}, to stop {}, to raise {}, level {:.4f}", base[music], base[music + 1], base[music + 2],
                base[music + 36], base[music + 37], level);
  }
  if (wants_stop && now - waiting_since > milliseconds(2500)) {
    REXLOG_INFO("[R4-SONG] still at level {:.4f} after 2.5 s: stopped", level);
    waiting = false;
    ctx.r4.u64 = 0;
    sub_8232BC40(ctx, base);
    ctx.r3.u64 = music;
  }
  __imp__sub_8232BCF8(ctx, base);
}
