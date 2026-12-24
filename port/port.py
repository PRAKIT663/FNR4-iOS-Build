#!/usr/bin/env python3
"""Turns the Fight Night Champion iOS tree (trishatiqui1224-ai/fnc-ios, pinned) into a Round 4 one.

usage: port.py <fnc-ios tree> <Round 4 Android tree> <this folder>
Every edit must match exactly the expected number of times, so a changed base stops the build."""
import re, shutil, sys
from pathlib import Path
from PIL import Image

base, r4, here = (Path(a).resolve() for a in sys.argv[1:4])

def edit(rel, *pairs):
    p = base / rel; s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        if s.count(old) != 1:
            sys.exit(f"{rel}: expected 1 match, found {s.count(old)}: {old[:70]!r}")
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8")

# 1. Champion-only code out: its hooks, camera and menu patches are addresses in Champion's executable.
for f in ("src/player_camera.cpp", "src/fnc_settings_menu.cpp"):
    (base / f).unlink()
edit("ios/CMakeLists.txt",
     ("    ${FNC_REPO}/src/player_camera.cpp\n", ""),
     ("    ${FNC_REPO}/src/fnc_settings_menu.cpp\n", ""),
     ('set(FNC_BUNDLE_ID "com.recomp.fncreborn.ios"', 'set(FNC_BUNDLE_ID "com.prakit663.fnr4"'),
     ('set(FNC_DISPLAY_NAME "Fight Night Champion")', 'set(FNC_DISPLAY_NAME "FNR4 Test")'),
     ('set(FNC_VERSION "1.0.17")', 'set(FNC_VERSION "0.11.6")'),
     ('set(FNC_VERSION_CODE "17")', 'set(FNC_VERSION_CODE "1")'),
     ('    MEDIA_ID="2DC50868"\n', ''),
     ('set(FNC_JOBS_RECOMP "2"', 'set(FNC_JOBS_RECOMP "3"'))

# 2. Round 4's own hooks (xav12k, Apache-2.0), plus the frame rate setting the launcher passes.
hooks = (r4 / "project/src/fnc_hooks.cpp").read_text(encoding="utf-8")
if "sub_82764440" not in hooks:
    sys.exit("Round 4 hooks changed")
(base / "src/fnc_hooks.cpp").write_text(
    hooks + (here / "round4_hooks.inc").read_text(encoding="utf-8") + '\nREXCVAR_DEFINE_DOUBLE(fnc_frame_rate, 60.0, "Game", "Not used by Round 4: the launcher passes it");\n', encoding="utf-8")

# 3. DLC packages are unpacked, not copied.
edit("src/fnc_app.h",
     ("#include <rex/rex_app.h>\n", "#include <cstdlib>\n#include <filesystem>\n#include <fstream>\n#include <string>\n#include <vector>\n\n"
      "#include <rex/logging.h>\n#include <rex/rex_app.h>\n#include <rex/system/kernel_state.h>\n#include <rex/system/xam/content_manager.h>\n"),
     ("  // void OnPostLoadXexImage() override {}\n", (here / "round4_app.inc").read_text(encoding="utf-8")),
     ('SetTitle("FNC Reborn")', 'SetTitle("Fight Night Round 4")'))

# 4. Launcher: no Champion camera, and the DLC text says what to do.
p = base / "ios/src/launcher.mm"; s = p.read_text(encoding="utf-8")
a, b = s.index('      {@"CAMERA MODES"'), s.index('      {@"CONTENT & DLC"')
s = s[:a] + s[b:]
s, n = re.subn(r"  // Camera settings\n(?:  args\.push_back\(std::string\(\"--fnc_(?:fp|view|tp)_[^\n]*\n)+", "", s)
if n != 1: sys.exit("launcher: camera arguments not found")
p.write_text(s, encoding="utf-8")
edit("ios/src/launcher.mm",
     ('@"Imports dumped DLC (Bare Knuckles Mode, Heavyweight Legends, Alternate Weight Classes) into 45410915/00000002/."',
      '@"Unzip your DLC, then put the files in the DLC folder of this app (Files app). They install at the next start."'))
edit("ios/src/save_manager.mm",
     ('@"Place dumped DLC files (Bare Knuckles Mode, Boxer Packs) into Documents/rex_data/content/45410915/00000002/ or pick via Files app."',
      '@"Unzip your DLC, then put the files in the DLC folder of this app (Files app). They install at the next start."'))
edit("ios/src/ios_main.mm",
     ('    SetArgument(args, "--fnc_frame_rate=30");\n    SetArgument(args, "--ios_fps_cap=30");\n', ''),   # from stability.patch: a cap below the game's own rate slows it down
     ("  // 3. Instant KO Replays mount scratch:/ cache:/\n", '  fs::create_directories(docs / "DLC", ec);\n  // 3. Instant KO Replays mount scratch:/ cache:/\n'))

# 5. First runs: log every missing function once and go on, so one run shows many of them.
edit("tools/ios/patch_ios_invalid_call_log.py",
     ('''                 uint32_t(ctx.lr), ctx.r1.u32, ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.ctr.u32, chain);
  }
  REX_FATAL("Call to invalid or unregistered function at guest address 0x{:08X}",
            ctx.last_indirect_target);
''', '''                 uint32_t(ctx.lr), ctx.r1.u32, ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.ctr.u32, chain);
  }
  if (first) REXLOG_ERROR("[R4-MISSING] 0x{:08X}", target);
  if (total.fetch_add(1) < 20000) {
    ctx.r3.u64 = 0;
    return;
  }
  REX_FATAL("Call to invalid or unregistered function at guest address 0x{:08X}",
            ctx.last_indirect_target);
'''),
     ("  if (base) {\n    auto read32", '''  static std::atomic<uint32_t> total{0}, seen[256]{};
  const uint32_t target = uint32_t(ctx.last_indirect_target);
  bool first = false;
  for (auto& slot : seen) {
    uint32_t was = 0;
    if (slot.compare_exchange_strong(was, target)) { first = true; break; }
    if (was == target) break;
  }
  if (base && first) {
    auto read32'''),
     ("#include <cstring>  // LOCAL PATCH", "#include <atomic>\n#include <cstring>  // LOCAL PATCH"))

# A crash on a null pointer names the callers, and the log lists the files the game opens.
edit("tools/parche_diagnostico.py",
     ("              c.r31.u32);\n#if defined(__APPLE__)", '''              c.r31.u32);
          {
            std::string cadena;
            uint32_t sp = c.r1.u32;
            for (int i = 0; i < 20 && sp >= 0x70000000u && sp < 0x80000000u && (sp & 3) == 0; ++i) {
              const uint32_t up = rex::memory::load_and_swap<uint32_t>(TranslateVirtual<const uint8_t*>(sp));
              if (up <= sp || up - sp > 0x40000 || up >= 0x80000000u) break;
              cadena += fmt::format(" <- 0x{:08X}",
                                    rex::memory::load_and_swap<uint32_t>(TranslateVirtual<const uint8_t*>(up - 8)));
              sp = up;
            }
            REXSYS_ERROR("  [R4-STACK]{}", cadena);
          }
#if defined(__APPLE__)'''))
edit("tools/ios/patch_ios_invalid_call_log.py",
     ('    (FILE, "the trap logs the caller", TRAP_ANCHOR, TRAP_NEW),\n', '''    (FILE, "the trap logs the caller", TRAP_ANCHOR, TRAP_NEW),
    ("src/kernel/xboxkrnl/xboxkrnl_io.cpp", "log opened files",
     \'\'\'    REXKRNL_IMPORT_RESULT("NtCreateFile", "{:#x} handle={:#x}", result, handle);\n\'\'\',
     \'\'\'    REXKRNL_IMPORT_RESULT("NtCreateFile", "{:#x} handle={:#x}", result, handle);
    REXKRNL_INFO("[R4-IO] open '{}' -> handle={:#x}", target_path, handle);\n\'\'\'),
'''))

# 6. Title ID and names in the app. The 82-byte Champion pipeline cache seed is left out.
for f in [base / "ios/CMakeLists.txt", *sorted((base / "ios/src").rglob("*"))]:
    if f.is_file():
        t = f.read_text(encoding="utf-8"); u = t.replace("45410915", "45410894").replace(" • Media ID: 2DC50868", "").replace("Fight Night Champion", "Fight Night Round 4")
        if u != t: f.write_text(u, encoding="utf-8")
edit("ios/CMakeLists.txt", ('    COMMAND ${CMAKE_COMMAND} -E copy_if_different "${_vkcache_src}" "${_app}/45410894.fbo.vkcache"\n', ''))
(base / "ios/resources/shaders/45410915.fbo.vkcache").unlink()

# 7. Settings file: Champion's camera keys out.
p = base / "config/FNCReborn.toml"
p.write_text("\n".join(l for l in p.read_text(encoding="utf-8").replace("45410915", "45410894").splitlines() if not re.match(r"fnc_(fp|tp|view)_", l)) + "\n", encoding="utf-8")

# 7b. Speed: Champion's ring textures are recognised by size (960-1280 KB). Round 4 draws the screen in three strips of 1280x256 and
# 1280x208 (1280 and 1120 KB) and an exposure image of 1080 KB, so every frame stopped four times for the GPU. The strips are read by the
# GPU only; the rest is read back a frame late once it repeats, as other sizes are.
edit("tools/ios/patch_ios_readback_limit.py", ("(res_width == 1280 && res_height == 720)", "res_width == 1280"))
edit("tools/ios/patch_ios_vulkan_smart_readback.py",
     ("        (written_length >= 960u * 1024u && written_length <= 1280u * 1024u) ||\n", ""))

