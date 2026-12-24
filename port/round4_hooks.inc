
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
// The state of the fight, a set of flags (object at *0x830BD118, words +20 and +24), goes to the sound mix with every change (sub_82321510).
// 0x80 means "in the menus", 0x200 (or 0x400, 0x10000, 0x40000: the other kinds of match, sub_8231BF50) "a fight is on". Leaving the menus,
// sub_8231BE08 takes 0x180 away on one thread while the game's own thread changes other flags of the same word; on the phone the removal is
// sometimes lost and the whole fight goes on with 0x281 in place of 0x201. The mix then has two states that want different levels, and whichever
// ends its fade last wins: music bus at 0.3548 instead of 0, commentary and crowd 20 dB down, for a round or until a pause. In the log of
// 24 December five rounds with 0x201 had no fault, the next fight with 0x281 lost its crowd three times. A fight never has the menu's flag.
// ---------------------------------------------------------------------------
extern "C" void __imp__sub_82321510(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_82315F00(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void sub_8232BC40(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_8231E298(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_8232BCF8(PPCContext& __restrict ctx, uint8_t* base);
namespace {
constexpr uint32_t kGameState = 0x830BD118, kFightOn = 0x200 | 0x400 | 0x10000 | 0x40000, kInMenus = 0x180;

float LoadFloat(const uint8_t* base, uint32_t address) {
  const uint32_t v = Load32(base, address);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}
}  // namespace

// 0x800: a boxer is down and the count is on (set by sub_8231E7B8, gone when he stands or is counted out). The pad shows the right stick then.
std::atomic<bool> r4_knockdown{false};

extern "C" void sub_82321510(PPCContext& __restrict ctx, uint8_t* base) {
  static uint32_t a = 0, b = 0;
  static int lines = 0;
  const uint32_t state = ctx.r3.u32;
  uint32_t x = Load32(base, state + 20);
  const uint32_t y = Load32(base, state + 24);
  if ((x & kFightOn) && (x & kInMenus)) {
    REXLOG_INFO("[R4-STATE] {:08X}: a fight with the menu's flag, taken away", x);
    x &= ~kInMenus;
    const uint32_t v = __builtin_bswap32(x);
    std::memcpy(base + state + 20, &v, 4);
  }
  if ((x != a || y != b) && lines < 600) {
    ++lines;
    REXLOG_INFO("[R4-STATE] {:08X} {:08X}, mode {}", x, y, Load32(base, state + 12));
  }
  a = x, b = y;
  r4_knockdown.store((x & 0x800) != 0, std::memory_order_relaxed);
  __imp__sub_82321510(ctx, base);
}
// The game's speed for the mix (0 = stands still, 1 = slow, 2 = normal, 3 = fast): logged.
extern "C" void sub_82315F00(PPCContext& __restrict ctx, uint8_t* base) {
  static uint32_t last = 99;
  static int lines = 0;
  if (ctx.r3.u32 != last && lines < 400) {
    ++lines;
    REXLOG_INFO("[R4-STATE] speed {}", int32_t(ctx.r3.u32));
  }
  last = ctx.r3.u32;
  __imp__sub_82315F00(ctx, base);
}

extern "C" void sub_8231E298(PPCContext& __restrict ctx, uint8_t* base) {
  const uint32_t what = Load32(base, ctx.r4.u32 + 16);
  __imp__sub_8231E298(ctx, base);
  const uint32_t state = Load32(base, kGameState);
  REXLOG_INFO("[R4-PAUSE] {} reasons {:04X}, state {:08X} {:08X}", (what >> 16) == 0 ? "pause," : (what >> 16) == 2 ? "play goes on," : "message",
              what & 0xFFFF, state ? Load32(base, state + 20) : 0, state ? Load32(base, state + 24) : 0);
}

// The music system, once a picture. When play goes on it stops the pause song only after the mix has turned it down to nothing: a song still
// waiting for its end after 2.5 s is stopped the way the game itself stops one at once (sub_8232BC40 with 0).
extern "C" void sub_8232BCF8(PPCContext& __restrict ctx, uint8_t* base) {
  using std::chrono::milliseconds;
  const uint32_t music = ctx.r3.u32;
  const auto now = std::chrono::steady_clock::now();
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

// ---------------------------------------------------------------------------
// The people in the stands (r4_crowd = false: empty seats). CrowdRenderer (sub_823E4318, one object) collects who is in view (sub_823E3E70, a walk
// through its tree), hands their places and poses to the GPU (sub_823E4210) and draws them only where its byte +700 says there is something to
// draw. The game has the same way out itself, behind a debug switch in sub_823E4210. The sound of the crowd is another system.
// ---------------------------------------------------------------------------
REXCVAR_DEFINE_BOOL(r4_crowd, true, "Game", "Round 4: draw the people in the stands");
extern "C" void __imp__sub_823E3E70(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void sub_823E3E70(PPCContext& __restrict ctx, uint8_t* base) {
  if (!REXCVAR_GET(r4_crowd)) return;
  __imp__sub_823E3E70(ctx, base);
}
extern "C" void __imp__sub_823E4210(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void sub_823E4210(PPCContext& __restrict ctx, uint8_t* base) {
  if (!REXCVAR_GET(r4_crowd)) {
    static bool said = false;
    if (!said) REXLOG_INFO("[R4-CROWD] the stands stay empty");
    said = true;
    base[ctx.r3.u32 + 700] = 0;
    return;
  }
  __imp__sub_823E4210(ctx, base);
}
