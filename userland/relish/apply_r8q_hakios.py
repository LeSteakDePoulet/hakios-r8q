#!/usr/bin/env python3
"""Adapt a fresh project-relish/relish-gpu checkout for r8q (SM8250 / Adreno 650 / HakiosGPU / iOS 27.2)."""
import os
import sys

ROOT = sys.argv[1]

# 1. darwin_priv.h: add hakios_mode flag
p = os.path.join(ROOT, "src/freedreno/drm/darwin/darwin_priv.h")
s = open(p).read()
assert "bool tunnel;" in s
s = s.replace("bool tunnel;", "bool tunnel;\n   bool hakios_mode;", 1)
open(p, "w").write(s)

# 2. darwin_device.c: add HakiosGPU (msm_drm over IOKit) adapter
p = os.path.join(ROOT, "src/freedreno/drm/darwin/darwin_device.c")
s = open(p).read()

hakios_adapter = r'''
/* r8q (SM8250 / Adreno 650) HakiosGPU (msm_drm over IOKit) adapter for relish-gpu's Darwin DRM backend. */
#include <dlfcn.h>
#include <mach/mach_time.h>
#include <pthread.h>
enum {
   HK_DRM_GEM_CLOSE      = 0x09,
   HK_MSM_GET_PARAM      = 0x40,
   HK_MSM_GEM_NEW        = 0x42,
   HK_MSM_GEM_INFO       = 0x43,
   HK_MSM_GEM_SUBMIT     = 0x46,
   HK_MSM_WAIT_FENCE     = 0x47,
   HK_HAKIOS_IMPORT_HOST = 0x7c,
   HK_HAKIOS_SURFACE     = 0x7e,
   HK_MSM_INFO_GET_IOVA  = 1,
   HK_MSM_SUBMIT_CMD_BUF = 1,
};
struct hk_timespec { int64_t sec, nsec; };
struct hk_msm_param { uint32_t pipe, param; uint64_t value; uint32_t len, pad; };
struct hk_msm_gem_new { uint64_t size; uint32_t flags, handle; };
struct hk_msm_gem_info { uint32_t handle, info; uint64_t value; uint32_t len, pad; };
struct hk_msm_submit_bo { uint32_t flags, handle; uint64_t presumed; };
struct hk_msm_submit_cmd { uint32_t type, submit_idx, submit_offset, size, pad, nr_relocs; uint64_t relocs; };
struct hk_msm_submit {
   uint32_t flags, fence, nr_bos, nr_cmds;
   uint64_t bos, cmds;
   int32_t fence_fd;
   uint32_t queueid;
   uint64_t in_syncobjs, out_syncobjs;
   uint32_t nr_in_syncobjs, nr_out_syncobjs, syncobj_stride, pad;
};
struct hk_msm_wait_fence { uint32_t fence, flags; struct hk_timespec timeout; uint32_t queueid; };
struct hk_drm_gem_close { uint32_t handle, pad; };
struct hk_surface {
   uint32_t surface, handle;
   uint64_t size;
   uint32_t offset, rowBytes, width, height, pixelFormat, planes;
};
struct hk_import_host {
   uint64_t address;
   uint64_t size;
   uint32_t handle, flags;
};

static uint64_t rl_bo_iova_cache[8193];
static uint64_t rl_bo_size_cache[8193];
static uint32_t rl_bo_refcnt[8193];
static pthread_mutex_t rl_surf_mtx = PTHREAD_MUTEX_INITIALIZER;
struct rl_surf_entry { uint32_t handle, sid; };
static struct rl_surf_entry rl_surf_table[128];

static void
rl_surf_register(uint32_t handle, uint32_t sid)
{
   if (!handle || !sid) return;
   pthread_mutex_lock(&rl_surf_mtx);
   int free_idx = -1;
   for (int i = 0; i < 128; i++) {
      if (rl_surf_table[i].handle == handle) {
         rl_surf_table[i].sid = sid;
         pthread_mutex_unlock(&rl_surf_mtx);
         return;
      }
      if (free_idx < 0 && rl_surf_table[i].handle == 0)
         free_idx = i;
   }
   if (free_idx >= 0) {
      rl_surf_table[free_idx].handle = handle;
      rl_surf_table[free_idx].sid = sid;
   }
   pthread_mutex_unlock(&rl_surf_mtx);
}

static void
rl_surf_unregister(uint32_t handle)
{
   if (!handle) return;
   pthread_mutex_lock(&rl_surf_mtx);
   for (int i = 0; i < 128; i++) {
      if (rl_surf_table[i].handle == handle) {
         rl_surf_table[i].handle = 0;
         rl_surf_table[i].sid = 0;
      }
   }
   pthread_mutex_unlock(&rl_surf_mtx);
}

static kern_return_t
rl_hk_ioctl(io_connect_t conn, uint32_t sel, void *data, size_t size)
{
   size_t out_bytes = size;
   return IOConnectCallStructMethod(conn, sel, data, size, data, &out_bytes);
}

static bool
rl_hk_param(io_connect_t conn, uint32_t p, uint64_t *val)
{
   struct hk_msm_param req = { .pipe = 1, .param = p, .value = 0, .len = 0, .pad = 0 };
   if (rl_hk_ioctl(conn, HK_MSM_GET_PARAM, &req, sizeof(req)) != KERN_SUCCESS)
      return false;
   *val = req.value;
   return true;
}

static kern_return_t
darwin_call_hakios(struct darwin_device *d, uint32_t method, const void *in, size_t in_size, void *out, size_t out_size)
{
   (void)in_size;
   (void)out_size;
   switch (method) {
   case NativeAdrenoMethodQuery: {
      struct NativeAdrenoAbiParams *p = (struct NativeAdrenoAbiParams *)out;
      memset(p, 0, sizeof(*p));
      p->abi_version = NativeAdrenoAbiVersion;
      p->input_bits = 32;
      p->output_bits = 36;
      p->flags = NativeAdrenoParamsHostImport;
      p->max_bo_bytes = 1ULL << NativeAdrenoAbiMaxBoBytesShift;
      return KERN_SUCCESS;
   }
   case NativeAdrenoMethodGetDeviceInfo: {
      struct NativeAdrenoAbiDeviceInfo *di = (struct NativeAdrenoAbiDeviceInfo *)out;
      memset(di, 0, sizeof(*di));
      uint64_t v = 0;
      di->chip_id = rl_hk_param(d->conn, 0x03, &v) ? (uint32_t)v : 0x06050002u;
      di->gmem_bytes = rl_hk_param(d->conn, 0x02, &v) ? (uint32_t)v : 0x120000u;
      di->gmem_base = rl_hk_param(d->conn, 0x06, &v) ? v : 0x100000ull;
      di->uche_trap_base = rl_hk_param(d->conn, 0x14, &v) ? v : 0x1fffffffff000ull;
      di->va_start = rl_hk_param(d->conn, 0x0e, &v) ? v : 0x10000000ull;
      di->va_size = rl_hk_param(d->conn, 0x0f, &v) ? v : 0xe0000000ull;
      di->highest_bank_bit = rl_hk_param(d->conn, 0x10, &v) ? (uint32_t)v : 16u;
      di->ubwc_swizzle = rl_hk_param(d->conn, 0x12, &v) ? (uint32_t)v : 6u;
      di->macrotile_mode = rl_hk_param(d->conn, 0x13, &v) ? (uint32_t)v : 1u;
      di->ubwc_version = 3; /* Adreno 650 (SM8250) = UBWC 3.0 */
      di->flags = 0;
      return KERN_SUCCESS;
   }
   case NativeAdrenoMethodBoAlloc: {
      const struct NativeAdrenoAbiBoAlloc *req = (const struct NativeAdrenoAbiBoAlloc *)in;
      struct NativeAdrenoAbiBoAllocReply *rep = (struct NativeAdrenoAbiBoAllocReply *)out;
      struct hk_msm_gem_new g = { .size = req->bytes, .flags = 0, .handle = 0 };
      kern_return_t kr = rl_hk_ioctl(d->conn, HK_MSM_GEM_NEW, &g, sizeof(g));
      if (kr != KERN_SUCCESS)
         return kr;
      if (g.handle <= 8192) {
         pthread_mutex_lock(&rl_surf_mtx);
         rl_bo_refcnt[g.handle] = 1;
         rl_bo_size_cache[g.handle] = req->bytes;
         rl_bo_iova_cache[g.handle] = 0;
         pthread_mutex_unlock(&rl_surf_mtx);
      }
      rep->handle = g.handle;
      return KERN_SUCCESS;
   }
   case NativeAdrenoMethodBoImport: {
      const struct NativeAdrenoAbiBoImport *req = (const struct NativeAdrenoAbiBoImport *)in;
      struct NativeAdrenoAbiBoAllocReply *rep = (struct NativeAdrenoAbiBoAllocReply *)out;
      typedef uint32_t (*lookup_fn)(void *);
      static lookup_fn lookup = NULL;
      if (!lookup)
         lookup = (lookup_fn)dlsym(RTLD_DEFAULT, "hakios_lookup_import_surface");
      uint32_t sid = lookup ? lookup((void *)(uintptr_t)req->address) : 0;
      if (!sid) {
         struct hk_import_host ih;
         memset(&ih, 0, sizeof(ih));
         ih.address = req->address;
         ih.size = req->bytes;
         kern_return_t kr = rl_hk_ioctl(d->conn, HK_HAKIOS_IMPORT_HOST, &ih, sizeof(ih));
         if (kr != KERN_SUCCESS || !ih.handle)
            return kr != KERN_SUCCESS ? kr : kIOReturnNoMemory;
         if (ih.handle <= 8192) {
            pthread_mutex_lock(&rl_surf_mtx);
            rl_bo_refcnt[ih.handle] = 1;
            rl_bo_size_cache[ih.handle] = req->bytes;
            rl_bo_iova_cache[ih.handle] = 0;
            pthread_mutex_unlock(&rl_surf_mtx);
         }
         rep->handle = ih.handle;
         return KERN_SUCCESS;
      }
      struct hk_surface hs;
      memset(&hs, 0, sizeof(hs));
      hs.surface = sid;
      hs.handle = 0;
      kern_return_t kr = rl_hk_ioctl(d->conn, HK_HAKIOS_SURFACE, &hs, sizeof(hs));
      if (kr != KERN_SUCCESS || !hs.handle)
         return kr != KERN_SUCCESS ? kr : kIOReturnNoMemory;
      if (hs.handle <= 8192) {
         pthread_mutex_lock(&rl_surf_mtx);
         rl_bo_refcnt[hs.handle]++;
         rl_bo_size_cache[hs.handle] = req->bytes;
         if (rl_bo_refcnt[hs.handle] == 1)
            rl_bo_iova_cache[hs.handle] = 0;
         pthread_mutex_unlock(&rl_surf_mtx);
      }
      rl_surf_register(hs.handle, sid);
      rep->handle = hs.handle;
      return KERN_SUCCESS;
   }
   case NativeAdrenoMethodBoMap: {
      const struct NativeAdrenoAbiBoMap *req = (const struct NativeAdrenoAbiBoMap *)in;
      struct NativeAdrenoAbiBoMapReply *rep = (struct NativeAdrenoAbiBoMapReply *)out;
      struct hk_msm_gem_info gi = { .handle = (uint32_t)req->handle, .info = HK_MSM_INFO_GET_IOVA, .value = 0, .len = 0, .pad = 0 };
      kern_return_t kr = rl_hk_ioctl(d->conn, HK_MSM_GEM_INFO, &gi, sizeof(gi));
      if (kr != KERN_SUCCESS)
         return kr;
      if (req->handle <= 8192)
         rl_bo_iova_cache[req->handle] = gi.value;
      rep->iova = gi.value;
      return KERN_SUCCESS;
   }
   case NativeAdrenoMethodBoCpuMap: {
      const struct NativeAdrenoAbiBoCpuMap *req = (const struct NativeAdrenoAbiBoCpuMap *)in;
      struct NativeAdrenoAbiBoCpuMapReply *rep = (struct NativeAdrenoAbiBoCpuMapReply *)out;
      rep->token = (uint32_t)req->handle;
      rep->reserved = 0;
      rep->bytes = req->handle <= 8192 ? rl_bo_size_cache[req->handle] : 0;
      return KERN_SUCCESS;
   }
   case NativeAdrenoMethodBoCpuUnmap:
      return KERN_SUCCESS;
   case NativeAdrenoMethodBoFree: {
      const struct NativeAdrenoAbiBoFree *req = (const struct NativeAdrenoAbiBoFree *)in;
      if (req->handle <= 8192) {
         pthread_mutex_lock(&rl_surf_mtx);
         if (rl_bo_refcnt[req->handle] > 1) {
            rl_bo_refcnt[req->handle]--;
            pthread_mutex_unlock(&rl_surf_mtx);
            return KERN_SUCCESS;
         }
         rl_bo_refcnt[req->handle] = 0;
         rl_bo_iova_cache[req->handle] = 0;
         rl_bo_size_cache[req->handle] = 0;
         pthread_mutex_unlock(&rl_surf_mtx);
      }
      struct hk_drm_gem_close cl = { .handle = (uint32_t)req->handle, .pad = 0 };
      rl_surf_unregister((uint32_t)req->handle);
      return rl_hk_ioctl(d->conn, HK_DRM_GEM_CLOSE, &cl, sizeof(cl));
   }
   case NativeAdrenoMethodSubmit: {
      const struct NativeAdrenoAbiSubmit *req = (const struct NativeAdrenoAbiSubmit *)in;
      struct NativeAdrenoAbiSubmitReply *rep = (struct NativeAdrenoAbiSubmitReply *)out;
      struct hk_msm_submit_bo bos[NativeAdrenoAbiMaxBuffers + 16];
      struct hk_msm_submit_cmd cmds[NativeAdrenoAbiMaxBuffers];
      uint32_t n = req->buffer_count;
      if (n == 0 || n > NativeAdrenoAbiMaxBuffers)
         return kIOReturnBadArgument;
      for (uint32_t i = 0; i < n; i++) {
         uint32_t h = (uint32_t)req->buffers[i].handle;
         uint64_t base = h <= 8192 ? rl_bo_iova_cache[h] : 0;
         if (!base) {
            struct hk_msm_gem_info gi = { .handle = h, .info = HK_MSM_INFO_GET_IOVA, .value = 0, .len = 0, .pad = 0 };
            if (rl_hk_ioctl(d->conn, HK_MSM_GEM_INFO, &gi, sizeof(gi)) == KERN_SUCCESS)
               base = gi.value;
         }
         uint32_t off = (req->buffers[i].iova >= base) ? (uint32_t)(req->buffers[i].iova - base) : 0;
         bos[i].flags = 0;
         bos[i].handle = h;
         bos[i].presumed = base;
         cmds[i].type = HK_MSM_SUBMIT_CMD_BUF;
         cmds[i].submit_idx = i;
         cmds[i].submit_offset = off;
         cmds[i].size = (uint32_t)req->buffers[i].bytes;
         cmds[i].pad = 0;
         cmds[i].nr_relocs = 0;
         cmds[i].relocs = 0;
      }
      uint32_t nr_bos = n;
      typedef uint32_t (*written_fn)(uint32_t *, uint32_t);
      static written_fn copy_written = NULL;
      if (!copy_written)
         copy_written = (written_fn)dlsym(RTLD_DEFAULT, "hakios_copy_written_surfaces");
      uint32_t sids[16];
      uint32_t nsids = copy_written ? copy_written(sids, 16) : 0;
      if (nsids > 0) {
         pthread_mutex_lock(&rl_surf_mtx);
         for (uint32_t s = 0; s < nsids && nr_bos < NativeAdrenoAbiMaxBuffers + 16; s++) {
            for (int i = 0; i < 128 && nr_bos < NativeAdrenoAbiMaxBuffers + 16; i++) {
               uint32_t h = rl_surf_table[i].handle;
               if (!h || rl_surf_table[i].sid != sids[s])
                  continue;
               bool dup = false;
               for (uint32_t k = 0; k < nr_bos; k++) {
                  if (bos[k].handle == h) { dup = true; break; }
               }
               if (!dup) {
                  bos[nr_bos].flags = 0;
                  bos[nr_bos].handle = h;
                  bos[nr_bos].presumed = h <= 8192 ? rl_bo_iova_cache[h] : 0;
                  nr_bos++;
               }
            }
         }
         pthread_mutex_unlock(&rl_surf_mtx);
      }
      struct hk_msm_submit sub;
      memset(&sub, 0, sizeof(sub));
      sub.flags = 1;
      sub.nr_bos = nr_bos;
      sub.nr_cmds = n;
      sub.bos = (uint64_t)(uintptr_t)bos;
      sub.cmds = (uint64_t)(uintptr_t)cmds;
      sub.fence_fd = -1;
      kern_return_t kr = rl_hk_ioctl(d->conn, HK_MSM_GEM_SUBMIT, &sub, sizeof(sub));
      if (kr != KERN_SUCCESS)
         return kr;
      rep->fence = sub.fence;
      return KERN_SUCCESS;
   }
   case NativeAdrenoMethodWaitFence: {
      const struct NativeAdrenoAbiWaitFence *req = (const struct NativeAdrenoAbiWaitFence *)in;
      struct hk_msm_wait_fence wf;
      memset(&wf, 0, sizeof(wf));
      wf.fence = (uint32_t)req->fence;
      if (req->timeout_ns > 0) {
         static mach_timebase_info_data_t tb = { 0, 0 };
         if (!tb.denom)
            mach_timebase_info(&tb);
         uint64_t now_ns = (uint64_t)(((__uint128_t)mach_continuous_time() * tb.numer) / tb.denom);
         uint64_t add_ns = req->timeout_ns > 60000000000ULL ? 60000000000ULL : req->timeout_ns;
         uint64_t end_ns = now_ns + add_ns;
         wf.timeout.sec = (int64_t)(end_ns / 1000000000ULL);
         wf.timeout.nsec = (int64_t)(end_ns % 1000000000ULL);
      }
      return rl_hk_ioctl(d->conn, HK_MSM_WAIT_FENCE, &wf, sizeof(wf));
   }
   case NativeAdrenoMethodGetTimestamp: {
      struct NativeAdrenoAbiTimestamp *rep = (struct NativeAdrenoAbiTimestamp *)out;
      uint64_t v = 0;
      rl_hk_param(d->conn, 0x05, &v);
      rep->ticks = v;
      return KERN_SUCCESS;
   }
   case NativeAdrenoMethodGetStatus: {
      struct NativeAdrenoAbiStatus *rep = (struct NativeAdrenoAbiStatus *)out;
      rep->faults = 0;
      rep->suspends = 0;
      return KERN_SUCCESS;
   }
   case NativeAdrenoMethodSetMetadata:
   case NativeAdrenoMethodGetMetadata:
   case NativeAdrenoMethodCreateQueue:
   case NativeAdrenoMethodCloseQueue:
      return KERN_SUCCESS;
   default:
      return kIOReturnUnsupported;
   }
}
'''

