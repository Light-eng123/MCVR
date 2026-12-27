#!/usr/bin/env python3
"""Exercise the exact patched mailbox/immediate present step with controlled fence/OS responses."""
from pathlib import Path
import os
import subprocess
ROOT = Path(__file__).resolve().parents[1]
cc = os.environ.get('HOST_CC', 'clang')
sanitize = [] if os.environ.get('HOST_NO_SANITIZE') else ['-fsanitize=address,undefined']
w = ROOT / 'build/wsi-diagnostics'
s = (w / 'wsi_common_videoout.c').read_text()
a = s.index('static void\nvideoout_mailbox_step_locked(struct wsi_videoout_output *out)\n{')
b = s.index('static VkResult\nvideoout_swapchain_queue_present', a)
extracted = s[a:b]
source = r'''
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define VK_TRUE 1
#define VK_SUCCESS 0
#define VIDEOOUT_BUFFERS 5
#define VIDEOOUT_QUEUE_WAIT_NS UINT64_C(1000000)
#define PS5_VIDEO_OUT_FLIP_VSYNC 1
typedef int VkResult;
struct timespec { long tv_sec, tv_nsec; };
struct wsi_device { VkResult (*WaitForFences)(int,unsigned,const uint64_t*,int,uint64_t); };
struct wsi_videoout_extent { uint32_t width, height; };
struct wsi_videoout_size { struct wsi_videoout_extent extent; uint64_t buffer_bytes; };
struct wsi_videoout_set { const struct wsi_videoout_size *size; uint8_t *buffers; };
struct wsi_videoout_swapchain {
   struct { const struct wsi_device *wsi; int device; int present_mode; } base;
   const struct wsi_videoout_set *set;
   uint32_t first;
   bool retired;
   uint32_t in_flight;
};
struct wsi_videoout_present { struct wsi_videoout_swapchain *chain; uint32_t buffer; uint64_t fence; };
struct wsi_videoout_output {
   int lock, changed, handle;
   int64_t flip_argument;
   struct { int64_t argument; bool held, pending; } buffer[5];
   struct wsi_videoout_present queue[25];
   uint32_t queue_head, queue_count;
};
static struct wsi_videoout_output videoout_output;
static struct wsi_device device;
static uint8_t pixels[5 * 4096];
static const struct wsi_videoout_size size = {{1920, 1080}, 4096};
static const struct wsi_videoout_set set = {&size, pixels};
static struct wsi_videoout_swapchain chain;
static unsigned locks, fence_calls, flip_calls, draw_calls, notes;
static unsigned cond_wait_calls;
static int fence_result, flip_result;
static uint64_t fence_seen, now_ns;
static struct timespec wait_until;
static int64_t shown_argument;
static char events[16][96];
static unsigned event_count;
static void event(const char *format, ...) {
   assert(event_count < ARRAY_SIZE(events));
   va_list args; va_start(args, format);
   vsnprintf(events[event_count++], sizeof(events[0]), format, args);
   va_end(args);
}
static void mtx_lock(int *unused) { (void)unused; assert(locks == 0); locks = 1; }
static void mtx_unlock(int *unused) { (void)unused; assert(locks == 1); locks = 0; }
static void cnd_broadcast(int *unused) { (void)unused; assert(locks == 1); }
static int cnd_timedwait(int *unused_cond, int *unused_lock, const struct timespec *until) {
   (void)unused_cond; (void)unused_lock; assert(locks == 1 && until != NULL);
   wait_until = *until; ++cond_wait_calls; return 0;
}
static uint64_t os_time_get_nano(void) { assert(locks == 1); return now_ns; }
static int64_t videoout_shown_argument_locked(void) { assert(locks == 1); return shown_argument; }
static VkResult wait_fence(int device_index, unsigned count, const uint64_t *fence, int all, uint64_t timeout) {
   assert(locks == 0 && device_index == 6 && count == 1 && all == 1 && timeout == UINT64_MAX);
   fence_seen = *fence; ++fence_calls; event("fence %llu", (unsigned long long)*fence);
   return fence_result;
}
static void prospero_keyboard_draw(uint8_t *data, unsigned width, unsigned height) {
   assert(locks == 1 && width == 1920 && height == 1080);
   assert(data >= pixels && data < pixels + sizeof(pixels));
   ++draw_calls; event("keyboard %u", (unsigned)((data - pixels) / 4096));
}
static int sceVideoOutSubmitFlip(int handle, int buffer, unsigned mode, int64_t argument) {
   assert(locks == 1 && handle == 7 && mode == PS5_VIDEO_OUT_FLIP_VSYNC);
   ++flip_calls; event("flip %d %lld", buffer, (long long)argument);
   return flip_result;
}
static void videoout_probe(const char *format, ...) { (void)format; }
static int client_input_present_trace(int consume) { (void)consume; return 0; }
static void client_input_present_note(const char *phase, unsigned index, long long value) {
   (void)phase; (void)index; (void)value; ++notes;
}
static unsigned videoout_flip_probe_count;
''' + extracted + r'''
static void setup(void) {
   videoout_output = (struct wsi_videoout_output){.handle = 7};
   chain = (struct wsi_videoout_swapchain){.base = {&device, 6, 0}, .set = &set, .first = 0, .retired = false, .in_flight = 1};
   device.WaitForFences = wait_fence;
   videoout_output.queue[0] = (struct wsi_videoout_present){&chain, 2, 42};
   videoout_output.queue_count = 1;
   videoout_output.buffer[2].pending = true;
   locks = 1; fence_calls = flip_calls = draw_calls = notes = event_count = cond_wait_calls = 0;
   fence_result = 0; flip_result = 0; fence_seen = 0; shown_argument = 0;
   now_ns = UINT64_C(5000000000); wait_until = (struct timespec){0, 0};
   videoout_flip_probe_count = 0;
   (void)videoout_flip_probe_count;
}
int main(void) {
   /* Newest frame, no flip outstanding: waits for its GPU work, draws the
    * keyboard overlay, flips at the next vblank with the next argument. */
   setup(); videoout_output.flip_argument = 9; videoout_output.buffer[2].argument = 0; shown_argument = 9;
   videoout_mailbox_step_locked(&videoout_output);
   assert(locks == 1 && fence_calls == 1 && fence_seen == 42 && flip_calls == 1 && draw_calls == 1 && notes == 0);
   assert(event_count == 3 && !strcmp(events[0], "fence 42") && !strcmp(events[1], "keyboard 2") && !strcmp(events[2], "flip 2 10"));
   assert(videoout_output.flip_argument == 10 && videoout_output.buffer[2].argument == 10);
   assert(!videoout_output.buffer[2].pending && videoout_output.queue_count == 0 && videoout_output.queue_head == 1 && chain.in_flight == 0);

   /* Two frames queued, no flip outstanding: the older one is dropped once
    * its GPU work is done and its buffer is freed; only the head moves. */
   setup(); videoout_output.flip_argument = 9; shown_argument = 9; chain.in_flight = 2;
   videoout_output.queue[1] = (struct wsi_videoout_present){&chain, 3, 43};
   videoout_output.queue_count = 2; videoout_output.buffer[3].pending = true;
   videoout_mailbox_step_locked(&videoout_output);
   assert(locks == 1 && fence_calls == 1 && fence_seen == 42 && flip_calls == 0 && draw_calls == 0);
   assert(videoout_output.flip_argument == 9 && !videoout_output.buffer[2].pending && videoout_output.buffer[3].pending);
   assert(videoout_output.queue_head == 1 && videoout_output.queue_count == 1 && chain.in_flight == 1);

   /* Flip outstanding, one frame queued: the worker waits on the queue with a
    * short timeout instead of blocking in WaitVblank, so a newer present wakes
    * it and can replace this frame before the vblank. */
   setup(); videoout_output.flip_argument = 10; shown_argument = 9;
   videoout_mailbox_step_locked(&videoout_output);
   assert(locks == 1 && fence_calls == 0 && flip_calls == 0 && draw_calls == 0 && event_count == 0);
   assert(cond_wait_calls == 1 && wait_until.tv_sec == 5 && wait_until.tv_nsec == 1000000);
   assert(videoout_output.flip_argument == 10 && videoout_output.buffer[2].pending);
   assert(videoout_output.queue_head == 0 && videoout_output.queue_count == 1 && chain.in_flight == 1);

   /* A newer present while that flip is still outstanding wakes the wait and
    * replaces the queued frame. The dropped frame's buffer is free again
    * before the vblank, so repeated presents can cycle it and are not capped
    * at three frames per refresh (about 180 FPS at 59.94 Hz). */
   videoout_output.queue[1] = (struct wsi_videoout_present){&chain, 3, 43};
   videoout_output.queue_count = 2; chain.in_flight = 2; videoout_output.buffer[3].pending = true;
   videoout_mailbox_step_locked(&videoout_output);
   assert(locks == 1 && fence_calls == 1 && fence_seen == 42 && flip_calls == 0);
   assert(videoout_output.flip_argument == 10 && !videoout_output.buffer[2].pending && videoout_output.buffer[3].pending);
   assert(videoout_output.queue_head == 1 && videoout_output.queue_count == 1 && chain.in_flight == 1);

   /* Four more presents while the flip is still outstanding keep cycling the
    * freed buffer before the vblank. Five presents in one refresh cross the
    * old three-frame-per-refresh ceiling (about 180 FPS at 59.94 Hz). */
   for (unsigned i = 0; i < 4; i++) {
      const unsigned buffer = (i & 1) ? 3 : 2;
      assert(!videoout_output.buffer[buffer].pending && !videoout_output.buffer[buffer].held);
      videoout_output.queue[(videoout_output.queue_head + videoout_output.queue_count) % ARRAY_SIZE(videoout_output.queue)] =
         (struct wsi_videoout_present){&chain, buffer, 44 + i};
      videoout_output.queue_count++; chain.in_flight++;
      videoout_output.buffer[buffer].pending = true;
      videoout_mailbox_step_locked(&videoout_output);
      assert(locks == 1 && fence_calls == 2 + i && fence_seen == 43 + i && flip_calls == 0);
      assert(!videoout_output.buffer[buffer == 2 ? 3 : 2].pending && videoout_output.buffer[buffer].pending);
      assert(videoout_output.queue_count == 1 && chain.in_flight == 1);
   }
   /* When the flip shows, the newest queued frame is flipped. */
   shown_argument = 10;
   videoout_mailbox_step_locked(&videoout_output);
   assert(locks == 1 && fence_calls == 6 && fence_seen == 47 && flip_calls == 1 && draw_calls == 1);
   assert(videoout_output.flip_argument == 11 && videoout_output.buffer[3].argument == 11);
   assert(videoout_output.queue_count == 0 && chain.in_flight == 0);

   /* A timed wait can expire while the flip is still outstanding: the queued
    * frame stays put and is flipped only after the flip shows. */
   setup(); videoout_output.flip_argument = 10; shown_argument = 9;
   videoout_mailbox_step_locked(&videoout_output);
   videoout_mailbox_step_locked(&videoout_output);
   assert(locks == 1 && cond_wait_calls == 2 && fence_calls == 0 && flip_calls == 0);
   assert(videoout_output.queue_count == 1 && videoout_output.buffer[2].pending);
   shown_argument = 10;
   videoout_mailbox_step_locked(&videoout_output);
   assert(locks == 1 && fence_calls == 1 && fence_seen == 42 && flip_calls == 1);
   assert(videoout_output.flip_argument == 11 && videoout_output.buffer[2].argument == 11);
   assert(!videoout_output.buffer[2].pending && videoout_output.queue_count == 0 && chain.in_flight == 0);

   /* Flip outstanding, two frames queued: the older queued frame is dropped
    * after its fence; the newest stays queued. */
   setup(); videoout_output.flip_argument = 10; shown_argument = 9; chain.in_flight = 2;
   videoout_output.queue[1] = (struct wsi_videoout_present){&chain, 3, 43};
   videoout_output.queue_count = 2; videoout_output.buffer[3].pending = true;
   videoout_mailbox_step_locked(&videoout_output);
   assert(locks == 1 && fence_calls == 1 && fence_seen == 42 && flip_calls == 0);
   assert(videoout_output.flip_argument == 10 && !videoout_output.buffer[2].pending && videoout_output.buffer[3].pending);
   assert(videoout_output.queue_head == 1 && videoout_output.queue_count == 1 && chain.in_flight == 1);

   /* The outstanding flip has shown: the single queued newest frame is
    * flipped with the next argument. */
   setup(); videoout_output.flip_argument = 10; shown_argument = 10;
   videoout_mailbox_step_locked(&videoout_output);
   assert(locks == 1 && fence_calls == 1 && flip_calls == 1 && draw_calls == 1);
   assert(videoout_output.flip_argument == 11 && videoout_output.buffer[2].argument == 11);
   assert(!videoout_output.buffer[2].pending && videoout_output.queue_count == 0 && chain.in_flight == 0);

   /* A frame whose GPU work failed is released without a flip. */
   setup(); fence_result = -4;
   videoout_mailbox_step_locked(&videoout_output);
   assert(locks == 1 && fence_calls == 1 && flip_calls == 0 && draw_calls == 0);
   assert(videoout_output.flip_argument == 0 && videoout_output.buffer[2].argument == 0);
   assert(!videoout_output.buffer[2].pending && videoout_output.queue_count == 0 && chain.in_flight == 0);

   /* A refused flip keeps the argument and releases the frame. */
   setup(); videoout_output.flip_argument = 9; shown_argument = 9; flip_result = -9;
   videoout_mailbox_step_locked(&videoout_output);
   assert(locks == 1 && fence_calls == 1 && flip_calls == 1 && draw_calls == 1);
   assert(videoout_output.flip_argument == 9 && videoout_output.buffer[2].argument == 0);
   assert(!videoout_output.buffer[2].pending && videoout_output.queue_count == 0 && chain.in_flight == 0);

   /* A retired swapchain's queued frame is never flipped. */
   setup(); videoout_output.flip_argument = 9; shown_argument = 9; chain.retired = true;
   videoout_mailbox_step_locked(&videoout_output);
   assert(locks == 1 && fence_calls == 1 && flip_calls == 0 && draw_calls == 0);
   assert(videoout_output.flip_argument == 9 && !videoout_output.buffer[2].pending);
   assert(videoout_output.queue_count == 0 && chain.in_flight == 0);

   /* A buffer of another set is not drawn on as a keyboard frame. */
   setup(); videoout_output.flip_argument = 9; shown_argument = 9; chain.first = 5;
   videoout_output.queue[0].buffer = 2;
   videoout_mailbox_step_locked(&videoout_output);
   assert(locks == 1 && fence_calls == 1 && flip_calls == 1 && draw_calls == 0);
   assert(videoout_output.flip_argument == 10 && videoout_output.buffer[2].argument == 10);

   puts("PASS exact mailbox/immediate present step: newest-frame flip after GPU fence, drop of superseded frames, short queue wait while a flip is outstanding so newer presents free buffers before the vblank, failed fence/flip release, retired swapchain drop, keyboard overlay bounds; synthetic OS only, PS5 pending");
   return 0;
}
'''
p = w / 'mailbox-host-check.c'
p.write_text(source)
binary = w / 'mailbox-host-check'
subprocess.run([cc, '-std=c11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter', *sanitize, str(p), '-o', str(binary)], check=True)
subprocess.run([str(binary)], check=True)
