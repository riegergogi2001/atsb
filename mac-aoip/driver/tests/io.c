/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * IO tests from one thread: the driver alone on a clock of its own, every sample out and in
 * for each format, the zero time stamps while the slope of the line changes, a rate chosen in
 * Audio MIDI Setup, and the time that one IO operation takes.
 */
#include <math.h>
#include <stdlib.h>

#include <unistd.h>

#include "host.h"

static OSStatus set_rate(Float64 rate)
{
    AudioObjectPropertyAddress a = {kAudioDevicePropertyNominalSampleRate, kAudioObjectPropertyScopeGlobal, 0};
    return DRIVER->SetPropertyData(driver, ATSB_DEVICE, 0, &a, 0, NULL, sizeof rate, &rate);
}

static void zero(Float64 *sample, UInt64 *host, UInt64 *seed)
{
    CHECK(DRIVER->GetZeroTimeStamp(driver, ATSB_DEVICE, 0, sample, host, seed) == noErr, "GetZeroTimeStamp");
}

/* Zero time stamps for `seconds`: they must step by one period, on a line of `ticks` a frame. */
static int own_clock_runs(double seconds, double ticks)
{
    Float64 sample, last_sample;
    UInt64 host, last_host, seed, last_seed, end = mach_absolute_time() + (UInt64)(seconds * (double)ticks_per_second);
    int stamps = 0;
    zero(&last_sample, &last_host, &last_seed);
    CHECK(last_sample == 0, "the time line begins at sample time 0");
    while (mach_absolute_time() < end) {
        usleep(1000);
        zero(&sample, &host, &seed);
        CHECK(seed == last_seed && host <= mach_absolute_time(), "seed and host time");
        if (sample != last_sample) {
            double step = (double)(host - last_host);
            CHECK(sample == last_sample + ATSB_ZERO_PERIOD && fabs(step - ATSB_ZERO_PERIOD * ticks) <= 1.0,
                  "own clock: step of %.0f frames in %.0f ticks", sample - last_sample, step);
            stamps++;
        }
        last_sample = sample;
        last_host = host;
    }
    return stamps;
}

void test_own_clock(void)
{
    int before = failures;
    float buffer[2 * 512];
    Boolean will = false, in_place = false;
    CHECK(device_rate() == 48000 && device_channels(ATSB_STREAM_OUT) == 2 && device_channels(ATSB_STREAM_IN) == 2, "alone: 2 channels each way at 48000 Hz");
    CHECK(DRIVER->StopIO(driver, ATSB_DEVICE, 0) != noErr, "StopIO without StartIO is an error");
    CHECK(DRIVER->StartIO(driver, 77, 0) != noErr, "StartIO of another device is an error");
    CHECK(DRIVER->WillDoIOOperation(driver, ATSB_DEVICE, 0, kAudioServerPlugInIOOperationWriteMix, &will, &in_place) == noErr && will && in_place,
          "does WriteMix");
    CHECK(DRIVER->WillDoIOOperation(driver, ATSB_DEVICE, 0, kAudioServerPlugInIOOperationReadInput, &will, &in_place) == noErr && will, "does ReadInput");
    CHECK(DRIVER->WillDoIOOperation(driver, ATSB_DEVICE, 0, kAudioServerPlugInIOOperationMixOutput, &will, &in_place) == noErr && !will,
          "does nothing else");

    host_start_io();
    UInt32 running = 0;
    CHECK(get(ATSB_DEVICE, kAudioDevicePropertyDeviceIsRunning, kAudioObjectPropertyScopeGlobal, &running, 4) && running == 1, "is running");
    silent_cycle(0, 512, buffer);
    silent_cycle(-512, 512, buffer);
    int stamps = own_clock_runs(0.6, (double)ticks_per_second / 48000);
    CHECK(stamps >= 2, "own clock at 48000 Hz: %d zero time stamps in 0.6 s", stamps);

    /* A rate chosen while no service is there is taken by the driver itself, through the host. */
    int performed = host_performs();
    CHECK(set_rate(44100) != noErr, "44100 Hz is refused");
    CHECK(set_rate(48000) == noErr && host_performs() == performed, "the rate in force again: nothing happens");
    CHECK(set_rate(96000) == noErr && host_wait_perform(performed) && device_rate() == 96000, "96000 Hz without the service");
    stamps = own_clock_runs(0.3, (double)ticks_per_second / 96000);
    CHECK(stamps >= 2, "own clock at 96000 Hz: %d zero time stamps in 0.3 s", stamps);
    performed = host_performs();
    CHECK(set_rate(48000) == noErr && host_wait_perform(performed) && device_rate() == 48000, "back to 48000 Hz");
    host_stop_io();
    CHECK(get(ATSB_DEVICE, kAudioDevicePropertyDeviceIsRunning, kAudioObjectPropertyScopeGlobal, &running, 4) && running == 0, "stopped");
    printf("own clock, no service: silence in, zero time stamps at 48000 and 96000 Hz: %s\n", failures == before ? "ok" : "FAILED");
}

