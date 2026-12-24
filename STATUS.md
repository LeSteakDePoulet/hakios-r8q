# Hardware & System Status — Samsung Galaxy S20 FE 4G (`r8q`)

This page tracks **what works**, **how it works** (drivers, hardware registers, and boot-args), and **what does not work yet** on the **Samsung Galaxy S20 FE 4G (`SM-G780G`, Snapdragon 865 `SM8250` / `kona`, 6 GB RAM)** running **HakiOS (XNU) + iOS 27.2 (`24B119`)**.

---

## Summary Matrix

| Subsystem | Status | Boot-arg / Driver | Notes |
| --- | --- | --- | --- |
| **UEFI Chainload (`Mu-Silicium` → `loader.efi`)** | Working | `Mu-r8q.img` + `BootShim` | Boots via stock `boot` partition with AVB v2 footer; `vbmeta` untouched |
| **XNU Kernel & SMP (7 CPU cores)** | Working | `bootcpu=7 cpus=7` | All 7 secondary + boot cores online (Kryo 585, ARMv8.2-A) |
| **UFS Storage (`ufs_darwin` APFS)** | Working | `ufs=2 root_apfs=ufs_darwin` | Native UFS HCI at `0x01d84000`, mounts APFS root + Data |
| **Display (Framebuffer)** | Working | UEFI GOP (`1080×2400`) | Linear BGRA8888 framebuffer handed off from UEFI |
| **GPU — Adreno 650 (`0x06050002`)** | Working | `gpu=1` (`drivers/board/adreno.c`) | 21/21 init steps pass, GMU + SMMU + zap shader up, 0 GPU faults |
| **Metal 3D Acceleration (`hmetal` direct Metal → Mesa 25.0.7 AIR → `ir3` → Adreno 650 PM4)** | Working | `metal=1`, `/hakios/var/local/hmetal/env` (`HM_GMEM=0`, `HM_UBWC_RT=0`, `HM_DEFER=1`, `CA_BACKDROP_SCALE=2`) | Direct Metal driver (`HakiosMetal.bundle`, 9.1 MB, zero Vulkan layer) over native `HakiosGPU` (`iokit_transport.cpp` with seed-based `dc civac`), `kChipA650` (`0x06050002`, 3 SPs / 3 CCUs, `tileAlignW = 96`), 239 precompiled QuartzCore+RenderBox shaders in `cache-seed` + persistent `/private/var/local/hmetal-cache`. Alternative Turnip + `metal2vulkan` (`SweetMetal2`) stack also supported. |
| **SpringBoard & App Launches** | Working | `HakiosMetal.bundle` | Stable boot, unlock, and app rendering with sandboxed `ShaderCache` fallback and duplicate IOSurface BO refcounting |
| **Touchscreen (`stm_fts`)** | Working | `touchscreen=1` (`drivers/board/stm_fts.c`) | Multi-touch over QUPv3 SPI/I2C (`stm,fts_touch`) |
| **Hardware Buttons (Power / Vol+ / Vol-)** | Working | `buttons=1` (`buttons-pmic`) | Power, Volume Up, Volume Down via SPMI PMIC |
| **Battery Fuel Gauge & Charging Status** | Working | `battery=1` (`drivers/board/battery.c`) | MAX77705 over bit-bang I2C (`gpio28`/`gpio29`), shows real % & charging in iOS |
| **CPU Frequency Scaling (`cpufreq-epss`)** | Working | `cpufreq=1` (`drivers/board/cpufreq.c`) | Scales up to 1.80 / 2.42 / 2.84 GHz (~3.4× speedup) |
| **Thermal Throttling (`TSENS`)** | Working | `thermal=2 th_trip=680 th_clear=620` | Reads SM8250 TSENS (`0x0c263000`, `0x0c265000`), throttles >68 °C and recovers <62 °C |
| **Wi-Fi (QCA6390 PCIe0 / `ath11k`)** | Working | `wifi=1 wifi_mac=02:11:22:33:44:55` | QCA6390 over SM8250 PCIe RC0 + MHI with `/fw/amss.bin`; joins WPA2 networks |
| **Backlight Control (DCS)** | Working | `backlight=2` | Brightness adjustable from Control Center |
| **Bluetooth (QCA6390 UART)** | In progress | `bt=2` (`drivers/board/bt_uart.c`) | RPMh rails (`smpa4`/`smpa6`/`smpa5`/`smpc8`/`rfclka1`), `BT_EN` (GPIO 76 SOUTH), and GCC HWCG fixed; UART HCI handoff still needs debugging |
| **Audio (Speakers / Mic / Earphone)** | Not working yet | — | LPASS / SoundWire / codec (`wcd938x` / speaker amp) not yet configured in `board.dts` |
| **Camera / Sensors (IMU) / Cellular** | Not working yet | — | Not brought up yet |

