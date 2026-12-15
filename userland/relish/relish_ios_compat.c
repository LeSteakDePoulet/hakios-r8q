/* SPDX-License-Identifier: MIT */
/* ABI translation layer + compatibility shims between HakiosMetal's NativeMetalObjects.h
 * and relish-gpu's librelish_nmb.dylib (relish-gpu/metal/src/nmb.rs). */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "bridge/NativeMetalObjects.h"

/* ---- Exact #[repr(C)] struct layouts from relish-gpu/metal/src/nmb.rs ---- */

struct RelishTextureDescriptor {
    uint64_t type, format, width, height, depth, levels, samples, array_length, usage, options;
    uint64_t rotation, framebuffer_only, is_drawable, swizzle, allow_gpu_optimized_contents;
};

struct RelishTessellation {
    uint64_t tessellates;
    uint64_t rest[7];
};

struct RelishRenderPipelineDescriptor {
    NmbFunction *vertex, *fragment;
    struct NmbColorAttachment colors[8];
    uint64_t depth_format, stencil_format, samples, topology, rasterization;
    uint64_t vertex_inputs;
    struct NmbVertexAttribute attributes[31];
    struct NmbVertexLayout layouts[31];
    struct RelishTessellation tessellation;
    NmbFunction *const *vertex_linked;
    uint64_t vertex_linked_count;
    NmbFunction *const *vertex_private_linked;
    uint64_t vertex_private_linked_count;
    NmbFunction *const *fragment_linked;
    uint64_t fragment_linked_count;
    NmbFunction *const *fragment_private_linked;
    uint64_t fragment_private_linked_count;
};

struct RelishComputePipelineDescriptor {
    NmbFunction *function;
    uint64_t max_threads, multiple_of_execution_width, indirect, max_call_stack_depth, adding_binary_functions;
    uint64_t mutability[31];
    NmbFunction *const *linked;
    uint64_t linked_count;
    NmbFunction *const *private_linked;
    uint64_t private_linked_count;
};

struct RelishPassAttachment {
    NmbTexture *texture;
    uint64_t level, slice, depth_plane, load, store;
    double clear[4];
    NmbTexture *resolve_texture;
    uint64_t resolve_level, resolve_slice, resolve_depth_plane, resolve_filter;
};

struct RelishRenderPassDescriptor {
    struct RelishPassAttachment colors[8], depth, stencil;
    uint64_t width, height, array_length, samples;
    NmbBuffer *visibility;
    uint64_t tile_width, tile_height, imageblock_sample_length, threadgroup_memory_length;
};

/* ---- Direct bindings to librelish_nmb.dylib exports ---- */

extern bool rl_nmb_device_heap_texture_size_and_align(const NmbDevice *, const struct RelishTextureDescriptor *, uint64_t out[2])
    __asm__("_nmb_device_heap_texture_size_and_align");
extern NmbTexture *rl_nmb_heap_new_texture(const NmbHeap *, const struct RelishTextureDescriptor *, uint64_t offset, bool *alias_reused)
    __asm__("_nmb_heap_new_texture");
extern NmbTexture *rl_nmb_texture_new(NmbDevice *, const struct RelishTextureDescriptor *)
    __asm__("_nmb_texture_new");
extern NmbTexture *rl_nmb_texture_new_on_buffer(NmbBuffer *, const struct RelishTextureDescriptor *, uint64_t offset, uint64_t bytes_per_row, bool iosurface)
    __asm__("_nmb_texture_new_on_buffer");
extern NmbTexture *rl_nmb_texture_new_linear(NmbBuffer *, const struct RelishTextureDescriptor *, uint64_t offset, uint64_t bytes_per_row, uint64_t bytes_per_image)
    __asm__("_nmb_texture_new_linear");
extern NmbTexture *rl_nmb_texture_new_on_surface(
    NmbDevice *d, NmbBuffer *b, const struct RelishTextureDescriptor *desc,
    uint64_t offset, uint64_t bytes_per_row, uint32_t pixel_format, uint64_t plane,
    uint64_t width, uint64_t height, uint64_t chroma_offset, uint64_t chroma_bytes_per_row,
    uint32_t ycbcr_matrix, const void *seed, const void *seed_context)
    __asm__("_nmb_texture_new_on_surface");