# 7c. Black or old textures: an iPhone page (16 KB) holds four of the game's 4 KB pages, but whether writes to it are watched was decided
# by the first of the four. Now any writable one counts.
edit("tools/ios/patch_ios_memory.py", ("BLOCKS = [\n", """WATCH_ANCHOR = \'\'\'    rex::memory::PageAccess current_page_access =
        ToPageAccess(page_table_[guest_page_number].current_protect);
    bool protect_system_page = false;
\'\'\'
WATCH_NEW = \'\'\'    rex::memory::PageAccess current_page_access =
        ToPageAccess(page_table_[guest_page_number].current_protect);
#if REX_PLATFORM_IOS
    {
      const uint32_t r4_last = std::min(
          uint32_t(rex::sat_sub(i * system_page_size_ + system_page_size_ - 1, host_address_offset()) >> page_size_shift_),
          uint32_t(page_table_.size() - 1));
      for (uint32_t g = guest_page_number + 1;
           g <= r4_last && current_page_access != rex::memory::PageAccess::kReadWrite; ++g) {
        const auto access = ToPageAccess(page_table_[g].current_protect);
        if (access == rex::memory::PageAccess::kReadWrite ||
            current_page_access == rex::memory::PageAccess::kNoAccess) {
          current_page_access = access;
        }
      }
    }
#endif
    bool protect_system_page = false;
\'\'\'
UNWATCH_ANCHOR = \'\'\'        if (ToPageAccess(page_table_[guest_page_number].current_protect) !=
            rex::memory::PageAccess::kReadWrite) {
          unprotect_page = false;
        }
\'\'\'
UNWATCH_NEW = \'\'\'#if REX_PLATFORM_IOS
        const uint32_t r4_last = std::min(
            uint32_t(rex::sat_sub(i * system_page_size_ + system_page_size_ - 1, host_address_offset()) >> page_size_shift_),
            uint32_t(page_table_.size() - 1));
        unprotect_page = false;
        for (uint32_t g = guest_page_number; g <= r4_last && !unprotect_page; ++g) {
          unprotect_page = ToPageAccess(page_table_[g].current_protect) == rex::memory::PageAccess::kReadWrite;
        }
#else
        if (ToPageAccess(page_table_[guest_page_number].current_protect) !=
            rex::memory::PageAccess::kReadWrite) {
          unprotect_page = false;
        }
#endif
\'\'\'
# 7d. Sound: after a gap wait for a few frames instead of playing them one by one, and log the gaps.
GAP_ANCHOR = \'\'\'    if (driver->frames_queued_.empty()) {
      if (sdl_callback_count < 10) {
\'\'\'
GAP_NEW = \'\'\'#if REX_PLATFORM_IOS
    {
      // The sound thread was late in fights: 5 ms holes at the edges of the device's 1024-sample buffers, hundreds a minute (see PACE_NEW).
      static thread_local bool r4_realtime = false;
      if (!r4_realtime) {
        r4_realtime = true;
        mach_timebase_info_data_t tb;
        mach_timebase_info(&tb);
        const auto ticks = [&](double ns) { return uint32_t(ns * tb.denom / tb.numer); };
        thread_time_constraint_policy_data_t policy;
        policy.period = ticks(21e6);
        policy.computation = ticks(3e6);
        policy.constraint = ticks(10e6);
        policy.preemptible = 1;
        const kern_return_t kr =
            thread_policy_set(pthread_mach_thread_np(pthread_self()), THREAD_TIME_CONSTRAINT_POLICY,
                              reinterpret_cast<thread_policy_t>(&policy), THREAD_TIME_CONSTRAINT_POLICY_COUNT);
        REXAPU_INFO("[R4-AUDIO] real-time priority for the sound thread: {}", kr == KERN_SUCCESS ? "set" : "FAILED");
      }
    }
    static auto r4_last = std::chrono::steady_clock::now();
    static double r4_late = 0;
    {
      const auto at = std::chrono::steady_clock::now();
      r4_late = std::max(r4_late, std::chrono::duration<double, std::milli>(at - r4_last).count());
      r4_last = at;
    }
    static bool r4_started = false, r4_refill = false;
    static uint32_t r4_gaps = 0, r4_silent = 0, r4_waited = 0;
    static size_t r4_lowest = SIZE_MAX;
    static auto r4_since = std::chrono::steady_clock::now();
    const size_t r4_queued = driver->frames_queued_.size();
    r4_started |= r4_queued != 0;
    if (r4_started) {
      r4_lowest = std::min(r4_lowest, r4_queued);
      if (!r4_queued && !r4_refill) {
        r4_refill = true;
        r4_waited = 0;
        ++r4_gaps;
      }
      if (r4_refill && (r4_queued >= 6 || (r4_queued && ++r4_waited > 12))) {
        r4_refill = false;
      }
      r4_silent += r4_refill ? 1 : 0;
      const auto now = std::chrono::steady_clock::now();
      if (now - r4_since >= std::chrono::seconds(5)) {
        REXAPU_INFO("[R4-AUDIO] 5 s: {} gaps, {} ms of silence, fewest frames waiting {}, longest wait between requests {:.0f} ms, holes left out {}", r4_gaps,
                    r4_silent * 16 / 3, r4_lowest, r4_late, r4_empty_frames.exchange(0));
        r4_late = 0;
        r4_since = now;
        r4_gaps = r4_silent = 0;
        r4_lowest = SIZE_MAX;
      }
    }
    if (driver->frames_queued_.empty() || r4_refill) {
#else
    if (driver->frames_queued_.empty()) {
#endif
      if (sdl_callback_count < 10) {
\'\'\'

# The device takes 1024 samples at a time, so four 256-sample callbacks went to the game back to back every 21 ms. The console asks for one
# every 5.33 ms; a mix with many voices was not ready for the next one and an empty frame went out: 5 ms holes on a 1024-sample grid, 5 % of
# the time, which also slows the sound. At least 4.6 ms between two callbacks now (faster than real time, so the queue still fills).
PACE_ANCHOR = '''        SCOPE_profile_cpu_i("apu", "rex::audio::AudioSystem->client_callback");
'''
PACE_NEW = '''#if REX_PLATFORM_IOS
        {
          static auto r4_due = std::chrono::steady_clock::now();
          const auto now = std::chrono::steady_clock::now();
          r4_due = std::max(r4_due + std::chrono::microseconds(4600), now - std::chrono::microseconds(1500));
          if (now < r4_due) std::this_thread::sleep_until(r4_due);
        }
#endif
        SCOPE_profile_cpu_i("apu", "rex::audio::AudioSystem->client_callback");
'''
EMPTY_ANCHOR = '''  std::memcpy(output_frame, input_frame, frame_samples_ * sizeof(float));
'''
EMPTY_NEW = '''  std::memcpy(output_frame, input_frame, frame_samples_ * sizeof(float));
  {
    // An all-zero frame right after a sounding one: a hole in the game's own mix (its mixer was late). The sound goes on after it exactly
    // where it stopped (measured on recordings: prediction error 0.35 against 11 for other positions), so the hole is left out and
    // another frame asked for. Real silence passes after eight frames, and nothing is left out while few frames wait.
    static bool r4_sounded = false;
    static int r4_left_out = 0;
    bool sounds = false;
    const uint32_t* words = reinterpret_cast<const uint32_t*>(output_frame);
    for (uint32_t i = 0; i < frame_samples_ && !sounds; ++i) sounds = (words[i] & 0xFFFFFF7Fu) != 0;
    if (sounds) {
      r4_sounded = true;
      r4_left_out = 0;
    } else if (r4_sounded) {
      r4_empty_frames.fetch_add(1, std::memory_order_relaxed);
      std::unique_lock<std::mutex> guard(frames_mutex_);
      if (r4_left_out < 8 && frames_queued_.size() > 6) {
        ++r4_left_out;
        frames_unused_.push(output_frame);
        guard.unlock();
        semaphore_->Release(1, nullptr);
        return;
      }
      r4_sounded = false;
    }
  }
'''

# After Control Center, a keyboard or a call the queue could stay stopped for good: SDL tried once, and only if it had seen the start.
SDL_BACK_ANCHOR = '''static void InterruptionEnd(SDL_AudioDevice *device)
{
    if (device != NULL && device->hidden != NULL && device->hidden->audioQueue != NULL && device->hidden->interrupted && AudioQueueStart(device->hidden->audioQueue, NULL) == AVAudioSessionErrorCodeNone) {
        device->hidden->interrupted = false;
    }
}
'''
SDL_BACK_NEW = '''static void InterruptionEndTry(SDL_AudioDevice *device, int left)
{
    if (device == NULL || device->hidden == NULL || device->hidden->audioQueue == NULL) {
        return;
    }
    const BOOL active = [[AVAudioSession sharedInstance] setActive:YES error:nil];
    const OSStatus started = AudioQueueStart(device->hidden->audioQueue, NULL);
    if (active && started == 0) {
        device->hidden->interrupted = false;
    } else if (left > 0) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), dispatch_get_main_queue(), ^{
          InterruptionEndTry(device, left - 1);
        });
    }
}

static void InterruptionEnd(SDL_AudioDevice *device)
{
    InterruptionEndTry(device, 10);
}
'''

GRADE_CVAR_ANCHOR = '''REXCVAR_DEFINE_BOOL(vulkan_readback_resolve, false, "GPU/Vulkan",
'''
GRADE_CVAR_NEW = '''REXCVAR_DEFINE_DOUBLE(r4_gamma, 1.0, "Display", "Picture: exponent, below 1 is brighter");
REXCVAR_DEFINE_DOUBLE(r4_contrast, 1.0, "Display", "Picture: contrast");
REXCVAR_DEFINE_DOUBLE(r4_red, 1.0, "Display", "Picture: red");
REXCVAR_DEFINE_DOUBLE(r4_green, 1.0, "Display", "Picture: green");
REXCVAR_DEFINE_DOUBLE(r4_blue, 1.0, "Display", "Picture: blue");

REXCVAR_DEFINE_BOOL(vulkan_readback_resolve, false, "GPU/Vulkan",
'''
# The brightness, contrast and tone go into the console's own gamma table, uploaded only when it changes: no cost per frame.
GRADE_ANCHOR = '''                        gamma_ramp_size);
          }
'''
GRADE_NEW = '''                        gamma_ramp_size);
          }
          {
            const double gain[3] = {REXCVAR_GET(r4_red), REXCVAR_GET(r4_green), REXCVAR_GET(r4_blue)};
            const double gamma = REXCVAR_GET(r4_gamma), contrast = REXCVAR_GET(r4_contrast);
            if (gamma != 1.0 || contrast != 1.0 || gain[0] != 1.0 || gain[1] != 1.0 || gain[2] != 1.0) {
              const auto grade = [&](double x, int channel) {
                x = std::pow(std::clamp(x, 0.0, 1.0), gamma);
                return std::clamp(((x - 0.5) * contrast + 0.5) * gain[channel], 0.0, 1.0);
              };
              if (use_pwl_gamma_ramp) {
                constexpr double kOne = 65472.0;
                auto* entries = reinterpret_cast<reg::DC_LUT_PWL_DATA*>(gamma_ramp_frame_upload);
                for (int i = 0; i < 128 * 3; ++i) {
                  const double from = grade(entries[i].base / kOne, i % 3) * kOne;
                  const double to = grade((double(entries[i].base) + entries[i].delta) / kOne, i % 3) * kOne;
                  entries[i].base = uint32_t(from);
                  entries[i].delta = uint32_t(std::max(0.0, to - from));
                }
              } else {
                auto* entries = reinterpret_cast<reg::DC_LUT_30_COLOR*>(gamma_ramp_frame_upload);
                for (int i = 0; i < 256; ++i) {
                  entries[i].color_10_red = uint32_t(grade(entries[i].color_10_red / 1023.0, 0) * 1023.0 + 0.5);
                  entries[i].color_10_green = uint32_t(grade(entries[i].color_10_green / 1023.0, 1) * 1023.0 + 0.5);
                  entries[i].color_10_blue = uint32_t(grade(entries[i].color_10_blue / 1023.0, 2) * 1023.0 + 0.5);
                }
              }
            }
          }
'''

COUNT_ANCHOR = '''}  // namespace rex::graphics

#ifdef _WIN32
'''
COUNT_NEW = '''}  // namespace rex::graphics

#ifdef __APPLE__
extern "C" __attribute__((visibility("default"), used)) uint64_t fnc_gpu_swap_count() {
  return rex::graphics::g_fnc_swaps.load(std::memory_order_relaxed);
}
#endif
#ifdef _WIN32
'''

BLOCKS = [
    ("src/system/xmemory.cpp", "watch a host page when any guest page in it is writable", WATCH_ANCHOR, WATCH_NEW),
    ("src/system/xmemory.cpp", "unprotect a host page when any guest page in it is writable", UNWATCH_ANCHOR, UNWATCH_NEW),
    ("src/graphics/fnc_swap_counter.cpp", "the frame count for the FPS label", COUNT_ANCHOR, COUNT_NEW),
    ("src/audio/sdl/sdl_audio_driver.cpp", "includes", "#include <array>\\n", "#include <array>\\n#if defined(__APPLE__)\\n#include <mach/mach.h>\\n#include <mach/mach_time.h>\\n#include <pthread.h>\\n#endif\\n#include <atomic>\\n#include <chrono>\\n#include <cstdint>\\n"),
    ("src/audio/sdl/sdl_audio_driver.cpp", "refill after a gap", GAP_ANCHOR, GAP_NEW),
    ("src/graphics/vulkan/command_processor.cpp", "picture settings", GRADE_CVAR_ANCHOR, GRADE_CVAR_NEW),
    ("src/graphics/vulkan/command_processor.cpp", "math", "#include <glslang/Public/ShaderLang.h>\\n", "#include <glslang/Public/ShaderLang.h>\\n#include <cmath>\\n"),
    ("src/graphics/vulkan/command_processor.cpp", "brightness, contrast and tone in the gamma table", GRADE_ANCHOR, GRADE_NEW),
    ("thirdparty/sdl3/src/audio/coreaudio/SDL_coreaudio.m", "bring the sound back after an interruption", SDL_BACK_ANCHOR, SDL_BACK_NEW),
    ("src/audio/audio_system.cpp", "pace the game's sound callback", PACE_ANCHOR, PACE_NEW),
    ("src/audio/audio_system.cpp", "includes", "#include <rex/assert.h>\\n", "#include <chrono>\\n#include <thread>\\n\\n#include <rex/assert.h>\\n"),
    ("src/audio/sdl/sdl_audio_driver.cpp", "count the game's empty frames", EMPTY_ANCHOR, EMPTY_NEW),
    ("src/audio/sdl/sdl_audio_driver.cpp", "the counter", "SDLAudioDriver::SDLAudioDriver(", "static std::atomic<uint32_t> r4_empty_frames{0};\\n\\nSDLAudioDriver::SDLAudioDriver("),
"""))

