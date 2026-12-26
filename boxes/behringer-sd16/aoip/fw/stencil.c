/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Packets written as tables. See stencil.h. */
#include "stencil.h"
#include <stdarg.h>

/* The bytes are written here and not by msg_put() and msg_bytes(): most steps have four or fewer, for which a call costs more than the work, and every frame
 * of the unit goes through this loop. */
void stencil_put(const uint8_t *steps, ...)
{
    const uint8_t *values = 0;
    uint8_t *to = msg.p + msg.n, *const end = msg.p + PKT_MAX;
    va_list next;
    va_start(next, steps);
    for (unsigned s; (s = *steps++); ) {
        const uint8_t *from = 0;
        uint32_t number = 0;                             /* zeros are one too */
        unsigned n = s & 63;
        if (s < 128) { from = steps; n = s; steps += s; }
        else if (s > STENCIL_BYTES(0)) {
            from = va_arg(next, const uint8_t *);
            if (s == STENCIL_VALUES) { values = from; continue; }
            n = s - STENCIL_BYTES(0);
        } else if (s > STENCIL_NUMBER(0)) { number = va_arg(next, uint32_t); n = s - STENCIL_NUMBER(0); }
        else if (s >= 192) from = values + *steps++;
        uint8_t *const stop = n < (unsigned)(end - to) ? to + n : end;
        if (from) while (to != stop) *to++ = *from++;
        else for (n *= 8; to != stop; ) *to++ = (uint8_t)(number >> ((n -= 8) & 31));
    }
    va_end(next);
    msg.n = (unsigned)(to - msg.p);
}

const uint8_t *stencil_end(const uint8_t *steps)
{
    for (unsigned s; (s = *steps++); ) steps += s < 128 ? s : s >= 192 && s <= STENCIL_NUMBER(0);
    return steps;
}