target_raw = "static kern_return_t\ndarwin_call_raw("
idx = s.find(target_raw)
assert idx != -1, "darwin_call_raw not found"
body_marker = "struct darwin_device *d = to_darwin_device(dev);"
bidx = s.find(body_marker, idx)
assert bidx != -1, "darwin_call_raw body not found"
bidx += len(body_marker)
s = s[:idx] + hakios_adapter + "\n" + s[idx:bidx] + "\n   if (d->hakios_mode)\n      return darwin_call_hakios(d, method, in, in_size, out, out_size);" + s[bidx:]

# In darwin_device_new: probe HakiosGPU before IOAcceleratorES
target_new = '   const char *service_name = getenv("FD_DARWIN_SERVICE");'
assert target_new in s, "darwin_device_new service_name not found"
hakios_open = '''   io_service_t hk_svc = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("HakiosGPU"));
   if (hk_svc) {
      io_connect_t hk_conn = 0;
      kern_return_t hk_kr = IOServiceOpen(hk_svc, mach_task_self(), 0, &hk_conn);
      IOObjectRelease(hk_svc);
      if (hk_kr == KERN_SUCCESS) {
         struct darwin_device *d = calloc(1, sizeof(*d));
         if (!d) { IOServiceClose(hk_conn); return NULL; }
         d->conn = hk_conn;
         d->hakios_mode = true;
         d->tunnel = false;
         struct fd_device *dev = &d->base;
         dev->fd = -1;
         dev->funcs = &funcs;
         dev->version = FD_VERSION_ROBUSTNESS;
         dev->bo_size = sizeof(struct darwin_bo);
         dev->has_cached_coherent = false;
         dev->closefd = false;
         simple_mtx_init(&d->address_space_lock, mtx_plain);
         simple_mtx_init(&d->submit_lock, mtx_plain);
         simple_mtx_init(&d->zombie_lock, mtx_plain);
         darwin_call(dev, NativeAdrenoMethodQuery, NULL, 0, &d->params, sizeof(d->params));
         darwin_call(dev, NativeAdrenoMethodGetDeviceInfo, NULL, 0, &d->info, sizeof(d->info));
         util_vma_heap_init(&d->address_space, d->info.va_start, d->info.va_size);
         return dev;
      }
   }
'''
s = s.replace(target_new, hakios_open + "\n" + target_new, 1)
open(p, "w").write(s)

