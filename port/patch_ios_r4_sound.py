#!/usr/bin/env python3
"""Round 4: the game's mixer in time. Copied into tools/ios by port.py and applied last.

fnc.log of 0.11.0 (30 fps held): 50 to 200 empty frames every 5 s in a fight, the queue run down to 4 of 37, then up to 1.3 s of silence. The
mixer is a guest thread like any other, and beside the renderer and the game's own workers it gets its turn late.
1. The thread that starts the XMA decoders all the time is the mixer: real-time priority, like the sound thread's. So is the one that calls it.
2. After an empty frame the game is asked again 1.5 ms later instead of 4.6: the mix was nearly ready.
3. An empty frame in the middle of sound is never played; if the queue does run dry, the sound fades out and in instead of being cut (crackle).
4. The reads of the music file are logged, to see whether the music stops being read or only being heard.
5. One hand on a decoder: the game's mixer (sub_826A7148) reads what it asked for a moment ago, and where it is not there yet it plays silence
   up to the end of that block of the sound. A kick decodes at once on the mixer's own thread, but the decoder's worker thread, woken by the kick
   before, could take the context first and be put aside by the renderer (Work() calls of 12 and 17 ms in the log). The worker is no longer
   woken, and a kick returns only when its contexts are decoded.
6. The "desatasco" (from a game that spins on one context) took a sound that plays alone for a hang: the mixer asks once per mix, 8 times in the
   40 ms. It now needs 20,000 questions; its answer means "buffer full" to this game.
7. The game's clock lost the fraction of a tick at every question (up to 1 of 50,000,000 a second each, asked thousands of times): kept."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from patch_engine import run  # noqa: E402

CL = "src/core/clock.cpp"
XD = "src/audio/xma_decoder.cpp"
AS = "src/audio/audio_system.cpp"
DR = "src/audio/sdl/sdl_audio_driver.cpp"
IO = "src/kernel/xboxkrnl/xboxkrnl_io.cpp"
XK = "src/kernel/xboxkrnl/xboxkrnl_audio_xma.cpp"

BLOCKS = [
    (CL, "no lost ticks", '''    uint64_t guest_tick_delta =
        host_tick_delta * guest_tick_ratio_.first / guest_tick_ratio_.second;
''', '''    static uint64_t r4_rest = 0;  // LOCAL PATCH - Round 4: the part of a tick left over, under tick_mutex_
    const uint64_t r4_scaled = host_tick_delta * guest_tick_ratio_.first + r4_rest;
    uint64_t guest_tick_delta = r4_scaled / guest_tick_ratio_.second;
    r4_rest = r4_scaled % guest_tick_ratio_.second;
'''),
    (AS, "helpers", "namespace rex::audio {\n", '''#if REX_PLATFORM_IOS
#include <mach/mach.h>
#include <mach/mach_time.h>
#include <pthread.h>
#endif
#include <atomic>
#include <chrono>
#include <thread>
// LOCAL PATCH - Round 4 (tools/ios/patch_ios_r4_sound.py).
std::atomic<bool> r4_ask_again{false};  // the frame the game just gave was empty: its mix is nearly ready
void R4RealTime(const char* what, double period_ms, double computation_ms, double constraint_ms) {
#if REX_PLATFORM_IOS
  mach_timebase_info_data_t tb;
  mach_timebase_info(&tb);
  const auto ticks = [&](double ms) { return uint32_t(ms * 1e6 * tb.denom / tb.numer); };
  thread_time_constraint_policy_data_t policy;
  policy.period = ticks(period_ms);
  policy.computation = ticks(computation_ms);
  policy.constraint = ticks(constraint_ms);
  policy.preemptible = 1;
  const kern_return_t kr =
      thread_policy_set(pthread_mach_thread_np(pthread_self()), THREAD_TIME_CONSTRAINT_POLICY,
                        reinterpret_cast<thread_policy_t>(&policy), THREAD_TIME_CONSTRAINT_POLICY_COUNT);
  REXAPU_INFO("[R4-AUDIO] real-time priority for {}: {}", what, kr == KERN_SUCCESS ? "set" : "FAILED");
#endif
}

namespace rex::audio {
'''),
    (AS, "ask again soon",
     '''          r4_due = std::max(r4_due + std::chrono::microseconds(4600), now - std::chrono::microseconds(1500));
''',
     '''          static thread_local bool r4_first = true;
          if (r4_first) {
            r4_first = false;
            R4RealTime("the thread that asks for sound", 5.33, 1.0, 4.0);
          }
          const bool again = r4_ask_again.exchange(false, std::memory_order_relaxed);
          r4_due = std::max(r4_due + std::chrono::microseconds(again ? 1500 : 4600),
                            now - std::chrono::microseconds(again ? 0 : 1500));
'''),
    (XD, "declare", "namespace rex::audio {\n",
     '''void R4RealTime(const char* what, double period_ms, double computation_ms, double constraint_ms);  // audio_system.cpp

namespace rex::audio {
'''),
    (XD, "the mixer", '''    uint32_t kicked_value = value;
''', '''    uint32_t kicked_value = value;
#if REX_PLATFORM_IOS
    {
      // LOCAL PATCH - Round 4: other threads start a decoder now and then, only the mixer thousands of times.
      static thread_local uint32_t r4_kicks = 0;
      if (++r4_kicks == 1500) {
        R4RealTime("the game's mixer", 5.33, 2.5, 5.0);
      }
    }
#endif
'''),
    (XD, "the kick decodes, not the worker", '''        if (context.Work()) {
          context.SignalWorkDone();
        }
      }
    }
    work_event_->Set();
''', '''        if (context.Work()) {
          context.SignalWorkDone();
        }
        context.Block(false);  // LOCAL PATCH - Round 4: decoded when the kick returns, whoever did it
      }
    }
'''),
    (XK, "a sound alone is no hang: count", '''    static std::atomic<int64_t> desde{0};
''', '''    static std::atomic<int64_t> desde{0};
    static std::atomic<uint32_t> r4_asked{0};  // LOCAL PATCH - Round 4: a hang asks without pause, a mixer once per mix
'''),
    (XK, "a sound alone is no hang: start", '''      vigilado.store(direccion, std::memory_order_relaxed);
''', '''      vigilado.store(direccion, std::memory_order_relaxed);
      r4_asked.store(0, std::memory_order_relaxed);
'''),
    (XK, "a sound alone is no hang", '''      const bool atascado = llevo > 40 && context''',
     '''      const bool atascado = r4_asked.fetch_add(1, std::memory_order_relaxed) > 20000 && llevo > 40 && context'''),
    (DR, "declare", "namespace rex::audio::sdl {\n", '''extern std::atomic<bool> r4_ask_again;  // audio_system.cpp

namespace rex::audio::sdl {
'''),
    (DR, "no hole is played",
     '''      if (r4_left_out < 8 && frames_queued_.size() > 6) {
        ++r4_left_out;
''',
     '''      if (r4_left_out < 24) {
        ++r4_left_out;
        r4_ask_again.store(true, std::memory_order_relaxed);
'''),
    (DR, "fade out",
     '''      std::memset(data, 0, len);
      if (!SDL_PutAudioStreamData(stream, data, len)) {
        REXAPU_ERROR("SDL_PutAudioStreamData() failed while''',
     '''      std::memset(data, 0, len);
      if (!r4_faded) {
        r4_faded = true;
        const int channels = std::max<int>(driver->sdl_device_channels_, 1);
        for (int i = 0; i < 128 && channels <= 8; ++i) {
          for (int c = 0; c < channels; ++c) data[i * channels + c] = r4_tail[c] * (1.0f - float(i + 1) / 128.0f);
        }
      }
      if (!SDL_PutAudioStreamData(stream, data, len)) {
        REXAPU_ERROR("SDL_PutAudioStreamData() failed while'''),
    (DR, "fade in",
     '''      if (!SDL_PutAudioStreamData(stream, data, len)) {
        REXAPU_ERROR("SDL_PutAudioStreamData() failed: ''',
     '''      if (const int channels = std::max<int>(driver->sdl_device_channels_, 1); channels <= 8) {
        if (r4_faded) {
          r4_faded = false;
          for (int i = 0; i < 128; ++i) {
            for (int c = 0; c < channels; ++c) data[i * channels + c] *= float(i + 1) / 128.0f;
          }
        }
        for (int c = 0; c < channels; ++c) r4_tail[c] = data[sample_count - channels + c];
      }
      if (!SDL_PutAudioStreamData(stream, data, len)) {
        REXAPU_ERROR("SDL_PutAudioStreamData() failed: '''),
    (DR, "the last sample played",
     '''  const float gain = GetOutputGain();
''',
     '''  const float gain = GetOutputGain();
  static float r4_tail[8] = {};   // LOCAL PATCH - Round 4: one output device
  static bool r4_faded = true;
'''),
    (IO, "music reads", '''        bool speech = false;
''', '''        // LOCAL PATCH - Round 4: the music file, every 5 s it is read.
        if (path.find("music") != std::string::npos || path.find("MUSIC") != std::string::npos) {
          static std::mutex r4_m;
          static uint32_t r4_count = 0;
          static uint64_t r4_bytes = 0;
          static auto r4_since = now;
          std::lock_guard<std::mutex> r4_lock(r4_m);
          ++r4_count;
          r4_bytes += bytes_read;
          if (now - r4_since >= std::chrono::seconds(5)) {
            REXLOG_INFO("[R4-MUSIC] {} reads, {} KiB of {} since {:.0f} s", r4_count, r4_bytes >> 10, path,
                        std::chrono::duration<double>(now - r4_since).count());
            r4_count = 0;
            r4_bytes = 0;
            r4_since = now;
          }
        }
        bool speech = false;
'''),
]

if __name__ == "__main__":
    sys.exit(run("r4_sound", BLOCKS))
