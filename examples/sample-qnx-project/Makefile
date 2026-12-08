# sensorhub — QNX SDP 8.0 build (qcc)
#   source ~/qnx800/qnxsdp-env.sh
#   make                        # AArch64 (default)
#   make TARGET=gcc_ntox86_64   # x86-64
#   make image                  # mkifs IFS image for QEMU

TARGET ?= gcc_ntoaarch64le
QCC ?= qcc
CFLAGS ?= -Wall -Wextra -O2

all: sensorhub

sensorhub: main.c
	$(QCC) -V$(TARGET) $(CFLAGS) -o $@ main.c

image: sensorhub
	mkifs -v sensorhub.build sensorhub.ifs

clean:
	rm -f sensorhub sensorhub.ifs

.PHONY: all image clean
