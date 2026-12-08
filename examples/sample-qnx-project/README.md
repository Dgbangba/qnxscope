# sensorhub — sample QNX 8.0 project

A minimal QNX Neutrino message-passing server (name_attach + MsgReceive/MsgReply + timer pulse sampling). It is the sample input for `qnxscope check` and the binary whose QNX evidence `qnxscope inspect` verifies after a qcc build.

## Build & run

- **QNX version:** QNX SDP 8.0 (QNX Everywhere, free for non-commercial use)
- **Target:** AArch64 — QEMU or target hardware (`gcc_ntoaarch64le`); x86-64 via `make TARGET=gcc_ntox86_64`
- **Toolchain:** qcc (QNX SDP 8.0)

```bash
source ~/qnx800/qnxsdp-env.sh
make            # builds ./sensorhub
make image      # builds sensorhub.ifs with mkifs (boot under QEMU)
```

Run `./sensorhub` on the QNX target/QEMU image; it attaches the name `sensorhub` and replies to reading requests.

## Verify with qnxscope

```bash
python3 -m qnxscope check .                          # readiness report
python3 -m qnxscope inspect ./sensorhub --expect qnx # QNX evidence in the binary
```
