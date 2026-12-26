/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * A service in the process of the test host. It makes and hands over the memory with the real
 * service_side.c, over real XPC, and keeps the header, the beat and the line as the contract
 * says. Its samples are a pattern that names sample time and channel.
 */
#include <math.h>
#include <sys/mman.h>

#include "host.h"

fake_service service;

float out_pattern(uint64_t sample, uint32_t channel)
{
    return (float)((sample * ATSB_MAX_CHANNELS + channel) % 1000003u + 1u);
}

float in_pattern(uint64_t sample, uint32_t channel)
{
    return -out_pattern(sample, channel);
}

void service_beat(void)
{
    atomic_store(&service.memory->service_beat, mach_absolute_time());
}

/* Channels, rate and a line that begins now, at a sample number that is not small. */
static void publish(uint32_t out, uint32_t in, uint32_t rate, uint64_t first_sample)
{
    atsb_shared *s = service.memory;
    service.out = out;
    service.in = in;
    service.rate = rate;
    service.nominal_ticks = (double)ticks_per_second / rate;
    service.line = (atsb_line){mach_absolute_time(), first_sample, service.nominal_ticks};
    atsb_generation_begin(s);
    atomic_store(&s->channels_out, out);
    atomic_store(&s->channels_in, in);
    atomic_store(&s->in_until, 0);
    atomic_store(&s->rate, rate);
    atsb_clock_write(s, &service.line);
    service_beat();
    atsb_generation_end(s);
}

bool service_in_force(void)
{
    return device_channels(ATSB_STREAM_OUT) == service.out && device_channels(ATSB_STREAM_IN) == service.in && device_rate() == service.rate;
}

void service_start(uint32_t out, uint32_t in, uint32_t rate)
{
    int before = host_performs();
    pthread_mutex_lock(&io_lock);
    service.memory = atsb_share_create();
    CHECK(service.memory && atsb_header_ok(service.memory) && atomic_load(&service.memory->generation) == 1, "share create");
    publish(out, in, rate, 5000000011ull);
    pthread_mutex_unlock(&io_lock);
    hook_endpoint(atsb_share_serve_test(service.memory));
    for (int i = 0; i < 2500 && host_performs() == before; i++) {
        hook_look();
        usleep(2000);
    }
    CHECK(host_performs() > before && service_in_force(), "the driver took the memory of the service: %u out, %u in at %u Hz", out, in, rate);
}

void service_stop(void)
{
    atsb_share_stop_test();
    hook_endpoint(NULL);
    munmap(service.memory, ATSB_SHARED_BYTES); /* the driver's own mapping must stay good */
    service.memory = NULL;
}

void service_reline(double ppm)
{
    atsb_line *l = &service.line;
    uint64_t sample = l->anchor_sample + (uint64_t)ceil(atsb_line_samples_since(l, l->anchor_sample, mach_absolute_time()));
    *l = (atsb_line){atsb_line_host_of(l, sample), sample, service.nominal_ticks * (1.0 + ppm * 1e-6)};
    atsb_clock_write(service.memory, l);
}

void service_change(uint32_t out, uint32_t in, uint32_t rate)
{
    publish(out, in, rate, service.line.anchor_sample + 777777777ull);
}

uint64_t service_base(Float64 zero_sample, UInt64 zero_host)
{
    const atsb_line *l = &service.line;
    return l->anchor_sample + (uint64_t)llround(atsb_line_samples_since(l, l->anchor_sample, zero_host)) - (uint64_t)zero_sample;
}
