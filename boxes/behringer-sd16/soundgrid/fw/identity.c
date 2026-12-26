/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő
 * Partly a port of WavesProtocol, Copyright (c) 2026 shaneyake, MIT licence: THIRD_PARTY_NOTICES.md */
/* The identities of identity.h: constants, kept in ROM. */
#include "box.h"
#include "identity.h"

/* IONIC 16: the vendor, device, version and services by which LV1 16 takes the unit for one (Hardware). The numbers belong to
 * Waves and are not assigned to this project. 16 preamps then a stereo AES input, silent
 * here; 12 line outputs, 9 to 12 digital here, then AES and headphones, which go nowhere. */
const struct sg_identity sg_id_ionic = {
    .name = "IONIC16 ", .name_len = 8, .nservices = 7, .services = { 0, 1, 2, 4, 9, 10, 16 },
    .fw_a = { 1, 13, 6, 1 }, .fw_b = { 17, 133, 133, 0 },
    .words = { 0, 26, 21, 0, 0xabcd, 2, 21, 0, 1 },
    .build = "Dec 22 2026, 12:00:00 (" BOX_NAME "-soundgrid 1)", .pad4 = 1,
    .inputs = 18, .outputs = 18, .dac_out = { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11 },
    .prop_id = 0, .prop_value = 1, .prop_default = 1, .prop_echo = 1, .prop_gateway = 1,
    .tunnel = TUN_IONIC, .mac_mode = 0x3a, .hw_limits = 1,
};

/* DiGiGrid D (WavesProtocol): reference of the tests. */
const struct sg_identity sg_id_d = {
    .name = "DigiGridD", .name_len = 9, .nservices = 7, .services = { 0, 1, 2, 4, 9, 10, 16 },
    .fw_a = { 1, 13, 8, 1 }, .fw_b = { 17, 15, 16, 0 },
    .words = { 0, 1, 2, 13, 0xabcd, 2, 2, 13, 0 },
    .build = "Oct 30 2021, 22:04:56", .pad4 = 0,
    .inputs = 4, .outputs = 4, .dac_out = { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11 },
    .prop_id = 0x20, .prop_value = 1, .prop_default = 0, .prop_echo = 0, .prop_gateway = 0,
    .tunnel = TUN_NONE, .mac_mode = 0,
};
