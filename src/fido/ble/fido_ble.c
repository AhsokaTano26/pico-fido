/* Experimental standard FIDO2 BLE transport for ESP-IDF / NimBLE.
 * CTAP and BOOT user presence are shared with USB under an exclusive gate. */
#include "ble_framing.h"
#include "fido_ble.h"
#include "picokeys.h"
#include "fido.h"
#include "ctap.h"
#include "ctap2_cbor.h"
#include "apdu.h"
#include "usb.h"
#include "button.h"
#include "hid/ctap_hid.h"
#include "led/led.h"
#include "pico_time.h"
#include "esp_log.h"
#include "esp_pm.h"
#include "nvs_flash.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "host/ble_hs.h"
#include "host/ble_store.h"
#include "host/util/util.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"
#include "freertos/semphr.h"
#include <stdatomic.h>
#include <string.h>

#define PAIRING_WINDOW_MS 60000u
#define BLE_INVALID_CONN BLE_HS_CONN_HANDLE_NONE
static const char *TAG = "fido_ble";
static SemaphoreHandle_t engine_gate, tx_gate, tx_done;
static QueueHandle_t requests, button_requests;
static TaskHandle_t worker;
static atomic_bool external_busy, request_active, command_pending, cancelled, button_outstanding;
static atomic_bool tx_in_flight;
static atomic_int tx_status;
static atomic_bool paired, subscribed, revision_selected;
static atomic_uint connection = BLE_INVALID_CONN;
static atomic_uint generation;
static atomic_uint pairing_started;
static atomic_bool pairing_open, advertise_pending;
static atomic_bool ready;
static atomic_uint connection_count, repeat_pairing_count, encryption_count, encryption_status;
static atomic_uint connection_stage;
static bool previous_owner_ble;
static unsigned previous_generation;
static uint8_t own_addr_type;
static uint16_t status_handle;
static fido_ble_rx_t rx;
static struct ble_npl_callout rx_timeout;
static atomic_uint last_keepalive;

extern const uint8_t fido_aid[];
extern int cbor_parse(uint8_t cmd, const uint8_t *data, size_t len);
extern void ble_store_config_init(void);

typedef struct {
    uint16_t conn;
    unsigned generation;
    uint8_t command;
    uint16_t length;
    uint8_t data[FIDO_BLE_MAX_REQUEST];
} ble_request_t;

/* A stable logical channel within one BLE connection; never a USB channel. */
static uint8_t response_storage[FIDO_BLE_MAX_RESPONSE + 7];
static CTAPHID_FRAME ble_request_header;
static bool pairing_enabled(void);

uint32_t fido_ble_diagnostic(unsigned field) {
    if (field >= 11 && field <= 13) {
        esp_pm_config_t config;
        if (esp_pm_get_configuration(&config) != ESP_OK) {
            return 0;
        }
        return field == 11 ? config.min_freq_mhz :
               field == 12 ? config.max_freq_mhz : config.light_sleep_enable;
    }
    switch (field) {
    case 0: return atomic_load(&ready);
    case 1: return atomic_load(&connection);
    case 2: return atomic_load(&paired);
    case 3: return atomic_load(&subscribed);
    case 4: return pairing_enabled();
    case 5: return atomic_load(&connection_count);
    case 6: return atomic_load(&repeat_pairing_count);
    case 7: return atomic_load(&encryption_count);
    case 8: return atomic_load(&encryption_status);
    case 9: return atomic_load(&connection_stage);
#ifdef CONFIG_PM_ENABLE
    case 10: return 1;
#endif
#ifdef CONFIG_BT_CTRL_MODEM_SLEEP
    case 14: return 1;
#endif
    default: return 0;
    }
}

static bool pairing_enabled(void) {
    return atomic_load(&pairing_open) &&
           (uint32_t)(board_millis() - atomic_load(&pairing_started)) < PAIRING_WINDOW_MS;
}

static void reset_authorization(void) {
    resetPinUvAuthToken();
    reset_gna_state();
    (void)fido_consume_selection_presence();
    led_confirmation_stop();
}

bool picokey_transport_usb_begin(void) {
    return !engine_gate || xSemaphoreTake(engine_gate, 0) == pdTRUE;
}