# 7e. The FPS label was a fixed text ("60.0 FPS"): count the game's own frames. The Metal capture button goes.
edit("ios/src/touch_controls.mm",
     ("""CGRectMake(20, 15, 130, 28)];""", """CGRectMake(CGRectGetMidX(g_overlay_container.bounds) - 45, CGRectGetHeight(g_overlay_container.bounds) - 36, 90, 26)];
    g_fps_label.autoresizingMask = UIViewAutoresizingFlexibleTopMargin | UIViewAutoresizingFlexibleLeftMargin | UIViewAutoresizingFlexibleRightMargin;"""),
     ("""    g_fps_label.text = @"60.0 FPS";
    [g_overlay_container addSubview:g_fps_label];
""", """    g_fps_label.text = @"– FPS";
    [g_overlay_container addSubview:g_fps_label];
    using SwapCount = uint64_t (*)();
    __block SwapCount count = nullptr;
    __block uint64_t last = 0;
    __block CFTimeInterval since = CACurrentMediaTime();
    [NSTimer scheduledTimerWithTimeInterval:1.0 repeats:YES block:^(NSTimer*) {
      if (!count) {
        count = reinterpret_cast<SwapCount>(dlsym(RTLD_DEFAULT, "fnc_gpu_swap_count"));
        if (!count) {
          NSString* path = [NSBundle.mainBundle.privateFrameworksPath stringByAppendingPathComponent:@"librexgpu-xenos.dylib"];
          if (void* library = dlopen(path.fileSystemRepresentation, RTLD_LAZY | RTLD_NOLOAD)) {
            count = reinterpret_cast<SwapCount>(dlsym(library, "fnc_gpu_swap_count"));
          }
        }
        if (!count) return;
        last = count();
        since = CACurrentMediaTime();
        return;
      }
      const uint64_t now = count();
      const CFTimeInterval at = CACurrentMediaTime();
      g_fps_label.text = [NSString stringWithFormat:@"%.0f FPS", double(now - last) / MAX(at - since, 0.001)];
      last = now;
      since = at;
    }];
"""))

# 7e2. Movies and loading screens leave the outer 10 columns and 6 rows of the 1280x720 image undrawn; what is left in the console's video
# memory there flashed as white and red bars (a TV hid them as overscan). Black bars over that edge, above the game, below the buttons.
edit("ios/src/touch_controls.mm",
     ("#pragma mark - Public API (fnc::touch)\n", """@interface R4EdgeMask : UIView
@end
@implementation R4EdgeMask {
  UIView* _bars[4];
}
// Black until the first movie runs: the game's first ~15 frames show memory it never filled (pink).
- (void)coverStart {
  UIView* cover = [[UIView alloc] initWithFrame:self.bounds];
  cover.backgroundColor = UIColor.blackColor;
  cover.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
  [self addSubview:cover];
  const CFTimeInterval start = CACurrentMediaTime();
  [NSTimer scheduledTimerWithTimeInterval:0.03 repeats:YES block:^(NSTimer* timer) {
    using SwapCount = uint64_t (*)();
    SwapCount count = nullptr;
    NSString* path = [NSBundle.mainBundle.privateFrameworksPath stringByAppendingPathComponent:@"librexgpu-xenos.dylib"];
    if (void* library = dlopen(path.fileSystemRepresentation, RTLD_LAZY | RTLD_NOLOAD)) {
      count = reinterpret_cast<SwapCount>(dlsym(library, "fnc_gpu_swap_count"));
      dlclose(library);
    }
    if ((count && count() >= 20) || CACurrentMediaTime() - start > 15) {
      [cover removeFromSuperview];
      [timer invalidate];
    }
  }];
}
- (void)layoutSubviews {
  [super layoutSubviews];
  const CGSize s = self.bounds.size;
  const CGFloat unit = MIN(s.width / 1280, s.height / 720);
  const CGFloat w = 1280 * unit, h = 720 * unit, x = (s.width - w) / 2, y = (s.height - h) / 2;
  const CGFloat side = 10 * unit + 0.5, edge = 6 * unit + 0.5;
  const CGRect frames[4] = {CGRectMake(x - 1, y, side + 1, h), CGRectMake(x + w - side, y, side + 1, h),
                            CGRectMake(x, y - 1, w, edge + 1), CGRectMake(x, y + h - edge, w, edge + 1)};
  for (int i = 0; i < 4; ++i) {
    if (!_bars[i]) {
      _bars[i] = [[UIView alloc] init];
      _bars[i].backgroundColor = UIColor.blackColor;
      [self addSubview:_bars[i]];
    }
    _bars[i].frame = frames[i];
  }
}
@end

#pragma mark - Public API (fnc::touch)
"""),
     ("void InstallFpsCounter() {\n", """void InstallEdgeMask() {
  dispatch_async(dispatch_get_main_queue(), ^{
    static R4EdgeMask* mask = nil;
    if (mask) return;
    UIView* window = g_overlay_container.superview;
    for (UIScene* scene in UIApplication.sharedApplication.connectedScenes) {
      if (window || ![scene isKindOfClass:UIWindowScene.class]) continue;
      for (UIWindow* w in ((UIWindowScene*)scene).windows) {
        if (w.isKeyWindow) { window = w; break; }
      }
    }
    if (!window) return;
    mask = [[R4EdgeMask alloc] initWithFrame:window.bounds];
    mask.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    mask.userInteractionEnabled = NO;
    if (g_overlay_container.superview == window) [window insertSubview:mask belowSubview:g_overlay_container];
    else [window addSubview:mask];
    [mask coverStart];
  });
}

void InstallFpsCounter() {
"""))
edit("ios/src/touch_controls.h", ("void InstallFpsCounter();\n", "void InstallFpsCounter();\nvoid InstallEdgeMask();\n"))
p = base / "ios/src/touch_controls.mm"; t = p.read_text(encoding="utf-8")
p.write_text("#include <dlfcn.h>\n#import <QuartzCore/QuartzCore.h>\n" + t, encoding="utf-8")
edit("ios/src/ios_main.mm", ("    fnc::touch::InstallFpsCounter();", "    if ([touchSettings[@\"show_fps\"] boolValue]) fnc::touch::InstallFpsCounter();\n    if (![touchSettings[@\"aspect\"] isEqualToString:@\"4:3\"]) fnc::touch::InstallEdgeMask();"),
     ("      dispatch_async(dispatch_get_main_queue(), ^{ fnc::gpu_capture::InstallButton(); });", "      // the Metal capture button is left out"))

