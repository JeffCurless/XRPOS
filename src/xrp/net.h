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
 * net.h — the robot's own WiFi network, and the `net` shell command.
 *
 * Off until someone turns it on over USB.  The choice, the password and the
 * channel are kept in net.txt, so after that the network is there whenever the
 * robot is on.  The name is XRP- and the last two bytes of the MAC address.
 */

#ifndef XRP_NET_H
#define XRP_NET_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    bool    up;             /* on the air now */
    char    name[12];       /* XRP-3F7A */
    char    password[16];   /* "" until the network is first turned on */
    uint8_t channel;
    int     joined;         /* computers on it */
} net_info_t;

/* Register `net`.  If net.txt says so, start the network from a thread. */
void net_init(void);

/* Start the network, unless it is up already, or stop it.  These do not change
 * what happens at the next power-on.  net_start returns NULL or what went wrong. */
const char *net_start(void);
void        net_stop(void);
void        net_get_info(net_info_t *info);

#endif /* XRP_NET_H */
