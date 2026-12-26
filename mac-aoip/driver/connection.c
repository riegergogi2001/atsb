/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * The connection of the driver to the service: it looks for the Mach service once a second on
 * a queue of its own, maps the memory that the service hands over, and brings another
 * generation, another memory or another rate into force through a configuration change of the
 * host. Nothing here runs in the IO thread.
 *
 * A mapping is never taken away under the IO thread: a new one comes into force only in
 * PerformDeviceConfigurationChange, when the host has stopped IO, and the old one is unmapped
 * a second after that. The memory of a service that died stays mapped until then.
 */
#include <dispatch/dispatch.h>
#include <mach/mach_time.h>
#include <pthread.h>
#include <sys/mman.h>
#include <xpc/xpc.h>

#include "driver.h"

static dispatch_queue_t queue;       /* everything below runs on it, but for the three calls of the host */
static xpc_connection_t connection;  /* to the service, or NULL */
static bool asked;                   /* a request for the memory is on its way */
/* When the host was asked for a change that it has not performed yet (mach_absolute_time), or 0.
 * Core Audio says noErr to a request that comes before the device is active, and forgets it:
 * the memory arrives within 3 ms of the start, sooner than that. So it is asked again. */
static _Atomic uint64_t change_asked;
enum { ASK_AGAIN_SECONDS = 2 };
static pthread_mutex_t memory_lock = PTHREAD_MUTEX_INITIALIZER; /* guards `newest` and the change of atsb.io */
static atsb_shared *newest;          /* the memory of the service that answered last; may be atsb.io */
static bool broken;                  /* the connection that `newest` came over broke; same lock */

#ifdef ATSB_TEST
static xpc_endpoint_t test_endpoint; /* stands for the Mach service */
#endif

static void unmap(atsb_shared *s)
{
    munmap(s, ATSB_SHARED_BYTES);
}

/* Unmap a memory that was in force, once no IO cycle that began with it can still run. */
static void retire(atsb_shared *s)
{
    if (s)
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), queue, ^{ unmap(s); });
}

typedef struct format {
    uint32_t generation, channels_out, channels_in, rate;
} format;

/* The generation, channels and rate of a memory, if it is between two changes and usable. */
static bool read_format(atsb_shared *s, format *f)
{
    *f = (format){atomic_load(&s->generation), atomic_load(&s->channels_out), atomic_load(&s->channels_in), atomic_load(&s->rate)};
    return !(f->generation & 1u) && atomic_load(&s->generation) == f->generation && atsb_format_ok(f->channels_out, f->channels_in, f->rate);
}

/* Ask the host for a change if the newest memory is not what is in force. */
static void consider(void)
{
    format f;
    pthread_mutex_lock(&memory_lock);
    atsb_shared *s = newest;
    bool other = s && !broken && read_format(s, &f) &&
                 (s != atomic_load(&atsb.io) || f.generation != atomic_load(&atsb.generation));
    pthread_mutex_unlock(&memory_lock);
    uint64_t now = mach_absolute_time(), before = atomic_load(&change_asked);
    if (!other || (before && now - before < ASK_AGAIN_SECONDS * atsb.ticks_per_second))
        return;
    atomic_store(&change_asked, now);
    if (atsb.host->RequestDeviceConfigurationChange(atsb.host, ATSB_DEVICE, ATSB_CHANGE_ADOPT, NULL) != noErr)
        atomic_store(&change_asked, 0);
}

static void take_reply(xpc_object_t reply)
{
    asked = false;
    if (xpc_get_type(reply) != XPC_TYPE_DICTIONARY)
        return;
    xpc_object_t memory = xpc_dictionary_get_value(reply, "memory");
    void *region = NULL;
    size_t bytes = memory && xpc_get_type(memory) == XPC_TYPE_SHMEM ? xpc_shmem_map(memory, &region) : 0;
    if (!region)
        return;
    if (bytes != ATSB_SHARED_BYTES || !atsb_header_ok(region)) { /* another version: no notice is taken of it */
        munmap(region, bytes);
        return;
    }
    pthread_mutex_lock(&memory_lock);
    atsb_shared *old = newest;
    newest = region;
    broken = false;
    if (old && old != atomic_load(&atsb.io))
        unmap(old);
    pthread_mutex_unlock(&memory_lock);
    consider();
}

static void open_connection(void)
{
#ifdef ATSB_TEST
    if (!test_endpoint)
        return;
    xpc_connection_t c = xpc_connection_create_from_endpoint(test_endpoint);
#else
    xpc_connection_t c = xpc_connection_create_mach_service(ATSB_MACH_SERVICE, queue, 0);
#endif
    xpc_connection_set_target_queue(c, queue);
    xpc_connection_set_event_handler(c, ^(xpc_object_t event) {
        if (xpc_get_type(event) != XPC_TYPE_ERROR)
            return;
        /* The service went away. Its memory stays mapped, the IO thread goes silent at once,
         * and the next look asks whoever answers to the name then. */
        if (c == connection) {
            asked = false;
            pthread_mutex_lock(&memory_lock);
            broken = true;
            if (newest && newest == atomic_load(&atsb.io))
                atomic_store(&atsb.lost, true);
            pthread_mutex_unlock(&memory_lock);
        }
        if (event == XPC_ERROR_CONNECTION_INVALID) {
            if (c == connection)
                connection = NULL;
            xpc_release(c);
        }
    });
    xpc_connection_resume(c);
    connection = c;
}