static void exact_format(uint32_t out, uint32_t in, uint32_t rate, float *buffer)
{
    static const UInt32 sizes[] = {512, 480, 37, 1024, ATSB_RING, 1, 4096};
    int before = failures;
    Float64 sample;
    UInt64 host, seed;
    int64_t time = 0;
    service_start(out, in, rate);
    atsb_shared *s = service.memory;
    CHECK(atomic_load(&s->running) == 0, "running is 0 before StartIO");
    host_start_io();
    CHECK(atomic_load(&s->running) == 1, "running is 1 after StartIO");
    zero(&sample, &host, &seed);
    uint64_t base = service_base(sample, host);
    exact_cycle(base, -1000, 512, buffer); /* Core Audio may ask for input from before the start */
    for (int cycle = 0; cycle < 70; cycle++) { /* 5 times around the ring */
        UInt32 frames = sizes[cycle % 7];
        exact_cycle(base, time, frames, buffer);
        time += frames;
    }
    /* The beat stops for more than a second: silence in, nothing written out. Then it is back. */
    atomic_store(&s->service_beat, mach_absolute_time() - 2 * ticks_per_second);
    silent_cycle(time, 512, buffer);
    int written = 0;
    for (uint32_t i = 0; i < ATSB_RING * out; i++)
        written += s->out[i] != 0.0f;
    CHECK(written == 0, "service away: %d samples were written to the out ring", written);
    exact_cycle(base, time, 512, buffer);
    /* More frames than the ring holds cannot be a cycle: silence, and nothing breaks. */
    for (UInt32 i = 0; i < (ATSB_RING + 1) * in; i++)
        buffer[i] = 1.0f;
    CHECK(do_io(kAudioServerPlugInIOOperationReadInput, time, ATSB_RING + 1, buffer) == noErr && buffer[0] == 0.0f &&
              buffer[(ATSB_RING + 1) * in - 1] == 0.0f,
          "a cycle longer than the ring");
    host_stop_io();
    CHECK(atomic_load(&s->running) == 0, "running is 0 after StopIO");
    service_stop();
    printf("exact: %2u out and %2u in at %u Hz, ring wrapped: %s\n", out, in, rate, failures == before ? "ok" : "FAILED");
}

void test_exact(void)
{
    float *buffer = malloc((ATSB_RING + 1) * ATSB_MAX_CHANNELS * sizeof(float));
    static const uint32_t formats[][3] = {{2, 2, 48000}, {1, 3, 48000}, {16, 16, 48000}, {4, 32, 96000}, {33, 2, 96000}, {64, 64, 96000}};
    for (int i = 0; i < 6; i++)
        exact_format(formats[i][0], formats[i][1], formats[i][2], buffer);
    free(buffer);
}

