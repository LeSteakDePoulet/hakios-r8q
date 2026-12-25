# Galaxy S20 FE 4G (`r8q` / SM8250) — iOS 27.2 Build & Change Log

Chronological log of every kernel, driver, GPU, storage, and partition change, what worked on device, and how to revert each change cleanly.

---

## Baseline (Pre-2026-12-24)
- **Image**: `Mu-r8q-hakios.img` (Dec 15, 2026, prebuilt kernel with `wifi_pcie` + `lx_mhi.c` + Turnip/SweetMetal2).
- **Working**: Boot to SpringBoard, touch (`stm_fts`), buttons, battery (`MAX77705`), thermal (`TSENS`), QCA6390 PCIe0 Wi-Fi (`ath11k` + MHI).
- **Broken / Missing**: Very slow UI (Turnip + SweetMetal2), 6 RenderBox home screen icon streaks, no persistence (`var_store` / `ramfs`), Slide-to-Power-Off rebooted instead of powering off, brightness slider greyed out.
- **Partition layout (`/dev/block/sda`)**: `#36 userdata` (53.6 GiB), `#37 darwin` (13.0 GiB iOS 27 System), `#38 darwin16` (40.6 GiB iOS 16). GPT backup saved at `scratch/sda_gpt.bak` and stock GPT at `backup/sda_gpt_stock.bin`.

---

## 2026-12-24 — Direct `hmetal` GPU Port (Adreno 650, Zero Vulkan Layer)
- **What changed**:
  - Built Mesa 25.0.7 + AIR frontend and `hmetal` (`HakiosMetal.bundle`, `arm64e`, ad-hoc signed) on Intel macOS Hackintosh (`matteo@192.168.0.21`) over native `HakiosGPU` IOKit transport (`iokit_transport.cpp`).
  - Added `kChipA650` (`0x06050002`, 3 SPs, 3 CCUs, 1152 KiB GMEM, `tileAlignW=96`, `tileMaxW=960`, `highestBankBit=16`), fixed non-power-of-two `tileAlignW=96` alignment in `render_encode.cpp`, added ARM64 `dc civac` cache maintenance + `0x7c` guard in `iokit_transport.cpp`, and set `HM_ENV_ROOT` to `/hakios/var/local/hmetal`.
  - Precompiled **239 Adreno 650 `.stage` shaders** (`QuartzCore.metallib` + `RenderBox.metallib`) via host `hm-seed` (`25.0.7+r8q-a650`) into `/hakios/var/local/hmetal/cache-seed/`.
  - Config in `/hakios/var/local/hmetal/env`: `*:HM_GMEM=0`, `*:HM_UBWC_RT=0`, `HM_DEFER=1`, `CA_BACKDROP_SCALE=2`, persistent cache at `/private/var/local/hmetal-cache`.
- **Verified on device**: Home screen icons render cleanly (fixed RenderBox icon streaks); smoother SpringBoard scrolling and animations.
- **How to revert**: Restore `Mu-r8q-hakios.img` (Dec 15) to `/dev/block/by-name/boot`.

---

## 2026-12-24 — Fresh XNU 12377 Kernel Build + `PSCI_SYSTEM_OFF` Shutdown
- **What changed**:
  - Set up WSL2 XNU 12377 build environment (`/root/hakios-xnu-kernel`, `/root/xnu-12377-hakios`, `TOOLCHAIN=cctools` via L1ghtmann `ld64`).
  - Patched `bsd/kern/kern_shutdown.c` to invoke `PSCI_SYSTEM_OFF` (`0x84000008`) on halt/power-off.
  - Updated `hakios-r8q/board.dts` + `soc.dtsi` with DCS backlight (`min=10`, `max=1023`, `msb-first`, `dispcc-mdss-gdscr=0x3000`, `dispcc-mdss-ahb-cbcr=0x2080`).
- **Verified on device**: Slide-to-Power-Off cleanly powers off the phone.
- **Regressions introduced** (root-caused later the same day):
  - Wi-Fi stopped working (Dec 8 `hakios-xnu-kernel` branch lacked `qca6390_pcie.c` + `lx_mhi.c`).
  - Buttons stopped working (`hakios-r8q/board.dts` had `pon = <0x808>` instead of `PM8150` slave 0 `pon = <0x008>`).
  - Brightness slider still greyed out in Control Center.
- **How to revert**: Flash `Mu-r8q-hakios.img` or `Mu-r8q-hakios-perf.img` to `boot`, or revert `bsd/kern/kern_shutdown.c` in `/root/xnu-12377-hakios`.

---

