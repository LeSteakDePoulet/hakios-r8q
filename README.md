# HakiOS on Samsung Galaxy S20 FE 4G (`r8q` / `SM-G780G`)

Board support package (`board.dts` + `soc.dtsi`) and step-by-step bringup guide for running **HakiOS (XNU + iOS 27.2)** on the **Samsung Galaxy S20 FE 4G (Snapdragon 865 / `SM8250` / `kona`, 6 GB RAM, codename `r8q`)**.

> **See [STATUS.md](STATUS.md)** for the full breakdown of **what works, how each subsystem works, and what does not work yet**.

> **Legal / Licensing Notice**: This repository contains **zero proprietary Apple or Qualcomm/Samsung files**. You must extract vendor firmware (`a650_*`, `htbtfw20.tlv`, `htnv20.bin`, `qca6390/*`) from your own device and supply your own iOS IPSW.

---

## Disclaimer

Flashing custom boot images and repartitioning UFS storage can **brick your device** or erase all data if done incorrectly.
- **Always back up** your stock `boot`, `dtbo`, `vbmeta`, `vbmeta_samsung`, and GPT table before touching anything.
- **Never flash or wipe `vbmeta` or `vbmeta_samsung`** on `SM-G780G` — this port boots directly from `/dev/block/by-name/boot` with an AVB v2 footer.

---

## Prerequisites

### Hardware
- **Samsung Galaxy S20 FE 4G** (`SM-G780G`, Snapdragon 865 `SM8250`, unlocked bootloader)
  - *Note: Exynos 990 (`r8s` / `SM-G780F`) is **not** supported.*
- **TWRP** installed and working (`adb` access in recovery)
- USB cable & PC with **Windows + WSL2 (Ubuntu 22.04/24.04)** or native Linux (~60 GB free during IPSW image build; ~2.5 GB after cleanup)

### Repositories
1. **This board package**: `https://github.com/LeSteakDePoulet/hakios-r8q`
2. **Kernel & Metal fork (`r8q-stm-fts` branch)**: `https://github.com/LeSteakDePoulet/hakios-xnu-kernel` (`git checkout r8q-stm-fts`)
3. **UEFI bootloader**: `Mu-Silicium` (`r8qPkg`) for `SM-G780G` (produces `BootShim.bin`, `SILICIUM_UEFI.fd`, and `r8q.dtb`)

---

## Step 1: Back Up Your Stock Partitions (From TWRP)

Boot into TWRP and back up your stock partitions before making any changes:

```bash
adb shell "dd if=/dev/block/by-name/boot of=/tmp/stock_boot.img bs=4096"
adb shell "dd if=/dev/block/by-name/dtbo of=/tmp/stock_dtbo.img bs=4096"
adb shell "dd if=/dev/block/by-name/vbmeta of=/tmp/vbmeta.img bs=4096"
adb shell "dd if=/dev/block/by-name/vbmeta_samsung of=/tmp/vbmeta_samsung.img bs=4096"
adb shell "dd if=/dev/block/sda of=/tmp/sda_gpt_stock.bin bs=4096 count=16"
adb pull /tmp/stock_boot.img ./backup/
adb pull /tmp/stock_dtbo.img ./backup/
adb pull /tmp/vbmeta.img ./backup/
adb pull /tmp/vbmeta_samsung.img ./backup/
adb pull /tmp/sda_gpt_stock.bin ./backup/
```

---

## Step 2: Pull Vendor Firmware From Your Phone

While in TWRP (with `/vendor` mounted), pull the GPU and Bluetooth/Wi-Fi firmware from your own phone:

```bash
adb shell "mount /vendor 2>/dev/null || true"
mkdir -p fw_local
# Adreno 650 GPU firmware
adb pull /vendor/firmware/a650_sqe.fw fw_local/
adb pull /vendor/firmware/a650_gmu.bin fw_local/
adb pull /vendor/firmware/a650_zap.mdt fw_local/
adb pull /vendor/firmware/a650_zap.b00 fw_local/
adb pull /vendor/firmware/a650_zap.b01 fw_local/
adb pull /vendor/firmware/a650_zap.b02 fw_local/
# QCA6390 Bluetooth firmware (for upcoming bt=2 work)
adb pull /vendor/firmware/htbtfw20.tlv fw_local/
adb pull /vendor/firmware/htnv20.bin fw_local/
```

