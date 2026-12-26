/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * The memory that the driver and the service share: the one definition of its layout
 * (interfaces.md, section 1). The service makes it, the driver maps it. Every field has a fixed
 * offset, checked below, so that another language can mirror it by numbers. Neither side ever
 * waits for the other: all words are atomics, the two rings are plain samples.
 */
#ifndef ATSB_SHARED_H
#define ATSB_SHARED_H

#include <math.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define ATSB_MACH_SERVICE "com.riegergeri.atsb.aoip"
#define ATSB_MAGIC 0x41545342u /* "ATSB" */
#define ATSB_VERSION 2u
#define ATSB_RING 16384u    /* frames in each ring, a power of two */
#define ATSB_MAX_CHANNELS 64u /* in each direction */
#define ATSB_HEADER_BYTES 16384u /* one page of Apple silicon: the rings begin on a page */

/** The shared memory. Offsets in bytes are in the comments and in the asserts below. */
typedef struct atsb_shared {
    /* Written by the service once. Other values: the driver takes no notice of the memory. */
    _Atomic uint32_t magic;   /*  0 */
    _Atomic uint32_t version; /*  4 */
    _Atomic uint32_t size;    /*  8: sizeof(atsb_shared) */
    /* Written by the service. Another generation: channels, rate or time are others now. Odd
     * while they change. */
    _Atomic uint32_t generation; /* 12 */
    _Atomic uint32_t channels_out; /* 16: 1 to ATSB_MAX_CHANNELS, played by programs */
    _Atomic uint32_t rate;         /* 20: 48000 or 96000 */
    /* The clock of the device as a line, a seqlock (clock_seq odd while written): sample
     * anchor_sample begins at anchor_host (mach_absolute_time), one frame lasts
     * ticks_per_frame (the bits of a double). */
    _Atomic uint32_t clock_seq;       /* 24 */
    _Atomic uint32_t channels_in;     /* 28: as channels_out, recorded by programs */
    _Atomic uint64_t anchor_host;     /* 32 */
    _Atomic uint64_t anchor_sample;   /* 40 */
    _Atomic uint64_t ticks_per_frame; /* 48 */
    _Atomic uint64_t service_beat;    /* 56: mach_absolute_time, 10 times a second */
    _Atomic uint64_t in_until;        /* 64: `in` holds the samples before this one; 0: none */
    uint8_t reserved1[56];            /* 72: the driver's words get a cache line of their own */
    /* Written by the driver. */
    _Atomic uint32_t wanted_rate; /* 128: chosen in Audio MIDI Setup; the service sets it to 0 */
    _Atomic uint32_t running;     /* 132: IO runs */
    _Atomic uint64_t driver_beat; /* 136: mach_absolute_time, once a second */
    uint8_t reserved2[ATSB_HEADER_BYTES - 144];
    /* Channel c of the frame with sample time t is at (t % ATSB_RING) * channels + c, with the
     * channels of that direction: frames lie close together, so few channels touch little memory. */
    float out[ATSB_RING * ATSB_MAX_CHANNELS]; /* 16384: written by the driver */
    float in[ATSB_RING * ATSB_MAX_CHANNELS];  /* 4210688: written by the service */
} atsb_shared;

#define ATSB_SHARED_BYTES 8404992u

_Static_assert(sizeof(_Atomic uint32_t) == 4 && sizeof(_Atomic uint64_t) == 8, "atomics are plain words");
_Static_assert(offsetof(atsb_shared, magic) == 0, "offset");
_Static_assert(offsetof(atsb_shared, version) == 4, "offset");
_Static_assert(offsetof(atsb_shared, size) == 8, "offset");
_Static_assert(offsetof(atsb_shared, generation) == 12, "offset");
_Static_assert(offsetof(atsb_shared, channels_out) == 16, "offset");
_Static_assert(offsetof(atsb_shared, rate) == 20, "offset");
_Static_assert(offsetof(atsb_shared, clock_seq) == 24, "offset");
_Static_assert(offsetof(atsb_shared, channels_in) == 28, "offset");
_Static_assert(offsetof(atsb_shared, anchor_host) == 32, "offset");
_Static_assert(offsetof(atsb_shared, anchor_sample) == 40, "offset");
_Static_assert(offsetof(atsb_shared, ticks_per_frame) == 48, "offset");
_Static_assert(offsetof(atsb_shared, service_beat) == 56, "offset");
_Static_assert(offsetof(atsb_shared, in_until) == 64, "offset");
_Static_assert(offsetof(atsb_shared, wanted_rate) == 128, "offset");
_Static_assert(offsetof(atsb_shared, running) == 132, "offset");
_Static_assert(offsetof(atsb_shared, driver_beat) == 136, "offset");
_Static_assert(offsetof(atsb_shared, out) == 16384, "offset");
_Static_assert(offsetof(atsb_shared, in) == 4210688, "offset");
_Static_assert(sizeof(atsb_shared) == ATSB_SHARED_BYTES, "size");
_Static_assert((ATSB_RING & (ATSB_RING - 1)) == 0, "ring is a power of two");

