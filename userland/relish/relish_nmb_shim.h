/* SPDX-License-Identifier: MIT */
/* Force-included when compiling SweetMetal2.mm / NativeBridgeMetalFrontend.mm against relish-gpu's
 * librelish_nmb.dylib, redirecting calls whose C struct layout or signature differs to the
 * ABI-translating wrappers in userland/relish/relish_ios_compat.c. */
#ifndef RELISH_NMB_SHIM_H
#define RELISH_NMB_SHIM_H

#define nmb_device_heap_texture_size_and_align    relish_nmb_device_heap_texture_size_and_align
#define nmb_heap_new_texture                      relish_nmb_heap_new_texture
#define nmb_texture_new                           relish_nmb_texture_new
#define nmb_texture_new_on_buffer                 relish_nmb_texture_new_on_buffer
#define nmb_texture_new_linear                    relish_nmb_texture_new_linear
#define nmb_texture_describe                      relish_nmb_texture_describe
#define nmb_render_pipeline_new                   relish_nmb_render_pipeline_new
#define nmb_render_pipeline_new_with_options      relish_nmb_render_pipeline_new_with_options
#define nmb_binary_archive_add_render             relish_nmb_binary_archive_add_render
#define nmb_compute_pipeline_new_with_descriptor  relish_nmb_compute_pipeline_new_with_descriptor
#define nmb_binary_archive_add_compute_descriptor relish_nmb_binary_archive_add_compute_descriptor
#define nmb_render_encoder_new                    relish_nmb_render_encoder_new

#endif