extern void rl_nmb_texture_describe(const NmbTexture *, struct RelishTextureDescriptor *out)
    __asm__("_nmb_texture_describe");

extern NmbRenderPipeline *rl_nmb_render_pipeline_new(NmbDevice *, const struct RelishRenderPipelineDescriptor *)
    __asm__("_nmb_render_pipeline_new");
extern NmbRenderPipeline *rl_nmb_render_pipeline_new_with_options(NmbDevice *, const struct RelishRenderPipelineDescriptor *, const struct NmbPipelineOptions *)
    __asm__("_nmb_render_pipeline_new_with_options");
extern bool rl_nmb_binary_archive_add_render(NmbBinaryArchive *, const struct RelishRenderPipelineDescriptor *)
    __asm__("_nmb_binary_archive_add_render");

extern NmbComputePipeline *rl_nmb_compute_pipeline_new_with_descriptor(NmbDevice *, const struct RelishComputePipelineDescriptor *, const struct NmbPipelineOptions *)
    __asm__("_nmb_compute_pipeline_new_with_descriptor");
extern bool rl_nmb_binary_archive_add_compute_descriptor(NmbBinaryArchive *, const struct RelishComputePipelineDescriptor *)
    __asm__("_nmb_binary_archive_add_compute_descriptor");

extern NmbEncoder *rl_nmb_render_encoder_new(NmbCommandBuffer *, const struct RelishRenderPassDescriptor *)
    __asm__("_nmb_render_encoder_new");

extern bool rl_nmb_function_set_specialized_name(NmbFunction *, const char *name)
    __asm__("_nmb_function_set_specialized_name");

/* ---- Struct converters ---- */

static void to_relish_tex_desc(const struct NmbTextureDescriptor *in, struct RelishTextureDescriptor *out) {
    memset(out, 0, sizeof(*out));
    if (!in) return;
    out->type = in->type;
    out->format = in->format;
    out->width = in->width;
    out->height = in->height;
    out->depth = in->depth;
    out->levels = in->levels;
    out->samples = in->samples;
    out->array_length = in->array_length;
    out->usage = in->usage;
    out->options = in->options;
    out->allow_gpu_optimized_contents = 1;
}

static void from_relish_tex_desc(const struct RelishTextureDescriptor *in, struct NmbTextureDescriptor *out) {
    if (!in || !out) return;
    out->type = in->type;
    out->format = in->format;
    out->width = in->width;
    out->height = in->height;
    out->depth = in->depth;
    out->levels = in->levels;
    out->samples = in->samples;
    out->array_length = in->array_length;
    out->usage = in->usage;
    out->options = in->options;
}

static void to_relish_render_desc(const struct NmbRenderPipelineDescriptor *in, struct RelishRenderPipelineDescriptor *out) {
    memset(out, 0, sizeof(*out));
    if (!in) return;
    out->vertex = in->vertex;
    out->fragment = in->fragment;
    memcpy(out->colors, in->colors, sizeof(out->colors));
    out->depth_format = in->depth_format;
    out->stencil_format = in->stencil_format;
    out->samples = in->samples;
    out->topology = in->topology;
    out->rasterization = in->rasterization;
    out->vertex_inputs = in->vertex_inputs;
    memcpy(out->attributes, in->attributes, sizeof(out->attributes));
    memcpy(out->layouts, in->layouts, sizeof(out->layouts));
    out->vertex_linked = in->vertex_linked.functions;
    out->vertex_linked_count = in->vertex_linked.function_count;
    out->vertex_private_linked = in->vertex_linked.private_functions;
    out->vertex_private_linked_count = in->vertex_linked.private_function_count;
    out->fragment_linked = in->fragment_linked.functions;
    out->fragment_linked_count = in->fragment_linked.function_count;
    out->fragment_private_linked = in->fragment_linked.private_functions;
    out->fragment_private_linked_count = in->fragment_linked.private_function_count;
}

