/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * The IO operations of the device: start and stop, the zero time stamps that tell Core Audio
 * the time of the network, and the copies between Core Audio's buffers and the shared rings.
 * What runs in the IO thread (zero time stamp, DoIOOperation) only loads atomic words and
 * copies: no lock, no allocation, no log, no system call (mach_absolute_time reads a page that
 * the kernel shares, it does not enter the kernel).
 */
#include <mach/mach_time.h>
#include <math.h>
#include <pthread.h>
#include <unistd.h>

#include "driver.h"

static pthread_mutex_t start_lock = PTHREAD_MUTEX_INITIALIZER; /* StartIO and StopIO only */

static atsb_line line_load(void)
{
    atsb_line l = {atomic_load_explicit(&atsb.line_host, memory_order_relaxed),
                   atomic_load_explicit(&atsb.line_sample, memory_order_relaxed), 0};
    uint64_t bits = atomic_load_explicit(&atsb.line_ticks_bits, memory_order_relaxed);
    memcpy(&l.ticks_per_frame, &bits, sizeof bits);
    return l;
}

static void line_store(const atsb_line *l)
{
    uint64_t bits;
    memcpy(&bits, &l->ticks_per_frame, sizeof bits);
    atomic_store_explicit(&atsb.line_host, l->anchor_host, memory_order_relaxed);
    atomic_store_explicit(&atsb.line_sample, l->anchor_sample, memory_order_relaxed);
    atomic_store_explicit(&atsb.line_ticks_bits, bits, memory_order_relaxed);
}

void atsb_line_forget(void)
{
    atomic_store_explicit(&atsb.line_ticks_bits, 0, memory_order_relaxed);
}

/* The memory in force, if its generation is still the one that was taken. */
static inline atsb_shared *current(void)
{
    atsb_shared *s = atomic_load_explicit(&atsb.io, memory_order_acquire);
    if (s && atomic_load_explicit(&s->generation, memory_order_acquire) ==
                 atomic_load_explicit(&atsb.generation, memory_order_relaxed))
        return s;
    return NULL;
}

atsb_shared *atsb_live(uint64_t now)
{
    atsb_shared *s = current();
    if (!s || atomic_load_explicit(&atsb.lost, memory_order_relaxed))
        return NULL;
    /* Signed: a beat written just after `now` was taken is not an old one. */
    int64_t age = (int64_t)(now - atomic_load_explicit(&s->service_beat, memory_order_relaxed));
    return age > (int64_t)(ATSB_AWAY_SECONDS * atsb.ticks_per_second) ? NULL : s;
}

/* The newest line: that of the memory, else the last one seen (the service is away, or is
 * writing it just now). */
static atsb_line newest_line(void)
{
    atsb_line l;
    atsb_shared *s = current();
    if (s && atsb_clock_read(s, &l) && current() == s) /* still: a line of the next generation counts other samples */
        line_store(&l);
    else
        l = line_load();
    return l;
}

void atsb_timeline_reset(uint64_t now)
{
    /* The service may be writing its line just now, for less than a microsecond unless it was
     * interrupted in that. IO is stopped and this is not its thread, so a short wait does no harm;
     * a clock of our own beside a living service would count other samples than the memory. */
    atsb_line l = newest_line();
    for (int tries = 0; tries < 50 && !atsb_line_ok(&l) && current(); tries++) {
        usleep(100);
        l = newest_line();
    }
    if (!atsb_line_ok(&l)) { /* no line yet: a clock of our own, on the clock of the Mac */
        l = (atsb_line){now, 0, (double)atsb.ticks_per_second / atomic_load(&atsb.rate)};
        line_store(&l);
    }
    uint64_t base = l.anchor_sample + (uint64_t)(int64_t)floor(atsb_line_samples_since(&l, l.anchor_sample, now));
    atomic_store(&atsb.base, base);
    atomic_store(&atsb.zero_count, 0);
    atomic_store(&atsb.zero_host, atsb_line_host_of(&l, base));
    atomic_fetch_add(&atsb.seed, 1);
}

OSStatus atsb_start_io(AudioServerPlugInDriverRef driver, AudioObjectID device, UInt32 client)
{
    (void)driver, (void)client;
    if (device != ATSB_DEVICE)
        return kAudioHardwareBadObjectError;
    pthread_mutex_lock(&start_lock);
    if (atomic_fetch_add(&atsb.starts, 1) == 0) {
        atsb_timeline_reset(mach_absolute_time());
        atsb_shared *s = atomic_load(&atsb.io);
        if (s)
            atomic_store(&s->running, 1);
    }
    pthread_mutex_unlock(&start_lock);
    return noErr;
}

