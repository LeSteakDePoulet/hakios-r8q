# HakiOS Device Package: Samsung Galaxy S20 FE (`r8q`)

Device package for the **Samsung Galaxy S20 FE (Snapdragon 865 / `SM-G780G`, codename `r8q`, SoC `SM8250` / `kona`)**.

## Hardware Summary
- **SoC**: Qualcomm Snapdragon 865 (`SM8250` / `kona`), 8 cores (4+3+1), 6 GB RAM
- **Display**: `ss_dsi_panel_S6E3FC3_AMS646YD01_FHD` (1080×2400), framebuffer at `0x9c000000` (`cont_splash_region`, size `0x02300000`)
- **Touchscreen**: STMicroelectronics FingerTip S (`fts5cu56a` / `stm,fts_touch`) on `i2c@994000` (`0x49`)
  - SDA: GPIO 12, SCL: GPIO 13, INT: GPIO 15, AVDD (`tsp_ldo_en`, 3.0V): GPIO 92
  - All four pins live on the SM8250 TLMM NORTH tile (`0x0f900000`)
  - Requires the `touch-stm-fts` driver (`drivers/board/stm_fts.c`) from [`LeSteakDePoulet/hakios-xnu-kernel`](https://github.com/LeSteakDePoulet/hakios-xnu-kernel)
- **Buttons**: PMXPRAIRIE PON (`0x808`) + PM8150L GPIO3 (`0x4c2`) via SPMI arbiter (`buttons-pmic`)
- **Storage**: 128 GB UFS (`0x01d84000`)

## Building
From a checkout of [`LeSteakDePoulet/hakios-xnu-kernel`](https://github.com/LeSteakDePoulet/hakios-xnu-kernel):

```sh
tools/device.py add --from https://github.com/LeSteakDePoulet/hakios-r8q.git
tools/boards.py check
tools/boards.py status r8q
arch/arm64/boot/build.sh
TOOLCHAIN=llvm XNU_CLANG_DIR=/usr/lib/llvm-20/bin DARWIN_SDK=$HOME/theos/sdks/iPhoneOS16.5.sdk kernel/build.sh
```

## Notes
- No proprietary Apple IPSW files, firmware blobs, or vendor device trees are included in this repository.
- Samsung devices do not have stock `fastboot`; boot images for `r8q` use Android boot header v1 with `gzip` compression and appended DTB (per `Project-Silicium/Mu-Silicium` `Resources/Configs/r8q.toml`).