/** The clock line as plain values, outside the shared memory. */
typedef struct atsb_line {
    uint64_t anchor_host;
    uint64_t anchor_sample;
    double ticks_per_frame;
} atsb_line;

/** True for a header that this version of the code may use. */
static inline bool atsb_header_ok(const atsb_shared *s)
{
    return atomic_load_explicit(&s->magic, memory_order_acquire) == ATSB_MAGIC &&
           atomic_load_explicit(&s->version, memory_order_relaxed) == ATSB_VERSION &&
           atomic_load_explicit(&s->size, memory_order_relaxed) == ATSB_SHARED_BYTES;
}

/** True for the channel counts and rates that exist. */
static inline bool atsb_format_ok(uint32_t channels_out, uint32_t channels_in, uint32_t rate)
{
    return channels_out >= 1 && channels_out <= ATSB_MAX_CHANNELS && channels_in >= 1 && channels_in <= ATSB_MAX_CHANNELS &&
           (rate == 48000 || rate == 96000);
}

/** True for a line that can be computed with. */
static inline bool atsb_line_ok(const atsb_line *l)
{
    return l->ticks_per_frame > 1.0 && l->ticks_per_frame < 1e9; /* also false for NaN */
}

/** Service: begin a change of channels, rate or time. The generation is odd until the end. */
static inline void atsb_generation_begin(atsb_shared *s)
{
    atomic_store_explicit(&s->generation, atomic_load_explicit(&s->generation, memory_order_relaxed) | 1u,
                          memory_order_release);
}

/** Service: end a change. The generation is a new even number. */
static inline void atsb_generation_end(atsb_shared *s)
{
    atomic_store_explicit(&s->generation, (atomic_load_explicit(&s->generation, memory_order_relaxed) | 1u) + 1u,
                          memory_order_release);
}

/** Service: publish the line. Readers never see half of it. */
static inline void atsb_clock_write(atsb_shared *s, const atsb_line *l)
{
    uint64_t bits;
    uint32_t seq = atomic_load_explicit(&s->clock_seq, memory_order_relaxed);
    memcpy(&bits, &l->ticks_per_frame, sizeof bits);
    atomic_store_explicit(&s->clock_seq, seq + 1u, memory_order_seq_cst);
    atomic_store_explicit(&s->anchor_host, l->anchor_host, memory_order_relaxed);
    atomic_store_explicit(&s->anchor_sample, l->anchor_sample, memory_order_relaxed);
    atomic_store_explicit(&s->ticks_per_frame, bits, memory_order_relaxed);
    atomic_store_explicit(&s->clock_seq, seq + 2u, memory_order_seq_cst);
}

/** Read the line. False if it was being written at each of a few tries, or is not usable: the
 *  caller goes on with the line it has. Never waits, so it may run in the IO thread. */
static inline bool atsb_clock_read(const atsb_shared *s, atsb_line *l)
{
    for (int tries = 0; tries < 4; tries++) {
        uint32_t seq = atomic_load_explicit(&s->clock_seq, memory_order_seq_cst);
        if (seq & 1u)
            continue;
        uint64_t host = atomic_load_explicit(&s->anchor_host, memory_order_relaxed);
        uint64_t sample = atomic_load_explicit(&s->anchor_sample, memory_order_relaxed);
        uint64_t bits = atomic_load_explicit(&s->ticks_per_frame, memory_order_relaxed);
        if (atomic_load_explicit(&s->clock_seq, memory_order_seq_cst) != seq)
            continue;
        l->anchor_host = host;
        l->anchor_sample = sample;
        memcpy(&l->ticks_per_frame, &bits, sizeof bits);
        return atsb_line_ok(l);
    }
    return false;
}

/** The sample time at host time `host`, counted from sample `base`. Counting from a near base
 *  keeps the numbers small, so a double holds them exactly enough after days of running. */
static inline double atsb_line_samples_since(const atsb_line *l, uint64_t base, uint64_t host)
{
    return (double)(int64_t)(host - l->anchor_host) / l->ticks_per_frame + (double)(int64_t)(l->anchor_sample - base);
}

/** The host time at which sample `sample` begins, rounded down to a tick: never after it. */
static inline uint64_t atsb_line_host_of(const atsb_line *l, uint64_t sample)
{
    return l->anchor_host + (uint64_t)(int64_t)floor((double)(int64_t)(sample - l->anchor_sample) * l->ticks_per_frame);
}

/** The place of sample time `t` in a ring. */
static inline uint32_t atsb_ring_index(uint64_t t)
{
    return (uint32_t)(t & (ATSB_RING - 1u));
}

#endif
