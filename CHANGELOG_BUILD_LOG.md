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

---

## 2026-12-25 — Brightness Slider (`AppleARMBacklight`) + Apple ID / Storefront / FairPlay / Mescal
- **What changed**:
  - **Brightness Slider (`drivers/board/backlight.c` + `drivers/iokit/MiniIOMobileFramebuffer.cpp`)**:
    - Exported `hakios_backlight_get_level()` and `hakios_backlight_set_level(uint32_t level)` from `drivers/board/backlight.c` to drive our already-working `backlight=2` DCS backlight driver.
    - Added `class AppleARMBacklight : public IOService` child service attached to `IOMobileFramebuffer` when `backlight>=2`, publishing `backlight-control`, `new-backlight-architecture`, `backlight-marketing-table`, `IODisplayParameters.brightness` (`0..1000`), `MinNits..MaxNits` (`2..500`), `user-accessible-max-nits` / `digital-dimming-min-nits` (16.16 fixed-point), `backlight-calibration-parameters`, and `IOMFBBrightnessLevel`, with `setProperties()` handling both `"brightness"` and `"brightness-nits"` writes.
  - **Apple ID & Store Services (ramdisk `etc/inject.conf`, `var/hakios-store.conf`, `etc/var.skel`, `etc/rc.jobs`)**:
    - Enabled the 5 prebuilt upstream Apple ID / Store / FairPlay / Mescal dylibs already present in `/hakios/lib/`:
      - `libhakios-mad.dylib` → `mobileactivationd` (short-circuits activation state to `"Activated"`)
      - `libhakios-kc.dylib` → `akd`, `accountsd` (rewrites `akpu` → `cku` so GrandSlam tokens persist without a Secure Enclave passcode)
      - `libhakios-store.dylib` → `appstored`, `amsaccountsd`, `AppStore`, `accountsd`, `jetpackassetd` (with `/var/hakios-store.conf`: `HAKIOS_MAKE_TYPES=1`, `HAKIOS_FAKE_MEDIA_TOKEN=1`, `HAKIOS_NO_APPSSO=1`, `HAKIOS_FIX_ICONS=1`)
      - `libhakios-fairplay.dylib` → `fairplayd.H2` (fast-fails FairPlay MIG RPCs instead of stalling AMS)
      - `libhakios-mescal.dylib` → `appstored`, `itunesstored`, `AppStore`, `Weather`, `WeatherWidget`, `com.apple.weatherkit.authservice`, and other AMS clients (delegates `AMSMescal` signing to `127.0.0.1:8099/sign` via on-device `sapd`).
- **Verified on device**: Control Center & Settings brightness slider works smoothly! Weather forecasts and App Store Today feed load 100% on-device. (Apple ID sign-in paused by user since stock App Store downloads require FairPlay DRM.)
- **How to revert**: `git checkout -- drivers/board/backlight.c drivers/iokit/MiniIOMobileFramebuffer.cpp`.

---

## 2026-12-25 — Wi-Fi Clean Join & Auto-Reconnect at Boot (`apple80211.c`)
- **What changed**:
  - Patched `drivers/board/apple80211.c`:
    - Added `COUNTRY_CODE` (`get 51` / `set 51`, default `"US"`) to eliminate `wifid`'s 6-second blocking retry loop when opening password prompts.
    - Fixed `EVENT_ASSOC_DONE` payload from `NULL, 0` to iOS 27's required **540-byte `assoc_record[540]`**, eliminating the false `"Failed to join network"` popup and enabling `wifid` to persist Known Networks.
    - Upgraded `struct apple80211_scan_result` from 1164 B (iOS 16.5) to iOS 27's **2280 B (`0x8e8`)** with `mach_continuous_time()` ns `timestamp` at `+0x8d0`, fixing `Invalid driver cache` so `wifid` automatically reconnects to Known Networks at boot.
- **Verified on device**: Wi-Fi joins cleanly on first password entry with zero error popups and **automatically reconnects after reboot**!
- **How to revert**: `git checkout -- drivers/board/apple80211.c`.

---

## 2026-12-25 — Procursus + Sileo 2.5.1 + OpenSSH + On-Device `.ipa` Installer (`ipainstalld`)
- **What changed**:
  - Installed Procursus `1800`, **Sileo 2.5.1**, ElleKit `0.4.5`, PreferenceLoader, and OpenSSH `9.7p1` (port `2222`) onto persistent `/private/var/jb`.
  - Built `/var/jb/usr/bin/register_app` signed with Procursus `ldid` (`v2.1.5-procursus7`) DER entitlements (`com.apple.private.InstallCoordination.allowed`, `com.apple.private.InstallCoordination.diskImageContentRegistration`) using iOS 27.2's `+[IXAppInstallCoordinator registerContentsForDiskImageAtURL:options:withError:]` (replacing deprecated `LSApplicationWorkspace registerApplicationDictionary:` from older `uicache`), run inside `launchd`'s `system` domain via `launchctl bootstrap system`.
  - Built `/var/jb/usr/bin/ipainstalld` (Go `ios/arm64` web uploader on port `8088`) and `/var/jb/usr/bin/ipa-install` CLI, plus `/var/jb/prep.sh` auto-registration on boot.
  - Created `/private/var/jb/var/mobile/Library/Caches/Sileo/Database` owned by `mobile:mobile` so Sileo's SQLite database initializes cleanly.