# 3. darwin_bo.c: use kernel-assigned mapped.iova when hakios_mode is true
p = os.path.join(ROOT, "src/freedreno/drm/darwin/darwin_bo.c")
s = open(p).read()
s = s.replace(
    "static uint64_t\nalloc_iova(struct fd_device *dev, uint32_t size)\n{",
    "static uint64_t\nalloc_iova(struct fd_device *dev, uint32_t size)\n{\n   if (to_darwin_device(dev)->hakios_mode) return 0x10000000ull;",
    1,
)
s = s.replace(
    "void\ndarwin_free_iova(struct fd_device *dev, uint64_t iova, uint32_t size)\n{",
    "void\ndarwin_free_iova(struct fd_device *dev, uint64_t iova, uint32_t size)\n{\n   if (to_darwin_device(dev)->hakios_mode) return;",
    1,
)
s = s.replace(
    "   struct NativeAdrenoAbiBoMapReply mapped = {0};\n   kr = darwin_call(dev, NativeAdrenoMethodBoMap, &map, sizeof(map), &mapped, sizeof(mapped));",
    "   struct NativeAdrenoAbiBoMapReply mapped = {0};\n   kr = darwin_call(dev, NativeAdrenoMethodBoMap, &map, sizeof(map), &mapped, sizeof(mapped));\n   if (kr == KERN_SUCCESS && to_darwin_device(dev)->hakios_mode) iova = mapped.iova;",
)
open(p, "w").write(s)

