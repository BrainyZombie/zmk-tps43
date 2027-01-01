#include "radio.h"
#include "adaptive.h"
#include "clock.h"
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/sys/printk.h>

#define UUID(n) BT_UUID_128_ENCODE(n, 0x44aa, 0x49b8, 0xace1, 0x4447ec325bb1)
#define SERVICE UUID(0x43ec0400)
#define STREAM_UUID UUID(0x43ec0401)
// Protect connection state, delivery counters and the queue together. Never
// wait for Bluetooth resources or perform a radio call while holding lock.
static K_MUTEX_DEFINE(lock);
static K_MUTEX_DEFINE(adv_lock);
static K_SEM_DEFINE(wake, 0, 1);
static struct bt_conn *peer;
static bool enabled, authorized, synced, advertising;
static uint8_t key[16];
static enum policy policy;
static struct backlog q;
static struct delivery delivery;
static atomic_t delayed;

void lab_radio_pressure(void) { atomic_set(&delayed, 1); }

static uint32_t epoch, serial, rejected, done_seq, done_us;
static unsigned outstanding;
static char name[11];

static void clear_queue(void) {
    q.count = q.head = 0;
    delivery.reason = HEALTHY;
    atomic_clear(&delayed);
    synced = false;
    epoch++;
    serial = outstanding = done_seq = done_us = 0;
}
static void joined(struct bt_conn *conn, uint8_t err) {
    k_mutex_lock(&lock, K_FOREVER);
    advertising = false;
    bool refuse = !enabled || peer;
    if (!err && !refuse) {
        peer = bt_conn_ref(conn);
        authorized = false;
        clear_queue();
    }
    k_mutex_unlock(&lock);
    if (err)
        k_sem_give(&wake);
    if (!err && refuse)
        bt_conn_disconnect(conn, BT_HCI_ERR_REMOTE_USER_TERM_CONN);
}
static void left(struct bt_conn *conn, uint8_t reason) {
    k_mutex_lock(&lock, K_FOREVER);
    if (conn == peer) {
        bt_conn_unref(peer);
        peer = NULL;
        authorized = false;
        clear_queue();
    }
    k_mutex_unlock(&lock);
    k_sem_give(&wake);
}
BT_CONN_CB_DEFINE(callbacks) = {.connected = joined, .disconnected = left};

// An encrypted, per-run USB token gates the stream. No BLE control of the MCU.
static ssize_t unlock(struct bt_conn *conn, const struct bt_gatt_attr *attr, const void *buf,
                      uint16_t len, uint16_t off, uint8_t flags) {
    k_mutex_lock(&lock, K_FOREVER);
    authorized =
        enabled && conn == peer && !off && len == sizeof key && !memcmp(buf, key, sizeof key);
    bool ok = authorized;
    clear_queue();
    k_mutex_unlock(&lock);
    return ok ? len : BT_GATT_ERR(BT_ATT_ERR_AUTHORIZATION);
}
static void subscription(const struct bt_gatt_attr *attr, uint16_t value) {
    if (value != BT_GATT_CCC_NOTIFY) {
        k_mutex_lock(&lock, K_FOREVER);
        clear_queue();
        k_mutex_unlock(&lock);
    }
}
BT_GATT_SERVICE_DEFINE(lab_svc, BT_GATT_PRIMARY_SERVICE(BT_UUID_DECLARE_128(SERVICE)),
                       BT_GATT_CHARACTERISTIC(BT_UUID_DECLARE_128(STREAM_UUID),
                                              BT_GATT_CHRC_NOTIFY | BT_GATT_CHRC_WRITE,
                                              BT_GATT_PERM_WRITE_ENCRYPT, NULL, unlock, NULL),
                       BT_GATT_CCC(subscription,
                                   BT_GATT_PERM_READ_ENCRYPT | BT_GATT_PERM_WRITE_ENCRYPT));
static const struct bt_data ad[] = {
    BT_DATA_BYTES(BT_DATA_FLAGS, BT_LE_AD_GENERAL | BT_LE_AD_NO_BREDR),
    BT_DATA_BYTES(BT_DATA_UUID128_ALL, SERVICE)};
static const struct bt_data sd[] = {BT_DATA(BT_DATA_NAME_COMPLETE, name, 10)};

