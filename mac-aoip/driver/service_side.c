/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * The service's side of the shared memory: makes it, and gives it to the driver, and to nobody
 * else, over XPC. See service_side.h.
 */
#include "service_side.h"

#include <dispatch/dispatch.h>
#include <errno.h>
#include <pwd.h>
#include <sys/mman.h>
#include <unistd.h>
#include <xpc/xpc.h>

static uid_t core_audio_user; /* _coreaudiod; 0 if this Mac has no such user: then root only */

#ifdef ATSB_TEST
enum { TEST_PEERS = 8 };
static xpc_connection_t test_listener, test_peers[TEST_PEERS];
static dispatch_queue_t test_queue;
#endif

atsb_shared *atsb_share_create(void)
{
    /* Shared and anonymous: the kind of region that xpc_shmem_create can hand to another process. */
    atsb_shared *s = mmap(NULL, ATSB_SHARED_BYTES, PROT_READ | PROT_WRITE, MAP_ANON | MAP_SHARED, -1, 0);
    if (s == MAP_FAILED)
        return NULL;
    atomic_store(&s->version, ATSB_VERSION);
    atomic_store(&s->size, ATSB_SHARED_BYTES);
    atomic_store(&s->generation, 1);
    atomic_store(&s->magic, ATSB_MAGIC);
    return s;
}

static bool allowed(uid_t user)
{
#ifdef ATSB_TEST
    if (user == geteuid())
        return true;
#endif
    return user == 0 || user == core_audio_user;
}

static void serve(xpc_connection_t listener, dispatch_queue_t queue, atsb_shared *shared)
{
    xpc_connection_set_event_handler(listener, ^(xpc_object_t peer) {
        if (xpc_get_type(peer) != XPC_TYPE_CONNECTION)
            return;
        bool let_in = allowed(xpc_connection_get_euid(peer));
        xpc_connection_set_target_queue(peer, queue);
        xpc_connection_set_event_handler(peer, ^(xpc_object_t message) {
            if (!let_in) /* a message may have come before the connection was cancelled */
                return;
            const char *wanted = xpc_get_type(message) == XPC_TYPE_DICTIONARY ? xpc_dictionary_get_string(message, "atsb") : NULL;
            xpc_object_t reply = wanted && strcmp(wanted, "memory") == 0 ? xpc_dictionary_create_reply(message) : NULL;
            if (!reply)
                return;
            xpc_object_t memory = xpc_shmem_create(shared, ATSB_SHARED_BYTES);
            xpc_dictionary_set_value(reply, "memory", memory);
            xpc_release(memory);
            xpc_connection_send_message(peer, reply);
            xpc_release(reply);
        });
        xpc_connection_resume(peer); /* XPC wants every connection resumed, also one that is refused */
        if (!let_in) {
            xpc_connection_cancel(peer);
            return;
        }
#ifdef ATSB_TEST
        for (int i = 0; i < TEST_PEERS; i++)
            if (!test_peers[i]) {
                test_peers[i] = xpc_retain(peer);
                break;
            }
#endif
    });
    xpc_connection_resume(listener);
}

static dispatch_queue_t prepare(void)
{
    struct passwd *user = getpwnam("_coreaudiod");
    core_audio_user = user ? user->pw_uid : 0;
    return dispatch_queue_create("com.riegergeri.atsb.aoip.share", DISPATCH_QUEUE_SERIAL);
}

int atsb_share_serve(atsb_shared *shared)
{
    if (!shared || !atsb_header_ok(shared))
        return EINVAL;
    dispatch_queue_t queue = prepare();
    xpc_connection_t listener = xpc_connection_create_mach_service(ATSB_MACH_SERVICE, queue, XPC_CONNECTION_MACH_SERVICE_LISTENER);
    if (!listener)
        return ENOMEM;
    serve(listener, queue, shared);
    return 0;
}

#ifdef ATSB_TEST
xpc_endpoint_t atsb_share_serve_test(atsb_shared *shared)
{
    test_queue = prepare();
    test_listener = xpc_connection_create(NULL, test_queue);
    serve(test_listener, test_queue, shared);
    return xpc_endpoint_create(test_listener);
}

void atsb_share_stop_test(void)
{
    dispatch_sync(test_queue, ^{
        xpc_connection_cancel(test_listener);
        xpc_release(test_listener);
        for (int i = 0; i < TEST_PEERS; i++)
            if (test_peers[i]) {
                xpc_connection_cancel(test_peers[i]);
                xpc_release(test_peers[i]);
                test_peers[i] = NULL;
            }
    });
}
#endif