# 4. patches/mesa/0006-util-futex-darwin-os_sync.patch: enable iOS 17.4+ as well as macOS 14.4+
p = os.path.join(ROOT, "patches/mesa/0006-util-futex-darwin-os_sync.patch")
s = open(p).read()
s = s.replace(
    "+#elif defined(__APPLE__) && defined(__ENVIRONMENT_MAC_OS_X_VERSION_MIN_REQUIRED__) && \\\n+      __ENVIRONMENT_MAC_OS_X_VERSION_MIN_REQUIRED__ >= 140400",
    "+#elif defined(__APPLE__) && ((defined(__ENVIRONMENT_MAC_OS_X_VERSION_MIN_REQUIRED__) && __ENVIRONMENT_MAC_OS_X_VERSION_MIN_REQUIRED__ >= 140400) || (defined(__ENVIRONMENT_IPHONE_OS_VERSION_MIN_REQUIRED__) && __ENVIRONMENT_IPHONE_OS_VERSION_MIN_REQUIRED__ >= 170400))",
)
# Adjust hunk count in futex.h if line count changed (2 lines -> 1 line)
s = s.replace("@@ -33,6 +33,10 @@", "@@ -33,6 +33,9 @@")
open(p, "w").write(s)

# 5. patches/mesa/0015-relish-nmb-dylib.patch: plain arm64 iOS uses librelish_metal.a directly (no relish_pac.c)
p = os.path.join(ROOT, "patches/mesa/0015-relish-nmb-dylib.patch")
s = open(p).read()
s = s.replace("['relish_surface.c', 'relish_pac.c', 'relish_gallium.c', 'relish_renderonly.c']",
              "['relish_surface.c', 'relish_gallium.c', 'relish_renderonly.c']")