void picokey_transport_usb_end(void) {
    if (engine_gate) {
        xSemaphoreGive(engine_gate);
    }
}

void picokey_transport_usb_request(void) {
    if (previous_owner_ble) {
        reset_authorization();
        previous_owner_ble = false;
    }
}

bool picokey_transport_busy(void) {
    return atomic_load(&external_busy);
}

bool picokey_transport_connected(void) {
    return atomic_load(&paired) && atomic_load(&connection) != BLE_INVALID_CONN;
}

bool picokey_transport_wait_button(uint32_t timeout_seconds, int *result) {
    if (!worker || xTaskGetCurrentTaskHandle() != worker) {
        return false;
    }
    if (atomic_load(&cancelled)) {
        *result = 2;
        return true;
    }
    atomic_store(&button_outstanding, true);
    if (xQueueSend(button_requests, &timeout_seconds, pdMS_TO_TICKS(1000)) != pdTRUE) {
        atomic_store(&button_outstanding, false);
        *result = 2;
        return true;
    }
    uint32_t event;
    do {
        queue_remove_blocking(&usb_to_card_q, &event);
    } while (event != EV_BUTTON_PRESSED && event != EV_BUTTON_TIMEOUT && event != EV_BUTTON_CANCELLED);
    atomic_store(&button_outstanding, false);
    *result = event == EV_BUTTON_PRESSED ? 0 : event == EV_BUTTON_TIMEOUT ? 1 : 2;
    return true;
}

static bool connection_valid(uint16_t conn, unsigned epoch) {
    return atomic_load(&connection) == conn && atomic_load(&generation) == epoch &&
           atomic_load(&paired) && atomic_load(&subscribed);
}

/* Never interleave notification fragments from separate messages. Wait for the
 * controller's TX completion before enqueueing the next fragment. */
static int send_message(uint16_t conn, unsigned epoch, uint8_t command,
                        const uint8_t *data, size_t length, bool wait) {
    if (!connection_valid(conn, epoch) ||
        xSemaphoreTake(tx_gate, wait ? pdMS_TO_TICKS(1000) : 0) != pdTRUE) {
        return BLE_HS_EBUSY;
    }
    size_t offset = 0;
    uint8_t sequence = 0;
    int rc = 0;
    do {
        uint8_t packet[FIDO_BLE_PACKET_SIZE];
        size_t count = fido_ble_tx_fragment(command, data, length, &offset, &sequence, packet);
        if (!count || !connection_valid(conn, epoch)) {
            rc = BLE_HS_ENOTCONN;
            break;
        }
        if (atomic_load(&tx_in_flight)) {
            if (!wait || xSemaphoreTake(tx_done, pdMS_TO_TICKS(2000)) != pdTRUE ||
                atomic_load(&tx_in_flight)) {
                rc = BLE_HS_EBUSY;
                break;
            }
        }
        while (xSemaphoreTake(tx_done, 0) == pdTRUE) { }
        struct os_mbuf *om = ble_hs_mbuf_from_flat(packet, count);
        if (!om) {
            rc = BLE_HS_ENOMEM;
            break;
        }
        atomic_store(&tx_status, 0);
        atomic_store(&tx_in_flight, true);
        rc = ble_gatts_notify_custom(conn, status_handle, om);
        if (rc) {
            atomic_store(&tx_in_flight, false);
        }
        if (rc != 0 || !wait) {
            break;
        }
        if (xSemaphoreTake(tx_done, pdMS_TO_TICKS(2000)) != pdTRUE) {
            rc = BLE_HS_ETIMEOUT;
            break;
        }
        if (atomic_load(&tx_status) != 0) {
            rc = atomic_load(&tx_status);
            break;
        }
    } while (offset < length);
    xSemaphoreGive(tx_gate);
    return rc;
}

static void send_error(uint8_t error) {
    send_message(atomic_load(&connection), atomic_load(&generation), FIDO_BLE_ERROR, &error, 1, false);
}

static void receive_timeout(struct ble_npl_event *event) {
    (void)event;
    if (rx.active) {
        fido_ble_rx_reset(&rx);
        send_error(0x05);
    }
}