---

## How Each Working Subsystem Works

### 1. Boot Chain & Partition Layout
- **UEFI**: `Mu-Silicium` (`r8qPkg`) is prepended with a 176-byte `BootShim.bin` and appended with the HakiOS payload (`loader.efi` + XNU kernel + `root26-darwin.apfs` ramdisk + `flashboot.apfs`) and `r8q.dtb`, wrapped in a standard Android `boot.img` with an AVB v2 footer signed with a local RSA-4096 key.
- **`vbmeta` / `vbmeta_samsung`**: **Never modified.** Only `/dev/block/by-name/boot` is flashed from TWRP.
- **Root filesystem**: Stored on a dedicated `darwin` GPT partition (`ufs_darwin`) formatted as APFS, mounted directly by XNU's native UFS driver (`ufs=2 root_apfs=ufs_darwin`).

### 2. Adreno 650 GPU & Metal (`gpu=1 metal=1 metal_profile=1`)
- **Kernel driver (`drivers/board/adreno.c`)**:
  - Brings up SM8250 Adreno 650 (`chip_id = 0x06050002`, 3 SPs, 3 CCUs, `highest-bank-bit = 16`, real GMEM = **1152 KiB** = `SZ_1M + SZ_128K`).
  - Loads `a650_sqe.fw`, `a650_gmu.bin`, and TrustZone zap shader (`a650_zap.*`) from `/fw/` inside `root26-darwin.apfs`.
  - All 21 initialization steps pass with zero SMMU/GPU faults.