void test_zero_time_stamps(void)
{
    int before = failures, stamps = 0, relines = 0;
    Float64 sample, last_sample;
    UInt64 host, last_host, seed, last_seed;
    service_start(4, 4, 96000);
    host_start_io();
    zero(&last_sample, &last_host, &last_seed);
    uint64_t base = service_base(last_sample, last_host);
    UInt64 end = mach_absolute_time() + (UInt64)(1.4 * (double)ticks_per_second);
    while (mach_absolute_time() < end) {
        /* As far off as the service goes, +-100 parts in 10^6, and 200 times as often: 2000 times a second. */
        service_reline(relines++ % 2 ? 100.0 : -100.0);
        service_beat();
        zero(&sample, &host, &seed);
        CHECK(seed == last_seed, "the seed stays within a generation");
        CHECK(sample >= last_sample && host >= last_host, "a zero time stamp went backwards: %.0f after %.0f", sample, last_sample);
        CHECK(host <= mach_absolute_time(), "a zero time stamp of the future");
        if (sample != last_sample) {
            double off = (double)(int64_t)(host - atsb_line_host_of(&service.line, base + (uint64_t)sample));
            CHECK(sample == last_sample + ATSB_ZERO_PERIOD && host > last_host, "one period on");
            CHECK(fabs(off) <= service.nominal_ticks, "a zero time stamp is %.0f ticks off the line", off);
            stamps++;
        } else {
            CHECK(host == last_host, "the same zero time stamp with another host time");
        }
        last_sample = sample;
        last_host = host;
        usleep(500);
    }
    CHECK(stamps >= 9, "%d zero time stamps in 1.4 s at 96000 Hz", stamps);
    host_stop_io();
    service_stop();
    printf("zero time stamps: %d given while the line got another slope %d times, none backwards: %s\n", stamps, relines,
           failures == before ? "ok" : "FAILED");
}

/* IO starts while the service writes its line: the time must be that of the service, not a clock of our own. */
static void *finish_line(void *unused)
{
    (void)unused;
    usleep(1500);
    atomic_fetch_add(&service.memory->clock_seq, 1);
    return NULL;
}

void test_line_in_the_making(void)
{
    int before = failures;
    Float64 sample;
    UInt64 host, seed;
    float buffer[4 * 512];
    pthread_t writer;
    service_start(4, 4, 48000);
    service_reline(0);
    atomic_fetch_add(&service.memory->clock_seq, 1); /* odd: half written */
    pthread_create(&writer, NULL, finish_line, NULL);
    host_start_io();
    pthread_join(writer, NULL);
    zero(&sample, &host, &seed);
    uint64_t base = service_base(sample, host);
    CHECK(base > 5000000000ull, "the time line lies on that of the service");
    exact_cycle(base, 0, 512, buffer);
    CHECK(own_clock_runs(0.6, (double)ticks_per_second / 48000) >= 2, "and it goes on");
    host_stop_io();
    service_stop();
    printf("line half written at the start of IO: %s\n", failures == before ? "ok" : "FAILED");
}

/* The driver says that it is there, but only in a memory that it uses. */
void test_beat(void)
{
    int before = failures;
    service_start(2, 2, 48000);
    atomic_store(&service.memory->driver_beat, 0);
    hook_look();
    uint64_t beat = atomic_load(&service.memory->driver_beat);
    CHECK(beat && mach_absolute_time() - beat < ticks_per_second, "a beat with every look");
    service_stop();
    printf("beat of the driver: %s\n", failures == before ? "ok" : "FAILED");
}