static void execute_request(const ble_request_t *request) {
    if (!connection_valid(request->conn, request->generation)) {
        return;
    }
    if (request->command == FIDO_BLE_PING) {
        send_message(request->conn, request->generation, FIDO_BLE_PING,
                     request->data, request->length, true);
        return;
    }
    if (xSemaphoreTake(engine_gate, 0) != pdTRUE) {
        send_error(0x06);
        return;
    }
    bool idle = !is_busy() && hid_transport_idle();
#ifdef USB_ITF_CCID
    idle = idle && ccid_transport_idle();
#endif
    if (!idle) {
        xSemaphoreGive(engine_gate);
        send_error(0x06);
        return;
    }
    /* Stop the idle USB worker before reusing its queues and global APDU state. */
    card_exit();
    atomic_store(&external_busy, true);
    struct apdu saved_apdu = apdu;
    CTAPHID_FRAME *saved_req = ctap_req, *saved_resp = ctap_resp;
    memset(response_storage, 0, sizeof(response_storage));
    memset(&ble_request_header, 0, sizeof(ble_request_header));
    ble_request_header.cid = 0xb1e00000u | (request->generation & 0xffffu);
    ble_request_header.init.cmd = CTAPHID_CBOR;
    ctap_req = &ble_request_header;
    ctap_resp = (CTAPHID_FRAME *)response_storage;
    memset(&apdu, 0, sizeof(apdu));
    apdu.rdata = ctap_resp->init.data + 1;
    if (!previous_owner_ble || previous_generation != request->generation) {
        reset_authorization();
        previous_owner_ble = true;
        previous_generation = request->generation;
    }
    if (select_app(CONST_BYTE_ARRAY(fido_aid + 1, fido_aid[0])) != PICOKEYS_OK) {
        ctap_resp->init.data[0] = CTAP2_ERR_PROCESSING;
    } else {
        atomic_store(&request_active, true);
        atomic_store(&last_keepalive, 0);
        led_set_mode(MODE_PROCESSING);
        int status = cbor_parse(CTAPHID_CBOR, request->data, request->length);
        ctap_resp->init.data[0] = atomic_load(&cancelled) ? CTAP2_ERR_KEEPALIVE_CANCEL : (uint8_t)status;
        if (status || atomic_load(&cancelled)) {
            apdu.rlen = 0;
        }
        atomic_store(&request_active, false);
    }
    size_t response_len = (size_t)apdu.rlen + 1;
    if (response_len > FIDO_BLE_MAX_RESPONSE) {
        response_len = 1;
        ctap_resp->init.data[0] = CTAP2_ERR_PROCESSING;
    }
    send_message(request->conn, request->generation, FIDO_BLE_MSG,
                 ctap_resp->init.data, response_len, true);
    if (!connection_valid(request->conn, request->generation) || atomic_load(&cancelled)) {
        reset_authorization();
        previous_owner_ble = false;
    }
    apdu = saved_apdu;
    ctap_req = saved_req;
    ctap_resp = saved_resp;
    led_set_mode(MODE_MOUNTED);
    atomic_store(&external_busy, false);
    xSemaphoreGive(engine_gate);
}

static void worker_task(void *arg) {
    (void)arg;
    card_init_core1();
    ble_request_t request;
    for (;;) {
        if (xQueueReceive(requests, &request, portMAX_DELAY) == pdTRUE) {
            execute_request(&request);
            atomic_store(&request_active, false);
            atomic_store(&command_pending, false);
        }
    }
}

static const ble_uuid128_t control_uuid = BLE_UUID128_INIT(
    0xbb,0x23,0xd6,0x7e,0xba,0xc9,0x2f,0xb4,0xee,0xec,0xaa,0xde,0xf1,0xff,0xd0,0xf1);
static const ble_uuid128_t status_uuid = BLE_UUID128_INIT(
    0xbb,0x23,0xd6,0x7e,0xba,0xc9,0x2f,0xb4,0xee,0xec,0xaa,0xde,0xf2,0xff,0xd0,0xf1);
static const ble_uuid128_t length_uuid = BLE_UUID128_INIT(
    0xbb,0x23,0xd6,0x7e,0xba,0xc9,0x2f,0xb4,0xee,0xec,0xaa,0xde,0xf3,0xff,0xd0,0xf1);
