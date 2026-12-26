/* Copyright (c) 2026 Rieger Gergő and the ATSB contributors
 *
 * What the service links to make the shared memory and to hand it to the driver over XPC
 * (interfaces.md, section 1). The layout of the memory is in shared.h.
 */
#ifndef ATSB_SERVICE_SIDE_H
#define ATSB_SERVICE_SIDE_H

#include "shared.h"

/** Make the shared memory: page-aligned, zeroed, header filled. The generation is 1, odd: the
 *  driver takes the memory once the service has set channels, rate and line and called
 *  atsb_generation_end(). NULL if the system gives no memory. It lives as long as the process. */
atsb_shared *atsb_share_create(void);

/** Answer the driver's connections to the Mach service com.riegergeri.atsb.aoip, on a queue of
 *  its own, and return at once: 0 or an errno. The name must be given to this process by
 *  launchd (MachServices of the daemon's plist). In a process started any other way the call
 *  also returns 0, and no driver is ever answered (tried: XPC reports nothing to the caller).
 *
 *  Who gets the memory: only a process whose effective user is root or _coreaudiod. Core Audio
 *  runs every driver in a helper process of that user. The memory holds all sound that
 *  programs play to the device and all that they record from it, and whoever maps it can also
 *  write into both, so no program of a logged-in user may have it. */
int atsb_share_serve(atsb_shared *shared);

#ifdef ATSB_TEST
#include <xpc/xpc.h>
/** Test: serve on a listener without a name and return its endpoint. Also lets the user of
 *  this process in. */
xpc_endpoint_t atsb_share_serve_test(atsb_shared *shared);
/** Test: end the listener and all connections of atsb_share_serve_test, as a service that dies. */
void atsb_share_stop_test(void);
#endif

#endif