# 7f. Launcher: settings that do nothing or are Champion's go; both logs are exported; Thai.
p = base / "ios/src/launcher.mm"; s = p.read_text(encoding="utf-8")
for key in ("native_renderer", "no_vulkan", "low_latency_audio"):
    s, n = re.subn(r'           \{@"' + key + r'", OptionType::kSwitch, @"[^"]*",\n            @"[^"]*",\n            @"(?:true|false)"\},\n', "", s)
    if n != 1: sys.exit(f"launcher: {key} not found")
p.write_text(s, encoding="utf-8")
edit("ios/src/launcher.mm",
     ('{"boot.txt", "fnc.log", "settings.json"}', '{"boot.txt", "fnc.log", "fnc.previous.log", "settings.json"}'),
     ("  cell.accessoryView = nil;\n", "  cell.accessoryView = nil;\n  cell.imageView.image = nil;\n  cell.detailTextLabel.numberOfLines = 2;\n"),
     ("    WriteSettings(documents, dict);\n  }\n\n  return dict;\n", """    WriteSettings(documents, dict);
  }
  if ([dict[@"settings_version"] intValue] < 11) {   // Round 4: performance cores on, the tested readback
    dict[@"settings_version"] = @"11";
    dict[@"pin_perf_cores"] = @"true";
    dict[@"readback_resolve"] = @"smart";
    dict[@"show_fps"] = @"true";
    WriteSettings(documents, dict);
  }

  return dict;
"""))
# 7g. The user's own cover above the tabs (a picture they pick; nothing is bundled). The render scale is a whole number in the engine:
# 0.75x and 1.5x did nothing. A test mode that never reads back the images repeated every frame.
edit("ios/CMakeLists.txt", ('    "-framework UIKit"\n', '    "-framework UIKit"\n    "-framework PhotosUI"\n'))
edit("ios/src/launcher.mm",
     ("#import <UIKit/UIKit.h>\n", "#import <PhotosUI/PhotosUI.h>\n#import <UIKit/UIKit.h>\n"),
     ('            {{@"0.75x (540p Battery Saver)", @"0.75"},\n             {@"1x (720p Console Default)", @"1"},\n             {@"1.5x (1080p Enhanced)", @"1.5"},\n',
      '            {{@"1x (720p Console Default)", @"1"},\n'),
     ('            {{@"Smart (Accurate and responsive)", @"smart"},\n',
      '            {{@"Smart (Accurate and responsive)", @"smart"},\n             {@"ลื่นที่สุด (ทดลอง)", @"skip"},\n'),
     ('  args.push_back(std::string("--readback_resolve=") + rb.UTF8String);\n',
      '  const bool skip_steady = [rb isEqualToString:@"skip"];\n  if (skip_steady) rb = @"smart";\n'
      '  args.push_back(std::string("--readback_resolve=") + rb.UTF8String);\n'
      '  args.push_back(std::string("--readback_resolve_smart_skip_steady=") + (skip_steady ? "true" : "false"));\n'),
     ("""    WriteSettings(documents, dict);
  }

  return dict;
""", """    WriteSettings(documents, dict);
  }
  if ([dict[@"settings_version"] intValue] < 12) {
    dict[@"settings_version"] = @"12";
    dict[@"scale"] = [dict[@"scale"] isEqualToString:@"2"] ? @"2" : @"1";
    dict[@"fps_cap"] = @"60";
    WriteSettings(documents, dict);
  }

  return dict;
"""),
     ("""           {@"choose_folder", OptionType::kAction,""", """           {@"cover", OptionType::kAction, @"เลือกรูปปก...",
            @"เลือกรูปจากคลังภาพมาแสดงด้านบนหน้านี้ รูปเก็บอยู่ในเครื่องของคุณเท่านั้น",
            @""},
           {@"choose_folder", OptionType::kAction,"""),
     ("""  UIView* header = [[UIView alloc] initWithFrame:CGRectMake(0, 0, 320, 52)];
""", """  [self buildHeader:segmentedControl];
}

- (void)buildHeader:(UISegmentedControl*)segmentedControl {
  UIImage* cover = [UIImage imageWithContentsOfFile:[NSString stringWithUTF8String:(_documentsPath / "cover.jpg").c_str()]];
  const CGFloat coverHeight = cover ? 170 : 0;
  UIView* header = [[UIView alloc] initWithFrame:CGRectMake(0, 0, 320, 52 + coverHeight)];
  if (cover) {
    UIImageView* view = [[UIImageView alloc] initWithImage:cover];
    view.contentMode = UIViewContentModeScaleAspectFit;
    view.translatesAutoresizingMaskIntoConstraints = NO;
    [header addSubview:view];
    [NSLayoutConstraint activateConstraints:@[
      [view.topAnchor constraintEqualToAnchor:header.topAnchor constant:8],
      [view.heightAnchor constraintEqualToConstant:coverHeight - 8],
      [view.leadingAnchor constraintEqualToAnchor:header.layoutMarginsGuide.leadingAnchor],
      [view.trailingAnchor constraintEqualToAnchor:header.layoutMarginsGuide.trailingAnchor],
    ]];
  }
"""),
     ("[segmentedControl.centerYAnchor constraintEqualToAnchor:header.centerYAnchor]", "[segmentedControl.centerYAnchor constraintEqualToAnchor:header.bottomAnchor constant:-26]"),
     ("- (void)tabChanged:(UISegmentedControl*)sender {", """- (void)picker:(PHPickerViewController*)picker didFinishPicking:(NSArray<PHPickerResult*>*)results {
  [picker dismissViewControllerAnimated:YES completion:nil];
  NSItemProvider* item = results.firstObject.itemProvider;
  if (![item canLoadObjectOfClass:UIImage.class]) return;
  NSString* path = [NSString stringWithUTF8String:(_documentsPath / "cover.jpg").c_str()];
  [item loadObjectOfClass:UIImage.class completionHandler:^(id<NSItemProviderReading> object, NSError*) {
    UIImage* image = (UIImage*)object;
    if (!image || image.size.width < 1 || image.size.height < 1) return;
    const CGFloat scale = MIN(1.0, 1200.0 / MAX(image.size.width, image.size.height));
    const CGSize size = CGSizeMake(image.size.width * scale, image.size.height * scale);
    UIGraphicsImageRendererFormat* format = [UIGraphicsImageRendererFormat defaultFormat];
    format.scale = 1;
    UIImage* small = [[[UIGraphicsImageRenderer alloc] initWithSize:size format:format] imageWithActions:^(UIGraphicsImageRendererContext*) {
      [image drawInRect:CGRectMake(0, 0, size.width, size.height)];
    }];
    if (![UIImageJPEGRepresentation(small, 0.9) writeToFile:path atomically:YES]) return;
    dispatch_async(dispatch_get_main_queue(), ^{
      UISegmentedControl* tabs = [[UISegmentedControl alloc] initWithItems:TabTitles()];
      tabs.selectedSegmentIndex = self->_currentTab;
      [tabs addTarget:self action:@selector(tabChanged:) forControlEvents:UIControlEventValueChanged];
      [self buildHeader:tabs];
    });
  }];
}

- (void)tabChanged:(UISegmentedControl*)sender {"""),
     ("""    } else if ([optKey isEqualToString:@"choose_folder"]) {""", """    } else if ([optKey isEqualToString:@"cover"]) {
      PHPickerConfiguration* configuration = [[PHPickerConfiguration alloc] init];
      configuration.filter = PHPickerFilter.imagesFilter;
      PHPickerViewController* photos = [[PHPickerViewController alloc] initWithConfiguration:configuration];
      photos.delegate = self;
      [self presentViewController:photos animated:YES completion:nil];
    } else if ([optKey isEqualToString:@"choose_folder"]) {"""),
)
p = base / "ios/src/launcher.mm"; s = p.read_text(encoding="utf-8")
s, n = re.subn(r"UIDocumentPickerDelegate(?=[,>])", "UIDocumentPickerDelegate, PHPickerViewControllerDelegate", s)
if n != 1: sys.exit(f"launcher: the picker protocol appears {n} times")
p.write_text(s, encoding="utf-8")
# 7h. Fast mode: in fights the GPU is never waited for; the command thread is the limit, and 6-11 ms of its frame is MoltenVK encoding the
# Metal commands inside vkQueueSubmit. Let MoltenVK do that on its own thread. A switch brings the old way back. The statistics go.
edit("ios/src/launcher.mm", ("""           {@"async_pipelines", OptionType::kSwitch,""", """           {@"fast_submit", OptionType::kSwitch, @"โหมดลื่น",
            @"แบ่งงานวาดภาพไปอีกคอร์ ถ้าเกมเด้งหรือภาพเพี้ยนให้ปิด",
            @"true"},
           {@"async_pipelines", OptionType::kSwitch,"""))
edit("ios/src/ios_main.mm",
     ("    auto gameArgs = BuildGameArguments(docs, caches, gameSource);\n", """    {
      const bool fast = [fnc::launcher::ReadSettings(docs)[@"fast_submit"] boolValue];
      if (fast) {
        setenv("MVK_CONFIG_SYNCHRONOUS_QUEUE_SUBMITS", "0", 1);
        setenv("MVK_CONFIG_PREFILL_METAL_COMMAND_BUFFERS", "0", 1);
      }
      fnc::boot::Trace(fast ? "round 4: fast mode, Metal encoding on its own thread" : "round 4: fast mode off");
    }
    auto gameArgs = BuildGameArguments(docs, caches, gameSource);
"""),
     ('"--audio_maxqframes=64"', '"--audio_maxqframes=40"'),   # 0.2 s ahead instead of 0.34: punches sound closer to the picture
     ('      "--ios_log_movie_shader_disasm=true",\n      "--ios_texture_stats=true",\n', '      "--ios_log_movie_shader_disasm=false",\n      "--ios_texture_stats=false",\n'))