static const ble_uuid128_t revision_uuid = BLE_UUID128_INIT(
    0xbb,0x23,0xd6,0x7e,0xba,0xc9,0x2f,0xb4,0xee,0xec,0xaa,0xde,0xf4,0xff,0xd0,0xf1);

static int gatt_access(uint16_t conn, uint16_t attr, struct ble_gatt_access_ctxt *ctxt, void *arg) {
    (void)attr;
    uintptr_t kind = (uintptr_t)arg;
    if (ctxt->op == BLE_GATT_ACCESS_OP_READ_CHR) {
        const uint8_t length[] = {0, FIDO_BLE_PACKET_SIZE};
        const uint8_t revision = 0x20;
        if (kind == 3) {
            return os_mbuf_append(ctxt->om, length, sizeof(length)) ? BLE_ATT_ERR_INSUFFICIENT_RES : 0;
        }
        if (kind == 4) {
            return os_mbuf_append(ctxt->om, &revision, 1) ? BLE_ATT_ERR_INSUFFICIENT_RES : 0;
        }
        const char *value = kind == 5 ? "Pico Keys" : kind == 6 ? "ESP32-S3 Zero" : "8.0-ble-experimental";
        return os_mbuf_append(ctxt->om, value, strlen(value)) ? BLE_ATT_ERR_INSUFFICIENT_RES : 0;
    }
    if (ctxt->op != BLE_GATT_ACCESS_OP_WRITE_CHR || conn != atomic_load(&connection) || !atomic_load(&paired)) {
        return BLE_ATT_ERR_INSUFFICIENT_AUTHEN;
    }
    uint8_t packet[FIDO_BLE_PACKET_SIZE];
    uint16_t len = OS_MBUF_PKTLEN(ctxt->om);
    if (len > sizeof(packet) || ble_hs_mbuf_to_flat(ctxt->om, packet, sizeof(packet), &len) != 0) {
        return BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN;
    }
    if (kind == 4) {
        if (len != 1 || packet[0] != 0x20 || atomic_load(&command_pending)) {
            return BLE_ATT_ERR_VALUE_NOT_ALLOWED;
        }
        atomic_store(&revision_selected, true);
        return 0;
    }
    if (kind != 1 || !atomic_load(&revision_selected) || !atomic_load(&subscribed)) {
        return BLE_ATT_ERR_UNLIKELY;
    }
    if (len == 3 && packet[0] == FIDO_BLE_CANCEL && !packet[1] && !packet[2]) {
        if (atomic_load(&command_pending)) {
            atomic_store(&cancelled, true);
        }
        fido_ble_rx_reset(&rx);
        ble_npl_callout_stop(&rx_timeout);
        return 0;
    }
    if (atomic_load(&command_pending)) {
        send_error(0x06);
        return 0;
    }
    int rc = fido_ble_rx_feed(&rx, packet, len, board_millis());
    if (rx.active) {
        ble_npl_callout_reset(&rx_timeout, ble_npl_time_ms_to_ticks32(FIDO_BLE_FRAGMENT_TIMEOUT_MS));
    } else {
        ble_npl_callout_stop(&rx_timeout);
    }
    if (rc > 0) {
        send_error((uint8_t)rc);
    } else if (rc == BLE_FRAME_DONE) {
        ble_request_t request = {
            .conn = conn, .generation = atomic_load(&generation),
            .command = rx.command, .length = rx.length,
        };
        memcpy(request.data, rx.data, rx.length);
        atomic_store(&cancelled, false);
        atomic_store(&command_pending, true);
        if (xQueueSend(requests, &request, 0) != pdTRUE) {
            atomic_store(&command_pending, false);
            send_error(0x06);
        }
    }
    return 0;
}