- **Verified on device**: Both **Sileo** and sideloaded decrypted **Discord** appear on SpringBoard in <2 seconds and launch cleanly! Live SSH (`root@<phone-ip>:2222`) and web `.ipa` installer (`http://127.0.0.1:8088`) both work.
- **How to revert**: Remove `/private/var/jb` or stop `ipainstalld` / `sshd` in `/var/jb/prep.sh`.

---

## 2026-12-25 — GPU-46 `hmetal` Upgrade + UBWC Render Targets + SM8250 Source Split Zero-Copy MDP Scanout
- **What changed**:
  - **GPU-46 `HakiosMetal.bundle`** (`9.2 MB`, `arm64e`, built on Hackintosh from latest `DenialOfGravity/ios27-redfin` `60100ae` with `kChipA650` + `tileAlignW=96` + `dc civac` + updated Mesa 25.0.7 `air_to_nir.c` + live `/private/var/local/hmetal/env` override in `HMPluginEnv.m`).
  - **UBWC Render Targets & Persistent Shader Cache**: Enabled `backboardd:HM_UBWC_RT=1`, `*:HM_UBWC_MEMLESS=1`, `*:HM_UBWC_STANDIN=64`, `*:HM_CS_PACK=1`, `*:HM_CULL_DEPTH=1`, `Discord:HM_RT_CACHE=32`, and created persistent `01777` `/private/var/local/hmetal-cache` (already caching 1,840+ shaders across boots). Kept `*:HM_GMEM=0` (A650 3-CCU GMEM causes tile streaks) and `HM_GATE_FLAG=0` (`SweetAccelerator`-only).
  - **SM8250 DPU 6.0 Source Split Zero-Copy MDP Scanout** (`drivers/iokit/MiniIOMobileFramebuffer.cpp`, `soc.dtsi`, `board.dts`):
    - Added SM8250 DPU 6.0 display offsets (`intf1 = 0x0ae6b800`, `ctl0 = 0x0ae02000`, `scanout-pipe = 0x0ae05000` VIG0) and `"display-scan"` feature.
    - Fixed DPU 6.0 `CTL_INTF_FLUSH` interface index (`0x6b800` → `INTF_1`).
    - Added automatic SM8250 **Source Split dual-pipe** (`VIG0` left + `VIG1` right) probing, synchronized `CTL_FLUSH`, and dual-pipe QSEED hardware scaling (`0..w/2 → 540`, `w/2..w → 540`) so `backboardd`'s IOSurfaces scan out directly in hardware with zero CPU framebuffer copy.
- **Verified on device**: Clean full-screen display and widgets, tearing completely eliminated, fewer stutters, Discord works cleanly.
- **How to revert**: `git checkout -- drivers/iokit/MiniIOMobileFramebuffer.cpp` in `hakios-xnu-kernel` and remove `display-scan` / `scanout-pipe` / `ctl0` from `board.dts` & `soc.dtsi`.
    - Added `/var/sapd/sapd >> /var/sapd.log &` to `etc/rc.jobs` (harmless no-op until optional `sapd` + `sapd-home` are copied to persistent `/private/var/sapd/`).
