/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * One IO cycle as Core Audio runs it, with every sample checked against the shared rings.
 */
#include "host.h"

OSStatus do_io(UInt32 operation, int64_t sample_time, UInt32 frames, float *buffer)
{
    AudioServerPlugInIOCycleInfo cycle = {0};
    cycle.mCurrentTime.mHostTime = mach_absolute_time();
    cycle.mInputTime.mSampleTime = (Float64)sample_time;
    cycle.mOutputTime.mSampleTime = (Float64)sample_time;
    AudioObjectID stream = operation == kAudioServerPlugInIOOperationReadInput ? ATSB_STREAM_IN : ATSB_STREAM_OUT;
    return DRIVER->DoIOOperation(driver, ATSB_DEVICE, stream, 0, operation, frames, &cycle, buffer, NULL);
}

/* The place of a frame in a ring of `channels`. */
static float *place(float *ring, uint64_t sample, uint32_t channels)
{
    return ring + (size_t)atsb_ring_index(sample) * channels;
}

void exact_cycle(uint64_t base, int64_t sample_time, UInt32 frames, float *buffer)
{
    atsb_shared *s = service.memory;
    uint64_t first = base + (uint64_t)sample_time;
    int wrong = 0;
    service_beat();

    for (UInt32 f = 0; f < frames; f++)
        for (uint32_t c = 0; c < service.out; c++)
            buffer[f * service.out + c] = out_pattern(first + f, c);
    CHECK(do_io(kAudioServerPlugInIOOperationWriteMix, sample_time, frames, buffer) == noErr, "WriteMix");
    for (UInt32 f = 0; f < frames; f++) {
        float *frame = place(s->out, first + f, service.out);
        for (uint32_t c = 0; c < service.out; c++) {
            wrong += frame[c] != out_pattern(first + f, c);
            frame[c] = 0.0f; /* taken: the service sets it to 0 */
        }
    }
    CHECK(wrong == 0, "out: %d wrong samples of %u frames at %lld, %u channels", wrong, frames, (long long)sample_time, service.out);

    /* All is there, then only the first third of it: what is not there yet must be silence. */
    for (UInt32 f = 0; f < frames; f++)
        for (uint32_t c = 0; c < service.in; c++)
            place(s->in, first + f, service.in)[c] = in_pattern(first + f, c);
    for (int part = 0; part < 2; part++) {
        UInt32 there = part ? frames / 3 : frames;
        wrong = 0;
        atomic_store(&s->in_until, first + there);
        for (UInt32 i = 0; i < frames * service.in; i++)
            buffer[i] = 12345.0f;
        CHECK(do_io(kAudioServerPlugInIOOperationReadInput, sample_time, frames, buffer) == noErr, "ReadInput");
        for (UInt32 f = 0; f < frames; f++)
            for (uint32_t c = 0; c < service.in; c++)
                wrong += buffer[f * service.in + c] != (f < there ? in_pattern(first + f, c) : 0.0f);
        CHECK(wrong == 0, "in: %d wrong samples of %u frames at %lld, %u channels, %u there", wrong, frames, (long long)sample_time, service.in, there);
    }
}

void silent_cycle(int64_t sample_time, UInt32 frames, float *buffer)
{
    uint32_t out = device_channels(ATSB_STREAM_OUT), in = device_channels(ATSB_STREAM_IN);
    int loud = 0;
    for (UInt32 i = 0; i < frames * (out > in ? out : in); i++)
        buffer[i] = 1.0f;
    CHECK(do_io(kAudioServerPlugInIOOperationWriteMix, sample_time, frames, buffer) == noErr, "WriteMix, service away");
    CHECK(do_io(kAudioServerPlugInIOOperationReadInput, sample_time, frames, buffer) == noErr, "ReadInput, service away");
    for (UInt32 i = 0; i < frames * in; i++)
        loud += buffer[i] != 0.0f;
    CHECK(loud == 0, "service away: %d input samples are not silence", loud);
}