static const struct ble_gatt_svc_def services[] = {
    {
        .type = BLE_GATT_SVC_TYPE_PRIMARY,
        .uuid = BLE_UUID16_DECLARE(0xfffd),
        .characteristics = (struct ble_gatt_chr_def[]) {
            { .uuid=&control_uuid.u, .access_cb=gatt_access, .arg=(void *)1,
              .flags=BLE_GATT_CHR_F_WRITE | BLE_GATT_CHR_F_WRITE_ENC },
            { .uuid=&status_uuid.u, .access_cb=gatt_access, .arg=(void *)2,
              .flags=BLE_GATT_CHR_F_NOTIFY, .val_handle=&status_handle },
            { .uuid=&length_uuid.u, .access_cb=gatt_access, .arg=(void *)3,
              .flags=BLE_GATT_CHR_F_READ },
            { .uuid=&revision_uuid.u, .access_cb=gatt_access, .arg=(void *)4,
              .flags=BLE_GATT_CHR_F_READ | BLE_GATT_CHR_F_WRITE | BLE_GATT_CHR_F_WRITE_ENC },
            {0}
        }
    },
    {
        .type = BLE_GATT_SVC_TYPE_PRIMARY,
        .uuid = BLE_UUID16_DECLARE(0x180a),
        .characteristics = (struct ble_gatt_chr_def[]) {
            { .uuid=BLE_UUID16_DECLARE(0x2a29), .access_cb=gatt_access, .arg=(void *)5, .flags=BLE_GATT_CHR_F_READ },
            { .uuid=BLE_UUID16_DECLARE(0x2a24), .access_cb=gatt_access, .arg=(void *)6, .flags=BLE_GATT_CHR_F_READ },
            { .uuid=BLE_UUID16_DECLARE(0x2a26), .access_cb=gatt_access, .arg=(void *)7, .flags=BLE_GATT_CHR_F_READ },
            {0}
        }
    },
    {0}
};

static void advertise(void);
static int gap_event(struct ble_gap_event *event, void *arg) {
    (void)arg;
    switch (event->type) {
    case BLE_GAP_EVENT_CONNECT:
        atomic_fetch_add(&connection_count, 1);
        atomic_store(&connection_stage, 1);
        if (event->connect.status != 0) {
            atomic_store(&advertise_pending, true);
            break;
        }
        atomic_store(&connection, event->connect.conn_handle);
        atomic_fetch_add(&generation, 1);
        atomic_store(&paired, false);
        atomic_store(&subscribed, false);
        atomic_store(&revision_selected, false);
        fido_ble_rx_reset(&rx);
        {
            struct ble_gap_conn_desc desc;
            struct ble_store_value_sec security;
            if (ble_gap_conn_find(event->connect.conn_handle, &desc) != 0) {
                ble_gap_terminate(event->connect.conn_handle, BLE_ERR_REM_USER_CONN_TERM);
                break;
            }
            struct ble_store_key_sec key = {.peer_addr = desc.peer_id_addr};
            atomic_store(&connection_stage, 2);
            bool known = ble_store_read_peer_sec(&key, &security) == 0 ||
                         ble_store_read_our_sec(&key, &security) == 0;
            atomic_store(&connection_stage, known ? 4 : 3);
            if (!known && !pairing_enabled()) {
                ble_gap_terminate(event->connect.conn_handle, BLE_ERR_REM_USER_CONN_TERM);
            }
            /* Let the central initiate pairing/encryption. Sending a slave
               Security Request here can cross BlueZ's initial Pairing Request.
               WRITE_ENC and the bonded/encrypted checks still gate FIDO I/O. */
        }
        break;
    case BLE_GAP_EVENT_ENC_CHANGE:
        atomic_fetch_add(&encryption_count, 1);
        atomic_store(&encryption_status, event->enc_change.status);
        {
            struct ble_gap_conn_desc desc;
            bool secure = event->enc_change.status == 0 &&
                ble_gap_conn_find(event->enc_change.conn_handle, &desc) == 0 &&
                desc.sec_state.encrypted && desc.sec_state.bonded;
            atomic_store(&paired, secure);
            if (secure) {
                atomic_store(&pairing_open, false);
                ESP_LOGI(TAG, "Encrypted bonded connection ready");
            } else {
                ble_gap_terminate(event->enc_change.conn_handle, BLE_ERR_REM_USER_CONN_TERM);
            }
        }
        break;
    case BLE_GAP_EVENT_DISCONNECT:
        atomic_store(&cancelled, true);
        atomic_store(&connection, BLE_INVALID_CONN);
        atomic_fetch_add(&generation, 1);
        atomic_store(&paired, false);
        atomic_store(&subscribed, false);
        atomic_store(&revision_selected, false);
        atomic_store(&advertise_pending, true);
        fido_ble_rx_reset(&rx);
        ble_npl_callout_stop(&rx_timeout);
        xSemaphoreGive(tx_done);
        atomic_store(&tx_in_flight, false);
        break;
    case BLE_GAP_EVENT_SUBSCRIBE:
        if (event->subscribe.attr_handle == status_handle) {
            atomic_store(&subscribed, event->subscribe.cur_notify != 0);
            if (!event->subscribe.cur_notify) {
                atomic_store(&cancelled, true);
            }
        }
        break;
    case BLE_GAP_EVENT_NOTIFY_TX:
        if (event->notify_tx.attr_handle == status_handle &&
            event->notify_tx.conn_handle == atomic_load(&connection)) {
            atomic_store(&tx_status, event->notify_tx.status);
            atomic_store(&tx_in_flight, false);
            xSemaphoreGive(tx_done);
        }
        break;
    case BLE_GAP_EVENT_REPEAT_PAIRING:
        atomic_fetch_add(&repeat_pairing_count, 1);
        /* A computer can lose its bond while the key still retains it. Only
           the physical pairing window authorizes replacement for this peer. */
        if (pairing_enabled()) {
            struct ble_gap_conn_desc desc;
            if (ble_gap_conn_find(event->repeat_pairing.conn_handle, &desc) == 0 &&
                ble_store_util_delete_peer(&desc.peer_id_addr) == 0) {
                ESP_LOGI(TAG, "Replacing peer bond during physical pairing window");
                return BLE_GAP_REPEAT_PAIRING_RETRY;
            }
        }
        return BLE_GAP_REPEAT_PAIRING_IGNORE;
    case BLE_GAP_EVENT_ADV_COMPLETE:
        atomic_store(&advertise_pending, true);
        break;
    default:
        break;
    }
    return 0;
}