static void to_relish_compute_desc(const struct NmbComputePipelineDescriptor *in, struct RelishComputePipelineDescriptor *out) {
    memset(out, 0, sizeof(*out));
    if (!in) return;
    out->function = in->function;
    out->max_threads = in->max_threads;
    out->multiple_of_execution_width = in->multiple_of_execution_width;
    out->indirect = in->indirect;
    out->max_call_stack_depth = in->max_call_stack_depth;
    out->adding_binary_functions = in->adding_binary_functions;
    memcpy(out->mutability, in->mutability, sizeof(out->mutability));
    out->linked = in->linked.functions;
    out->linked_count = in->linked.function_count;
    out->private_linked = in->linked.private_functions;
    out->private_linked_count = in->linked.private_function_count;
}

static void to_relish_pass_attachment(const struct NmbPassAttachment *in, struct RelishPassAttachment *out) {
    memset(out, 0, sizeof(*out));
    if (!in) return;
    out->texture = in->texture;
    out->level = in->level;
    out->slice = in->slice;
    out->depth_plane = in->depth_plane;
    out->load = in->load;
    out->store = in->store;
    memcpy(out->clear, in->clear, sizeof(out->clear));
}

static void to_relish_pass_desc(const struct NmbRenderPassDescriptor *in, struct RelishRenderPassDescriptor *out) {
    memset(out, 0, sizeof(*out));
    if (!in) return;
    for (int i = 0; i < 8; i++) to_relish_pass_attachment(&in->colors[i], &out->colors[i]);
    to_relish_pass_attachment(&in->depth, &out->depth);
    to_relish_pass_attachment(&in->stencil, &out->stencil);
    out->width = in->width;
    out->height = in->height;
    out->array_length = in->array_length;
    out->samples = in->samples;
    out->visibility = in->visibility;
}

/* ---- Translated wrappers (called via relish_nmb_shim.h) ---- */

bool relish_nmb_device_heap_texture_size_and_align(const NmbDevice *d, const struct NmbTextureDescriptor *desc, uint64_t out[2]) {
    struct RelishTextureDescriptor rd;
    to_relish_tex_desc(desc, &rd);
    return rl_nmb_device_heap_texture_size_and_align(d, desc ? &rd : NULL, out);
}

NmbTexture *relish_nmb_heap_new_texture(const NmbHeap *h, const struct NmbTextureDescriptor *desc, uint64_t offset) {
    struct RelishTextureDescriptor rd;
    bool alias_reused = false;
    to_relish_tex_desc(desc, &rd);
    return rl_nmb_heap_new_texture(h, desc ? &rd : NULL, offset, &alias_reused);
}

NmbTexture *relish_nmb_texture_new(NmbDevice *d, const struct NmbTextureDescriptor *desc) {
    struct RelishTextureDescriptor rd;
    to_relish_tex_desc(desc, &rd);
    return rl_nmb_texture_new(d, desc ? &rd : NULL);
}

NmbTexture *relish_nmb_texture_new_on_buffer(NmbBuffer *b, const struct NmbTextureDescriptor *desc, uint64_t offset, uint64_t bytes_per_row, bool iosurface) {
    struct RelishTextureDescriptor rd;
    to_relish_tex_desc(desc, &rd);
    return rl_nmb_texture_new_on_buffer(b, desc ? &rd : NULL, offset, bytes_per_row, iosurface);
}

NmbTexture *relish_nmb_texture_new_linear(NmbBuffer *b, const struct NmbTextureDescriptor *desc, uint64_t offset, uint64_t bytes_per_row, uint64_t bytes_per_image) {
    struct RelishTextureDescriptor rd;
    to_relish_tex_desc(desc, &rd);
    return rl_nmb_texture_new_linear(b, desc ? &rd : NULL, offset, bytes_per_row, bytes_per_image);
}

void relish_nmb_texture_describe(const NmbTexture *t, struct NmbTextureDescriptor *out) {
    struct RelishTextureDescriptor rd;
    memset(&rd, 0, sizeof(rd));
    rl_nmb_texture_describe(t, &rd);
    from_relish_tex_desc(&rd, out);
}

