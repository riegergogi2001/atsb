/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The status record. See sg_status.h. */
#include "sg_status.h"
#include "util.h"

void sg_status(const sg_t *s, uint8_t *d)
{
    uint32_t w[SG_STATUS_LEN / 4];
    w[0] = SG_STATUS_VERSION; w[1] = SG_STATUS_LEN / 4;
    w[2] = s->rate; w[3] = s->token; w[4] = s->running; w[5] = s->n_unknown; w[6] = s->n_refused;
    sg_hw_status(w + 7);
    for (unsigned i = 0; i < SG_STATUS_LEN / 4; i++) put_word(d + 4 * i, w[i]);
}