int lab_radio_start(uint32_t run, enum policy next, const uint8_t token[16]) {
    static bool initialized;
    if (!initialized) {
        // Dedicated random-static lab identity. Never use the keyboard's identity.
        bt_addr_le_t addr = {.type = BT_ADDR_LE_RANDOM,
                             .a = {{0xb1, 0x5b, 0x32, 0xec, 0x43, 0xe4}}};
        if (bt_id_create(&addr, NULL) != 0 || bt_enable(NULL))
            return -EIO;
        initialized = true;
    }
    k_mutex_lock(&lock, K_FOREVER);
    if (peer || advertising) {
        k_mutex_unlock(&lock);
        return -EBUSY;
    }
    memcpy(key, token, sizeof key);
    snprintk(name, sizeof name, "T4%08x", run);
    policy = next;
    memset(&q, 0, sizeof q);
    rejected = 0;
    delivery = (struct delivery){0};
    clear_queue();
    authorized = false;
    enabled = true;
    k_mutex_unlock(&lock);
    k_sem_give(&wake);
    return 0;
}
void lab_radio_stop(void) {
    k_mutex_lock(&lock, K_FOREVER);
    enabled = authorized = false;
    memset(key, 0, sizeof key);
    clear_queue();
    struct bt_conn *c = peer ? bt_conn_ref(peer) : NULL;
    k_mutex_unlock(&lock);
    k_mutex_lock(&adv_lock, K_FOREVER);
    bt_le_adv_stop();
    k_mutex_unlock(&adv_lock);
    k_mutex_lock(&lock, K_FOREVER);
    advertising = false;
    k_mutex_unlock(&lock);
    if (c) {
        bt_conn_disconnect(c, BT_HCI_ERR_REMOTE_USER_TERM_CONN);
        bt_conn_unref(c);
    }
    // Keep USB-only runs free of advertising and active links.
    for (;;) {
        k_mutex_lock(&lock, K_FOREVER);
        bool down = !peer && !advertising;
        k_mutex_unlock(&lock);
        if (down)
            return;
        k_msleep(5);
    }
}

static bool all_up(const struct packet *p) {
    if (p->error)
        return false;
    for (unsigned i = 0; i < SLOTS; i++)
        if (p->slot[i].id)
            return false;
    return true;
}

// Caller holds lock. Only a valid empty sample can start a new epoch.
static void enqueue(const struct packet *p) {
    if (!synced && !all_up(p))
        return;
    struct packet item = *p;
    if (!synced)
        item.flags |= SYNC;
    item.enqueue_us = now_us();
    item.epoch = epoch;
    item.overflow = q.overflow;
    enum policy strategy = policy;
    if (policy == ADAPTIVE) {
        update_delivery(&delivery, &q, item.enqueue_us, link_budget(item.interval), outstanding,
                        atomic_clear(&delayed));
        strategy = delivery.reason ? LATEST : ALL;
    }
    synced = offer(&q, &item, strategy);
    if (!synced)
        clear_queue();
    k_sem_give(&wake);
}

void lab_radio_offer(struct packet *p) {
    k_mutex_lock(&lock, K_FOREVER);
    struct bt_conn *c = authorized && peer ? bt_conn_ref(peer) : NULL;
    uint32_t generation = epoch;
    k_mutex_unlock(&lock);
    p->mtu = p->interval = 0;
    if (!c)
        return;
    struct bt_conn_info info;
    p->mtu = bt_gatt_get_mtu(c);
    bool ready = p->mtu >= sizeof *p + 3 && !bt_conn_get_info(c, &info) &&
                 bt_conn_get_security(c) >= BT_SECURITY_L2 &&
                 bt_gatt_is_subscribed(c, &lab_svc.attrs[2], BT_GATT_CCC_NOTIFY);
    if (ready)
        p->interval = info.le.interval;
    k_mutex_lock(&lock, K_FOREVER);
    if (ready && generation == epoch && peer == c && authorized)
        enqueue(p);
    k_mutex_unlock(&lock);
    bt_conn_unref(c);
}

// The completion token is a monotonically increasing submission number.
// Discard callbacks from a previous connection or a purged backlog.
struct pending {
    uint32_t id, epoch, seq;
};
BUILD_ASSERT(CONFIG_TPS43_MAX_IN_FLIGHT <= CONFIG_BT_CONN_TX_MAX);
static struct pending sent[CONFIG_BT_CONN_TX_MAX];
static uint32_t submission;
static void completed(struct bt_conn *c, void *user) {
    uint32_t id = (uintptr_t)user;
    uint32_t stamp = now_us();
    k_mutex_lock(&lock, K_FOREVER);
    struct pending s = sent[id % ARRAY_SIZE(sent)];
    if (s.id == id && s.epoch == epoch && c == peer && outstanding) {
        outstanding--;
        done_seq = s.seq;
        done_us = stamp;
    }
    k_mutex_unlock(&lock);
    k_sem_give(&wake);
}
// Serialize start/stop without taking the queue lock across a Zephyr call.
static void advertise(void) {
    k_mutex_lock(&adv_lock, K_FOREVER);
    k_mutex_lock(&lock, K_FOREVER);
    bool start = enabled && !peer && !advertising;
    if (start)
        advertising = true;
    k_mutex_unlock(&lock);
    int rc =
        start ? bt_le_adv_start(BT_LE_ADV_CONN_FAST_1, ad, ARRAY_SIZE(ad), sd, ARRAY_SIZE(sd)) : 0;
    k_mutex_unlock(&adv_lock);
    if (rc) {
        k_mutex_lock(&lock, K_FOREVER);
        advertising = false;
        k_mutex_unlock(&lock);
        k_msleep(100);
    }
}