NmbRenderPipeline *relish_nmb_render_pipeline_new(NmbDevice *d, const struct NmbRenderPipelineDescriptor *desc) {
    struct RelishRenderPipelineDescriptor rd;
    to_relish_render_desc(desc, &rd);
    return rl_nmb_render_pipeline_new(d, desc ? &rd : NULL);
}

NmbRenderPipeline *relish_nmb_render_pipeline_new_with_options(NmbDevice *d, const struct NmbRenderPipelineDescriptor *desc, const struct NmbPipelineOptions *options) {
    struct RelishRenderPipelineDescriptor rd;
    to_relish_render_desc(desc, &rd);
    return rl_nmb_render_pipeline_new_with_options(d, desc ? &rd : NULL, options);
}

bool relish_nmb_binary_archive_add_render(NmbBinaryArchive *a, const struct NmbRenderPipelineDescriptor *desc) {
    struct RelishRenderPipelineDescriptor rd;
    to_relish_render_desc(desc, &rd);
    return rl_nmb_binary_archive_add_render(a, desc ? &rd : NULL);
}

NmbComputePipeline *relish_nmb_compute_pipeline_new_with_descriptor(NmbDevice *d, const struct NmbComputePipelineDescriptor *desc, const struct NmbPipelineOptions *options) {
    struct RelishComputePipelineDescriptor rd;
    to_relish_compute_desc(desc, &rd);
    return rl_nmb_compute_pipeline_new_with_descriptor(d, desc ? &rd : NULL, options);
}

bool relish_nmb_binary_archive_add_compute_descriptor(NmbBinaryArchive *a, const struct NmbComputePipelineDescriptor *desc) {
    struct RelishComputePipelineDescriptor rd;
    to_relish_compute_desc(desc, &rd);
    return rl_nmb_binary_archive_add_compute_descriptor(a, desc ? &rd : NULL);
}

NmbEncoder *relish_nmb_render_encoder_new(NmbCommandBuffer *c, const struct NmbRenderPassDescriptor *desc) {
    struct RelishRenderPassDescriptor rd;
    to_relish_pass_desc(desc, &rd);
    return rl_nmb_render_encoder_new(c, desc ? &rd : NULL);
}

/* ---- Compatibility implementations for symbols not exported by librelish_nmb.dylib ---- */

uint64_t nmb_buffer_heap_offset(const NmbBuffer *buf) { (void)buf; return 0; }
uint64_t nmb_texture_heap_offset(const NmbTexture *tex) { (void)tex; return 0; }

bool nmb_compute_pipeline_required_threads(const NmbComputePipeline *pipe, uint64_t out[3]) {
    (void)pipe;
    if (out) { out[0] = 0; out[1] = 0; out[2] = 0; }
    return false;
}

uint64_t nmb_compute_pipeline_static_threadgroup_memory(const NmbComputePipeline *pipe) {
    (void)pipe;
    return 0;
}

NmbFunction *nmb_function_new_with_descriptor(
    NmbLibrary *lib, const char *name, const char *specialized_name, uint64_t options,
    const struct NmbConstant *constants, uint32_t count, bool has_constants)
{
    (void)options;
    NmbFunction *fn = (has_constants || count > 0)
        ? nmb_function_new_specialized(lib, name, constants, count)
        : nmb_function_new(lib, name);
    if (fn && specialized_name && specialized_name[0] != '\0') {
        rl_nmb_function_set_specialized_name(fn, specialized_name);
    }
    return fn;
}

NmbTexture *nmb_texture_new_iosurface(NmbBuffer *b, const struct NmbTextureDescriptor *desc, const struct NmbSurfacePlane *plane) {
    if (!b || !desc || !plane) return NULL;
    struct RelishTextureDescriptor rd;
    to_relish_tex_desc(desc, &rd);
    return rl_nmb_texture_new_on_surface(
        NULL, b, &rd,
        plane->offset, plane->bytes_per_row,
        plane->pixel_format, plane->plane,
        plane->width, plane->height,
        plane->has_ycbcr ? plane->chroma_offset : 0,
        plane->chroma_bytes_per_row,
        0, NULL, NULL);
}
