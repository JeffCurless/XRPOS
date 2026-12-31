/*
 * MIT License with Commons Clause
 *
 * Copyright (c) 2026 Jeff Curless
 *
 * Required Notice: Copyright (c) 2026 Jeff Curless.
 *
 * This software is licensed under the MIT License, subject to the Commons Clause
 * License Condition v1.0. You may use, copy, modify, and distribute this software,
 * but you may not sell the software itself, offer it as a paid service, or use it
 * in a product or service whose value derives substantially from the software
 * without prior written permission from the copyright holder.
 */
/*
 * xrp_btstack_config.h — BTstack settings for the game controller (gamepad.c).
 *
 * picoOS's own btstack_config.h, made for scanning only, includes this first;
 * what is defined here replaces its defaults.  Set by PICOOS_BTSTACK_CONFIG in
 * CMakeLists.txt.
 */
#ifndef XRP_BTSTACK_CONFIG_H
#define XRP_BTSTACK_CONFIG_H

/* 255 B covers an LE packet with data length extension (251 B) and every
 * Classic HID report a gamepad sends. */
#define HCI_ACL_PAYLOAD_SIZE                    (255 + 4)

/* One game controller at a time.  Fixed pools, so the
 * SRAM cost is known at link time:
 *   HCI connections  the controller, plus one spare for a pairing attempt
 *   L2CAP            HID control + interrupt services; channels for those
 *                    two and the SDP query that reads the HID descriptor
 *   LE               one GATT client, one HID-over-GATT host, one whitelist
 *                    entry for reconnecting.
 * LE Secure Connections uses the controller's P-256 (no software ECC): an
 * ECDH in software would run for most of a second in the async context IRQ. */
#define ENABLE_LE_SECURE_CONNECTIONS            1
#define MAX_NR_HCI_CONNECTIONS                  2
#define MAX_NR_L2CAP_SERVICES                   3
#define MAX_NR_L2CAP_CHANNELS                   4
#define MAX_NR_HID_HOST_CONNECTIONS             1
#define MAX_NR_HIDS_HOSTS                       1
#define MAX_NR_GATT_CLIENTS                     1
#define MAX_NR_SM_LOOKUP_ENTRIES                2
#define MAX_NR_WHITELIST_ENTRIES                1
#define MAX_NR_LE_DEVICE_DB_ENTRIES             1
#define MAX_NR_SERVICE_RECORD_ITEMS             0
#define MAX_NR_RFCOMM_MULTIPLEXERS              0
#define MAX_NR_RFCOMM_SERVICES                  0
#define MAX_NR_RFCOMM_CHANNELS                  0
#define MAX_NR_BTSTACK_LINK_KEY_DB_MEMORY_ENTRIES 0
#define MAX_NR_BNEP_SERVICES                    0
#define MAX_NR_BNEP_CHANNELS                    0
#define MAX_NR_HFP_CONNECTIONS                  0
#define MAX_NR_AVDTP_STREAM_ENDPOINTS           0
#define MAX_NR_AVDTP_CONNECTIONS                0
#define MAX_NR_AVRCP_CONNECTIONS                0
#define MAX_NR_AVRCP_BROWSING_CONNECTIONS       0
#define MAX_NR_BATTERY_SERVICE_CLIENTS          0
#define MAX_NR_GOEP_SERVER_SERVICES             0
#define MAX_NR_GOEP_SERVER_CONNECTIONS          0
#define MAX_NR_HCI_ISO_STREAMS                  0

#endif /* XRP_BTSTACK_CONFIG_H */