void test_wanted_rate(void)
{
    int before = failures;
    service_start(2, 2, 48000);
    CHECK(set_rate(96000) == noErr && atomic_load(&service.memory->wanted_rate) == 96000, "the rate chosen is handed to the service");
    CHECK(device_rate() == 48000, "and is not in force before the service says so");
    /* The service takes it, sets it back to 0 and begins another generation. */
    int performed = host_performs();
    atomic_store(&service.memory->wanted_rate, 0);
    service_change(2, 2, 96000);
    hook_look();
    CHECK(host_wait_perform(performed) && device_rate() == 96000, "the rate of the service is in force");
    /* Core Audio forgets a request that comes before the device is active, and says noErr. */
    performed = host_performs();
    pthread_mutex_lock(&io_lock);
    lose_requests = 1;
    pthread_mutex_unlock(&io_lock);
    service_change(4, 1, 48000);
    hook_look();
    for (int i = 0; i < 5 && host_performs() == performed; i++) {
        sleep(1);
        hook_look();
    }
    CHECK(host_performs() == performed + 1 && service_in_force(), "a request that was forgotten is made again, once");
    service_change(2, 2, 96000);
    hook_look();
    CHECK(host_wait_perform(performed + 1) && device_rate() == 96000, "and the next one as ever");
    AudioStreamBasicDescription format;
    AudioObjectPropertyAddress a = {kAudioStreamPropertyVirtualFormat, kAudioObjectPropertyScopeGlobal, 0};
    CHECK(get(ATSB_STREAM_OUT, a.mSelector, a.mScope, &format, sizeof format), "format");
    format.mSampleRate = 48000;
    CHECK(DRIVER->SetPropertyData(driver, ATSB_STREAM_OUT, 0, &a, 0, NULL, sizeof format, &format) == noErr &&
              atomic_load(&service.memory->wanted_rate) == 48000,
          "a stream format with the other rate asks for that rate");
    format.mChannelsPerFrame = 6;
    CHECK(DRIVER->SetPropertyData(driver, ATSB_STREAM_OUT, 0, &a, 0, NULL, sizeof format, &format) != noErr, "other channels are refused");
    service_stop();
    printf("wanted rate: to the service and back as another generation: %s\n", failures == before ? "ok" : "FAILED");
}

static int by_value(const void *a, const void *b)
{
    return (*(const uint64_t *)a > *(const uint64_t *)b) - (*(const uint64_t *)a < *(const uint64_t *)b);
}

void test_speed(bool assert_fast)
{
    enum { ROUNDS = 20000, FRAMES = 512 };
    static float buffer[FRAMES * ATSB_MAX_CHANNELS];
    static uint64_t took[2][ROUNDS];
    Float64 sample;
    UInt64 host, seed;
    service_start(ATSB_MAX_CHANNELS, ATSB_MAX_CHANNELS, 96000);
    host_start_io();
    AudioServerPlugInIOCycleInfo cycle = {0};
    for (int i = 0; i < ROUNDS; i++) {
        if (i % 100 == 0)
            service_beat();
        cycle.mCurrentTime.mHostTime = mach_absolute_time();
        cycle.mInputTime.mSampleTime = cycle.mOutputTime.mSampleTime = (Float64)i * FRAMES;
        for (int op = 0; op < 2; op++) {
            UInt32 operation = op ? kAudioServerPlugInIOOperationReadInput : kAudioServerPlugInIOOperationWriteMix;
            uint64_t begin = mach_absolute_time();
            DRIVER->DoIOOperation(driver, ATSB_DEVICE, op ? ATSB_STREAM_IN : ATSB_STREAM_OUT, 0, operation, FRAMES, &cycle, buffer, NULL);
            took[op][i] = mach_absolute_time() - begin;
        }
    }
    uint64_t begin = mach_absolute_time();
    for (int i = 0; i < ROUNDS; i++)
        zero(&sample, &host, &seed);
    double zero_ns = (double)(mach_absolute_time() - begin) * 1e9 / (double)ticks_per_second / ROUNDS;
    host_stop_io();
    service_stop();
    double ns = 1e9 / (double)ticks_per_second, median[2];
    for (int op = 0; op < 2; op++) {
        qsort(took[op], ROUNDS, sizeof(uint64_t), by_value);
        median[op] = (double)took[op][ROUNDS / 2] * ns;
        printf("speed: %s of 512 frames, 64 channels: median %.0f ns, 99.9 %% under %.0f ns, longest %.0f ns\n",
               op ? "ReadInput" : "WriteMix ", median[op], (double)took[op][ROUNDS - ROUNDS / 1000] * ns, (double)took[op][ROUNDS - 1] * ns);
    }
    printf("speed: GetZeroTimeStamp: %.0f ns on average\n", zero_ns);
    if (assert_fast) /* 512 frames at 96000 Hz last 5.3 ms; a copy of 128 KB that takes 0.1 ms would be a fault */
        CHECK(median[0] < 100000 && median[1] < 100000, "an IO operation is slow");
}
