#define _GNU_SOURCE
/* Keep ISP/kernel-driven exposure updates on the V1.1 FPC2's real bus.
 * open() redirection alone does not update sensor register-table bus IDs. */
#include <dlfcn.h>
#include <string.h>
#include <unistd.h>
#include "ax_isp_api.h"

typedef AX_S32 (*set_bus_fn)(ISP_PIPE_ID, AX_SNS_COMMBUS_T);
typedef AX_S32 (*register_fn)(AX_U8, AX_SENSOR_REGISTER_FUNC_T *);
static set_bus_fn original_set_bus;

static AX_S32 camera_set_bus(ISP_PIPE_ID pipe, AX_SNS_COMMBUS_T bus)
{
    if (!original_set_bus)
        return -1;
    if (pipe == 0 && bus.busType == ISP_SNS_CONNECT_I2C_TYPE && bus.I2cDev == 0) {
        const char message[] = "CAMERA_SENSOR_BUS_ROUTE 0 -> 7\n";
        bus.I2cDev = 7;
        (void)write(STDERR_FILENO, message, sizeof(message) - 1);
    }
    return original_set_bus(pipe, bus);
}

AX_S32 AX_ISP_RegisterSensor(AX_U8 pipe, AX_SENSOR_REGISTER_FUNC_T *sensor)
{
    static register_fn real_register;
    static void *proton;
    if (!real_register)
        *(void **)(&real_register) = dlsym(RTLD_NEXT, "AX_ISP_RegisterSensor");
    /* Python loads its extension dependencies locally, outside RTLD_NEXT's
     * global scope. Reuse the already loaded ISP library in that case. */
    if (!real_register) {
        if (!proton)
            proton = dlopen("/opt/lib/libax_proton.so", RTLD_NOW | RTLD_NOLOAD);
        if (proton)
            *(void **)(&real_register) = dlsym(proton, "AX_ISP_RegisterSensor");
    }
    if (!real_register)
        return -1;
    if (pipe == 0 && sensor && sensor->pfn_sensor_set_bus_info &&
        sensor->pfn_sensor_set_bus_info != camera_set_bus) {
        Dl_info origin = {0};
        if (dladdr((void *)sensor->pfn_sensor_set_bus_info, &origin) && origin.dli_fname) {
            const char *name = strrchr(origin.dli_fname, '/');
            name = name ? name + 1 : origin.dli_fname;
            if (!strcmp(name, "libsns_os04a10.so")) {
                original_set_bus = sensor->pfn_sensor_set_bus_info;
                sensor->pfn_sensor_set_bus_info = camera_set_bus;
            }
        }
    }
    return real_register(pipe, sensor);
}
