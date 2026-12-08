/*
 * sensorhub — sample QNX 8.0 project used to demonstrate qnxscope.
 *
 * A tiny Neutrino message-passing server: clients send a reading
 * request, the server replies with the latest (simulated) sensor value
 * and a monotonic timestamp. A periodic timer pulse drives sampling.
 *
 * Build with QNX SDP 8.0:  source ~/qnx800/qnxsdp-env.sh && make
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/neutrino.h>
#include <sys/dispatch.h>

#define ATTACH_NAME "sensorhub"
#define PULSE_CODE_SAMPLE 1

typedef struct {
    uint16_t type;      /* 1 = read request */
    int32_t  value;     /* sensor value x100 */
    uint64_t stamp_ns;  /* CLOCK_MONOTONIC nanoseconds */
} reading_msg_t;

static uint64_t now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

int main(void) {
    name_attach_t *attach = name_attach(NULL, ATTACH_NAME, 0);
    if (attach == NULL) {
        perror("name_attach");
        return EXIT_FAILURE;
    }

    /* Periodic sampling pulse every 500 ms. */
    struct sigevent ev;
    SIGEV_PULSE_INIT(&ev, attach->coid, SIGEV_PULSE_PRIO_INHERIT, PULSE_CODE_SAMPLE, 0);
    timer_t timer;
    if (TimerCreate(CLOCK_MONOTONIC, &ev, &timer) == -1) {
        perror("TimerCreate");
        return EXIT_FAILURE;
    }
    struct itimerspec its = { .it_value = {0, 500000000}, .it_interval = {0, 500000000} };
    TimerSettime(timer, 0, &its, NULL);

    int32_t latest = 0;
    printf("[sensorhub] listening on '%s'\n", ATTACH_NAME);
    for (;;) {
        reading_msg_t msg;
        struct _msg_info info;
        int rcvid = MsgReceive(attach->chid, &msg, sizeof(msg), &info);
        if (rcvid == -1) {
            perror("MsgReceive");
            break;
        }
        if (rcvid == 0) { /* pulse: take a (simulated) sample */
            latest += 7;
            continue;
        }
        msg.value = latest;
        msg.stamp_ns = now_ns();
        if (MsgReply(rcvid, 0, &msg, sizeof(msg)) == -1) {
            perror("MsgReply");
        }
    }
    name_detach(attach, 0);
    return EXIT_SUCCESS;
}