s = s.replace("librelish_metal_pac.a", "librelish_metal.a")
open(p, "w").write(s)

# 6. metal/Cargo.toml & metal/src/lib.rs: point metal2vulkan to our layout
p = os.path.join(ROOT, "metal/Cargo.toml")
s = open(p).read()
s = s.replace("../../../metal-work/metal2vulkan/crates/metal2vulkan",
              "../../metal-work/metal2vulkan/crates/metal2vulkan")
open(p, "w").write(s)

p = os.path.join(ROOT, "metal/src/lib.rs")
s = open(p).read()
s = s.replace("../../../../metal-work/metal2vulkan/",
              "../../../metal-work/metal2vulkan/")
# iOS 27.2 backboardd (Liquid Glass) blends R32Float (color attachment 2) and SpringBoard uses
# framebuffer fetch with sample-rate shading (compositeSphere); a6xx / freedreno supports all of these.
assert "vk::Format::R32G32_SFLOAT," in s
s = s.replace(
    "        vk::Format::R32G32_SFLOAT,\n",
    "        vk::Format::R32_SFLOAT,\n"
    "        vk::Format::R32G32_SFLOAT,\n"
    "        vk::Format::R32G32B32A32_SFLOAT,\n",
    1,
)
assert "vk::Format::R16_SFLOAT," in s
s = s.replace(
    "        vk::Format::R16_SFLOAT,\n",
    "        vk::Format::R16_SFLOAT,\n"
    "        vk::Format::R16G16_SFLOAT,\n"
    "        vk::Format::R8G8_UNORM,\n",
    1,
)
assert "d.features.insert(metal2vulkan::device::VkFeature::RasterizationOrderColorAttachmentAccess);" in s
s = s.replace(
    "    d.features.insert(metal2vulkan::device::VkFeature::RasterizationOrderColorAttachmentAccess);\n",
    "    d.features.insert(metal2vulkan::device::VkFeature::RasterizationOrderColorAttachmentAccess);\n"
    "    d.features.insert(metal2vulkan::device::VkFeature::SampleRateShading);\n"
    "    d.features.insert(metal2vulkan::device::VkFeature::ShaderImageGatherExtended);\n"
    "    d.limits.max_per_stage_descriptor_sampled_images = d.limits.max_per_stage_descriptor_sampled_images.max(128);\n"
    "    d.limits.max_per_stage_descriptor_storage_images = d.limits.max_per_stage_descriptor_storage_images.max(8);\n"
    "    d.limits.max_per_stage_descriptor_uniform_buffers = d.limits.max_per_stage_descriptor_uniform_buffers.max(16);\n",
    1,
)
# Safe mirror_out: never memcpy back into read-only (VM_PROT_READ-only) host mappings (avoids SIGBUS in backboardd on unlock)
assert "unsafe { std::ptr::copy_nonoverlapping(self.0.mirror, self.0.contents, self.0.length as usize) };" in s
s = s.replace(
    "            unsafe { std::ptr::copy_nonoverlapping(self.0.mirror, self.0.contents, self.0.length as usize) };",
    "            unsafe { rg_mirror_copy_out(self.0.contents.cast(), self.0.mirror.cast(), self.0.length) };",
    1,
)
open(p, "w").write(s)

