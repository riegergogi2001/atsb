/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* ARP. See net_arp.h. */
#include "net_arp.h"
#include "net.h"
#include "net_choice.h"
#include "net_linklocal.h"
#include "util.h"

/* Places in the frame: operation, then sender and target, each an Ethernet and an IPv4 address. */
enum { ARP_OP = 20, ARP_SHA = 22, ARP_SPA = 28, ARP_THA = 32, ARP_TPA = 38, ARP_LEN = 42 };

static void arp_send(const uint8_t *to, unsigned op, uint32_t sender, const uint8_t *tha, uint32_t target)
{
    uint8_t *b = (uint8_t *)net.buf;
    mac_copy(b, to); mac_copy(b + ETH_SRC, net.dev->mac);
    put_halves(b + ETH_TYPE, 0x01000608); put_halves(b + 16, 0x04060008); put_half(b + ARP_OP, op << 8);
    mac_copy(b + ARP_SHA, net.dev->mac); put_halves(b + ARP_SPA, sender);
    mac_copy(b + ARP_THA, tha); put_halves(b + ARP_TPA, target);
    net_send(net.buf, 0, net.buf, ARP_LEN);
}

void arp_ask(uint32_t sender, uint32_t target)
{
    static const uint8_t nobody[6];
    arp_send(BCAST, 1, sender, nobody, target);
}

void arp_frame(const uint8_t *f, unsigned len)
{
    if (len < ARP_LEN || halves(f + ETH_TYPE) != 0x01000608 || halves(f + 16) != 0x04060008) return;
    uint32_t sender = halves(f + ARP_SPA), target = halves(f + ARP_TPA);
    int asks = half(f + ARP_OP) == 0x0100;
    uint32_t asked = asks ? target : 0;
    if (mac_same(f + ARP_SHA, net.dev->mac) || choice_conflict(sender, asked) || linklocal_conflict(sender, asked)) return;
    if (asks && net.ip && target == net.ip) arp_send(f + ETH_SRC, 2, target, f + ARP_SHA, sender);
}
