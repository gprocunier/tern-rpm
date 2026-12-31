/* SPDX-License-Identifier: MIT
 * Check that the native loader can resolve the core graphical interfaces,
 * including backends opened dynamically and missing from ldd output.
 */
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>

static const struct {
    const char *library;
    const char *symbol;
} interfaces[] = {
    {"libfontconfig.so.1", "FcInit"},
    {"libwayland-client.so.0", "wl_display_connect"},
    {"libwayland-cursor.so.0", "wl_cursor_theme_load"},
    {"libwayland-egl.so.1", "wl_egl_window_create"},
    {"libxkbcommon.so.0", "xkb_context_new"},
    {"libxcb.so.1", "xcb_connect"},
    {"libEGL.so.1", "eglGetDisplay"},
    {"libEGL_mesa.so.0", "__egl_Main"},
    {"libvulkan.so.1", "vkCreateInstance"},
};

int main(void)
{
    const size_t count = sizeof(interfaces) / sizeof(interfaces[0]);
    for (size_t i = 0; i < count; i++) {
        const char *library = interfaces[i].library;
        void *handle = dlopen(library, RTLD_NOW | RTLD_LOCAL);
        if (!handle) {
            fprintf(stderr, "Cannot load %s: %s\n", library, dlerror());
            return EXIT_FAILURE;
        }
        dlerror();
        dlsym(handle, interfaces[i].symbol);
        const char *error = dlerror();
        if (error) {
            fprintf(stderr, "Cannot resolve %s: %s\n", library, error);
            return EXIT_FAILURE;
        }
        printf("Native interface OK %s %s\n", library, interfaces[i].symbol);
        dlclose(handle);
    }
    return EXIT_SUCCESS;
}