// With lock held, decide whether the sender should wait for a deadline,
// a new sample or the next callback. Transition frames bypass pacing.
static k_timeout_t send_delay(uint32_t last) {
    if (!enabled || !q.count)
        return K_FOREVER;
    uint32_t now = now_us();
    uint32_t budget = link_budget(front(&q)->interval);
    if (policy == ADAPTIVE && now - front(&q)->enqueue_us > budget)
        pressure(&delivery, now, BACKLOG);
    bool conserve = policy == ADAPTIVE && delivery.reason;
    if (conserve)
        prune(&delivery, &q, now, budget);
    bool parallel = policy == ALL || (policy == ADAPTIVE && !conserve);
    if (!q.count || outstanding >= (parallel ? CONFIG_TPS43_MAX_IN_FLIGHT : 1))
        return K_FOREVER;
    uint32_t spacing = conserve ? budget : policy == COALESCE ? CONFIG_TPS43_COALESCE_US : 0;
    uint32_t elapsed = now - last;
    if (q.count == 1 && !edge(front(&q)) && elapsed < spacing)
        return K_USEC(spacing - elapsed);
    return K_NO_WAIT;
}

static int notify(struct bt_conn *c, struct packet *p, uint32_t id, bool adaptive) {
    struct bt_gatt_notify_params params = {.attr = &lab_svc.attrs[2],
                                           .data = p,
                                           .len = sizeof *p,
                                           .func = completed,
                                           .user_data = (void *)(uintptr_t)id};
    int rc = bt_gatt_notify_cb(c, &params);
    // A transient buffer shortage should not throw away an ordered lift.
    // Only this sender can submit. Retain order and bound retries.
    for (unsigned retry = 0; adaptive && (rc == -ENOMEM || rc == -EAGAIN) && retry < 3; ++retry) {
        k_mutex_lock(&lock, K_FOREVER);
        bool current = epoch == p->epoch && peer == c && authorized;
        if (current)
            pressure(&delivery, now_us(), TX_BUSY);
        k_mutex_unlock(&lock);
        if (!current)
            break;
        k_msleep(2);
        k_mutex_lock(&lock, K_FOREVER);
        current = epoch == p->epoch && peer == c && authorized;
        k_mutex_unlock(&lock);
        if (!current)
            break;
        rc = bt_gatt_notify_cb(c, &params);
    }

    return rc;
}

static void transmit(void *a, void *b, void *d) {
    uint32_t last = 0;
    for (;;) {
        k_mutex_lock(&lock, K_FOREVER);
        if (enabled && !peer && !advertising) {
            k_mutex_unlock(&lock);
            advertise();
            continue;
        }
        k_timeout_t delay = send_delay(last);
        if (!K_TIMEOUT_EQ(delay, K_NO_WAIT)) {
            k_mutex_unlock(&lock);
            k_sem_take(&wake, delay);
            continue;
        }
        bool adaptive = policy == ADAPTIVE;
        struct packet p = *front(&q);
        p.depth = q.count + outstanding;
        pop(&q);
        p.serial = ++serial;
        p.rejected = rejected;
        p.reason = delivery.reason;
        p.expired = delivery.expired;
        p.switches = delivery.switches;
        p.done_seq = done_seq;
        p.done_us = done_us;
        struct bt_conn *c = bt_conn_ref(peer);
        outstanding++;
        uint32_t id = ++submission;
        sent[id % ARRAY_SIZE(sent)] = (struct pending){id, epoch, p.seq};
        k_mutex_unlock(&lock);
        p.submit_us = last = now_us();
        seal(&p);
        int rc = notify(c, &p, id, adaptive);
        if (rc) {
            k_mutex_lock(&lock, K_FOREVER);
            if (epoch == p.epoch) {
                rejected++;
                clear_queue();
            }
            k_mutex_unlock(&lock);
        }
        bt_conn_unref(c);
    }
}
K_THREAD_DEFINE(sender, 4096, transmit, NULL, NULL, NULL, 6, 0, 0);