---

## Step 3: Set Up the Build Environment (Linux / WSL2)

Clone the kernel fork on the `r8q-stm-fts` branch and drop this board package into `arch/arm64/boot/dts/r8q/`:

```bash
git clone -b r8q-stm-fts https://github.com/LeSteakDePoulet/hakios-xnu-kernel.git /root/hakios-xnu-kernel
git clone https://github.com/LeSteakDePoulet/hakios-r8q.git /root/hakios-xnu-kernel/arch/arm64/boot/dts/r8q
```

Follow upstream `hakios-xnu-kernel` instructions to install:
- `clang-20`, `lld-20`, `python3`, `ninja`, `meson`, `openssl`
- `xnu-12377-hakios` + `xnu-12377-hakios-deps` (`kernel/setup.sh`)
- `theos` with `iPhoneOS16.5.sdk` and `ldid`

---

## Step 4: Build the XNU Kernel & UEFI `loader.efi`

```bash
cd /root/hakios-xnu-kernel
export BOARD=r8q
export TOOLCHAIN=cctools
export XNU_CLANG_DIR=/usr/lib/llvm-20/bin

# Build the UEFI chainloader (arch/arm64/boot/loader.efi)
make -C arch/arm64/boot BOARD=r8q

# Build the XNU kernel with r8q board drivers (stm_fts, Adreno 650, MAX77705 battery, cpufreq, thermal)
bash kernel/build.sh
```

The built kernel will be at `/root/xnu-12377-hakios/BUILD/obj/mach.development.bcm2837`.

---

## Step 5: Build the Mesa 26.2.5 Adreno 650 Metal Stack

> **Important:** Use the **Mesa 26.2.5 (`libhakios-air.dylib` + `metal_driver.m`)** stack for Adreno 650. The native `HakiosMetalCA.m` plugin currently has a 3-CCU tiling mismatch on A650 (see [STATUS.md](STATUS.md)).

```bash
cd /root/hakios-xnu-kernel
export THEOS=/root/theos
export LLVM=/usr/lib/llvm-20/bin

# 1. Cross-compile Mesa 26.2.5 freedreno (FD650) + AIR frontend -> libhakios-air.dylib
bash components/metal/tools/mk-mesa26-linux.sh

# 2. Compile metal_driver.m (includes HakiosMetalTextureLayout iOS 27.2 fix) -> HakiosMetal.bundle
bash components/metal/tools/mk-metal-linux.sh
```

Outputs:
- `components/metal/build/mesa26-linux/out/libhakios-air.dylib`
- `components/metal/build/metal-linux/HakiosMetal.bundle/{HakiosMetal,Info.plist}`

---

## Step 6: Prepare the iOS 27.2 RootFS & Ramdisk (`root26-darwin.apfs`)

1. Download the **iOS 27.2 (`24B119`)** IPSW for `iPhone12,1` and build `system27.apfs`, `flashboot.apfs`, and `root26-darwin-tree` using `hakios-xnu-kernel/darwin/userland/` scripts (`mkimage26.py` + `root26-darwin.sh`).
2. Copy your extracted vendor firmware and the Mesa 26.2.5 Metal stack into `root26-darwin-tree`:

```bash
mkdir -p /root/ios27/root26-darwin-tree/fw
cp fw_local/* /root/ios27/root26-darwin-tree/fw/

cp /root/hakios-xnu-kernel/components/metal/build/mesa26-linux/out/libhakios-air.dylib \
   /root/ios27/root26-darwin-tree/lib/libhakios-air.dylib

mkdir -p /root/ios27/root26-darwin-tree/lib/HakiosMetal.bundle
cp /root/hakios-xnu-kernel/components/metal/build/metal-linux/HakiosMetal.bundle/HakiosMetal \
   /root/ios27/root26-darwin-tree/lib/HakiosMetal.bundle/HakiosMetal
cp /root/hakios-xnu-kernel/components/metal/build/metal-linux/HakiosMetal.bundle/Info.plist \
   /root/ios27/root26-darwin-tree/lib/HakiosMetal.bundle/Info.plist

python3 /root/hakios-xnu-kernel/tools/apfs/mkapfs.py -z --plain fw \
  -o /root/ios27/root26-darwin.apfs \
  Darwin=/root/ios27/root26-darwin-tree
```

