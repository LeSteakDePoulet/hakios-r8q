/* Compatibility shims for the 6 nmb_* functions called by SweetMetal2 / NativeBridgeMetalFrontend
 * that relish-gpu's librelish_nmb.dylib does not export yet. */
#include <stddef.h>
#include <stdint.h>

uint64_t nmb_buffer_heap_offset(void *buf) { (void)buf; return 0; }
uint64_t nmb_texture_heap_offset(void *tex) { (void)tex; return 0; }
void nmb_compute_pipeline_required_threads(void *pipe, uint64_t *w, uint64_t *h, uint64_t *d) {
    (void)pipe;
    if (w) *w = 0;
    if (h) *h = 0;
    if (d) *d = 0;
}
uint64_t nmb_compute_pipeline_static_threadgroup_memory(void *pipe) { (void)pipe; return 0; }
void *nmb_function_new_with_descriptor(void *lib, const char *name, const void *desc) {
    extern void *nmb_function_new(void *lib, const char *name);
    (void)desc;
    return nmb_function_new(lib, name);
}
void *nmb_texture_new_iosurface(void *dev, void *surface, const void *desc, uint64_t plane) {
    /* NativeBridgeMetalFrontend falls back to nmb_buffer_new_no_copy + nmb_texture_new_linear when NULL */
    (void)dev; (void)surface; (void)desc; (void)plane;
    return NULL;
}