# 7i. Picture settings: sharpening (AMD CAS and FSR 1 are in the SDK's sources, MIT, but compiled out), brightness, contrast, tone,
# texture filtering and the size of the picture sent to the screen (lifecycle.mm had it, without a setting or its registration).
edit("ios/CMakeLists.txt", ("set(REXGLUE_ENABLE_TRACY OFF CACHE", "add_compile_definitions(REX_HAS_FIDELITYFX_SDK=1)\nset(REXGLUE_ENABLE_TRACY OFF CACHE"))
edit("ios/src/lifecycle.mm", ('  if (preset == "720p") target_h = 720;\n', '  if (preset == "480p") target_h = 480;\n  else if (preset == "540p") target_h = 540;\n  else if (preset == "720p") target_h = 720;\n'))
edit("ios/src/launcher.mm",
     ('''           {@"show_fps", OptionType::kSwitch,''', '''           {@"output_size", OptionType::kChoice, @"ขนาดภาพที่ส่งออกจอ",
            @"ต่ำลงภาพเบลอขึ้นแต่เครื่องร้อนช้าลง เฟรมตอนชกอาจไม่ต่าง เพราะติดที่ซีพียู",
            @"retina",
            {{@"เต็มจอ (ค่าเริ่มต้น)", @"retina"},
             {@"900p", @"900p"},
             {@"720p", @"720p"},
             {@"540p", @"540p"},
             {@"480p", @"480p"}}},
           {@"picture", OptionType::kChoice, @"ความคมของภาพ",
            @"CAS เพิ่มความคม FSR ขยายภาพให้ขอบคมขึ้น ใช้แรงการ์ดจอเพิ่มเล็กน้อย",
            @"bilinear",
            {{@"ปกติ (ค่าเริ่มต้น)", @"bilinear"},
             {@"คม (CAS)", @"cas"},
             {@"คมมาก (CAS)", @"cas_max"},
             {@"FSR", @"fsr"},
             {@"FSR คมมาก", @"fsr_max"}}},
           {@"brightness", OptionType::kChoice, @"ความสว่าง",
            @"ไม่กินแรงเครื่องเพิ่ม",
            @"1",
            {{@"มืดมาก", @"1.3"},
             {@"มืดลง", @"1.15"},
             {@"ปกติ (ค่าเริ่มต้น)", @"1"},
             {@"สว่างขึ้น", @"0.87"},
             {@"สว่างมาก", @"0.76"}}},
           {@"contrast", OptionType::kChoice, @"คอนทราสต์",
            @"ไม่กินแรงเครื่องเพิ่ม",
            @"1",
            {{@"นุ่ม", @"0.9"},
             {@"ปกติ (ค่าเริ่มต้น)", @"1"},
             {@"เข้ม", @"1.1"},
             {@"เข้มมาก", @"1.2"}}},
           {@"tone", OptionType::kChoice, @"โทนสี",
            @"ไม่กินแรงเครื่องเพิ่ม",
            @"normal",
            {{@"ปกติ (ค่าเริ่มต้น)", @"normal"},
             {@"อุ่น", @"warm"},
             {@"เย็น", @"cool"}}},
           {@"aniso", OptionType::kChoice, @"ความคมของพื้นผิว",
            @"พื้นเวทีและเชือกที่มองเฉียงๆ จะคมขึ้น",
            @"3",
            {{@"ปิด", @"0"},
             {@"4x (ค่าเริ่มต้น)", @"3"},
             {@"8x", @"4"},
             {@"16x", @"5"}}},
           {@"show_fps", OptionType::kSwitch,'''),
     ("  // Clear memory page state\n", '''  // Picture
  {
    const std::string picture = (s[@"picture"] ?: @"bilinear").UTF8String;
    args.push_back("--present_effect=" + picture.substr(0, picture.find('_')));
    args.push_back(std::string("--present_cas_additional_sharpness=") + (picture == "cas_max" ? "1.0" : "0.0"));
    args.push_back(std::string("--present_fsr_sharpness_reduction=") + (picture == "fsr_max" ? "0.0" : "0.6"));
    args.push_back(std::string("--ios_display_preset=") + (s[@"output_size"] ?: @"retina").UTF8String);
    args.push_back(std::string("--r4_gamma=") + (s[@"brightness"] ?: @"1").UTF8String);
    args.push_back(std::string("--r4_contrast=") + (s[@"contrast"] ?: @"1").UTF8String);
    NSString* tone = s[@"tone"] ?: @"normal";
    const bool warm = [tone isEqualToString:@"warm"], cool = [tone isEqualToString:@"cool"];
    args.push_back(std::string("--r4_red=") + (cool ? "0.9" : "1.0"));
    args.push_back(std::string("--r4_green=") + (warm || cool ? "0.97" : "1.0"));
    args.push_back(std::string("--r4_blue=") + (warm ? "0.86" : "1.0"));
    args.push_back(std::string("--anisotropic_override=") + (s[@"aniso"] ?: @"3").UTF8String);
  }

  // Clear memory page state
'''))
edit("ios/src/ios_main.mm", ("    auto gameArgs = BuildGameArguments(docs, caches, gameSource);\n", '''    // Only for a smaller picture: the default keeps the path that has been tested.
    if (![fnc::launcher::ReadSettings(docs)[@"output_size"] isEqualToString:@"retina"]) nfsmw::lifecycle::RegisterMetalPresetCallbacks();
    auto gameArgs = BuildGameArguments(docs, caches, gameSource);
'''))
# 7j. The game never moves more than 1/30 s per picture, so anything under 30 fps is slow motion. The 30 cap counted whole screen refreshes
# from the last picture: one that was 1 ms late lost 17 ms for good (28 ms of work, yet 26 fps). A late picture is now made up for.
edit("tools/ios/patch_ios_fps_cap.py", ("  last_swap_vblank = nfsmw_vblank_seq.load(std::memory_order_acquire);\n  have_last = true;\n", '''  const uint32_t now = nfsmw_vblank_seq.load(std::memory_order_acquire);
  const uint32_t due = last_swap_vblank + vblanks;
  const bool late = vblanks > 1 && have_last && int32_t(now - due) > 0 && now - due <= vblanks;
  last_swap_vblank = late ? due : now;
  have_last = true;
'''))