3. Create a ~10–12 GB `darwin` GPT partition on `/dev/block/sda` (by shrinking `userdata` in TWRP using `sgdisk`) and flash `system27.apfs` onto `/dev/block/by-name/darwin` once:

```bash
adb push /root/ios27/system27.apfs /tmp/system27.apfs
adb shell "dd if=/tmp/system27.apfs of=/dev/block/by-name/darwin bs=4M; sync"
```

---

## Step 7: Pack & Flash the Boot Image (`Mu-r8q-hakios.img`)

1. Build the HakiOS payload with the recommended stable boot arguments:

```bash
python3 /root/hakios-xnu-kernel/arch/arm64/boot/mkpayload.py \
  -o /root/build/r8q-ios27-metal.payload \
  loader=/root/hakios-xnu-kernel/arch/arm64/boot/loader.efi \
  kernel=/root/xnu-12377-hakios/BUILD/obj/mach.development.bcm2837 \
  ramdisk=/root/ios27/root26-darwin.apfs \
  flashboot=/root/ios27/flashboot.apfs \
  --cmdline "bootcpu=7 ufs=2 root_apfs=ufs_darwin launchd_unsecure_cache=1 touchscreen=1 buttons=1 battery=1 gpu=1 metal=1 metal_profile=1 cpufreq=1 thermal=2 th_trip=600 th_clear=540 cpus=7 rd=md0 debug=0x8 serial=3 loader_return_after=0"
```

2. Wrap `gzip(BootShim.bin + SILICIUM_UEFI.fd + r8q-ios27-metal.payload) + r8q.dtb` into a 64 MiB Android `boot.img` with an AVB v2 footer.
3. Flash **only** the `boot` partition from TWRP and reboot:

```bash
adb push Mu-r8q-hakios.img /tmp/boot.img
adb shell "dd if=/tmp/boot.img of=/dev/block/by-name/boot bs=4096; sync; twrp reboot system"
```

---

## Recommended Boot Arguments Explained

| Boot-arg | Purpose |
| --- | --- |
| `bootcpu=7 cpus=7` | Boot on prime core 7 and bring up 7 CPU cores |
| `ufs=2 root_apfs=ufs_darwin` | Native SM8250 UFS driver + mount APFS `darwin` partition |
| `touchscreen=1 buttons=1 battery=1` | Enable `stm_fts` touch, PMIC buttons, and MAX77705 battery |
| `gpu=1 metal=1 metal_profile=1` | Adreno 650 GPU + Mesa 26.2.5 Metal driver |
| `cpufreq=1 thermal=2 th_trip=600 th_clear=540` | Full SM8250 CPU clocks with active throttling above 60 °C (clears below 54 °C) |
| `loader_return_after=0` | Stay booted indefinitely (`loader_return_after=65` writes a 4 MB kernel+userspace log to `/dev/block/by-name/logdump` after 65 s for debugging) |

---

## Debugging & Capturing Logs

To capture full XNU + userspace logs without a UART cable:
1. Set `loader_return_after=60` in `--cmdline`, flash, and boot.
2. After 60 seconds, XNU flushes the log buffer to `/dev/block/by-name/logdump` and returns to recovery/bootloader.
3. In TWRP, pull the log:

```bash
adb shell "dd if=/dev/block/by-name/logdump of=/tmp/logdump.bin bs=4096 count=1024"
adb pull /tmp/logdump.bin .
strings logdump.bin | less
```

---

## Restoring Stock Android

Boot into TWRP (or Odin Download Mode) and flash your backed-up `stock_boot.img` back to `/dev/block/by-name/boot`:

```bash
adb push ./backup/stock_boot.img /tmp/stock_boot.img
adb shell "dd if=/tmp/stock_boot.img of=/dev/block/by-name/boot bs=4096; sync; twrp reboot system"
```

---

## Credits

- **HakiOS (`oosexgang/hakios-xnu-kernel`)** for the XNU ARM64 bringup, Metal AIR frontend, and board driver framework
- **Project Silicium (`Mu-Silicium`)** for SM8250 / `r8q` UEFI support
- **Mesa (`freedreno`)** for Adreno 650 open-source GPU support