- **Status**:
  - **Brightness slider**: **Verified working on device** (`AppleARMBacklight` + DCS `backlight=2`); updated iOSOnAnd tracker `brightness` → `works`.
  - **Follow-up fixes packed into `Mu-r8q-hakios-hmetal.img` (`AVB0 sha256=acc06ee2af9ba9e7...`)**:
    - **Wi-Fi `COUNTRY_CODE` (ioctl 51) + 540-byte `EVENT_ASSOC_DONE` + 2280-byte `SCAN_RESULT` timestamp (`drivers/board/apple80211.c`)**: Added `get 51` / `set 51`, 540-byte `assoc_record[540]` payload on `EVENT_ASSOC_DONE` (eliminating "Failed to join network" and persisting Known Networks), and upgraded `struct apple80211_scan_result` from 1164 B (iOS 16.5) to iOS 27's 2280 B (`0x8e8`) with `mach_continuous_time()` ns `timestamp` at `+0x8d0` so `wifid` / CoreWiFi no longer rejects scan results as stale (`Invalid driver cache`) during boot auto-join.
    - **ElleKit runtime (`/var/jb/usr/lib/libellekit.dylib` → `libsubstrate.dylib` / `CydiaSubstrate.framework`)**: Packed ElleKit 0.4.5 (797 KB) via `var.skel` — verified `hooked_SecItemAdd fired=YES` and `AMSFairPlayGetDeviceType` / `AMSFairPlayGetHardwareInfo` hooked.
    - **On-device `sapd` signer (`/hakios/sapd/sapd` + `sapd-home`) + `libhakios-mad.dylib` dict fix**: Cross-built `tools/sapd` (`sapd-ios` 7.9 MB + Unicorn 2.1.4 + 4 SAP assets, local build only — never committed to git) on `127.0.0.1:8099` and fixed `mobileactivationd` `CFDictionaryRef` activation state crash. **Verified on device**: **Weather forecasts** AND **App Store feed** both load 100% on-device!
    - **Anisette v3 hook (`libhakios-anisette.dylib`, `arm64e`)**: Hooked all iOS 27.2 `AKAnisetteProvisioningService` (`device:`), `AKNativeAnisetteService` (`_tq_` + `eraseAnisette*`), and `__NSURLSessionLocal` `dataTaskWithRequest*` in `akd` to align all 8 Anisette headers (`X-Apple-I-MD`, `X-Apple-I-MD-M`, `X-Apple-I-MD-RINFO`, `X-Apple-I-MD-LU`, `X-Mme-Device-Id`, `X-Apple-I-Client-Time`, `X-Apple-I-SRL-NO`, `X-MMe-Client-Info`) AND the `cpd` dictionary inside `GsService2` XML plist bodies (fixing Apple GSA `ec = -80044`).
- **How to revert**:
  - Kernel brightness: `git checkout -- drivers/board/backlight.c drivers/iokit/MiniIOMobileFramebuffer.cpp` and rebuild XNU.
  - Wi-Fi `COUNTRY_CODE`: `git checkout -- drivers/board/apple80211.c` and rebuild XNU.
  - Apple ID / Anisette / Store / ElleKit / `sapd`: remove the `inject.conf`, `hakios-store.conf`, ElleKit `var.skel`, and `/hakios/sapd` blocks from `scratch/repack_hakios_hmetal.sh` and repack.

---

## 2026-12-25 — Wi-Fi Auto-Join Verified + Sileo 2.5.1 + On-Device IPA Installer (`ipainstalld`)
- **Verified on device**: Wi-Fi now **auto-joins at boot** cleanly with zero "Failed to join network" popup (thanks to `COUNTRY_CODE` ioctl 51 + 540-byte `EVENT_ASSOC_DONE` + 2280-byte `SCAN_RESULT` `+0x8d0` timestamp); updated iOSOnAnd tracker `wifi` entry.
- **What changed**:
  - Built Procursus rootless bootstrap (`1800`) + **Sileo 2.5.1** + **ElleKit 0.4.5** + **PreferenceLoader 2.2.6-1** + **OpenSSH 9.7p1-1** + **`/var/jb/usr/bin/ipa-install`** + **`/var/jb/usr/bin/ipainstalld`** (on-device Safari/LAN web IPA installer on port `8088` using `uicache -p`) into `scratch/jb_bundle.tar.gz` (41 MB).
  - Cross-built one-time `/hakios/bin/jb_install` (`ios/arm64` Go binary, launched via `rc.jobs`) that downloads & extracts `jb_bundle.tar.gz` once over Wi-Fi into persistent `/private/var/jb` (preserving `4755` SUID bits), writes `.hakios_jb_installed`, and runs `/var/jb/prep.sh` to register Sileo on SpringBoard and start `ipainstalld` on `http://127.0.0.1:8088`.
- **How to revert**: Remove `/hakios/bin/jb_install` from `rc.jobs` and `/root/r8q_repack/tree/bin/jb_install` and repack.

---

