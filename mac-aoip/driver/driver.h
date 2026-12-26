/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * What the files of the driver share: the objects it shows to Core Audio, the numbers chosen
 * for time and latency, its one state, and the calls from one file into another.
 */
#ifndef ATSB_DRIVER_H
#define ATSB_DRIVER_H

#include <CoreAudio/AudioServerPlugIn.h>

#include "shared.h"

/* Texts and identifiers of the device (interfaces.md). */
#define ATSB_DEVICE_NAME "ATSB VSC"
#define ATSB_MAKER "ATSB"
#define ATSB_DEVICE_UID "com.riegergeri.atsb.aoip.device"
#define ATSB_MODEL_UID "com.riegergeri.atsb.aoip.model"

/** The objects of the driver. The plug-in itself is kAudioObjectPlugInObject (1). */
enum { ATSB_DEVICE = 2, ATSB_STREAM_IN = 3, ATSB_STREAM_OUT = 4 };

/* Numbers, all in one place. To be confirmed inside Core Audio (README.md).
 * Zero time stamps: every 12000 frames, 250 ms at 48000 Hz and 125 ms at 96000 Hz. Apple's
 * header allows no less than 10923; near that floor each one carries a fresh slope of the line.
 * They are computed from the line, not measured, so the host is told to use them as they are
 * (clock algorithm "raw"). Latency: the driver adds none, frame t is in the memory at time t; what the
 * service and the network add is not known here. Output safety: 1 ms between the end of a
 * write and the service taking the frame, for the error of the line. Input safety: the service
 * may write up to 2 ms late (interfaces.md), so 3 ms. */
#define ATSB_ZERO_PERIOD 12000u
#define ATSB_LATENCY_FRAMES 0u
#define ATSB_OUT_SAFETY(rate) ((rate) / 1000u)
#define ATSB_IN_SAFETY(rate) (3u * (rate) / 1000u)
#define ATSB_AWAY_SECONDS 1u /* a beat older than this: the service is away */

/** What a configuration change asks for, as inChangeAction: this value, or a rate in Hz for a
 *  change of the rate while the service is away. */
#define ATSB_CHANGE_ADOPT 1u

/** The one state of the driver. Everything the IO thread reads is an atomic word. */
typedef struct atsb_driver {
    AudioServerPlugInHostRef host;
    uint64_t ticks_per_second; /* of mach_absolute_time */
    /* The configuration in force. Changed only in PerformDeviceConfigurationChange. */
    _Atomic(atsb_shared *) io;   /* the memory the IO thread uses; NULL: none */
    _Atomic uint32_t generation; /* of `io` when it was taken */
    _Atomic uint32_t channels_out, channels_in;
    _Atomic uint32_t rate;
    _Atomic bool lost; /* the connection to the service of `io` broke */
    /* The time line: the last line seen, and how the sample time of Core Audio lies on it. */
    _Atomic uint64_t line_host, line_sample, line_ticks_bits;
    _Atomic uint64_t base;      /* the sample of the line that is sample time 0 of Core Audio */
    _Atomic int64_t zero_count; /* the last zero time stamp given: its number, */
    _Atomic uint64_t zero_host; /* and its host time */
    _Atomic uint64_t seed;
    _Atomic uint32_t starts; /* StartIO minus StopIO */
} atsb_driver;

extern atsb_driver atsb;

/* io.c */
/** The shared memory if the service behind it is alive at host time `now`, else NULL. */
atsb_shared *atsb_live(uint64_t now);
/** Forget the last line: the next time line begins on the memory's line or a clock of our own. */
void atsb_line_forget(void);
/** Begin the time line anew at host time `now`, with sample time 0. Only while IO is stopped. */
void atsb_timeline_reset(uint64_t now);
OSStatus atsb_start_io(AudioServerPlugInDriverRef, AudioObjectID device, UInt32 client);
OSStatus atsb_stop_io(AudioServerPlugInDriverRef, AudioObjectID device, UInt32 client);
OSStatus atsb_get_zero_time_stamp(AudioServerPlugInDriverRef, AudioObjectID device, UInt32 client, Float64 *sample,
                                  UInt64 *host, UInt64 *seed);
OSStatus atsb_will_do_io_operation(AudioServerPlugInDriverRef, AudioObjectID device, UInt32 client, UInt32 operation,
                                   Boolean *will, Boolean *in_place);
OSStatus atsb_do_io_operation(AudioServerPlugInDriverRef, AudioObjectID device, AudioObjectID stream, UInt32 client,
                              UInt32 operation, UInt32 frames, const AudioServerPlugInIOCycleInfo *cycle, void *main_buffer,
                              void *secondary_buffer);

/* connection.c */
/** Begin to look for the service, once a second, on a queue of its own. */
void atsb_connection_start(void);
/** A rate was chosen in Audio MIDI Setup or by a program: hand it to the service, or change
 *  it here if the service is away. */
OSStatus atsb_set_rate(Float64 rate);
/** PerformDeviceConfigurationChange: IO is stopped, take the new configuration. */
OSStatus atsb_perform_change(UInt64 action);
/** AbortDeviceConfigurationChange: the host will not perform what was asked. */
void atsb_abort_change(void);

/* properties.c */
/** What a property is asked with. */
typedef struct atsb_query {
    AudioObjectID object;
    const AudioObjectPropertyAddress *address;
    UInt32 qualifier_bytes;
    const void *qualifier;
} atsb_query;

/** No value of a property is longer than this: the longest is the layout of ATSB_MAX_CHANNELS channels. */
#define ATSB_VALUE_BYTES 2048u

/** One property of one kind of object: how to read it, and what a caller may do with it. */
typedef struct atsb_property {
    AudioObjectID object; /* ATSB_STREAM_IN stands for both streams */
    AudioObjectPropertySelector selector;
    /** Writes the whole value to `out` (ATSB_VALUE_BYTES, aligned) and returns its bytes. */
    UInt32 (*get)(const atsb_query *q, void *out);
    UInt8 list;     /* 0, or the bytes of one item of a list that a short buffer may cut */
    UInt8 cf;       /* the value is a CF object, retained for the caller */
    UInt8 settable; /* handled in atsb_property_set */
} atsb_property;

/** The property of an object, or NULL and the error to give: bad object or unknown property. */
const atsb_property *atsb_property_find(AudioObjectID object, const AudioObjectPropertyAddress *address, OSStatus *error);
/** Set a settable property of an object. Only the rate can change, through atsb_set_rate. */
OSStatus atsb_property_set(const atsb_property *p, AudioObjectID object, UInt32 bytes, const void *data);

#endif