p = os.path.join(ROOT, "metal/src/ffi.rs")
s = open(p).read()
assert "pub fn rg_cpu_cache_flush(" in s
s = s.replace(
    "    pub fn rg_cpu_cache_flush(",
    "    pub fn rg_mirror_copy_out(dst: *mut c_void, src: *const c_void, size: u64);\n"
    "    pub fn rg_cpu_cache_flush(",
    1,
)
open(p, "w").write(s)

# Pass f.alias (MTLFunctionDescriptor.specializedName, e.g. Core Image "custom_blend" in iconservicesagent)
# to metal2vulkan's LinkedFunction::with_specialized_name so linked icons render instead of turning black.
p = os.path.join(ROOT, "metal/src/nmb.rs")
s = open(p).read()
old_linked = "        Ok(LinkedFunction::new(f.desc.function.clone()).with_constants(f.desc.constants.clone()))"
assert old_linked in s
s = s.replace(
    old_linked,
    "        let mut lf = LinkedFunction::new(f.desc.function.clone()).with_constants(f.desc.constants.clone());\n"
    "        if let Some(ref alias) = f.alias {\n"
    "            lf = lf.with_specialized_name(alias.clone());\n"
    "        }\n"
    "        Ok(lf)",
    1,
)
open(p, "w").write(s)

