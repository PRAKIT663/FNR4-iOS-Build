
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
// Pause and the sound mix. The mix (which sound is loud, which one is silent) is made by the modules of the game's sound event system: small
// graphs of fades and timers that take a step some 60 times a second. They are fed by functions (the state of the fight: sub_82321510, sent by a
// pause (0) and its end (2) in sub_8231E298) and by global values (the speed of the game: sub_82315F00). Seen in the phone's logs: after about
// every second pause the fades end somewhere else than where they were before it, music bus at 0.3548 instead of 0, commentary 20 dB down,
// crowd almost gone, until some later pause happens to put it right.
// So the graphs are copied when a pause starts, and when play goes on each goes back to what it was at that moment. Only graphs without voices of
// their own (nothing in them that points at a playing sound), and only their working data: what the game has sent them stays as sent.
//
// Layout (from sub_8267BD58, which makes an instance, and sub_8267C158, which walks the banks):
//   bank:     +10 modules, +28 offset of the first, +60 id, +68 being removed, +80 next bank's link (link = bank + 80)
//   module:   +32/+34 global and function inputs, +36 voices, +37/+38 inputs of a class, +39 class handles, +40 code, +48 size, +56 instances
//   instance: +0 next, +16 code, then from +24 the inputs, then the data
// ---------------------------------------------------------------------------
#include <vector>
extern "C" void __imp__RtlEnterCriticalSection(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__RtlLeaveCriticalSection(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_82321510(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_82315F00(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void sub_8232BC40(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_8231E298(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_8232BCF8(PPCContext& __restrict ctx, uint8_t* base);
namespace {
constexpr uint32_t kGameState = 0x830BD118, kSoundSystem = 0x8300E454, kSoundBanks = 0x82F896F8, kStateFunction = 0x82F77658;

float LoadFloat(const uint8_t* base, uint32_t address) {
  const uint32_t v = Load32(base, address);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}
uint32_t Load16(const uint8_t* base, uint32_t address) { return uint32_t(base[address]) << 8 | base[address + 1]; }

struct MixGraph {
  uint32_t module, instance, size;  // of the instance
  uint32_t data;                    // offset of its data
  uint32_t state_input;             // offset of the input that takes the state of the fight; 0 = none
  bool simple;                      // no voices, no class handles
  std::vector<uint8_t> copy;
};
std::vector<MixGraph> g_mix_before_pause;  // game thread only
bool g_mix_kept = false;

bool GuestOk(uint32_t address) { return address >= 0x10000u && address < 0xDFF00000u && (address & 3) == 0; }

// Takes the sound system's own lock, the way its functions do.
bool LockSound(PPCContext& __restrict ctx, uint8_t* base, bool enter) {
  const uint32_t system = Load32(base, kSoundSystem);
  if (!GuestOk(system) || Load32(base, system + 64) || Load32(base, system + 68)) return false;
  const uint64_t r3 = ctx.r3.u64;
  ctx.r3.u64 = Load32(base, system + 76);
  if (enter)
    __imp__RtlEnterCriticalSection(ctx, base);
  else
    __imp__RtlLeaveCriticalSection(ctx, base);
  ctx.r3.u64 = r3;
  return true;
}

std::vector<MixGraph> WalkMix(const uint8_t* base) {
  std::vector<MixGraph> all;
  const uint32_t state_interface = Load32(base, kStateFunction);
  int banks = 0;
  for (uint32_t link = Load32(base, kSoundBanks); GuestOk(link) && banks < 256; link = Load32(base, link), ++banks) {
    const uint32_t bank = link - 80;
    if (Load32(base, bank + 68)) continue;
    uint32_t module = bank + Load32(base, bank + 28);
    for (uint32_t n = Load16(base, bank + 10); n && GuestOk(module); --n) {
      const uint32_t size = Load32(base, module + 48);
      int count = 0;
      for (uint32_t at = Load32(base, module + 56); GuestOk(at) && count < 256; at = Load32(base, at), ++count) {
        if (size < 24 || size > 0x40000 || Load32(base, at + 16) != Load32(base, module + 40)) break;
        MixGraph g{module, at, size, 24, 0, base[module + 36] == 0 && base[module + 39] == 0, {}};
        if (base[module + 37]) g.data += 20;
        g.data += 28 * Load16(base, module + 32);
        if (base[module + 38] && g.data + 20 <= size) g.data += (base[at + g.data + 16] + 5u) * 4;
        for (uint32_t k = Load16(base, module + 34); k && g.data + 28 <= size; --k) {
          if (state_interface && Load32(base, at + g.data) == state_interface) g.state_input = g.data;
          g.data += (base[at + g.data + 24] + 7u) * 4;
        }
        if (g.data <= size) all.push_back(std::move(g));
      }
      module += (base[module + 36] + base[module + 39] + 15u) * 4;
    }
  }
  return all;
}

void KeepMix(PPCContext& __restrict ctx, uint8_t* base) {
  g_mix_kept = false;
  if (!LockSound(ctx, base, true)) {
    REXLOG_WARN("[R4-MIX] the sound system has another kind of lock: the mix is left alone");
    return;
  }
  g_mix_before_pause = WalkMix(base);
  size_t bytes = 0, simple = 0;
  for (MixGraph& g : g_mix_before_pause) {
    if (!g.simple) continue;
    g.copy.assign(base + g.instance, base + g.instance + g.size);
    bytes += g.size;
    ++simple;
  }
  LockSound(ctx, base, false);
  g_mix_kept = true;
  REXLOG_INFO("[R4-MIX] a pause starts: {} graphs, {} without voices kept ({} bytes)", g_mix_before_pause.size(), simple, bytes);
  for (const MixGraph& g : g_mix_before_pause)
    if (g.state_input)
      REXLOG_INFO("[R4-MIX]   listens to the fight's state: module {:08X}, {} bytes, voices {}, classes {}", g.module, g.size, base[g.module + 36],
                  base[g.module + 39]);
}

void PutMixBack(PPCContext& __restrict ctx, uint8_t* base) {
  if (!g_mix_kept || !LockSound(ctx, base, true)) return;
  g_mix_kept = false;
  int back = 0, gone = 0, changed = 0;
  const std::vector<MixGraph> now = WalkMix(base);
  for (const MixGraph& g : g_mix_before_pause) {
    if (g.copy.empty()) continue;
    bool found = false;
    for (const MixGraph& n : now) found = found || (n.instance == g.instance && n.module == g.module && n.size == g.size && n.data == g.data);
    if (!found) {
      ++gone;
      continue;
    }
    uint8_t* live = base + g.instance;
    if (std::memcmp(live + g.data, g.copy.data() + g.data, g.size - g.data) != 0) ++changed;
    std::memcpy(live + g.data, g.copy.data() + g.data, g.size - g.data);
    // The state the end of the pause has just sent: when it is the one from before the pause, it is no news to this graph.
    if (g.state_input) {
      const uint32_t values = live[g.state_input + 24] * 4u;
      if (std::memcmp(live + g.state_input + 28, g.copy.data() + g.state_input + 28, values) == 0) live[g.state_input + 25] = g.copy[g.state_input + 25];
    }
    ++back;
  }
  LockSound(ctx, base, false);
  g_mix_before_pause.clear();
  REXLOG_INFO("[R4-MIX] play goes on: {} graphs back to where they were ({} had moved), {} are gone", back, changed, gone);
}

bool PausedState(const uint8_t* base) {
  const uint32_t state = Load32(base, kGameState);
  return state && ((Load32(base, state + 20) & 2) != 0 || (Load32(base, state + 24) & 0x10000) != 0);
}
}  // namespace

// Every state of the fight that goes to the mix, and every change of the game's speed (0 = stands still, 1 = slow, 2 = normal, 3 = fast): logged.
extern "C" void sub_82321510(PPCContext& __restrict ctx, uint8_t* base) {
  static uint32_t a = 0, b = 0;
  static int lines = 0;
  const uint32_t state = ctx.r3.u32, x = Load32(base, state + 20), y = Load32(base, state + 24);
  if ((x != a || y != b) && lines < 600) {
    ++lines;
    REXLOG_INFO("[R4-STATE] {:08X} {:08X}, mode {}", x, y, Load32(base, state + 12));
  }
  a = x, b = y;
  __imp__sub_82321510(ctx, base);
}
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
  const uint32_t message = ctx.r4.u32;
  const uint32_t what = Load32(base, message + 16);
  const bool was_paused = PausedState(base);
  if (!was_paused && (what >> 16) == 0) KeepMix(ctx, base);
  __imp__sub_8231E298(ctx, base);
  const bool paused = PausedState(base);
  if (was_paused && !paused) PutMixBack(ctx, base);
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
