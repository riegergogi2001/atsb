/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * IO tests with an IO thread that never stops, as in Core Audio: while it runs, the service
 * begins another generation, dies, and comes back as a new one with a new memory. Every cycle
 * is checked: exact samples while the service is there, silence while it is not, and zero time
 * stamps that never go backwards.
 */
#include <stdlib.h>
#include <sys/mman.h>

#include "host.h"

/* All under io_lock. */
static bool stop;
static bool awaiting; /* the service changed, died or came back, and the host has not performed the change yet: silence */
static int seen_performs;
static int exact_cycles, silent_cycles;

static void *io_thread(void *unused)
{
    float *buffer = malloc(512 * ATSB_MAX_CHANNELS * sizeof(float));
    Float64 sample, last_sample = 0;
    UInt64 host, last_host = 0, seed, last_seed = 0;
    uint64_t base = 0;
    int64_t time = 0;
    bool exact = false;
    (void)unused;
    for (;;) {
        pthread_mutex_lock(&io_lock);
        if (stop) {
            pthread_mutex_unlock(&io_lock);
            break;
        }
        CHECK(DRIVER->GetZeroTimeStamp(driver, ATSB_DEVICE, 0, &sample, &host, &seed) == noErr, "GetZeroTimeStamp");
        if (seed != last_seed) { /* the host started IO anew */
            CHECK(sample == 0, "a new time line begins at sample time 0");
            time = 0;
        } else {
            CHECK(sample >= last_sample && host >= last_host, "a zero time stamp went backwards");
        }
        last_sample = sample, last_host = host, last_seed = seed;
        if (performs != seen_performs) { /* a change was performed: see what is in force now */
            seen_performs = performs;
            awaiting = false;
            exact = service.memory && service_in_force();
            if (exact)
                base = service_base(sample, host);
        }
        if (exact && !awaiting) {
            if (exact_cycles % 20 == 0)
                service_reline(exact_cycles % 40 ? 100.0 : -100.0);
            exact_cycle(base, time, 512, buffer);
            exact_cycles++;
        } else {
            silent_cycle(time, 512, buffer);
            silent_cycles++;
        }
        time += 512;
        pthread_mutex_unlock(&io_lock);
        usleep(300);
    }
    free(buffer);
    return NULL;
}

/* Wait until the IO thread has run `more` cycles of one kind; false after 10 s. */
static bool cycles(const int *counter, int more)
{
    pthread_mutex_lock(&io_lock);
    int target = *counter + more;
    pthread_mutex_unlock(&io_lock);
    for (int i = 0; i < 5000; i++) {
        pthread_mutex_lock(&io_lock);
        bool reached = *counter >= target;
        pthread_mutex_unlock(&io_lock);
        if (reached)
            return true;
        usleep(2000);
    }
    return false;
}

void test_live(void)
{
    int before = failures;
    pthread_t thread;
    float probe[512 * ATSB_MAX_CHANNELS];

    service_start(4, 4, 96000);
    pthread_mutex_lock(&io_lock);
    seen_performs = performs - 1; /* the IO thread looks at what is in force in its first cycle */
    pthread_mutex_unlock(&io_lock);
    host_start_io();
    pthread_create(&thread, NULL, io_thread, NULL);
    CHECK(cycles(&exact_cycles, 100), "exact cycles with the service there");

    /* Another generation while IO runs: silence at once, the new format after the host's change. */
    pthread_mutex_lock(&io_lock);
    service_change(16, 48, 48000);
    awaiting = true;
    int performed = performs;
    pthread_mutex_unlock(&io_lock);
    CHECK(cycles(&silent_cycles, 20), "silent cycles while the generation is not the driver's");
    hook_look();
    CHECK(host_wait_perform(performed) && service_in_force(), "the new generation is in force");
    CHECK(cycles(&exact_cycles, 100), "exact cycles in the new generation");
    printf("live: generation change while IO runs: ok so far, %d exact and %d silent cycles\n", exact_cycles, silent_cycles);

    /* The service dies. The driver keeps its mapping; the input goes silent as soon as XPC
     * tells it, which is waited for here with the IO thread held. */
    pthread_mutex_lock(&io_lock);
    awaiting = true;
    service_stop();
    uint64_t died = mach_absolute_time();
    bool silent = false;
    for (int i = 0; i < 2000 && !silent; i++) {
        usleep(500);
        probe[0] = 1.0f;
        do_io(kAudioServerPlugInIOOperationReadInput, 0, 512, probe);
        silent = probe[0] == 0.0f;
    }
    double silent_ms = (double)(mach_absolute_time() - died) * 1e3 / (double)ticks_per_second;
    CHECK(silent, "the input is silent within a second of the death of the service");
    pthread_mutex_unlock(&io_lock);
    CHECK(cycles(&silent_cycles, 200), "silent cycles on the old memory, service dead");
    printf("live: service died: input silent after %.1f ms, IO went on\n", silent_ms);

    /* It comes back as a new process would: new memory, other format. No hook: the driver's
     * own look, once a second, must find it. */
    performed = host_performs();
    pthread_mutex_lock(&io_lock);
    service.memory = atsb_share_create();
    pthread_mutex_unlock(&io_lock);
    CHECK(service.memory != NULL, "share create");
    xpc_endpoint_t endpoint = atsb_share_serve_test(service.memory);
    pthread_mutex_lock(&io_lock);
    service_change(2, 2, 96000);
    pthread_mutex_unlock(&io_lock);
    uint64_t back = mach_absolute_time();
    hook_endpoint(endpoint);
    CHECK(host_wait_perform(performed) && service_in_force(), "the new service is in force");
    double back_ms = (double)(mach_absolute_time() - back) * 1e3 / (double)ticks_per_second;
    CHECK(cycles(&exact_cycles, 100), "exact cycles with the new service");
    CHECK(atomic_load(&service.memory->running) == 1, "running is 1 in the new memory");

    pthread_mutex_lock(&io_lock);
    stop = true;
    pthread_mutex_unlock(&io_lock);
    pthread_join(thread, NULL);
    host_stop_io();
    service_stop();
    printf("live: service came back after %.0f ms; %d exact and %d silent cycles: %s\n", back_ms, exact_cycles, silent_cycles,
           failures == before ? "ok" : "FAILED");
}