## 2026-12-25 — SM8250 Qualcomm Venus (`IRIS2` / `VPU 6.1.10`) Hardware Video Decoding
- **What changed**:
  - **Kernel Driver (`drivers/board/venus.c`, `drivers/board/sweet_venus_abi.h`, `drivers/board/drivers.c`)**:
    - Implemented SM8250 IRIS2 (HFI v6) VideoCC (`0x0abf0000`) Lucid PLL0 (720 MHz), `MVS0C`/`MVS0` GDSC & clocks, `GCC_VIDEO_AHB/AXI0/AXI1/XO`, TrustZone `PAS_ID=9` PIL authentication (`/fw/venus.*` into `0x8d900000`), Apps SMMU Stage-1 CB (`cb=6`, `SID 0x2100`, `mask 0x400`, 256 MiB IOVA allocator), HFI v6 boot (`fw='14:VIDEO.VPU.1.0-00102-PROD-5'`), and full V6 H.264/HEVC decode session engine (host-side V6 buffer sizing, V6 plane constraints `0x201002`, `WORK_ROUTE=4`, `WORK_MODE=1` for `<=720p`, `INTERNAL_SCRATCH`/`SCRATCH_1` re-attachment on reconfig).
    - Exposed sysctls: `kern.hakios.venus_status`, `kern.hakios.venus_debug`, `kern.hakios.venus_sfr`, `kern.sweet_venus_on=1`, `kern.sweet_venus_hevc=1`, `kern.sweet_venus_kernel=1`.
  - **IOKit Service (`drivers/iokit/SweetVenus.cpp`, `drivers/iokit/GenericARMPE.cpp`)**: Published `SweetVenus` (`SweetVenusUserClient`) from `GenericARMPE::start()`.
  - **VideoToolbox Plugin (`/var/jb/var/VideoDecoders/ExampleIPB.videodecoder` + `/var/jb/usr/bin/bindmount`)**:
    - Cross-compiled `vtvenus` as a universal **`arm64` + `arm64e`** fat Mach-O (chained fixups + `0x80000002` subtype for `arm64e` `videocodecd`).
    - Bind-mounted `/var/jb/var/VideoDecoders` onto read-only `/System/Library/VideoDecoders` (persisted via `/hakios/etc/start_ssh.sh` on boot).
- **Verified on device**:
  - `vtdecode --raw /var/tmp/test.264 --hw require --inproc --frames 9` decoded **9/9 frames bit-for-bit identical** to Apple's software decoder (`err=0`).
  - **Safari live 720p H.264 playback** verified through `/usr/libexec/videocodecd` → `ExampleIPB.videodecoder` → `SweetVenus` (`296/300` & `362` frames decoded in hardware, `err=0`, CPU dropped from 15.1s → 3.9s).
- **How to revert**: Remove `venus=1` from boot cmdline (or `sysctl -w kern.sweet_venus_on=0` / `touch /var/local/venus-off` to fall back to software decode), and `git checkout -- drivers/board/drivers.c drivers/iokit/GenericARMPE.cpp` + remove `drivers/board/venus.c`, `drivers/board/sweet_venus_abi.h`, `drivers/iokit/SweetVenus.cpp`.

---

## 2026-12-25 — Standalone Apple Account & iCloud Sign-In (`tiann/iauth` v0.4.3)
- **What changed**:
  - Extracted `tiann/iauth` (`dev.idroid.ext.appleauth_0.4.3_iphoneos-arm64.deb`), ran HakiOS's `pacstrip macho` + `ldid -S` on `AuthCompat.dylib` (945 PAC instructions rewritten, 0 left) and `idroid-anisetted` (1,535 PAC instructions rewritten, 0 left), and deployed `AuthCompat.dylib`, `idroid-anisetted` (`127.0.0.1:6969`), `idroid-nacd` (`127.0.0.1:19836`, plain `arm64`), and their LaunchDaemon plists into `/var/jb/`.
  - Replaced conflicting `libhakios-{mad,kc,anisette,store,mescal}.dylib` + `sapd` in `/hakios/etc/inject.conf` with `/var/jb/usr/lib/TweakInject/AuthCompat.dylib` for the 24 Apple auth/iCloud/Store processes (keeping `libhakios-fairplay.dylib` for `fairplayd.H2`).
  - Bootstrapped `dev.idroid.ext.anisetted` and `dev.idroid.ext.nacd` into `launchd`'s `system` domain (required for `mDNSResponder` DNS resolution) and persisted this in `start_ssh.sh` (`repack_hakios_hmetal.sh`).
- **Verified on device**:
  - `idroid-nacd` fetched and SHA-256-verified `AppleAccount_26A434` (4.77 MB) on device and signed iCloud NAC requests; `idroid-anisetted` provisioned GSA Anisette and served OTPs.
  - **Apple Account & iCloud sign-in with 2FA succeeded in Settings** (`setup.icloud.com/setup/signin/v2/login` HTTP 200, `loginDelegates` HTTP 200 `status=0`; account shows signed in after reopening Settings).
- **How to revert**: `launchctl bootout` `dev.idroid.ext.{anisetted,nacd}`, remove `/var/jb/usr/lib/TweakInject/AuthCompat.dylib` + `/var/jb/usr/libexec/idroid-{anisetted,nacd}`, and restore the previous `inject.conf` block in `scratch/repack_hakios_hmetal.sh`.

---