# 7k. Punches. Round 4 wants whole movements of the stick (hook: side, then up; uppercut: down, side, up; straights: diagonally up) and
# knows no button punches without its update; the pad was tuned for Champion, where one flick is enough, and turned "up" into nothing.
# A flick now plays the whole movement, and so do the buttons of the button styles.
edit("ios/src/touch_controls.mm",
     ("  if (g_virtual_pad && axis >= 0 && axis < 6) {\n", """  if (axis >= 0 && axis < 6) g_axis_now[axis] = value;
  // SDL reads a trigger from -32768 (up) to 32767 (down). 0 left it half pressed for good: after one touch of RT or LT the
  // boxer kept blocking or leaning and no punch came out.
  if (axis == kFNCAxisTriggerLeft || axis == kFNCAxisTriggerRight) value = Sint16(int(value) * 2 - (value == 32767 ? 32767 : 32768));
  if (g_virtual_pad && axis >= 0 && axis < 6) {
    // Blocking in Round 4 is RT with the right stick held up (head) or down (body), and the thumb that holds RT is the one for
    // that stick. RT alone blocks high, with the move stick pulled down it blocks low; the stick itself still decides when it is used.
    static bool blocking = false;
    const bool held = g_axis_now[kFNCAxisTriggerRight] > 8000;
    if (held || blocking) {
      int x = g_axis_now[kFNCAxisRightX], y = g_axis_now[kFNCAxisRightY];
      if (held && std::abs(x) < 8000 && std::abs(y) < 8000) {
        const int lx = g_axis_now[kFNCAxisLeftX], ly = g_axis_now[kFNCAxisLeftY];
        x = 0;
        y = ly > 20000 && ly > std::abs(lx) * 3 / 2 ? 32767 : -32767;
      }
      if (!held) x = y = g_axis_now[kFNCAxisRightX] = g_axis_now[kFNCAxisRightY] = 0;   // before RT goes up, or it would be a punch
      const bool pressing = held && !blocking;
      if (pressing) SDL_SetJoystickVirtualAxis(g_virtual_pad, kFNCAxisTriggerRight, 32767);
      SDL_SetJoystickVirtualAxis(g_virtual_pad, kFNCAxisRightX, Sint16(x));
      SDL_SetJoystickVirtualAxis(g_virtual_pad, kFNCAxisRightY, Sint16(y));
      blocking = held;
      if (axis == kFNCAxisRightX || axis == kFNCAxisRightY) return;
    }
"""),
     ("""  if (g_virtual_pad && button >= 0) {
    SDL_SetJoystickVirtualButton(g_virtual_pad, button, pressed);
  }
""", """  if (!g_virtual_pad || button < 0 || button >= 16) return;
  // The game looks at the pad once per picture: a quick tap between two pictures was lost. A press lasts at least two of them.
  static CFTimeInterval down_at[16] = {};
  static unsigned press[16] = {};
  if (pressed) {
    ++press[button];
    down_at[button] = CACurrentMediaTime();
    SDL_SetJoystickVirtualButton(g_virtual_pad, button, true);
    return;
  }
  const double left = down_at[button] + R4_HoldMs() / 1000.0 - CACurrentMediaTime();
  if (left <= 0) {
    SDL_SetJoystickVirtualButton(g_virtual_pad, button, false);
    return;
  }
  const unsigned mine = press[button];
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, int64_t(left * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
    if (mine == press[button]) SDL_SetJoystickVirtualButton(g_virtual_pad, button, false);
  });
"""),
     ("static inline void FNC_SendButton(int button, bool pressed) {\n", """// How long an input must last for the game to see it: a little over two of its pictures at the present frame rate.
static int R4_HoldMs() {
  static double fps = 30;
  static bool started = false;
  if (!started) {
    started = true;
    using SwapCount = uint64_t (*)();
    __block SwapCount count = nullptr;
    __block uint64_t last = 0;
    __block CFTimeInterval since = CACurrentMediaTime();
    [NSTimer scheduledTimerWithTimeInterval:0.5 repeats:YES block:^(NSTimer*) {
      if (!count) {
        NSString* path = [NSBundle.mainBundle.privateFrameworksPath stringByAppendingPathComponent:@"librexgpu-xenos.dylib"];
        if (void* library = dlopen(path.fileSystemRepresentation, RTLD_LAZY | RTLD_NOLOAD)) {
          count = reinterpret_cast<SwapCount>(dlsym(library, "fnc_gpu_swap_count"));
        }
        if (count) last = count();
        since = CACurrentMediaTime();
        return;
      }
      const uint64_t now = count();
      const CFTimeInterval at = CACurrentMediaTime();
      if (at > since) fps = double(now - last) / (at - since);
      last = now;
      since = at;
    }];
  }
  return int(std::clamp(2200.0 / std::max(fps, 1.0), 75.0, 220.0));
}

static inline void FNC_SendButton(int button, bool pressed) {
"""),
     ("static unsigned g_move_buttons = 0;\n", "static unsigned g_move_buttons = 0;\nstatic Sint16 g_axis_now[6] = {};\n"),
     ("static void FNC_SendDirection(int button, bool pressed) {\n", '''enum R4Punch : int { kPunchNone = -1, kLeftStraight, kRightStraight, kLeftHook, kRightHook, kLeftUppercut, kRightUppercut };

// Plays one punch on the right stick; each position is held for two of the game's pictures.
static void R4_Punch(int punch) {
  static unsigned turn = 0;
  static CFTimeInterval busy_until = 0;
  if (punch < 0) return;
  const unsigned mine = ++turn;
  const int side = punch & 1 ? 1 : -1;
  const float d = 0.7071f;
  const bool body = g_axis_now[kFNCAxisTriggerLeft] > 8000;   // LT held: single flicks are body punches
  struct Step { float x, y; int ms; };
  std::vector<Step> steps;
  const int hold = R4_HoldMs();
  if (CACurrentMediaTime() < busy_until) steps.push_back({0, 0, hold / 2});
  if (punch >= kLeftUppercut) {
    steps.push_back({side * d, d, hold});
    if (!body) steps.push_back({float(side), 0, hold});
  } else if (punch >= kLeftHook) {
    steps.push_back({float(side), 0, hold});
  }
  if (punch < kLeftHook || !body) steps.push_back({side * d, -d, hold});
  steps.push_back({0, 0, 0});
  int at = 0;
  for (const Step& step : steps) {
    const Step now = step;
    void (^send)(void) = ^{
      if (mine != turn) return;
      FNC_SendAxis(kFNCAxisRightX, Sint16(now.x * 32767));
      FNC_SendAxis(kFNCAxisRightY, Sint16(now.y * 32767));
    };
    if (at == 0) send();
    else dispatch_after(dispatch_time(DISPATCH_TIME_NOW, int64_t(at) * NSEC_PER_MSEC), dispatch_get_main_queue(), send);
    at += step.ms;
  }
  busy_until = CACurrentMediaTime() + at / 1000.0;
}

// The four punch buttons, as in the game's own update: X and Y straights, A and B hooks, both of one side an uppercut.
static void R4_PunchButton(int punch, bool pressed) {
  static bool held[4] = {}, used[4] = {};
  if (punch < 0 || punch > 3) return;
  held[punch] = pressed;
  if (!pressed) return;
  used[punch] = false;
  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 40 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
    if (used[punch]) return;
    const int other = punch ^ 2;
    const bool both = held[punch] && held[other];
    used[punch] = true;
    if (both) used[other] = true;
    R4_Punch(both ? kLeftUppercut + (punch & 1) : punch);
  });
}

static void FNC_SendDirection(int button, bool pressed) {
'''),
     ("@property(nonatomic, assign) BOOL digitalMovement;\n", "@property(nonatomic, assign) BOOL digitalMovement;\n@property(nonatomic, assign) int punch;   // R4Punch + 1, 0 for an ordinary button\n"),
     ("  if (self.digitalMovement) {\n    FNC_SendDirection(_sdlButton, pressed);\n  }\n", "  if (self.digitalMovement) {\n    FNC_SendDirection(_sdlButton, pressed);\n  }\n  if (self.punch) R4_PunchButton(self.punch - 1, pressed);\n"),
     ("    } else if (_sdlButton >= 0 && !self.digitalMovement) {\n      FNC_SendButton(_sdlButton, true);", "    } else if (_sdlButton >= 0 && !self.digitalMovement && !self.punch) {\n      FNC_SendButton(_sdlButton, true);"),
     ('initWithTitle:@"X" subtitle:nil ', 'initWithTitle:@"X" subtitle:@" " '),
     ('initWithTitle:@"Y" subtitle:nil ', 'initWithTitle:@"Y" subtitle:@" " '),
     ('  _btnA.subtitleText = _menuNavigationMode ? @"OK" : nil;\n  _btnB.subtitleText = _menuNavigationMode ? @"BACK" : nil;\n',
      '''  const BOOL punchButtons = g_boxing_style != 0 && !_menuNavigationMode;
  _btnX.punch = punchButtons ? kLeftStraight + 1 : 0;
  _btnY.punch = punchButtons ? kRightStraight + 1 : 0;
  _btnA.punch = punchButtons ? kLeftHook + 1 : 0;
  _btnB.punch = punchButtons ? kRightHook + 1 : 0;
  _btnA.subtitleText = _menuNavigationMode ? @"OK" : punchButtons ? @"ฮุกซ้าย" : nil;
  _btnB.subtitleText = _menuNavigationMode ? @"BACK" : punchButtons ? @"ฮุกขวา" : nil;
  _btnX.subtitleText = punchButtons ? @"ตรงซ้าย" : nil;
  _btnY.subtitleText = punchButtons ? @"ตรงขวา" : nil;
  [_btnX setNeedsLayout];
  [_btnY setNeedsLayout];
'''),
     ("  BOOL _wasAtRim;\n}", "  BOOL _wasAtRim;\n  BOOL _punched;\n}"),
     ("- (void)resetStick {\n  _activeTouch = nil;\n  _wasAtRim = NO;\n  FNC_SendAxis(_axisX, 0);\n  FNC_SendAxis(_axisY, 0);\n",
      "- (void)resetStick {\n  _activeTouch = nil;\n  _wasAtRim = NO;\n  _punched = NO;\n  if (!(_isFspcPunchStick && g_straight_calibration && g_axis_now[kFNCAxisTriggerRight] <= 8000)) {   // a punch under way ends by itself\n    FNC_SendAxis(_axisX, 0);\n    FNC_SendAxis(_axisY, 0);\n  }\n"),
)
p = base / "ios/src/touch_controls.mm"; t = p.read_text(encoding="utf-8")
a = t.index("  // Fight Night Round 4 Full Spectrum Punch Control (FSPC) Tuning\n")
b = t.index("  FNC_SendAxis(_axisX, (Sint16)std::round(normX * 32767.0f));\n", a)
t = t[:a] + '''  if (_isFspcPunchStick && g_straight_calibration && g_axis_now[kFNCAxisTriggerRight] <= 8000) {
    if (rawMag < 0.30f) _punched = NO;
    if (_punched || rawMag < 0.50f) return;
    _punched = YES;
    const float fromTop = std::atan2(std::fabs(dirX), -dirY) * (180.0f / 3.14159265f);   // 0 up, 90 to the side, 180 down
    R4_Punch((fromTop < 60.0f ? kLeftStraight : fromTop < 120.0f ? kLeftHook : kLeftUppercut) + (dirX > 0 ? 1 : 0));
    return;
  }

''' + t[b:]
if "#include <vector>" not in t: t = "#include <vector>\n" + t
p.write_text(t, encoding="utf-8")
# 7l. Black blocks in the ring walk: they stay in place on the screen and have the size of an EDRAM tile of a 480x270 picture (40x16),
# so a part of that picture is lost between passes. Which optimisation loses it can only be seen on the phone: one switch to try them,
# and extra_args.txt in the app's folder for any other setting, without a new build.
edit("ios/src/launcher.mm", ('''           {@"clear_memory_page_state", OptionType::kSwitch,''', '''           {@"block_test", OptionType::kChoice, @"ทดสอบแก้ก้อนดำ",
            @"ลองทีละแบบแล้วดูฉากเดินเข้าเวที ถ้าแบบไหนก้อนดำหายให้จำเลขไว้ แบบที่ไม่หายให้กลับเป็นปิด",
            @"0",
            {{@"ปิด", @"0"},
             {@"แบบ 1 (ช้ามากตอนพักยก ความละเอียดต่ำกว่า 1x ไม่มีผล)", @"1"},
             {@"แบบ 2", @"2"},
             {@"แบบ 3", @"3"},
             {@"แบบ 4", @"4"},
             {@"แบบ 5", @"5"},
             {@"แบบ 6", @"6"}}},
           {@"clear_memory_page_state", OptionType::kSwitch,'''))
edit("ios/src/ios_main.mm", ("  if (StabilityTrial(docs)) {\n    SetArgument(args, \"--ios_async_submits=false\");\n  }\n  return args;\n", '''  if (StabilityTrial(docs)) {
    SetArgument(args, "--ios_async_submits=false");
  }
  switch ([fnc::launcher::ReadSettings(docs)[@"block_test"] intValue]) {
    case 1: SetArgument(args, "--gpu_sin_msaa=false"); break;
    case 2: SetArgument(args, "--fnc_rt_no_edram_wrap=false"); break;
    case 3: SetArgument(args, "--direct_host_resolve=false"); break;
    case 4: SetArgument(args, "--ios_async_occlusion=false"); break;
    case 5: SetArgument(args, "--mrt_edram_used_range_clamp_to_min=false"); break;
    case 6:
      SetArgument(args, "--vulkan_adelantar_subidas=false");
      SetArgument(args, "--ios_batch_uploads=false");
      SetArgument(args, "--ios_async_upload_copies=false");
      break;
    default: break;
  }
  std::ifstream extra(docs / "extra_args.txt");
  for (std::string line; std::getline(extra, line);) {
    while (!line.empty() && (line.back() == '\\r' || line.back() == ' ')) line.pop_back();
    if (line.rfind("--", 0) == 0) SetArgument(args, line);
  }
  return args;
'''))
p = base / "ios/src/ios_main.mm"; t = p.read_text(encoding="utf-8")
if "#include <fstream>" not in t: p.write_text("#include <fstream>\n" + t, encoding="utf-8")
p = base / "ios/src/touch_controls.mm"; t = p.read_text(encoding="utf-8")
if "#include <algorithm>" not in t: p.write_text("#include <algorithm>\n" + t, encoding="utf-8")
# 7m. The scene itself below 720p (port/patch_ios_r4_scene_scale.py).
shutil.copy(here / "patch_ios_r4_scene_scale.py", base / "tools/ios/patch_ios_r4_scene_scale.py")
shutil.copy(here / "patch_ios_r4_stereo.py", base / "tools/ios/patch_ios_r4_stereo.py")
for f in ("patch_ios_r4_sound.py", "patch_ios_r4_readback.py", "patch_ios_r4_framegen.py", "patch_ios_r4_textures.py", "R4Framegen.h", "r4_shaders.h"):
    shutil.copy(here / f, base / "tools/ios" / f)