static void advertise(void) {
    if (!ble_hs_synced() || atomic_load(&connection) != BLE_INVALID_CONN) {
        return;
    }
    ble_gap_adv_stop();
    struct ble_hs_adv_fields fields = {0};
    ble_uuid16_t uuid = BLE_UUID16_INIT(0xfffd);
    fields.flags = BLE_HS_ADV_F_BREDR_UNSUP | (pairing_enabled() ? BLE_HS_ADV_F_DISC_GEN : 0);
    fields.uuids16 = &uuid;
    fields.num_uuids16 = 1;
    fields.uuids16_is_complete = 1;
    const char *name = "Pico Key BLE";
    fields.name = (const uint8_t *)name;
    fields.name_len = strlen(name);
    fields.name_is_complete = 1;
    int rc = ble_gap_adv_set_fields(&fields);
    struct ble_gap_adv_params params = {0};
    params.conn_mode = BLE_GAP_CONN_MODE_UND;
    params.disc_mode = pairing_enabled() ? BLE_GAP_DISC_MODE_GEN : BLE_GAP_DISC_MODE_NON;
    if (!rc) {
        rc = ble_gap_adv_start(own_addr_type, NULL, BLE_HS_FOREVER, &params, gap_event, NULL);
    }
    if (rc) {
        ESP_LOGW(TAG, "Advertising failed: %d", rc);
    }
}

static void on_sync(void) {
    if (ble_hs_util_ensure_addr(0) == 0 && ble_hs_id_infer_auto(0, &own_addr_type) == 0) {
        atomic_store(&advertise_pending, true);
    }
}

static void on_reset(int reason) {
    ESP_LOGW(TAG, "NimBLE reset: %d", reason);
    atomic_store(&cancelled, true);
    atomic_store(&paired, false);
    atomic_store(&connection, BLE_INVALID_CONN);
    atomic_fetch_add(&generation, 1);
}

static void host_task(void *arg) {
    (void)arg;
    nimble_port_run();
    nimble_port_freertos_deinit();
}