- **Userspace Metal (`HakiosMetal.bundle`: Turnip Vulkan + `metal2vulkan` + `SweetMetal2`)**:
  - Adapted from `Jagaimozito/ios-vayu` (`ios27` branch) and built via `.github/workflows/metal-ios27-r8q.yml` on `macos-15`.
  - Key Adreno 650 / `r8q` fixes in `userland/turnip/patches/0102-r8q-hakios-gpu-kmd.patch` and `userland/metal2/SweetMetal2.mm`:
    - Mapped `HK_HAKIOS_IMPORT_HOST` to `0x7c` (`BoardGPU.cpp` `kHakiosHost`), with Adreno 650 defaults (`0x06050002`, 1152 KiB GMEM, `gmem_base = 0` matching `adreno.c`, `highest_bank_bit = 16`, `macrotile_mode = 1`).
    - Linked `libvulkan_freedreno.dylib` with `-Wl,-fixup_chains` and stamped Mach-O `cpusubtype = 0x80000002` (`arm64e`) so iOS 27.2 `dyld` loads Turnip natively.
    - Fixed `WaitFence` deadline clock to use `mach_continuous_time()` (matching `BoardGPU.cpp`'s `millisecondsUntil()`).
    - Added per-handle BO refcounting for duplicate `HK_HAKIOS_SURFACE` imports to prevent premature `HK_DRM_GEM_CLOSE` / `VK_ERROR_DEVICE_LOST`.
    - Fixed `ShaderCache` sandbox fallback in `SweetMetal2.mm` by probing actual file creation instead of `access(W_OK)`.
    - Sets `TU_DEBUG=noubwc` via `/var/local/mtl2-env` (avoiding UBWC 4.0 crashes while keeping full on-chip GMEM speed and no disk logging overhead).

### 3. Battery Status (`battery=1`)
- **Driver (`drivers/board/battery.c` — `max77705_battery_thread`)**:
  - Uses software bit-bang I2C (`i2c_gpio.h`) on TLMM NORTH `gpio28` (SDA) and `gpio29` (SCL).
  - Polls the **MAX77705** fuel gauge at I2C slave `0x36` (`RepSOC`, `VCELL`, `Temp`, `AvgCurrent`, `FullCapRep`, `RepCap`, `Cycles`) and charger status at slave `0x69` (`0xB1` `CHG_INT_OK`).
  - Feeds real battery percentage and USB charging state directly into iOS's status bar and Control Center.

### 4. Touchscreen & Buttons (`touchscreen=1 buttons=1`)
- **Touch (`drivers/board/stm_fts.c`)**: Dedicated driver for the S20 FE's STMicroelectronics `stm_fts` touchscreen controller.
- **Buttons (`buttons-pmic`)**: Reads Power, Volume Up, and Volume Down through SM8250 SPMI PMIC registers.

### 5. CPU Frequency Scaling & Active Thermal Management (`cpufreq=1 thermal=2`)
- **CPU scaling (`cpufreq-epss`)**: Drives SM8250 EPSS/OSM frequency domains (`0x18591000`, 4 small + 3 big + 1 prime cores) up to `1804 / 2419 / 2841 MHz` (~3.4× faster than UEFI boot clocks).
- **Thermal throttling (`thermal=2 th_trip=600 th_clear=540`)**:
  - Reads both SM8250 TSENS controllers (`0x0c263000`, `0x0c265000`).
  - `board.dts` defines safe minimum floors (`floor-mhz = <1000 1100 1100>`).
  - Note: `thermal=1` (default) is **read-only logging** — you **must** pass `thermal=2` alongside `cpufreq=1` to prevent overheating. With `th_trip=600 th_clear=540`, clocks step down above 60 °C and recover below 54 °C, keeping the SoC around 52–60 °C (GPU ~43–48 °C).

---

## What Does Not Work Yet (and Why)

### 1. Minor RenderBox Vector Icon Streaks (6 Home Screen Icons)
- **Symptom**: Clock, Settings, Games, Wallet, Mail, and FaceTime icons show small horizontal streaks; the rest of SpringBoard, Control Center, widgets, and wallpaper are clean.
- **Root cause**: iOS 27's RenderBox composites overlapping vector shapes using programmable blending + `[encoder textureBarrier]`, and `- (void)textureBarrier { }` is currently a no-op in `components/metal/src/metal_driver.m`.
- **Next step**: Wire `- (void)textureBarrier` to flush via `rwa_finish()` (or emit `PIPE_TEXTURE_BARRIER_FRAMEBUFFER` in `air_metal.c`).

### 2. Bluetooth (`bt=2`, QCA6390 over QUPv3 UART6)
- **What's already done**:
  - `board.dts` configures `qupv3_se6_4uart` (`serial-engine = 0x998000`, `wrapper = 0x9c0000`, `uart-pins = <16 17 18 19>`, `sw-ctrl = <124>`).
  - Verified SM8250 GCC clock offsets (`0x17004`, `0x17008`, `0x1772c`, `clock-source = 0x17730`, `vote-register = 0x52008`, `votes = <9 8 6 7 16>`).
  - Patched `drivers/board/bt_uart.c` for TLMM SOUTH GPIO `BT_EN` (GPIO 76 at `tlmm - 0x400000`), optional `rf-clock`, and hardware clock-gating (`HWCG` bit 1) on `gcc_qupv3_wrap_0_s_ahb_clk`.
  - Power rails (`smpa4`, `smpa6`, `smpa5`, `smpc8`, `rfclka1`) and `BT_EN` come up cleanly.
- **What's left**: Capture a `logdump` after `clocks_on()` to debug GENI UART6 baud/protocol, `htbtfw20.tlv` / `htnv20.bin` firmware download, and `bt-host` handoff to `bluetoothd`.

### 3. Wi-Fi (QCA6390 over PCIe RC0)
- **Root cause**: `hakios-xnu-kernel`'s `drivers/board/wifi.c` only supports WCN6750 (WPSS Hexagon DSP). The S20 FE uses a **QCA6390** over **PCIe RC0** (`wlan-en-gpio = 90`, `wl-reset-gpio = 20`, MHI transport).
- **Next step**: Port SM8250 PCIe0 + MHI + QCA6390 Wi-Fi bringup (similar to OnePlus 8 Pro SM8250) using the phone's `/vendor/firmware/qca6390/*` files.

### 4. Audio (Speakers, Microphones, Bluetooth Audio)
- **Root cause**: LPASS / SoundWire / codec nodes in `soc.dtsi` and `board.dts` are not yet filled in or enabled.

### 5. Native iOS 27 `HakiosMetalCA.m` Plugin on Adreno 650
- **Root cause**: `components/metal/plugin/` was written for Adreno 635 (`num_ccu = 2`, `a6xx_gen4`). On Adreno 650 (`num_ccu = 3`, `a6xx_gen3`), even with `kGmemBytes = 1152 * 1024`, `kNumCcu = 3`, and `kTileAlignW = 96`, it renders triple-duplicated / striped frames. Use the **Mesa 26.2.5 (`libhakios-air.dylib` + `metal_driver.m`)** stack instead.