edit("tools/ios/prepare_sdk.py", ('    "patch_ios_capture_trace",\n', '    "patch_ios_capture_trace",\n    "patch_ios_r4_scene_scale",\n    "patch_ios_r4_stereo",\n    "patch_ios_r4_framegen",\n    "patch_ios_r4_textures",\n    "patch_ios_r4_sound",\n    "patch_ios_r4_readback",\n'))
edit("ios/src/launcher.mm",
     ("""    args.push_back(std::string("--ios_display_preset=")""", """    args.push_back(std::string("--r4_scene_sixteenths=") + std::to_string(scale.doubleValue < 1.0 ? int(scale.doubleValue * 16.0 + 0.5) : 16));
    args.push_back(std::string("--ios_display_preset=")"""))
table = [l.rstrip("\n").split("\t") for l in (here / "thai.tsv").read_text(encoding="utf-8").splitlines() if l.strip()]
unused = {en for en, _ in table}
for f in ("ios/src/launcher.mm", "ios/src/save_manager.mm"):
    p = base / f; s = p.read_text(encoding="utf-8")
    for en, th in table:
        a, b = f'@"{en}"', '@"' + th.replace('"', '\\"') + '"'
        if a in s: s = s.replace(a, b); unused.discard(en)
    p.write_text(s, encoding="utf-8")
# One row for the resolution: 2x and 1x are the engine's own scale, below 1x the scene is drawn smaller. (Two rows were one too many: the
# first ended at 1x and looked like the limit.)
edit("ios/src/launcher.mm",
     ("""            @"1x คือ 720p เท่าเครื่อง Xbox 2x คมขึ้นแต่ช้าลงมาก แนะนำ 1x",
            @"1",
            {{@"1x (720p ค่าเริ่มต้น)", @"1"},
             {@"2x (1440p)", @"2"}}},""", """            @"ต่ำกว่า 1x ลดเฉพาะฉาก 3 มิติ ตัวหนังสือกับเมนูยังคมเท่าเดิม แนะนำ 0.75x",
            @"1",
            {{@"0.375x (270p เบลอมาก)", @"0.375"},
             {@"0.5x (360p)", @"0.5"},
             {@"0.625x (450p)", @"0.625"},
             {@"0.75x (540p)", @"0.75"},
             {@"1x (720p เท่าเครื่อง Xbox)", @"1"},
             {@"2x (1440p ช้ามาก)", @"2"}}},"""),
     ("""  NSString* scale = s[@"scale"] ?: @"1";
  args.push_back(std::string("--resolution_scale=") + scale.UTF8String);""", """  NSString* scale = s[@"scale"] ?: @"1";
  args.push_back(std::string("--resolution_scale=") + (scale.doubleValue >= 2.0 ? "2" : "1"));"""),
     ("""    dict[@"fps_cap"] = @"60";
    WriteSettings(documents, dict);
  }

  return dict;""", """    dict[@"fps_cap"] = @"60";
    WriteSettings(documents, dict);
  }
  if (NSString* old = dict[@"scene_size"]) {   // 0.9.1 and 0.9.2 had a row of its own for the sizes below 1x
    if (old.intValue < 16 && old.intValue >= 6 && ![dict[@"scale"] isEqualToString:@"2"]) {
      dict[@"scale"] = [NSString stringWithFormat:@"%g", old.intValue / 16.0];
    }
    [dict removeObjectForKey:@"scene_size"];
    WriteSettings(documents, dict);
  }

  return dict;"""))
# Opening the app writes a new one-line log; do not let that push out the log of the last fight.
edit("ios/src/ios_main.mm", ("  if (ec || bytes == 0) return;\n  fs::rename(current, logs / \"fnc.previous.log\", ec);",
                             "  if (ec || bytes < 4096) return;\n  fs::rename(current, logs / \"fnc.previous.log\", ec);"))
# 8. Output size below the screen's own: black picture. MoltenVK calls a swapchain optimal only when the drawable is exactly the layer's points
# times its scale, rounded; the preset asked for an even width (1172 for 1170.69), so every picture was "suboptimal" and the swapchain was
# made again each time. The size is now what the layer itself gives.
edit("ios/src/lifecycle.mm",
     ("""  g_preset_drawable_w.store(target_w, std::memory_order_relaxed);""", """  if (preset != "retina") {
    const CGSize points = screen.bounds.size;
    const CGFloat high = std::min(points.width, points.height), wide = std::max(points.width, points.height);
    scale = high > 0 ? CGFloat(target_h) / high : native_scale;
    CGSize size = metalLayer.bounds.size;
    if (size.width < 1 || size.height < 1 || size.width < size.height) size = CGSizeMake(wide, high);
    target_w = uint32_t(std::lrint(size.width * scale));
    target_h = uint32_t(std::lrint(size.height * scale));
  }

  g_preset_drawable_w.store(target_w, std::memory_order_relaxed);"""))
# 9. No vibration at all: the launcher's switch was never read.
edit("ios/src/ios_haptics.mm", ("  return g_ios_haptics_enabled.load(std::memory_order_relaxed) && REXCVAR_GET(ios_haptics);", "  return false;"))
edit("ios/src/ios_main.mm", ("    IOSHaptics_Init(true);", "    IOSHaptics_Init(false);"))
edit("ios/src/launcher.mm",
     ("""           {@"haptics", OptionType::kSwitch, @"สั่นเมื่อโดนหมัด",
            @"เครื่องสั่นตอนชก การ์ด และโดนน็อก",
            @"true"},
""", ""),
# 10. The pad (touch_pad.inc): six punch buttons or the flick pad, a menu page, and every button can be moved and resized.
     ("""            @"แบบปุ่มไม่ต้องตั้งอะไรในเกม แต่ในเมนูเกมต้องแตะ RING MODE ให้เป็น MENU NAV ก่อนถึงจะกด A และ B ได้",
            @"0",
            {{@"ปัดออกหมัด", @"0"},
             {@"ปุ่มออกหมัด + สติ๊กเดิน", @"1"},
             {@"ปุ่มล้วน", @"2"}}},""", """            @"6 ปุ่ม: แถวซ้ายคือมือซ้าย แถวขวาคือมือขวา บนตรง กลางฮุก ล่างเสย",
            @"6",
            {{@"ปุ่มหมัด 6 ปุ่ม (ง่ายสุด)", @"6"},
             {@"ปัดออกหมัด", @"0"}}},"""),
     ("""@"เปิดหน้าแก้ผังปุ่ม",""", """@"ลากปุ่มเพื่อย้าย ปรับขนาดและความชัดได้ ในเกมกดปุ่ม ปรับปุ่ม ด้านบนได้เหมือนกัน","""),
     ("""  if (NSString* old = dict[@"scene_size"]) {""", """  if ([dict[@"settings_version"] intValue] < 13) {   // the new pad
    dict[@"settings_version"] = @"13";
    dict[@"boxing_style"] = @"6";
    [dict removeObjectForKey:@"haptics"];
    WriteSettings(documents, dict);
  }
  if (NSString* old = dict[@"scene_size"]) {"""))
p = base / "ios/src/touch_controls.mm"; t = p.read_text(encoding="utf-8")
def cut(t, a, b, new):
    if t.count(a) != 1 or t.count(b) != 1: sys.exit(f"touch_controls.mm: {a!r} {t.count(a)}, {b!r} {t.count(b)}")
    return t[:t.index(a)] + new + t[t.index(b):]
t = cut(t, "#pragma mark - Glassmorphic Button View", "#pragma mark - Analog Thumbstick View", "")
t = cut(t, "#pragma mark - Main Overlay Container", "@interface R4EdgeMask : UIView", (here / "touch_pad.inc").read_text(encoding="utf-8"))
t = cut(t, "UIViewController* MakeLayoutEditor() {", "#endif\n\n}  // namespace fnc::touch", """UIViewController* MakeLayoutEditor() {
  R4LayoutController* editor = [[R4LayoutController alloc] init];
  editor.modalPresentationStyle = UIModalPresentationFullScreen;
  return editor;
}
""")
for old, new in (("  UIImpactFeedbackGenerator* _edgeHaptic;\n", ""),
                 ("    _edgeHaptic = [[UIImpactFeedbackGenerator alloc] initWithStyle:UIImpactFeedbackStyleRigid];\n", ""),
                 ("      [_edgeHaptic impactOccurredWithIntensity:0.65];\n", ""),
                 ("@property(nonatomic, assign) BOOL isFspcPunchStick;\n@end", "@property(nonatomic, assign) BOOL isFspcPunchStick;\n- (void)resetStick;\n@end"),
                 ("static int g_boxing_style = 0;", "static int g_boxing_style = 6;")):
    if t.count(old) != 1: sys.exit(f"touch_controls.mm: {old!r} {t.count(old)}")
    t = t.replace(old, new)