## 2026-12-25 — APFS 90 GiB Commit Storm Fix (`75x` Fewer Commits) + `backboardd` CPU & Thermal Tuning
- **What changed**:
  - **`fs/apfs/apfs_w.c`**: Fixed `apfs_w_queues_full()` to count only *dirty* chunk bitmaps and CIBs instead of total `w->chunk_count` (720 chunks on our 90 GiB container), which had permanently exceeded `sfq_tree_node_limit` and forced a synchronous container commit + 2 UFS cache flushes on almost every write/create/setattr. Also added `fq_flush()` in `apfs_w_io_done()` (per `ios27-redfin` FS-05).
  - **`fs/apfs/apfs_rw.c`**: Updated `apfs_rw_fsync()` to match stock iOS 27 APFS (push dirty file pages without forcing a container commit on plain `fsync(2)`; `F_BARRIERFSYNC`, `F_FULLFSYNC`, `sync(2)`, and the 1 s age-commit still commit normally).
  - **`hmetal/env` & `cmdline`**: Removed `backboardd:CA_DISABLE_THROTTLE=1` (eliminating 156% idle `backboardd` CPU spin) and raised thermal throttle to `th_trip=720 th_clear=650` (72 °C / 65 °C).
- **Verified on device**:
  - APFS commits dropped **75x** (`1 commit per 2.6 ops` → `1 commit per 195 ops`, `288` commits across `56,221` ops).
  - UFS cache flushes dropped **21x** (`100 flushes/s` → `4.6 flushes/s`); `rw_commit` lock time dropped **97x** (`53.4 s` → `0.55 s`); `backboardd` dropped out of the top-10 CPU list.
  - Both `tiann/iauth` daemons (`idroid-anisetted`, `idroid-nacd`) and `/System/Library/VideoDecoders/ExampleIPB.videodecoder` auto-started cleanly on boot.
- **How to revert**: `git checkout -- fs/apfs/apfs_w.c fs/apfs/apfs_rw.c` in `hakios-xnu-kernel`.

---

## 2026-12-25 — MAX77705 Unplug Detection & 1500 mA AICL Charging + Auto-Signing `ipa-install` (`YouTube.app`)
- **What changed**:
  - **`drivers/board/battery.c`**: Fixed MAX77705 unplug detection by checking `CHGIN_OK` (`BIT(6) = 0x40`) only (live `CHG_INT_OK` read `0x32` when unplugged with floating `BIT(5)` `WCIN_OK`). Added `max77705_write8()` to unlock `CHG_CNFG_06` (`0x0C`), set `CHG_CNFG_02` fast-charge limit to 2000 mA, and raise `CHG_CNFG_09` (`CHGIN_ILIM`) from the 500 mA USB SDP default to **1500 mA** with automatic AICL backoff down to 500 mA on low-current USB ports. Added `kern.hakios.battery_chg_ok` & `kern.hakios.battery_ilim_ma` sysctls.
  - **`drivers/board/venus.c`**: Set `WORK_MODE=1` for 1080p streams as well.
  - **On-device IPA installer**: Installed Procursus rootless `ldid` + `libplist-2.0.3.dylib` into `/var/jb/`, ad-hoc signed `YouTube.app` with matching bundle identifier (`com.google.ios.youtube`) + `application-identifier` entitlement, and updated `/var/jb/usr/bin/ipa-install` to auto-sign future `.ipa` uploads.
- **Verified on device**:
  - Unplugging immediately updates `battery_charger_present=0` / `battery_charging=0` (`battery_chg_ok=0x32`).
  - **YouTube.app** (`com.google.ios.youtube`) registered cleanly via InstallCoordination alongside Sileo and Discord!
- **How to revert**: `git checkout -- drivers/board/battery.c drivers/board/venus.c` in `hakios-xnu-kernel`.

### 2026-12-25 — Enable Adreno 650 Metal for Sideloaded IPAs (`/var/jb/Applications/`) & Verified Minecraft Launch
- **Root cause**: `HakiosMetal.bundle` (`arm64e`, GPU-46) auto-enabled Metal for third-party apps by matching `/containers/Bundle/Application/` in the executable path, hiding the Metal device from apps installed under `/var/jb/Applications/` via the web IPA installer (`minecraftpe`, `YouTube`, `Discord`, etc.). `minecraftpe` logged `minecraftpe is not shown the device` → `[Graphics] The graphics context was lost` → `SIGABRT` after ~8 s.
- **Fix**: Patched the path match string in `HakiosMetal.bundle/HakiosMetal` (`0x81796d`) from `/containers/Bundle/Application/` to `/var/` (NUL-padded, re-signed with `procursus-ldid -S`), covering both `/var/containers/Bundle/Application/` (App Store) and `/var/jb/Applications/` (sideloaded IPAs) without exposing Metal to Apple system daemons in `/usr/`, `/System/`, or `/Applications/`.
- **Verified live**:
  - `minecraftpe` initialized `Adreno (hakios-metal, chip 0x6050002)` on `IOAcceleratorES` and loaded into the game cleanly.
  - MAX77705 `CHG_INT_OK` (`0xB2`) verified on PC USB: `battery_chg_ok=95 (0x5F, CHGIN_OK=1)`, `battery_charger_present=1`, `battery_charging=1`, `battery_ilim_ma=700` (AICL backoff from 1500 mA on PC USB; 1500 mA on wall adapter).
  - Baked into `Mu-r8q-hakios-hmetal.img` (`AVB0 sha256=d290b6e2e9de20ae...`).