# 7. src/gallium/relish_gallium.c: iPhoneOS SDK stubs <mach/mach_vm.h> with #error + safe rg_mirror_copy_out
p = os.path.join(ROOT, "src/gallium/relish_gallium.c")
s = open(p).read()
assert "#include <mach/mach_vm.h>" in s
s = s.replace(
    "#include <mach/mach_vm.h>",
    "#include <mach/vm_map.h>\n"
    "extern kern_return_t mach_vm_region(vm_map_t, mach_vm_address_t *, mach_vm_size_t *, "
    "vm_region_flavor_t, vm_region_info_t, mach_msg_type_number_t *, mach_port_t *);",
    1,
)
assert "rg_cpu_cache_flush_mapped(const void *ptr, uint64_t size)" in s
mirror_helper = """void rg_mirror_copy_out(void *dst, const void *src, uint64_t size);
void
rg_mirror_copy_out(void *dst, const void *src, uint64_t size)
{
#ifdef __APPLE__
   mach_vm_address_t at = (mach_vm_address_t)(uintptr_t)dst;
   const mach_vm_address_t end = at + size;
   while (at < end) {
      mach_vm_address_t addr = at;
      mach_vm_size_t len = 0;
      vm_region_basic_info_data_64_t info;
      mach_msg_type_number_t count = VM_REGION_BASIC_INFO_COUNT_64;
      mach_port_t object = MACH_PORT_NULL;
      kern_return_t kr = mach_vm_region(mach_task_self(), &addr, &len, VM_REGION_BASIC_INFO_64,
                                        (vm_region_info_t)&info, &count, &object);
      if (kr != KERN_SUCCESS || addr >= end)
         break;
      if (addr > at)
         at = addr;
      mach_vm_address_t stop = MIN2(addr + len, end);
      if ((info.protection & (VM_PROT_READ | VM_PROT_WRITE)) == (VM_PROT_READ | VM_PROT_WRITE)) {
         uint64_t off = (uint64_t)(at - (mach_vm_address_t)(uintptr_t)dst);
         memcpy((uint8_t *)dst + off, (const uint8_t *)src + off, (size_t)(stop - at));
      }
      if (object != MACH_PORT_NULL)
         mach_port_deallocate(mach_task_self(), object);
      at = stop;
   }
#else
   memcpy(dst, src, (size_t)size);
#endif
}

uint64_t
rg_cpu_cache_flush_mapped(const void *ptr, uint64_t size)"""
s = s.replace("uint64_t\nrg_cpu_cache_flush_mapped(const void *ptr, uint64_t size)", mirror_helper, 1)
# Lower load_local_invocation_index for ir3 AFTER nir_lower_system_values (which creates load_local_invocation_index from derefs)
assert "   NIR_PASS(_, nir, nir_lower_system_values);" in s
s = s.replace(
    "   NIR_PASS(_, nir, nir_lower_system_values);",
    "   NIR_PASS(_, nir, nir_lower_system_values);\n"
    "   if (stage == MESA_SHADER_COMPUTE) {\n"
    "      const nir_lower_compute_system_values_options csv = {.lower_local_invocation_index = true};\n"
    "      NIR_PASS(_, nir, nir_lower_compute_system_values, &csv);\n"
    "   }",
    1,
)
open(p, "w").write(s)

print("apply_r8q_hakios.py: patched relish-gpu cleanly for r8q (Adreno 650 + HakiosGPU + iOS 27.2)")
