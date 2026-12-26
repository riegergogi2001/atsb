/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The unit as the modules see it, for tests on the computer: what they send and write to the audio block is noted here instead of
 * leaving. Nothing goes on a network. The unit has address OUR_IP on port A, and no port B until our_ip() gives it one. */
#ifndef PLATFORM_H
#define PLATFORM_H
#include "device.h"
#include "msg.h"
#include "udp.h"

#define SENT_MAX 256                     /* an announcement on both networks at once */

/* A datagram that a module has sent. */
typedef struct {
    uint8_t  mac[6];                     /* zeros for a group */
    uint32_t ip; uint16_t port, from;
    unsigned side; uint32_t our_ip;      /* the port that it left through, 0 A, 1 B, and our address there */
    unsigned len; uint8_t data[PKT_MAX];
} sent_t;
extern sent_t sent[SENT_MAX];
extern unsigned sent_n;                  /* a test sets it back to 0 */
/* The questions for Ethernet addresses, in the same way. */
typedef struct { unsigned side; uint32_t sender, target; } ask_t;
extern ask_t asks[SENT_MAX];
extern unsigned asks_n;

#define OUR_IP   IPV4(169, 254, 7, 9)
#define OUR_IP_B IPV4(172, 31, 7, 9)
/* Our address on a port, 0: the port is not used. */
void our_ip(unsigned side, uint32_t ip);

/* The input, from 1 on, that a value for AUD_TX_SLOT names, 0: silence. Written anew here, from docs/interfaces.md: with 32 inputs bit 11 says that there is one, else bit 4. */
static inline unsigned slot_input(uint32_t v) { return TX_CHANNELS > 16 ? (v >> 11 & 1 ? (v & 31) + 1 : 0) : v & 16 ? (v & 15) + 1 : 0; }

/* The last value written to each register of the audio block, and what a read gives. */
extern uint32_t aud_wrote[32], aud_reads[32];
extern unsigned aud_writes;              /* number of writes */
/* Called at each write if set, for tables that share a register. */
extern void (*aud_hook)(unsigned n, uint32_t v);

/* A datagram as a module receives it, from a unit whose Ethernet address ends with the last byte of `ip`. */
udp_in_t from(uint32_t ip, unsigned port, unsigned at, const uint8_t *data, unsigned len);
/* Fills the buffer of udp_data() with noise: whoever counts on its old content fails. */
void udp_dirty(void);

#endif