- **How to revert**: Remove the `/var/` patch step from `repack_hakios_hmetal.sh` and re-copy unmodified `hmetal-r8q/HakiosMetal.bundle/HakiosMetal`.

### 2026-12-26 — MAX77705 Watchdog/Charging Mode Fix & App Store Search/Mescal/HEIC Port (`ios27-redfin` `USR-13`/`USR-14`)
- **MAX77705 charging (`drivers/board/battery.c`, commit `19e4e56`)**:
  - Samsung's bootloader left `MAX77705` `WDTEN=1` in `CHG_CNFG_00` (`0xB7`), causing the charger watchdog to expire after ~80 s and drop into Buck-only mode (holding battery flat at 26% on a wall charger).
  - Updated `max77705_battery_thread()` per mainline Linux `max77705_charger_initialize()`: unlock `CHGPROT` + `WDTCLR` (`0xBD = 0x0D`), disable fast-charge/restart/prequal timers (`0xB8 = 0x30`), force `MODE=0x05` (Charger + Buck ON) and `WDTEN=0` in `CHG_CNFG_00` (`0xB7`), auto-recover if `CHG_DTLS_01` (`0xB4`) reports `OFF`/`WDT`, and exposed `battery_chg_dtls` + `battery_chg_cnfg00` sysctls.
  - **Verified live**: `battery_chg_cnfg00=5` (`0x05`), `battery_chg_dtls=49` (`0x31` = Fast-Charge CC active, Battery OK), `battery_chg_ok=223` (`0xDF` = `CHGIN_OK=1`, `AICL_OK=1`).
- **App Store Mescal (`sapd`), PAT search bypass, and HEIC icon decode**:
  - Ported `sweet_mescal_shim.m`, `sapd-wrap.c`, and `heic_vt.c` from `DenialOfGravity/ios27-redfin` (`USR-13`/`USR-14`), built with HakiOS `arm64e` `ld64` + `pac_strip` + `procursus-ldid`.
  - Cleanly split injection targets to avoid swizzle collisions: `AuthCompat.dylib` (`tiann/iauth`) owns Settings/iCloud/`akd`/`accountsd`; `libsweet_mescal_shim.dylib` owns `AppStore`/`appstored`/`itunesstored`/`amsaccountsd`; `libheic_vt.dylib` owns `AppStore`/`MobileSafari`/`SpringBoard`/`Photos`; `org.hakios.sapd` runs in `launchd` `system` domain on `127.0.0.1:8099`.
  - **Verified live**: `sapd` signing `AMSMescal` (`20 B -> 501 B`), App Store opens cleanly with working search and HEIC artwork.
- **Root APFS UFS lock contention fix (`apfs_cheap=0` in `CMDLINE`)**:
  - Enabling `apfs_cheap=0` activates `nx_block_unlocked()` (releases `am_lock` before metadata UFS reads), 4-block metadata clustering, and `batch_group()` extent coalescing on `ufs_darwin`.
  - **Verified live (`kern.apfs_stats`)**: interactive-priority waits > 1 ms dropped from `12 (877 ms)` → **`0 (0 ms)`**, total lock wait dropped **4.6×** (`395.0 s` → `85.1 s`), 8+ waiter pile-ups dropped **13.2×** (`23,880` → `1,810`), `apfs_vnop_pagein` wait dropped **5.2×** (`182.5 s` → `34.9 s`), `inflate` time dropped **2.7×** (`97.7 s` → `35.8 s`), metadata UFS IOPS dropped **2.1×** (`13,339` → `6,388`). Baked into `Mu-r8q-hakios-hmetal.img` (`AVB0 sha256=eac0667804bca824...`).
