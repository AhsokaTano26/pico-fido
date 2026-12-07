#include "picokeys.h"
#include "apdu.h"
#include "usb.h"
#include "usb/command.h"
#include "emulation.h"
#include "hid/ctap_hid.h"
#include "io.h"
#include "button.h"
#include "ccid/ccid.h"
#include "fs/flash.h"
#include "random.h"
#include "fs/file.h"
#include "../../src/piv/piv_device.h"
#include <assert.h>
#include <stdatomic.h>
#include <stdio.h>
#include <unistd.h>

extern void *cbor_thread(void *);
static bool refuse_worker_launch;
static bool refuse_command_allocation;
void *usb_test_command_malloc(size_t size) {
    if(refuse_command_allocation)return NULL;
    uint8_t *data=malloc(size);assert(data);
    return data;
}
bool usb_card_worker_launch(void *(*worker)(void *)) {
    if(refuse_worker_launch)return false;
    return pthread_create(&hcore1,NULL,worker,NULL)==0;
}
static atomic_bool unloaded;
static int unload_delayed(void) {
    usleep(50000); // external cleanup must finish before the owner is reusable
    atomic_store(&unloaded,true);return 0;
}
static app_t test_app={.unload=unload_delayed};
static atomic_bool waiting,released;
static uint8_t observed[32];
extern void tud_vendor_rx_cb(uint8_t,const uint8_t *,uint16_t);
extern void tud_hid_set_report_cb(uint8_t,uint8_t,hid_report_type_t,const uint8_t *,uint16_t);
extern void ccid_task(void);
extern void hid_task(void);
extern uint8_t last_cmd;
extern CTAPHID_FRAME last_req;
static int private_operation(void) {
    atomic_store(&waiting,true);
    while(!atomic_load(&released))usleep(1000);
    assert(apdu.nc==32);memcpy(observed,apdu.data,32);
    memcpy(res_APDU,observed,32);res_APDU_size=32;return SW_OK();
}
static void inject(uint8_t type,uint8_t seq,const uint8_t *data,size_t size) {
    memset(emul_rx,0,10);emul_rx[0]=type;emul_rx[1]=(uint8_t)size;
    emul_rx[2]=(uint8_t)(size>>8);emul_rx[6]=seq;
    if(size)memcpy(emul_rx+10,data,size);emul_rx_size=(uint16_t)(10+size);
    tud_vendor_rx_cb(ITF_SC_CCID,NULL,0);
}
static void check_interleaved(bool reset) {
    usb_test_clear_io();atomic_store(&waiting,false);atomic_store(&released,false);
    test_app.process_apdu=private_operation;current_app=&test_app;
    uint8_t request[38]={0,0x87,0x11,0x9A,32};
    for(unsigned int i=0;i<32;++i)request[5+i]=(uint8_t)(0x40+i);
    request[37]=0;
    inject(0x6F,11,request,sizeof(request));
    uint8_t *header=apdu.header,*output=res_APDU;
    assert(usb_command_busy());
    for(unsigned int i=0;i<2000 && !atomic_load(&waiting);++i)usleep(1000);
    assert(atomic_load(&waiting));
    uint8_t ping[64]={1,2,3,4,CTAPHID_PING};
    usb_test_hid_block(true);
    tud_hid_set_report_cb(ITF_HID_CTAP,0,0,ping,sizeof(ping));
    assert(apdu.header==header && res_APDU==output && INS(apdu)==0x87);
    size_t size;usb_test_hid(&size);assert(size==0);
    usb_test_hid_block(false);hid_task();
    const uint8_t *bytes=usb_test_hid(&size);
    assert(size==64 && bytes[4]==CTAPHID_ERROR && bytes[7]==6);
    uint32_t before_cancel=apdu_session_epoch();ping[4]=CTAPHID_CANCEL;
    tud_hid_set_report_cb(ITF_HID_CTAP,0,0,ping,sizeof(ping));hid_task();
    assert(apdu_session_epoch()==before_cancel); // a different protocol cannot cancel PIV
    uint8_t intruder[]={0,0xF8,0,0,0};inject(0x6F,12,intruder,sizeof(intruder));
    inject(0x65,13,NULL,0);ccid_task();ccid_task();
    assert(apdu.header==header && res_APDU==output && INS(apdu)==0x87);
    if(reset){usb_test_clear_io();ccid_transport_reset();}
    atomic_store(&released,true);
    for(unsigned int i=0;i<2000 && usb_command_busy();++i){ccid_task();usleep(1000);}
    for(unsigned int i=0;i<10;++i)ccid_task();
    assert(!usb_command_busy());
    assert(!memcmp(observed,request+5,32));
    bytes=usb_test_vendor(&size);
    if(reset)assert(size==0);
    else {
        assert(size==64 && bytes[0]==0x80 && bytes[6]==12 && bytes[7]==0x40);
        assert(bytes[10]==0x81 && bytes[16]==13);
        assert(bytes[20]==0x80 && bytes[26]==11 && bytes[27]==0);
        assert(!memcmp(bytes+30,request+5,32) && bytes[62]==0x90 && bytes[63]==0);
    }
    card_exit();assert(pthread_join(hcore1,NULL)==0);
}
static void check(void *(*worker)(void *)) {
    atomic_store(&unloaded,false);current_app=&test_app;
    uint32_t event=EV_EXIT;queue_add_blocking(&usb_to_card_q,&event);
    pthread_t task;assert(pthread_create(&task,NULL,worker,NULL)==0);
    queue_remove_blocking(&card_to_usb_q,&event);
    assert(event==EV_EXIT+1 && atomic_load(&unloaded) && current_app==NULL);
    assert(pthread_join(task,NULL)==0);
}
static void check_reference_command(void) {
    for(unsigned int i=0;i<13;++i)apdu_session_invalidate();
    uint8_t response[64]={0};apdu.rdata=response;apdu.ne=256;
    current_app=&test_app;
    assert(usb_command_begin(ITF_CCID,apdu_session_epoch()));
    uint32_t event=EV_VERIFY_CMD_AVAILABLE;queue_add_blocking(&usb_to_card_q,&event);
    pthread_t task;assert(pthread_create(&task,NULL,apdu_thread,NULL)==0);
    queue_remove_blocking(&card_to_usb_q,&event);assert(event==EV_VERIFY_CMD_AVAILABLE+1);
    queue_remove_blocking(&card_to_usb_q,&event);
    assert(event==EV_EXEC_FINISHED && finished_data_size==2 && usb_command_finish(ITF_CCID));
    assert(response[0]==0x6F && response[1]==0);
    event=EV_EXIT;queue_add_blocking(&usb_to_card_q,&event);
    queue_remove_blocking(&card_to_usb_q,&event);assert(event==EV_EXIT+1);
    assert(pthread_join(task,NULL)==0);
}
static void check_own_cancel(void) {
    usb_test_clear_io();uint8_t header[5]={0,0x87,0x11,0x9A,0},output[64]={0};
    apdu.header=header;apdu.rdata=output;last_cmd=CTAPHID_CBOR;
    uint8_t cancel[64]={1,2,3,4,CTAPHID_CANCEL};memcpy(&last_req.cid,cancel,4);
    uint32_t epoch=apdu_session_epoch();assert(usb_command_begin(ITF_HID,epoch));
    cancel_button=false;usb_test_hid_block(true);
    cancel[0]=9;tud_hid_set_report_cb(ITF_HID_CTAP,0,0,cancel,sizeof(cancel));
    assert(apdu_session_epoch()==epoch && !cancel_button);
    cancel[0]=1;tud_hid_set_report_cb(ITF_HID_CTAP,0,0,cancel,sizeof(cancel));
    assert(apdu_session_epoch()!=epoch && cancel_button && apdu.header==header && res_APDU==output);
    usb_test_hid_block(false);hid_task();
    size_t size;const uint8_t *bytes=usb_test_hid(&size);
    assert(size==64 && bytes[4]==CTAPHID_CBOR && bytes[7]==0x2D);
    usb_command_completed(epoch);assert(!usb_command_finish(ITF_HID));cancel_button=false;
}
static void check_hid_reset(void) {
    usb_test_clear_io();usb_test_hid_block(true);
    uint8_t ping[64]={1,2,3,4,CTAPHID_PING,0,1,0x42};
    tud_hid_set_report_cb(ITF_HID_CTAP,0,0,ping,64);
    extern void driver_exec_finished_cont_hid(uint8_t,uint16_t,uint16_t);
    driver_exec_finished_cont_hid(ITF_HID_CTAP,1,7);
    ccid_transport_reset();usb_test_hid_block(false);
    for(unsigned int i=0;i<10;++i)hid_task();
    size_t size;usb_test_hid(&size);assert(size==0);
}
static int long_response(void) {
    for(unsigned int i=0;i<465;++i)res_APDU[i]=(uint8_t)i;
    res_APDU_size=465;return SW_OK();
}
static void check_handoff(void) {
    usb_test_clear_io();card_start(ITF_CCID,apdu_thread);
    test_app.process_apdu=long_response;current_app=&test_app;
    uint8_t request[]={0,0xCB,0x3F,0xFF,0};inject(0x6F,21,request,sizeof(request));
    assert(usb_command_busy());
    for(unsigned int i=0;i<2000 && usb_command_busy();++i){ccid_task();usleep(1000);}
    for(unsigned int i=0;i<10;++i)ccid_task();
    size_t size;const uint8_t *bytes=usb_test_vendor(&size);
    assert(size==268 && bytes[266]==0x61 && bytes[267]==209);
    struct apdu saved=apdu;
    card_exit();assert(pthread_join(hcore1,NULL)==0);
    apdu=saved; // reproduce BLE restoring its saved APDU view after handoff
    usb_test_clear_io();uint8_t more[]={0,0xC0,0,0,209};inject(0x6F,22,more,sizeof(more));
    for(unsigned int i=0;i<2000 && usb_command_busy();++i){ccid_task();usleep(1000);}
    for(unsigned int i=0;i<10;++i)ccid_task();bytes=usb_test_vendor(&size);
    assert(size==12 && bytes[10]==0x6A && bytes[11]==0x82);
    card_exit();assert(pthread_join(hcore1,NULL)==0);
}
static void check_piv_feedback(void) {
    char directory[]="/tmp/piv-feedback-XXXXXX";
    assert(mkdtemp(directory) && chdir(directory)==0);
    random_init();low_flash_init();file_scan_flash();piv_device_init();
    uint8_t output[1024]={0};apdu.rdata=output;
    uint8_t select[]={0,0xA4,4,0,5,0xA0,0,0,3,8};
    uint8_t verify[]={0,0x20,0,0x80,8,'1','2','3','4','5','6',0xFF,0xFF};
    uint8_t challenge[]={0,0x87,3,0x9B,4,0x7C,2,0x80,0};
    const uint8_t *commands[]={select,verify,challenge};size_t sizes[]={sizeof(select),sizeof(verify),sizeof(challenge)};
    for(unsigned int i=0;i<3;++i) {
        piv_device_init();led_set_mode(MODE_MOUNTED);
        assert(apdu_process(0,CONST_BYTE_ARRAY(commands[i],sizes[i]))==1);
        assert(process_apdu()==0x9000);
        led_frame_t frame;extern bool picokey_led_frame(uint32_t,led_frame_t *);
        uint8_t settings[PIV_SETTINGS_SIZE];assert(piv_device_settings(settings)==0);
        assert(picokey_led_frame(board_millis(),&frame));
        uint32_t idle=((uint32_t)settings[3]<<16)|((uint32_t)settings[4]<<8)|settings[5];
        assert(frame.rgb==idle); // public SELECT, VERIFY, first challenge do not announce execution/success
    }
}
static void check_hid_worker_launch_failure(void) {
    usb_test_clear_io();refuse_worker_launch=true;
    uint8_t request[64]={9,8,7,6,CTAPHID_MSG,0,5,0,3,0,0,0};
    uint8_t *previous=apdu.header;
    tud_hid_set_report_cb(ITF_HID_CTAP,0,0,request,64);hid_task();
    size_t size;const uint8_t *bytes=usb_test_hid(&size);
    assert(size==64 && bytes[4]==CTAPHID_ERROR && bytes[7]==0x7F);
    assert(apdu.header==previous && !usb_command_busy() && !is_busy());
    refuse_worker_launch=false;usb_test_clear_io();
    tud_hid_set_report_cb(ITF_HID_CTAP,0,0,request,64);
    for(unsigned int i=0;i<2000 && usb_command_busy();++i){hid_task();usleep(1000);}
    for(unsigned int i=0;i<10;++i)hid_task();bytes=usb_test_hid(&size);
    assert(size==64 && bytes[4]==CTAPHID_MSG && !memcmp(bytes+7,"U2F_V2",6));
    card_exit();assert(pthread_join(hcore1,NULL)==0);
}
static void check_hid_public_queries_without_worker(void) {
    refuse_worker_launch=true;
    const uint8_t commands[]={CTAPHID_VERSION,CTAPHID_UUID,CTAPHID_ADMIN};
    for(unsigned int i=0;i<3;++i) {
        usb_test_clear_io();uint8_t request[64]={9,8,7,6,0,0,0,0x80};request[4]=commands[i];
        if(commands[i]==CTAPHID_ADMIN)request[6]=1;
        tud_hid_set_report_cb(ITF_HID_CTAP,0,0,request,64);hid_task();
        size_t size;const uint8_t *bytes=usb_test_hid(&size);
        assert(size==64 && bytes[4]==commands[i] && !usb_command_busy() && !is_busy());
    }
    refuse_worker_launch=false;
}
static void check_hid_otp_apdu_dispatch(void) {
    usb_test_clear_io();uint8_t request[64]={9,8,7,6,CTAPHID_OTP,0,5,0,0xFE,0,0,0};
    tud_hid_set_report_cb(ITF_HID_CTAP,0,0,request,64);
    for(unsigned int i=0;i<2000 && usb_command_busy();++i){hid_task();usleep(1000);}
    for(unsigned int i=0;i<10;++i)hid_task();size_t size;const uint8_t *bytes=usb_test_hid(&size);
    assert(size==64 && bytes[4]==CTAPHID_OTP && bytes[6]==2 && bytes[7]==0x6D && bytes[8]==0);
    assert(!usb_command_busy() && !is_busy());card_exit();assert(pthread_join(hcore1,NULL)==0);
}
static void check_hid_snapshot_failure(void) {
    usb_test_clear_io();refuse_command_allocation=true;
    uint8_t request[64]={9,8,7,6,CTAPHID_MSG,0,5,0,3,0,0,0};
    tud_hid_set_report_cb(ITF_HID_CTAP,0,0,request,64);hid_task();
    size_t size;const uint8_t *bytes=usb_test_hid(&size);
    assert(size==64 && bytes[4]==CTAPHID_MSG && bytes[6]==2 && bytes[7]==0x6A && bytes[8]==0x84);
    assert(!usb_command_busy() && !is_busy());
    refuse_command_allocation=false;usb_test_clear_io();
    tud_hid_set_report_cb(ITF_HID_CTAP,0,0,request,64);
    for(unsigned int i=0;i<2000 && usb_command_busy();++i){hid_task();usleep(1000);}
    for(unsigned int i=0;i<10;++i)hid_task();bytes=usb_test_hid(&size);
    assert(size==64 && bytes[4]==CTAPHID_MSG && !memcmp(bytes+7,"U2F_V2",6));
    card_exit();assert(pthread_join(hcore1,NULL)==0);
}
static void ccid_wait(void) {
    for(unsigned int i=0;i<2000 && usb_command_busy();++i){ccid_task();usleep(1000);}
    for(unsigned int i=0;i<10;++i)ccid_task();assert(!usb_command_busy());
}
static void check_otp_minimum_config(void) {
    uint8_t select[]={0,0xA4,4,0,7,0xA0,0,0,5,0x27,0x20,1};
    inject(0x6F,60,select,sizeof(select));ccid_wait();
    uint8_t config[57]={0,1,1,0,52};config[5]=0x42;
    uint16_t crc=0xFFFF;
    for(size_t i=5;i<55;++i){crc^=config[i];for(unsigned int bit=0;bit<8;++bit)crc=(uint16_t)((crc>>1)^((crc&1)?0x8408:0));}
    crc=(uint16_t)~crc;config[55]=(uint8_t)crc;config[56]=(uint8_t)(crc>>8);
    usb_test_clear_io();inject(0x6F,61,config,sizeof(config));ccid_wait();
    size_t size;const uint8_t *bytes=usb_test_vendor(&size);
    assert(size>=12 && bytes[size-2]==0x90 && bytes[size-1]==0);
    card_exit();assert(pthread_join(hcore1,NULL)==0);
}
static void check_short_payload_consumers(void) {
    uint8_t select_fido[]={0,0xA4,4,0,8,0xA0,0,0,6,0x47,0x2F,0,1};
    inject(0x6F,62,select_fido,sizeof(select_fido));ccid_wait();
    uint8_t auth[71]={0,2,7,0,66};auth[69]=255;
    usb_test_clear_io();inject(0x6F,63,auth,sizeof(auth));ccid_wait();
    size_t size;const uint8_t *bytes=usb_test_vendor(&size);
    assert(size==12 && bytes[10]==0x67 && bytes[11]==0);
    uint8_t select_oath[]={0,0xA4,4,0,7,0xA0,0,0,5,0x27,0x21,1};
    inject(0x6F,64,select_oath,sizeof(select_oath));ccid_wait();
    apdu.nc=0;apdu.data=NULL;
    assert(current_app && current_app->process_apdu);
    apdu.header=(uint8_t[]){0,5,0,0};
    assert(current_app->process_apdu()==0x6700);
    uint8_t rename[]={0,5,0,0};usb_test_clear_io();inject(0x6F,65,rename,sizeof(rename));ccid_wait();
    bytes=usb_test_vendor(&size);assert(size==12 && bytes[10]==0x67 && bytes[11]==0);
    card_exit();assert(pthread_join(hcore1,NULL)==0);
}
static void hid_wait(void) {
    for(unsigned int i=0;i<2000 && usb_command_busy();++i){hid_task();usleep(1000);}
    for(unsigned int i=0;i<10;++i)hid_task();assert(!usb_command_busy());
}
static void check_hid_short_le_continuation(void) {
    uint8_t request[64]={9,8,7,6,CTAPHID_MSG,0,5,0,3,0,0,1};
    usb_test_clear_io();
    tud_hid_set_report_cb(ITF_HID_CTAP,0,0,request,sizeof(request));hid_wait();
    size_t size;const uint8_t *bytes=usb_test_hid(&size);
    const uint8_t first[]={0x55,0x61,5};
    assert(size==64 && bytes[4]==CTAPHID_MSG && bytes[6]==sizeof(first));
    assert(!memcmp(bytes+7,first,sizeof(first)));
    uint8_t first_report[64];memcpy(first_report,bytes,sizeof(first_report));
    request[8]=0xC0;request[11]=5;
    usb_test_clear_io();
    tud_hid_set_report_cb(ITF_HID_CTAP,0,0,request,sizeof(request));hid_wait();
    bytes=usb_test_hid(&size);
    const uint8_t remaining[]={0x32,0x46,0x5F,0x56,0x32,0x90,0};
    assert(size==64 && bytes[4]==CTAPHID_MSG && bytes[6]==sizeof(remaining));
    assert(!memcmp(bytes+7,remaining,sizeof(remaining)));
    for(size_t i=7+sizeof(first);i<64;++i)assert(first_report[i]==0);
    for(size_t i=7+sizeof(remaining);i<64;++i)assert(bytes[i]==0);
    card_exit();assert(pthread_join(hcore1,NULL)==0);
    puts("PASS: HID short-Le GET RESPONSE preserves every byte and zeroes report padding");
}
static void check_hid_partial_timeout(void) {
    const uint8_t commands[]={CTAPHID_MSG,CTAPHID_CBOR};
    for(size_t i=0;i<sizeof(commands);++i) {
        uint8_t request[64]={9,8,7,6,0,0,60};request[4]=commands[i];
        usb_test_clear_io();
        tud_hid_set_report_cb(ITF_HID_CTAP,0,0,request,sizeof(request));
        assert(!usb_command_busy() && !is_busy());
        usleep(600000);hid_task();
        size_t size;const uint8_t *bytes=usb_test_hid(&size);
        assert(size==64 && bytes[4]==CTAPHID_ERROR && bytes[7]==CTAP1_ERR_MSG_TIMEOUT);
        assert(hid_transport_idle() && !usb_command_busy() && !is_busy());
        card_exit();assert(pthread_join(hcore1,NULL)==0);
    }
    puts("PASS: abandoned HID fragments expire without retaining a busy command");
}
int main(int argc,char **argv) {
    if(argc>1 && (!strcmp(argv[1],"otp_minimum") || !strcmp(argv[1],"short_payload") ||
                 !strcmp(argv[1],"hid_continuation") || !strcmp(argv[1],"partial_timeout"))) {
        char directory[]="/tmp/usb-payload-XXXXXX";
        assert(mkdtemp(directory) && chdir(directory)==0);
        random_init();low_flash_init();file_scan_flash();
        usb_init();inject(0x62,1,NULL,0);for(unsigned int i=0;i<10;++i)ccid_task();
        if(!strcmp(argv[1],"otp_minimum"))check_otp_minimum_config();
        else if(!strcmp(argv[1],"short_payload"))check_short_payload_consumers();
        else if(!strcmp(argv[1],"hid_continuation"))check_hid_short_le_continuation();
        else check_hid_partial_timeout();
        return 0;
    }
    if(argc>1 && !strcmp(argv[1],"cancel")) {
        usb_init();check_own_cancel();puts("PASS: matched CBOR cancellation retains input and queues status");return 0;
    }
    queue_init(&usb_to_card_q,sizeof(uint32_t),64);
    queue_init(&card_to_usb_q,sizeof(uint32_t),64);
    check(cbor_thread);check(apdu_thread);
    usb_init();inject(0x62,1,NULL,0);
    for(unsigned int i=0;i<10;++i)ccid_task();
    check_interleaved(false);check_interleaved(true);
    check_reference_command();
    check_own_cancel();
    check_hid_reset();
    check_handoff();
    check_piv_feedback();
    check_hid_worker_launch_failure();
    check_hid_public_queries_without_worker();
    check_hid_otp_apdu_dispatch();
    check_hid_snapshot_failure();
    puts("PASS: real USB ownership, cancellation, reset, handoff, cleanup and PIV feedback");
    return 0;
}