## 2026-12-24 — Native In-Kernel R/W APFS Persistence on 94.2 GiB `userdata` (Removed iOS 16)
- **What changed**:
  - **GPT Repartition (`/dev/block/sda`)**: Copied 13.0 GiB `darwin` (iOS 27 System) to end of disk (`27809792..31217663`), deleted `#38 darwin16` (40.6 GiB iOS 16), and expanded `#36 userdata` to **94.2 GiB** (`3116288..27809791`).
  - **UFS Driver (`drivers/board/ufs.c`)**:
    - Bound `userdata` (from block 0) to `/dev/ufs_darwin_var` and `/dev/rufs_darwin_var` via `ufshc_set_write_window()` when `ufs_write=1` + `ufs_native=1` on boards without a 20 GiB `darwin` layout.
    - Fixed `pmap_assert_free` panic on boot #2 (from concurrent `ufs_worker` threads colliding on legacy `buf_map()` for the same UPL, per `ios27-redfin` FS-03 + DSP-05): switched `ufs_var_strategy()` to `buf_map_range_with_prot(bp, &mapped, is_write ? VM_PROT_READ : VM_PROT_DEFAULT)` + `buf_unmap_range(bp)`.
  - **APFS Template & Cmdline**: Built `apfsprogs/mkapfs`, generated a **90 GiB** sparse APFS template (`var-apfs-90g.tmpl`, 1.3 MB) into `/etc/var-apfs.tmpl`, and set `var_apfs=1 var_store=new` in `cmdline`.
  - **Debug helper (`osfmk/kern/debug.c`)**: Added opt-in `panic_halt=1` boot-arg so panics stay on screen when debugging (inactive unless `panic_halt=1` is passed).
- **Verified on device**: Boots cleanly to SpringBoard across reboots, wallpaper loads, **Settings → General → About shows 94 GB available**, and user data persists across reboots.
- **How to revert**:
  - Partition table: restore `scratch/sda_gpt.bak` (or `backup/sda_gpt_stock.bin`) via `sgdisk --load-backup=... /dev/block/sda` in TWRP (note: `darwin` was moved to sector `27809792`).
  - Kernel: revert `drivers/board/ufs.c` via `git checkout -- drivers/board/ufs.c` and change `var_apfs=1 var_store=new` back to `var_store=1` in `scratch/repack_hakios_hmetal.sh`.

---

## 2026-12-25 — Buttons Fix (`pon = <0x008>`) + QCA6390 PCIe0/MHI Wi-Fi Port + WPA3/AKM Fix
- **What changed**:
  - **Buttons (`hakios-r8q/board.dts`)**: Changed `pon = <0x808>` (non-existent `PMXPRAIRIE` slave 8) to `pon = <0x008>` (`PM8150` slave 0 `qcom,power-on@800` per `phone.dts`). **Verified working on device!**
  - **QCA6390 PCIe0 + MHI Wi-Fi**:
    - Ported `lx_mhi.c`, `mhi_host.{c,h}`, `lx_pci.c`, `lx_sae.{c,h}` + LinuxKPI PCI/MHI patches from `dekefake/hackios-op8pro` into `kernel/lx/`, enabled `pci pcic mhi` in `kernel/lx/build.sh`, added `akm`/`address` to `include/board/sta.h`, and rebuilt `ath11k.o` (602 KB, 0 stubs).
    - Added `drivers/board/qca6390_pcie.{h,c}` with verified Dec 18 `r8q` fixes (`tlmm_south` `0x0f500000` for GPIO 90 `WLAN_EN`, `smpa5=1900 mV`, no `smpa4` vote, SMMU `wifi-stream = <0x1c01 0x0>` in `r8q/soc.dtsi`) and wired `over_pci` + QRTR carrier + `RADIO_TABLES = 64` in `drivers/board/lx.c` and `drivers/board/wifi.c`. **Verified scanning Wi-Fi networks on device!**
    - Patched `drivers/board/apple80211.c`: added iOS 27 656-byte `ASSOCIATE` struct decoder (`u32` `auth_lower`/`auth_upper` at `+0x8/+0xc`, shifting `ssid_length..key` by +4 bytes vs iOS 16.5's 592-byte struct), removed `auth_refused()` gate, and populated `what->akm` from `asked->auth_upper`.
- **Verified on device**: Power/Volume buttons work (`pon = <0x008>`), QCA6390 Wi-Fi scans and connects on iOS 27.2 (cosmetic "Failed to join network" popup may appear while connecting, but association and network connectivity succeed), alongside 94 GB persistent APFS `/private/var`, `PSCI_SYSTEM_OFF` shutdown, and direct `hmetal` GPU.
- **How to revert**:
  - Buttons: revert `pon = <0x008>` in `hakios-r8q/board.dts`.
  - Wi-Fi: `git checkout -- drivers/board/lx.c drivers/board/wifi.c drivers/board/apple80211.c include/board/lx.h include/board/sta.h kernel/lx/ arch/arm64/boot/dts/r8q/soc.dtsi` and remove `drivers/board/qca6390_pcie.{c,h}`.