void picokey_transport_task(void) {
    if (!atomic_load(&ready)) {
        return;
    }
    static bool hold_handled;
    uint32_t now = board_millis();
    if (button_pressed_duration == 0) {
        hold_handled = false;
    }
    if (!hold_handled && button_pressed_duration >= 2000 && !is_busy() && !is_req_button_pending()) {
        hold_handled = true;
        atomic_store(&pairing_started, now);
        atomic_store(&pairing_open, true);
        atomic_store(&advertise_pending, true);
        ESP_LOGI(TAG, "Pairing enabled for 60 seconds");
    }
    if (atomic_load(&pairing_open) && !pairing_enabled()) {
        atomic_store(&pairing_open, false);
        atomic_store(&advertise_pending, true);
        uint16_t conn = atomic_load(&connection);
        if (conn != BLE_INVALID_CONN && !atomic_load(&paired)) {
            ble_gap_terminate(conn, BLE_ERR_REM_USER_CONN_TERM);
        }
    }
    if (atomic_exchange(&advertise_pending, false)) {
        advertise();
    }
    uint32_t timeout;
    if (xQueueReceive(button_requests, &timeout, 0) == pdTRUE) {
        button_wait_start_timeout(timeout);
    }
    if (atomic_load(&cancelled) && atomic_load(&button_outstanding)) {
        cancel_button = true;
    }
    if (atomic_load(&external_busy) && atomic_load(&request_active) &&
        (uint32_t)(now - atomic_load(&last_keepalive)) >= 500) {
        uint8_t status = is_req_button_pending() ? 2 : 1;
        if (send_message(atomic_load(&connection), atomic_load(&generation),
                         FIDO_BLE_KEEPALIVE, &status, 1, false) == 0) {
            atomic_store(&last_keepalive, now);
        }
    }
    if (!is_busy() && !is_req_button_pending()) {
        uint32_t mode = led_get_mode();
        if (pairing_enabled() && (mode == MODE_MOUNTED || mode == MODE_NOT_MOUNTED || mode == MODE_SUSPENDED)) {
            led_set_mode(MODE_BLE_PAIRING);
        } else if (!pairing_enabled() && mode == MODE_BLE_PAIRING) {
            led_set_mode(MODE_MOUNTED);
        }
    }
}

int picokey_transport_init(void) {
    esp_err_t err = nvs_flash_init();
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "NVS unavailable (%s); BLE disabled, USB retained", esp_err_to_name(err));
        return -1;
    }
    engine_gate = xSemaphoreCreateMutex();
    tx_gate = xSemaphoreCreateMutex();
    tx_done = xSemaphoreCreateBinary();
    requests = xQueueCreate(1, sizeof(ble_request_t));
    button_requests = xQueueCreate(1, sizeof(uint32_t));
    if (!engine_gate || !tx_gate || !tx_done || !requests || !button_requests) {
        ESP_LOGE(TAG, "BLE allocation failed");
        return -1;
    }
    err = nimble_port_init();
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "NimBLE init failed: %s", esp_err_to_name(err));
        return -1;
    }
    ble_hs_cfg.sync_cb = on_sync;
    ble_hs_cfg.reset_cb = on_reset;
    ble_hs_cfg.store_status_cb = ble_store_util_status_rr;
    ble_hs_cfg.sm_io_cap = BLE_HS_IO_NO_INPUT_OUTPUT;
    ble_hs_cfg.sm_bonding = 1;
    ble_hs_cfg.sm_sc = 1;
    ble_hs_cfg.sm_our_key_dist = BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;
    ble_hs_cfg.sm_their_key_dist = BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;
    ble_svc_gap_init();
    ble_svc_gatt_init();
    ble_svc_gap_device_name_set("Pico Key BLE");
    ble_svc_gap_device_appearance_set(0);
    int rc = ble_gatts_count_cfg(services);
    if (!rc) {
        rc = ble_gatts_add_svcs(services);
    }
    if (rc || xTaskCreatePinnedToCore(worker_task, "fido_ble", 16384, NULL,
             CONFIG_TINYUSB_TASK_PRIORITY - 2, &worker, 1) != pdPASS) {
        ESP_LOGE(TAG, "BLE service/worker init failed: %d", rc);
        return -1;
    }
    ble_store_config_init();
    ble_npl_callout_init(&rx_timeout, nimble_port_get_dflt_eventq(), receive_timeout, NULL);
    nimble_port_freertos_init(host_task);
    atomic_store(&ready, true);
    ESP_LOGI(TAG, "FIDO BLE ready; hold BOOT for 2 seconds to pair (cyan LED)");
    return 0;
}