if "UIImpactFeedbackGenerator" in t: sys.exit("touch_controls.mm still vibrates")
p.write_text(t, encoding="utf-8")
# 11. Activation (the owner's issuer and code system, own keychain service), asked for at "เล่น"; NarutoIssuer.h is made by the workflow.
shutil.copy(here / "R4Activation.h", base / "ios/src/R4Activation.h")
for f in ("r4-activation.png", "r4-cover.jpg"): shutil.copy(here / "brand" / f, base / "ios/resources" / f)
edit("ios/CMakeLists.txt",
     ('    "-framework PhotosUI"\n', '    "-framework PhotosUI"\n    "-framework Security"\n'),
     ('    COMMAND ${CMAKE_COMMAND} -E copy_if_different "${_title_icon_src}" "${_app}/title_icon_64x64.png"\n',
      '    COMMAND ${CMAKE_COMMAND} -E copy_if_different "${_title_icon_src}" "${_app}/title_icon_64x64.png"\n'
      '    COMMAND ${CMAKE_COMMAND} -E copy_if_different "${CMAKE_CURRENT_SOURCE_DIR}/resources/r4-activation.png" "${_app}/r4-activation.png"\n'
      '    COMMAND ${CMAKE_COMMAND} -E copy_if_different "${CMAKE_CURRENT_SOURCE_DIR}/resources/r4-cover.jpg" "${_app}/r4-cover.jpg"\n'))
edit("ios/src/launcher.mm",
     ('#include "touch_controls.h"\n', '#include "touch_controls.h"\n#import "R4Activation.h"\n'),
     ("""    if (fs::exists(_selectedSource, ec)) {
      if (_done) _done(_selectedSource);
      return;
    }""", """    if (fs::exists(_selectedSource, ec)) {
      static bool asking = false;
      if (asking) return;
      asking = true;
      NRActivate(self, ^{
        asking = false;
        if (self->_done) self->_done(self->_selectedSource);
      });
      return;
    }"""),
# 12. The app's own cover until the player picks a picture.
     ("""  const CGFloat coverHeight = cover ? 170 : 0;""", """  const BOOL ownCover = cover == nil;
  if (ownCover) cover = [UIImage imageWithContentsOfFile:[NSBundle.mainBundle pathForResource:@"r4-cover" ofType:@"jpg"]];
  const CGFloat coverHeight = cover ? 170 : 0;"""),
     ("""    view.contentMode = UIViewContentModeScaleAspectFit;
    view.translatesAutoresizingMaskIntoConstraints = NO;""", """    view.contentMode = ownCover ? UIViewContentModeScaleAspectFill : UIViewContentModeScaleAspectFit;
    view.clipsToBounds = YES;
    view.layer.cornerRadius = ownCover ? 16 : 0;
    view.translatesAutoresizingMaskIntoConstraints = NO;"""))
# 13. One switch for phones short of memory; on by itself with 4 GB (iPhone 13).
edit("ios/src/launcher.mm",
     ("""      {@"ประสิทธิภาพ", nil,
       {
""", """      {@"ประสิทธิภาพ", nil,
       {
           {@"low_memory", OptionType::kSwitch, @"โหมดประหยัดแรม",
            @"เปิดเมื่อแอปเด้งกลางเกม หรือเครื่องแรม 4 GB ใช้แรมภาพพื้นผิวแค่ 256 MB อาจกระตุกตอนเปลี่ยนฉาก",
            NSProcessInfo.processInfo.physicalMemory < 5000000000ull ? @"true" : @"false"},
"""),
     ("""  if (tc_int <= 0) tc_int = 512;
""", """  if (tc_int <= 0) tc_int = 512;
  const bool low_memory = [s[@"low_memory"] boolValue];
  if (low_memory) tc_int = 256;
"""),
     ("""  args.push_back(std::string("--texture_cache_memory_limit_render_to_texture=256"));""",
      """  args.push_back(std::string("--texture_cache_memory_limit_render_to_texture=") + (low_memory ? "128" : "256"));"""),
     ("""(scale.doubleValue >= 2.0 ? "2" : "1"));""", """(scale.doubleValue >= 2.0 && ![s[@"low_memory"] boolValue] ? "2" : "1"));"""))
# These were set again after the launcher's settings, so the rows for memory and for the effects never did anything.
edit("ios/src/ios_main.mm",
     ("""  SetArgument(args, "--async_shader_compilation=false");
  SetArgument(args, "--texture_cache_memory_limit_soft=512");
  SetArgument(args, "--texture_cache_memory_limit_hard=1024");
  SetArgument(args, "--texture_cache_memory_limit_render_to_texture=256");
""", ""))
# 14. After the PES 2018 port by JPCPhone (GPL-3.0): made pictures, textures kept as ASTC and let go when idle, a smaller scene in the heat.
edit("ios/src/launcher.mm",
     ("""           {@"fast_submit", OptionType::kSwitch,""", """           {@"frame_generation", OptionType::kSwitch, @"สร้างภาพแทรกระหว่างเฟรม",
            @"การ์ดจอวาดภาพเพิ่มระหว่างเฟรมจริง ภาพดูลื่นขึ้นตอนเกมได้ต่ำกว่า 45 FPS ปุ่มตอบช้าลงราว 0.02 วินาที ถ้าขอบภาพเพี้ยนให้ปิด",
            @"true"},
           {@"crowd", OptionType::kSwitch, @"แสดงคนดูในสนาม",
            @"ปิดแล้วเก้าอี้จะว่าง ลดงานการ์ดจอ เสียงเชียร์ยังอยู่ (ทดลอง)",
            @"true"},
           {@"auto_size", OptionType::kSwitch, @"ลดความละเอียดเองตอนเครื่องไม่ไหว",
            @"ลดเฉพาะฉาก 3 มิติเมื่อการ์ดจอทำไม่ทัน (เดินขึ้นเวที พักยก) หรือเครื่องร้อนจัด แล้วปรับกลับเอง ไม่มีผลกับ 2x",
            @"true"},
           {@"fast_submit", OptionType::kSwitch,"""),
     ("""           {@"low_memory", OptionType::kSwitch,""", """           {@"compress_textures", OptionType::kSwitch, @"บีบภาพพื้นผิว",
            @"ภาพพื้นผิวส่วนใหญ่ใช้แรมเหลือราว 1 ใน 4 สีเกือบเหมือนเดิม ถ้าภาพเพี้ยนให้ปิด",
            @"true"},
           {@"low_memory", OptionType::kSwitch,"""),
     ("""  if (low_memory) tc_int = 256;
""", """  if (low_memory) tc_int = 256;
  const auto on = [&](NSString* key) { return !s[key] || [s[key] boolValue]; };
  args.push_back(std::string("--r4_frame_generation=") + (on(@"frame_generation") ? "true" : "false"));
  args.push_back(std::string("--r4_auto_size=") + (on(@"auto_size") ? "true" : "false"));
  args.push_back(std::string("--r4_crowd=") + (on(@"crowd") ? "true" : "false"));
  args.push_back(std::string("--r4_astc_textures=") + (on(@"compress_textures") ? "true" : "false"));
  args.push_back(std::string("--r4_texture_idle_seconds=") + (low_memory ? "20" : "45"));
"""))
edit("ios/src/lifecycle.mm",
     ("""void Install(std::function<void()> pause, std::function<void()> resume) {
""", """void Install(std::function<void()> pause, std::function<void()> resume) {
  // How hot the phone is, for the scene's size (patch_ios_r4_scene_scale.py).
  r4_thermal_state.store(int(NSProcessInfo.processInfo.thermalState), std::memory_order_relaxed);
  [NSNotificationCenter.defaultCenter addObserverForName:NSProcessInfoThermalStateDidChangeNotification
                                                  object:nil
                                                   queue:nil
                                              usingBlock:^(NSNotification*) {
                                                r4_thermal_state.store(int(NSProcessInfo.processInfo.thermalState), std::memory_order_relaxed);
                                              }];
"""),
     ("#include \"lifecycle.h\"\n", "#include \"lifecycle.h\"\n#include <atomic>\nextern std::atomic<int> r4_thermal_state;  // the SDK's vulkan_presenter.cpp\n"))
edit("ios/src/touch_controls.mm",
     ('#include "touch_controls.h"\n', '#include "touch_controls.h"\n#include <atomic>\nextern std::atomic<bool> r4_menu_page;  // the SDK\'s vulkan_presenter.cpp\n'))
# How much memory the app has left, and what the processor does: every 30 s in fnc.log (an iPhone 13 ends the app in a real venue).
edit("ios/src/ios_main.mm", ('    fnc::boot::Trace(initialized ? "game: OnInitialize done, entering main loop"',
     '    if (initialized) nfsmw::memory::StartPeriodicReports(30);\n    fnc::boot::Trace(initialized ? "game: OnInitialize done, entering main loop"'))
# 15. The row for the output size is gone: every size but the screen's own stayed black on the iPhone 15 after two attempts, and there is nothing
# to win (scaling the finished 720p picture to the screen costs the GPU well under a millisecond). The saved choice is no longer read.
edit("ios/src/launcher.mm",
     ("""           {@"output_size", OptionType::kChoice, @"ขนาดภาพที่ส่งออกจอ",
            @"ต่ำลงภาพเบลอขึ้นแต่เครื่องร้อนช้าลง เฟรมตอนชกอาจไม่ต่าง เพราะติดที่ซีพียู",
            @"retina",
            {{@"เต็มจอ (ค่าเริ่มต้น)", @"retina"},
             {@"900p", @"900p"},
             {@"720p", @"720p"},
             {@"540p", @"540p"},
             {@"480p", @"480p"}}},
""", ""),
     ("""    args.push_back(std::string("--ios_display_preset=") + (s[@"output_size"] ?: @"retina").UTF8String);""",
      """    args.push_back("--ios_display_preset=retina");"""))
edit("ios/src/ios_main.mm",
     ("""    if (![fnc::launcher::ReadSettings(docs)[@"output_size"] isEqualToString:@"retina"]) nfsmw::lifecycle::RegisterMetalPresetCallbacks();
""", ""))
if unused: sys.exit(f"thai.tsv: not in the app: {sorted(unused)}")

# 8. Own icon.
icon = Image.open(here / "icon-1024.png").convert("RGB")
res = base / "ios/resources"
for f in [*res.glob("AppIcon*.png"), res / "title_icon_64x64.png", res / "Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png"]:
    size = Image.open(f).size
    icon.resize(size, Image.LANCZOS).save(f)

left = [str(f.relative_to(base)) for d in ("src", "ios/src") for f in (base / d).rglob("*") if f.is_file() and re.search(r"45410915|2DC50868|sub_82(7C6380|E3E5A0)", f.read_text(encoding="utf-8", errors="ignore"))]
print("ported to Round 4; Champion leftovers in comments only:" if left else "ported to Round 4", *left)
