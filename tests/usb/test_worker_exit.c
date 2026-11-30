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
    card_start(ITF_CCID,apdu_thread);usb_send_event(EV_CMD_AVAILABLE);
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
    assert(usb_send_command(apdu_session_epoch()));
    for(unsigned int i=0;i<2000 && usb_command_busy();++i){ccid_task();usleep(1000);}
    for(unsigned int i=0;i<10;++i)ccid_task();
    size_t size;const uint8_t *bytes=usb_test_vendor(&size);
    assert(size==268 && bytes[266]==0x61 && bytes[267]==209);
    struct apdu saved=apdu;
    card_exit();assert(pthread_join(hcore1,NULL)==0);
    apdu=saved; // reproduce BLE restoring its saved APDU view after handoff
    usb_test_clear_io();uint8_t more[]={0,0xC0,0,0,209};inject(0x6F,22,more,sizeof(more));
    process_apdu();apdu_finish();extern void driver_exec_finished_ccid(uint8_t,uint16_t);
    driver_exec_finished_ccid(ITF_SC_CCID,apdu_next());
    for(unsigned int i=0;i<10;++i)ccid_task();bytes=usb_test_vendor(&size);
    assert(size==12 && bytes[10]==0x6A && bytes[11]==0x82);
}
static void check_piv_feedback(void) {
    char directory[]="/private/tmp/piv-feedback-XXXXXX";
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
int main(int argc,char **argv) {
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
    puts("PASS: real USB ownership, cancellation, reset, handoff, cleanup and PIV feedback");
    return 0;
}
