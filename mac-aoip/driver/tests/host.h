/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * What the files of the test host share: the loaded driver, the stand-in for Core Audio's
 * host, the service in the same process, and the checks.
 */
#ifndef ATSB_TEST_HOST_H
#define ATSB_TEST_HOST_H

#include <CoreAudio/AudioServerPlugIn.h>
#include <mach/mach_time.h>
#include <pthread.h>
#include <stdio.h>
#include <unistd.h>
#include <xpc/xpc.h>

#include "../driver.h" /* object numbers, names and the chosen numbers; no code of the driver */
#include "../service_side.h"

/* host.c */
extern AudioServerPlugInDriverRef driver;
#define DRIVER (*driver)
extern int failures;
extern uint64_t ticks_per_second;
extern void (*hook_endpoint)(xpc_endpoint_t); /* NULL in a release build of the driver */
extern void (*hook_look)(void);
/** Held by the stand-in host while it stops IO, performs a change and starts IO again, and by
 *  whoever plays the IO thread during each cycle: as Core Audio never does both at once. */
extern pthread_mutex_t io_lock;
extern bool io_started;              /* the host has IO running; under io_lock */
extern int lose_requests;           /* the host forgets so many requests for a change, as Core Audio does before a device is active; under io_lock */
extern int performs;                 /* configuration changes performed; under io_lock */
void host_start_io(void);
void host_stop_io(void);
int host_performs(void);
/** Wait until the stand-in host has performed more than `before` changes; false after 5 s. */
bool host_wait_perform(int before);

#define CHECK(condition, ...)                                 \
    do {                                                      \
        if (!(condition)) {                                   \
            failures++;                                       \
            if (failures <= 20) {                             \
                fprintf(stderr, "FAIL %s:%d: ", __FILE__, __LINE__); \
                fprintf(stderr, __VA_ARGS__);                 \
                fprintf(stderr, "\n");                        \
            }                                                 \
        }                                                     \
    } while (0)

/** Read a property of fixed size; false on an error or another size. */
bool get(AudioObjectID object, AudioObjectPropertySelector selector, AudioObjectPropertyScope scope, void *value, UInt32 bytes);
uint32_t device_rate(void);
/** Channels of a stream. */
uint32_t device_channels(AudioObjectID stream);

/* service.c: the service in this process, with the real service_side.c */
typedef struct fake_service {
    atsb_shared *memory; /* NULL: the service is dead */
    atsb_line line;
    double nominal_ticks; /* ticks of a frame at exactly the rate */
    uint32_t out, in, rate; /* channels of each direction */
} fake_service;
extern fake_service service;
/** Start a service with this format and wait until the driver has taken its memory. */
void service_start(uint32_t out, uint32_t in, uint32_t rate);
/** The service dies: its connections end and its own mapping of the memory goes. */
void service_stop(void);
void service_beat(void);
/** Renew the line at now, with a slope that is `ppm` parts in 10^6 off the nominal one. */
void service_reline(double ppm);
/** Another generation: new channels and rate, and a line with other sample numbers. */
void service_change(uint32_t out, uint32_t in, uint32_t rate);
/** The format of the service is the one that the device shows. */
bool service_in_force(void);
/** The sample of the service's line that is sample time 0 of Core Audio, from a zero time stamp. */
uint64_t service_base(Float64 zero_sample, UInt64 zero_host);
float out_pattern(uint64_t sample, uint32_t channel);
float in_pattern(uint64_t sample, uint32_t channel);

/* cycle.c: one IO cycle with every sample checked */
OSStatus do_io(UInt32 operation, int64_t sample_time, UInt32 frames, float *buffer);
/** Write `frames` at `sample_time`, check them in the out ring and take them as the service
 *  does; fill the in ring, read it, check. */
void exact_cycle(uint64_t base, int64_t sample_time, UInt32 frames, float *buffer);
/** A cycle while the service is away: the input must be silence. */
void silent_cycle(int64_t sample_time, UInt32 frames, float *buffer);

/* The tests */
void test_walk(void);            /* walk.c */
void test_own_clock(void);       /* io.c */
void test_exact(void);
void test_zero_time_stamps(void);
void test_line_in_the_making(void);
void test_beat(void);
void test_wanted_rate(void);
void test_speed(bool assert_fast);
void test_live(void);            /* live.c */

#endif