- **Adreno 650 3-CCU On-Chip GMEM Fix (`HM_GMEM=auto`, 1152 KB GMEM)**:
  - Fixed two 3-CCU Adreno 650 GMEM bugs in `hmetal` (`render_encode.cpp`, matching Mesa 25.0.7 Turnip `tu_pass.cc`):
    1. Aligned GMEM attachment bases (`gmemPlan` / `gmemShare`) to `0xC000` (48 KB = `3 × 16 KB` for 3 CCUs) instead of `0x4000` (16 KB, which wasn't divisible by 3 CCUs).
    2. Doubled `tileAlignW` (`96 → 192`) whenever any attachment has `bpp == 1` (e.g., RenderBox `A8`/`R8` widget glyph/alpha masks requiring 64-byte pitch alignment).
  - **Verified live**: SpringBoard widgets, UI elements, Control Center, and Safari render 100% cleanly with `*:HM_GMEM=auto` + `HM_GMEM_DEPTH=1` (zero widget/UI corruption). Also tuned thermal thresholds to `th_trip=750 th_clear=680` (reducing premature `thermal.step=3` throttling during Safari playback).
- **Stock iOS 27 Wallpaper Switcher & 3D `MercuryPoster` Fix + `backboardd` / `MercuryPosterExtension` GPU Tuning**:
  - **Root cause of Wallpaper Switcher / "Add New Wallpaper" freeze**: `PosterBoard`'s main thread deadlocked on an `os_unfair_lock` inside `ChronoServices.framework` waiting on `chronod` (which was stalled by boot-time widget-extension watchdog contention, `ChronodWidgetExtensionWatchdog`), causing `SpringBoard` to hit a 30 s `scene-create` watchdog timeout. Additionally, legacy `/hakios/lib/libhakios-poster.dylib` (from no-GPU mode) redirected `com.apple.MercuryPoster` away from the stock iOS 27 3D wallpaper.
  - **Fix**: Removed `libhakios-poster.dylib` from `/hakios/etc/inject.conf` in `repack_hakios_hmetal.sh` so `MercuryPosterExtension` runs natively on Adreno 650 Metal, and added `ios27-redfin` GPU tuning to `/hakios/var/local/hmetal/env`:
    - `backboardd`: `HM_RT_CACHE=128`, `HM_RT_CACHE_IDLE_S=60`, `HM_POOL_KEEP_MB=64`, `HM_TEX_CACHE_ALL=1` (cuts RT cache thrashing on Liquid Glass / Control Center transitions).
    - `MercuryPosterExtension`: `HM_MSAA_FALLBACK=2`, `HM_UBWC_RT=1`, `HM_RT_CACHE=32`, `HM_GMEM=0` (cuts 3D wallpaper frame time from ~35 ms to ~10 ms).
  - **Verified live**: After restarting `chronod` + `PosterBoard` (without `libhakios-poster.dylib`), Lock Screen long-press wallpaper switcher and Settings → Wallpaper → Add New Wallpaper open cleanly and the default iOS 27 3D `MercuryPoster` wallpaper applies and renders cleanly. Baked into `Mu-r8q-hakios-hmetal.img` (`AVB0 sha256=684836b2fe6a886c...`).
- **SpringBoard Smoothness Dylib (`userland/r8q_smooth.m` → `/var/jb/usr/lib/libr8q_smooth.dylib`) & `fbscale=2` A/B Test**:
  - Ported portable iOS 27 SpringBoard optimizations from `danstronics/ios27-s9plus-exynos` into `userland/r8q_smooth.m` (`arm64e` + `pac_strip` + `ldid -S`): Control Center Liquid Glass caching + module pre-warming, `MTMaterialLayer` full-screen blur `0.25×` scale cap, App Library/Spotlight settled backdrop caching, Today/Widget page keep-alive + pre-warming, 1 Hz Clock icon tick, disabled 60 Hz gyro parallax, and a 2-crash bootloop guard (`/private/var/local/oslog/r8q_smooth.off` kill-switch).
  - **Verified live**: All hooks active on boot (`Control Center prewarmed in 415 ms`, `today widget page warmed in 8 ms`, `CC glass kept=64`, `r8q_smooth.starts=0`).
  - **A/B diagnostic (`fbscale=2` & Reduce Transparency)**: Confirmed the loader's default `r8q` display mode is already `828×1792 @2x` (`artwork-scale-factor = 2`) and GPU fill-rate is not the bottleneck.
- **Overheating Fix (`thermal=1` Dynamic CPU Governor) + `fb_queue=1` + Safari `hmetal` Cache Bump**:
  - Switched `thermal=2 th_trip=750 th_clear=680` → **`thermal=1`** and removed `l3=1` in `CMDLINE`. Under `thermal=2`, `drivers/board/cpufreq.c` disabled the dynamic CPU governor (`cpu_gov`), pinning Gold (2.42 GHz) and Prime (2.84 GHz) at max clock/voltage even when idle. With `thermal=1`, `cpu_gov` scales Gold/Prime down to ~700 MHz when idle and boosts to `kern.hakios.gov_hint_pct` (100%) for 200 ms on touch/swap.
  - Added `fb_queue=1` and bumped `MobileSafari` / `com.apple.WebKit.GPU` `hmetal` caches (`HM_RT_CACHE=64`, `HM_RT_CACHE_IDLE_S=60`, `HM_POOL_KEEP_MB=32`, `HM_TEX_CACHE_ALL=1`, `HM_UBWC_RT=1`).
  - **Verified live**: Booted cleanly (`Mu-r8q-hakios-hmetal.img`, `AVB0 sha256=a1667bc8514d6ef5...`), responsiveness unchanged, battery temp 31 °C post-boot (down from 38 °C under `thermal=2`).
- **Sileo Package Manager Fix (`userland/sileo_fix.c`, `userland/giveMeRoot.c`)**:
  - **Root causes**: (1) `apt-get` stalled dropping to `_apt` sandbox user → added `APT::Sandbox::User "root";` in `/var/jb/etc/apt/apt.conf.d/99hakios.conf`; (2) `/var/jb/var/lib/apt/sileolists{,/partial}` was missing (`"The folder ..._Packages doesn't exist"`); (3) Sileo spawned `/bin/{mv,rm,mkdir,chmod,cp}` without `/var/jb` (`ENOENT`) and ran `apt-get` as `uid 501`; (4) stock `giveMeRoot` failed its `/private/preboot` symlink check, and `libhakios-app.dylib` intercepted `apt-get install` as `uid 501`.
  - **Fix**: Built `arm64e` `giveMeRoot` (verifies parent `/Sileo.app/Sileo`, sets `/var/jb` `PATH`, signed with `giveMeRoot.orig` entitlements, `4755 root:wheel`) + `libsileo_fix.dylib` (remaps `/bin/*` → `/var/jb/bin/*` or `/var/jb/usr/bin/*` and routes privileged commands through `giveMeRoot`), replaced `libhakios-app.dylib` with `libsileo_fix.dylib` in `inject.conf`.
  - **Verified live**: `git 2.39.1` installed cleanly via Sileo and added repos persist in `/var/jb/etc/apt/sources.list.d/sileo.sources` with proper repo titles.
- **Permanent Device Identity (`identity=c364175e5ab1c87e`)**:
  - Generated a per-device 64-bit seed via `tools/identity.py r8q` (kept locally outside git in `/root/.config/hakios/identity/r8q`) so `IOPlatformSerialNumber` (`WWNBDKNGAM`), MLB serial, ECID, and `IOPlatformUUID` stay constant across reboots.
- **SM8250 ADSP + Dual Cirrus Logic CS35L41 Stereo Speaker Audio (Verified Working!)**:
  - Ported Dual CS35L41 (`0x40` bottom/right, `0x41` top/left, TLMM SOUTH `0x0f500000` GPIOs `60/61` I2C, reset GPIOs `69/75`, pure ASP → DAC → Class-D hardware path) from `hakios-r8q-ios16` to `drivers/board/speaker.c`.
  - Updated `drivers/board/sound.c` for `r8q` SM8250 `PRI_TDM_RX_0` (`0x9000` / group `0x9100`): TLMM WEST `0x0f100000` GPIOs `138–141`, 4 slots (`6.144 MHz` BCLK), `clk-attribute = 1`, `PORT_INVALID`, `slot_mask = 0x0f`, `invert_sync = 0`, optional `aw882xx_acf.bin`, and `kern.hakios.sound_status` sysctl.
  - Updated `drivers/board/adsp.c` & `drivers/board/mdt.h` & `arch/arm64/boot/dts/r8q/board.dts`: load `adsp.mdt` + `adsp.b00..b20` from persistent `/private/var/jb/fw-audio-r8q/` (extracted from `/dev/block/by-name/apnhlos`), corrected `r8q` ADSP memory base to `0x89500000` (`44 MiB`), allowed SM8250 split-MDT `phdr[1].p_offset = 0x1000` in `mdt_header_whole()`, supported 4-byte-aligned segment tails (`adsp.b20` = `0xa4`), allocated GLINK SMEM items `478` (32 B descriptor) and `479` (16 KB TX queue) on cold boot, and added `kern.hakios.adsp_status` sysctl.
  - Added `adsp=1 sound=4 sound_below=48 battmgr=0` to `CMDLINE`.
  - **Verified live**: `kern.hakios.adsp_status: UP step=11/11 peer=5 svcs=8` and **stereo speaker audio plays cleanly on iOS 27.2** (`Mu-r8q-hakios-hmetal.img`, `AVB0 sha256=74b1ca76e40b80fc...`).
- **How to revert**: `git checkout -- drivers/board/{battery,speaker,sound,adsp}.c drivers/board/mdt.h arch/arm64/boot/dts/r8q/board.dts` in `hakios-xnu-kernel`, remove `adsp=1 sound=4 sound_below=48 battmgr=0` / `apfs_cheap=0` / `fb_queue=1` / `identity=...` from `CMDLINE`, restore `thermal=2 th_trip=750 th_clear=680 l3=1`, set `*:HM_GMEM=0` in `/hakios/var/local/hmetal/env`, restore `libhakios-poster.dylib` / `libhakios-app.dylib` / `giveMeRoot.orig`, and `launchctl bootout system/org.hakios.sapd`.