/* Once a second. With a service that is there and unchanged it loads a few words and returns. */
static void look(void)
{
    if (!connection)
        open_connection();
    pthread_mutex_lock(&memory_lock);
    bool have = newest && !broken;
    if (have && newest == atomic_load(&atsb.io)) /* under the lock nobody takes it out of force and unmaps it */
        atomic_store(&newest->driver_beat, mach_absolute_time());
    pthread_mutex_unlock(&memory_lock);
    if (connection && !have && !asked) {
        xpc_object_t message = xpc_dictionary_create(NULL, NULL, 0);
        xpc_dictionary_set_string(message, "atsb", "memory");
        xpc_connection_send_message_with_reply(connection, message, queue, ^(xpc_object_t reply) { take_reply(reply); });
        xpc_release(message);
        asked = true;
    }
    consider();
}

void atsb_connection_start(void)
{
    queue = dispatch_queue_create("com.riegergeri.atsb.aoip.driver",
                                  dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL, QOS_CLASS_UTILITY, 0));
    dispatch_source_t timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, queue);
    dispatch_source_set_timer(timer, DISPATCH_TIME_NOW, NSEC_PER_SEC, NSEC_PER_SEC / 10);
    dispatch_source_set_event_handler(timer, ^{ look(); });
    dispatch_resume(timer); /* lives as long as the driver */
}

OSStatus atsb_set_rate(Float64 rate)
{
    if (rate != 48000.0 && rate != 96000.0)
        return kAudioDeviceUnsupportedFormatError;
    if ((uint32_t)rate == atomic_load(&atsb.rate))
        return noErr;
    atsb_shared *s = atsb_live(mach_absolute_time());
    if (s) { /* the service changes the rate and the generation; the next look sees it */
        atomic_store(&s->wanted_rate, (uint32_t)rate);
        return noErr;
    }
    return atsb.host->RequestDeviceConfigurationChange(atsb.host, ATSB_DEVICE, (UInt64)rate, NULL);
}

OSStatus atsb_perform_change(UInt64 action)
{
    format f;
    atsb_shared *old = NULL, *dropped = NULL;
    bool changed = false;
    pthread_mutex_lock(&memory_lock);
    if (action == ATSB_CHANGE_ADOPT) {
        atsb_shared *s = newest;
        /* A host that was only slow performs the change twice: the second time all is in force. */
        if (s && read_format(s, &f) &&
            (s != atomic_load(&atsb.io) || f.generation != atomic_load(&atsb.generation) || atomic_load(&atsb.lost))) {
            old = atomic_load(&atsb.io) == s ? NULL : atomic_load(&atsb.io);
            atomic_store(&atsb.generation, f.generation);
            atomic_store(&atsb.channels_out, f.channels_out);
            atomic_store(&atsb.channels_in, f.channels_in);
            atomic_store(&atsb.rate, f.rate);
            atomic_store(&atsb.lost, broken);
            atomic_store(&atsb.io, s);
            atomic_store(&s->running, atomic_load(&atsb.starts) > 0);
            atomic_store(&s->driver_beat, mach_absolute_time());
            changed = true;
        }
    } else if (action == 48000 || action == 96000) {
        /* The rate changes here, without the service. Its memory goes out of force, so that a
         * service that comes back is taken as new, with the rate that it has. */
        old = atomic_load(&atsb.io);
        dropped = newest == old ? NULL : newest;
        newest = NULL;
        atomic_store(&atsb.lost, false);
        atomic_store(&atsb.io, NULL);
        atomic_store(&atsb.generation, 0);
        atomic_store(&atsb.rate, (uint32_t)action);
        changed = true;
    }
    pthread_mutex_unlock(&memory_lock);
    atomic_store(&change_asked, 0);
    if (!changed)
        return noErr; /* the service is in the middle of a change: the next look asks again */
    retire(old);
    retire(dropped);
    atsb_line_forget();
    if (atomic_load(&atsb.starts) > 0)
        atsb_timeline_reset(mach_absolute_time());
    return noErr;
}

void atsb_abort_change(void)
{
    atomic_store(&change_asked, 0);
}

#ifdef ATSB_TEST
/** Test hook: the endpoint of a service in the same process, in place of the Mach service; NULL: none. */
__attribute__((visibility("default"))) void atsb_test_endpoint(xpc_endpoint_t endpoint)
{
    dispatch_sync(queue, ^{ test_endpoint = endpoint; });
}

/** Test hook: look for the service now, not at the next second. */
__attribute__((visibility("default"))) void atsb_test_look(void)
{
    dispatch_sync(queue, ^{ look(); });
}
#endif
