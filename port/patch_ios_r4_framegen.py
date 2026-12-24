#!/usr/bin/env python3
"""Round 4: a made picture between each two of the game's (cvar r4_frame_generation; R4Framegen.h).

Copied into tools/ios by port.py, which also puts R4Framegen.h and r4_shaders.h into the SDK's include/rex/ui/vulkan.

A fight runs at about 24 pictures a second because of the processor, while the graphics chip is idle half of the time. When the presenter paints
a new picture N it first makes the one halfway between N-1 and N and shows that; N itself follows half a frame later, from a timer on the main
thread. Nothing is added to the game's own threads. Off, nothing here runs."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from patch_engine import find_sdk, run  # noqa: E402

VP = "src/ui/vulkan/vulkan_presenter.cpp"
VPH = "include/rex/ui/vulkan/presenter.h"
PR = "src/ui/presenter.cpp"
PRH = "include/rex/ui/presenter.h"
FN = "include/rex/ui/vulkan/functions/device_1_0.inc"

BLOCKS = [
    (FN, "copy an image", "XE_UI_VULKAN_FUNCTION(vkCmdClearColorImage)\n",
     "XE_UI_VULKAN_FUNCTION(vkCmdClearColorImage)\nXE_UI_VULKAN_FUNCTION(vkCmdCopyImage)\n"),

    (VPH, "one more picture to paint from: descriptor",
     '''          kGuestOutputDescriptorSetGuestOutput0Sampled + kGuestOutputMailboxSize,
''',
     '''          kGuestOutputDescriptorSetGuestOutput0Sampled + kGuestOutputMailboxSize + 1,  // Round 4: + the made one
'''),
    (VPH, "one more picture to paint from: reference",
     '''    std::array<std::pair<uint64_t, std::shared_ptr<GuestOutputImage>>, kGuestOutputMailboxSize>
''',
     '''    std::array<std::pair<uint64_t, std::shared_ptr<GuestOutputImage>>, kGuestOutputMailboxSize + 1>
'''),
    (VPH, "the made picture",
     '''  std::array<GuestOutputImageInstance, kGuestOutputMailboxSize> guest_output_images_;
''',
     '''  std::array<GuestOutputImageInstance, kGuestOutputMailboxSize> guest_output_images_;
  // LOCAL PATCH - Round 4: what to paint now, `real` or the picture made before it (patch_ios_r4_framegen.py).
  std::shared_ptr<GuestOutputImage> R4PictureToPaint(uint32_t mailbox_index,
                                                     const std::shared_ptr<GuestOutputImage>& real,
                                                     VkCommandBuffer command_buffer);
  std::shared_ptr<GuestOutputImage> r4_made_image_;
'''),

    (VP, "headers and settings",
     '''extern bool ios_vk_google_display_timing;  // vulkan_device.cpp
namespace {
uint64_t IosNowNs() {''',
     '''extern bool ios_vk_google_display_timing;  // vulkan_device.cpp
#include <rex/ui/vulkan/R4Framegen.h>
REXCVAR_DEFINE_BOOL(r4_frame_generation, false, "GPU",
                    "Round 4: show a made picture between each two of the game's");
// Set by the app: the pad shows its menu page (no movement is followed in the menus).
std::atomic<bool> r4_menu_page{false};
// Set by the app: how hot the phone is (NSProcessInfoThermalState).
std::atomic<int> r4_thermal_state{0};
// When the real picture held back behind a made one is to be painted; 0: none.
std::atomic<uint64_t> r4_real_due_ns{0};
namespace {
// One presenter per app; only whoever owns the painting comes here.
struct {
  R4Framegen<rex::ui::vulkan::VulkanDevice::Functions> maker;
  uint32_t mailbox_index = UINT32_MAX;
  uint64_t last_new = 0, interval = 0;
  bool made_showing = false;
  uint32_t real = 0, made = 0, late = 0;
  uint64_t report = 0;
} r4_fg;
uint64_t IosNowNs() {'''),
    (VP, "choose what to paint",
     '''Presenter::PaintResult VulkanPresenter::PaintAndPresentImpl(bool execute_ui_drawers) {
''',
     '''#if REX_PLATFORM_IOS
std::shared_ptr<VulkanPresenter::GuestOutputImage> VulkanPresenter::R4PictureToPaint(
    uint32_t mailbox_index, const std::shared_ptr<GuestOutputImage>& real,
    VkCommandBuffer command_buffer) {
  if (!REXCVAR_GET(r4_frame_generation) || r4_fg.maker.failed()) {
    r4_real_due_ns.store(0, std::memory_order_relaxed);
    return real;
  }
  const uint64_t now = IosNowNs();
  if (mailbox_index == r4_fg.mailbox_index) {
    // Painted again without a new picture: the held one when its time has come.
    if (r4_fg.made_showing && now + 2000000 < r4_real_due_ns.load(std::memory_order_relaxed)) {
      return r4_made_image_;
    }
    r4_fg.made_showing = false;
    r4_real_due_ns.store(0, std::memory_order_relaxed);
    return real;
  }
  r4_fg.late += r4_fg.made_showing;  // the next picture came before the held one was shown
  r4_fg.mailbox_index = mailbox_index;
  r4_fg.made_showing = false;
  r4_real_due_ns.store(0, std::memory_order_relaxed);
  ++r4_fg.real;
  const uint64_t since = now - r4_fg.last_new;
  r4_fg.last_new = now;
  const bool together = since < 110000000;  // not after a load or a pause
  r4_fg.interval = !together ? 0 : r4_fg.interval ? (r4_fg.interval * 3 + since) / 4 : since;
  if (now - r4_fg.report > 5000000000ull) {
    if (r4_fg.report) {
      REXLOG_INFO("[R4-FG] {} pictures from the game, {} made between them, {} real ones skipped, {} ms apart",
                  r4_fg.real, r4_fg.made, r4_fg.late, r4_fg.interval / 1000000);
    }
    r4_fg.report = now;
    r4_fg.real = r4_fg.made = r4_fg.late = 0;
  }
  // At more than about 45 a second there is no room on a 60 Hz screen.
  if (r4_fg.interval && r4_fg.interval < 22000000) {
    r4_fg.maker.Reset();
    return real;
  }
  const VkExtent2D extent = real->extent();
  if (!r4_made_image_ || r4_made_image_->extent().width != extent.width ||
      r4_made_image_->extent().height != extent.height) {
    // The old one stays alive in the paint references while it is in use.
    r4_made_image_ = GuestOutputImage::Create(vulkan_device_, extent.width, extent.height);
    if (!r4_made_image_) {
      return real;
    }
  }
  const bool made = r4_fg.maker.Record(
      vulkan_device_->functions(), vulkan_device_->device(), command_buffer,
      [this](const VkImageCreateInfo& info, VkImage& image, VkDeviceMemory& memory) {
        return util::CreateDedicatedAllocationImage(vulkan_device_, info, util::MemoryPurpose::kDeviceLocal,
                                                    image, memory);
      },
      [this] { paint_context_.submission_tracker.AwaitAllSubmissionsCompletion(); }, real->image(),
      extent.width, extent.height, r4_made_image_->image(), r4_made_image_->view(), together,
      r4_menu_page.load(std::memory_order_relaxed));
  if (r4_fg.maker.failed()) {
    REXLOG_ERROR("[R4-FG] cannot run on this device: pictures are shown as the game draws them");
  }
  if (!made) {
    return real;
  }
  ++r4_fg.made;
  r4_fg.made_showing = true;
  r4_real_due_ns.store(now + std::clamp<uint64_t>(r4_fg.interval / 2, 8000000, 34000000),
                       std::memory_order_relaxed);
  return r4_made_image_;
}
#endif

Presenter::PaintResult VulkanPresenter::PaintAndPresentImpl(bool execute_ui_drawers) {
'''),
    (VP, "paint it",
     '''    // the new reference or is exclusively owned by main target painting (and
    // multiple threads can't paint the main target at the same time).
  }
''',
     '''    // the new reference or is exclusively owned by main target painting (and
    // multiple threads can't paint the main target at the same time).
#if REX_PLATFORM_IOS
    // LOCAL PATCH - Round 4. Still under the consumer lock: the picture is copied here.
    if (guest_output_image) {
      guest_output_image =
          R4PictureToPaint(guest_output_mailbox_index, guest_output_image, draw_command_buffer);
    }
#endif
  }
'''),
    (VP, "no pacing by the cap",
     '''    const uint64_t interval = cap == 30 ? 33333333ull : cap == 40 ? 25000000ull : 0;
''',
     '''    const uint64_t interval = REXCVAR_GET(r4_frame_generation) ? 0  // Round 4: twice as many pictures
                              : cap == 30 ? 33333333ull : cap == 40 ? 25000000ull : 0;
'''),
    (VP, "the end",
     '''  guest_output_image_refresher_submission_tracker_.Shutdown();
''',
     '''  guest_output_image_refresher_submission_tracker_.Shutdown();
#if REX_PLATFORM_IOS
  r4_real_due_ns.store(0, std::memory_order_relaxed);
  r4_fg.maker.Destroy(vulkan_device_->functions(), vulkan_device_->device());
  r4_fg.mailbox_index = UINT32_MAX;
  r4_made_image_.reset();
#endif
'''),

    (PRH, "paint the held picture",
     '''  bool RequestPaintOrConnectionRecoveryViaWindow(bool force_ui_thread_paint_tick);
''',
     '''  bool RequestPaintOrConnectionRecoveryViaWindow(bool force_ui_thread_paint_tick);
  static void R4PaintHeldPicture(void* due);  // Round 4, main thread (patch_ios_r4_framegen.py)
  void R4ScheduleHeldPicture();
'''),
    (PR, "the timer",
     '''void Presenter::PaintFromUIThread(bool force_paint) {
''',
     '''#if REX_PLATFORM_IOS
// LOCAL PATCH - Round 4: the real picture behind a made one, half a frame later (patch_ios_r4_framegen.py). Not a wait in the paint: this is
// the thread the fingers come in on.
}  // namespace ui
}  // namespace rex
#include <dispatch/dispatch.h>
#include <mach/mach_time.h>
extern std::atomic<uint64_t> r4_real_due_ns;  // vulkan_presenter.cpp
namespace rex {
namespace ui {
namespace {
Presenter* r4_presenter = nullptr;  // main thread only
uint64_t r4_scheduled_due = 0;
}  // namespace
void Presenter::R4PaintHeldPicture(void*) {
  // The time is cleared when the presenter goes, so it is looked at first.
  if (r4_scheduled_due && r4_scheduled_due == r4_real_due_ns.load(std::memory_order_relaxed) &&
      r4_presenter->window_ && r4_presenter->surface_) {
    r4_presenter->RequestPaintOrConnectionRecoveryViaWindow(true);
  }
}
void Presenter::R4ScheduleHeldPicture() {
  const uint64_t due = r4_real_due_ns.load(std::memory_order_relaxed);
  if (!due || due == r4_scheduled_due) {
    return;
  }
  r4_presenter = this;
  r4_scheduled_due = due;
  static mach_timebase_info_data_t base = {};
  if (!base.denom) {
    mach_timebase_info(&base);
  }
  const uint64_t now = mach_absolute_time() * base.numer / base.denom;
  dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW, due > now ? int64_t(due - now) : 0),
                   dispatch_get_main_queue(), nullptr, &Presenter::R4PaintHeldPicture);
}
#endif

void Presenter::PaintFromUIThread(bool force_paint) {
'''),
    (PR, "do not sleep past the held picture",
     '''    const auto deadline =
        ios_ui_tick::last_paint +
        std::chrono::duration_cast<std::chrono::steady_clock::duration>(
            std::chrono::duration<double>(1.0 / double(hz)));
''',
     '''    auto deadline =
        ios_ui_tick::last_paint +
        std::chrono::duration_cast<std::chrono::steady_clock::duration>(
            std::chrono::duration<double>(1.0 / double(hz)));
    // LOCAL PATCH - Round 4: this wait holds the main thread, so the timer of the held picture could not run in it, and six of seven real
    // pictures were skipped (fnc.log of 0.11.0).
    if (const uint64_t held = r4_real_due_ns.load(std::memory_order_relaxed)) {
      static mach_timebase_info_data_t base = {};
      if (!base.denom) {
        mach_timebase_info(&base);
      }
      const uint64_t now = mach_absolute_time() * base.numer / base.denom;
      deadline = std::min(deadline, std::chrono::steady_clock::now() + std::chrono::nanoseconds(held > now ? held - now : 0));
    }
'''),
    (PR, "start it",
     '''      ios_timing::g_ui_paints.fetch_add(1, std::memory_order_relaxed);
''',
     '''      ios_timing::g_ui_paints.fetch_add(1, std::memory_order_relaxed);
#if REX_PLATFORM_IOS
      R4ScheduleHeldPicture();
#endif
'''),
]

if __name__ == "__main__":
    # New files next to the changed ones; both patches need the shaders.
    for name in ("R4Framegen.h", "r4_shaders.h"):
        (find_sdk(BLOCKS[0][0]) / "include/rex/ui/vulkan" / name).write_text(pathlib.Path(__file__).with_name(name).read_text(encoding="utf-8"), encoding="utf-8")
    sys.exit(run("r4_framegen", BLOCKS))