OSStatus atsb_stop_io(AudioServerPlugInDriverRef driver, AudioObjectID device, UInt32 client)
{
    (void)driver, (void)client;
    if (device != ATSB_DEVICE)
        return kAudioHardwareBadObjectError;
    OSStatus result = noErr;
    pthread_mutex_lock(&start_lock);
    if (atomic_load(&atsb.starts) == 0) {
        result = kAudioHardwareIllegalOperationError;
    } else if (atomic_fetch_sub(&atsb.starts, 1) == 1) {
        atsb_shared *s = atomic_load(&atsb.io);
        if (s)
            atomic_store(&s->running, 0);
    }
    pthread_mutex_unlock(&start_lock);
    return result;
}

OSStatus atsb_get_zero_time_stamp(AudioServerPlugInDriverRef driver, AudioObjectID device, UInt32 client, Float64 *sample,
                                  UInt64 *host, UInt64 *seed)
{
    (void)driver, (void)client;
    if (device != ATSB_DEVICE)
        return kAudioHardwareBadObjectError;
    atsb_line l = newest_line();
    if (!atsb_line_ok(&l))
        return kAudioHardwareNotRunningError;
    int64_t period = ATSB_ZERO_PERIOD;
    uint64_t base = atomic_load_explicit(&atsb.base, memory_order_relaxed);
    int64_t count = atomic_load_explicit(&atsb.zero_count, memory_order_relaxed);
    uint64_t at = atomic_load_explicit(&atsb.zero_host, memory_order_relaxed);
    /* The line is renewed with another slope now and then, so the same instant can compute to
     * a slightly earlier sample than before. A time stamp that was given stays as it was, and
     * the next one, always one period on, is given once its time on the newest line has come. */
    if (atsb_line_samples_since(&l, base, mach_absolute_time()) >= (double)((count + 1) * period)) {
        uint64_t next_at = atsb_line_host_of(&l, base + (uint64_t)((count + 1) * period));
        if ((int64_t)(next_at - at) > 0) {
            count += 1;
            at = next_at;
            atomic_store_explicit(&atsb.zero_count, count, memory_order_relaxed);
            atomic_store_explicit(&atsb.zero_host, at, memory_order_relaxed);
        }
    }
    *sample = (Float64)(count * period);
    *host = at;
    *seed = atomic_load_explicit(&atsb.seed, memory_order_relaxed);
    return noErr;
}

OSStatus atsb_will_do_io_operation(AudioServerPlugInDriverRef driver, AudioObjectID device, UInt32 client, UInt32 operation,
                                   Boolean *will, Boolean *in_place)
{
    (void)driver, (void)client;
    if (device != ATSB_DEVICE)
        return kAudioHardwareBadObjectError;
    *will = operation == kAudioServerPlugInIOOperationReadInput || operation == kAudioServerPlugInIOOperationWriteMix;
    *in_place = true;
    return noErr;
}

OSStatus atsb_do_io_operation(AudioServerPlugInDriverRef driver, AudioObjectID device, AudioObjectID stream, UInt32 client,
                              UInt32 operation, UInt32 frames, const AudioServerPlugInIOCycleInfo *cycle, void *main_buffer,
                              void *secondary_buffer)
{
    (void)driver, (void)stream, (void)client, (void)secondary_buffer;
    if (device != ATSB_DEVICE)
        return kAudioHardwareBadObjectError;
    bool input = operation == kAudioServerPlugInIOOperationReadInput;
    if (!input && operation != kAudioServerPlugInIOOperationWriteMix)
        return noErr;
    size_t channels = atomic_load_explicit(input ? &atsb.channels_in : &atsb.channels_out, memory_order_relaxed);
    size_t frame = channels * sizeof(float);
    atsb_shared *s = frames <= ATSB_RING ? atsb_live(cycle->mCurrentTime.mHostTime) : NULL;
    if (!s) { /* the service is away: record silence, play into nothing */
        if (input)
            memset(main_buffer, 0, frames * frame);
        return noErr;
    }
    Float64 time = input ? cycle->mInputTime.mSampleTime : cycle->mOutputTime.mSampleTime;
    uint64_t t = (uint64_t)(int64_t)time + atomic_load_explicit(&atsb.base, memory_order_relaxed);
    uint32_t wanted = frames;
    if (input) { /* only what the service has written: beyond that lies the sound of a ring ago */
        int64_t there = (int64_t)(atomic_load_explicit(&s->in_until, memory_order_acquire) - t);
        frames = there <= 0 ? 0 : there < frames ? (uint32_t)there : frames;
        memset((float *)main_buffer + frames * channels, 0, (wanted - frames) * frame);
    }
    uint32_t at = atsb_ring_index(t);
    uint32_t first = frames < ATSB_RING - at ? frames : ATSB_RING - at; /* up to the end of the ring */
    float *buffer = main_buffer;
    if (input) {
        memcpy(buffer, s->in + at * channels, first * frame);
        memcpy(buffer + first * channels, s->in, (frames - first) * frame);
    } else {
        memcpy(s->out + at * channels, buffer, first * frame);
        memcpy(s->out, buffer + first * channels, (frames - first) * frame);
    }
    return noErr;
}
