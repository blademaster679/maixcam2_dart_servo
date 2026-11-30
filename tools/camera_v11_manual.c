/* Small ABI bridge built against the board-matched Axera MSP headers.
 * Sensor conversion-gain group writes remain in the official sensor driver. */
#include <stdint.h>
#include "ax_isp_3a_api.h"

int camera_v11_set_manual(uint32_t exposure_us, uint32_t gain_q10, uint32_t lcg)
{
    if (!exposure_us || gain_q10 < 1024 || lcg > 1)
        return -1;
    AX_ISP_IQ_AE_PARAM_T ae = {0};
    AX_S32 rc = AX_ISP_IQ_GetAeParam(0, &ae);
    if (rc)
        return rc;
    ae.nEnable = 0;
    ae.tExpManual.nShutter = exposure_us;
    ae.tExpManual.nShortShutter = exposure_us / 16;
    ae.tExpManual.nVsShutter = exposure_us;
    ae.tExpManual.nAGain = gain_q10;
    ae.tExpManual.nDgain = 1024;
    ae.tExpManual.nIspGain = 1024;
    ae.tExpManual.nSnsTotalAGain = gain_q10;
    ae.tExpManual.nSysTotalGain = gain_q10;
    ae.tExpManual.nShortAgain = gain_q10;
    ae.tExpManual.nShortDgain = 1024;
    ae.tExpManual.nVsAgain = gain_q10;
    ae.tExpManual.nVsDgain = 1024;
    ae.tExpManual.nHcgLcg = (AX_U8)lcg;
    return AX_ISP_IQ_SetAeParam(0, &ae);
}

int camera_v11_get_manual(uint32_t *out, uint32_t words)
{
    if (!out || words != 16)
        return -1;
    AX_ISP_IQ_AE_PARAM_T ae = {0};
    AX_ISP_IQ_AE_STATUS_T status = {0};
    AX_S32 rc = AX_ISP_IQ_GetAeParam(0, &ae);
    if (rc)
        return rc;
    rc = AX_ISP_IQ_GetAeStatus(0, &status);
    if (rc)
        return rc;
    out[0] = ae.nEnable;
    out[1] = ae.tExpManual.nShutter;
    out[2] = ae.tExpManual.nAGain;
    out[3] = ae.tExpManual.nDgain;
    out[4] = ae.tExpManual.nIspGain;
    out[5] = ae.tExpManual.nHcgLcg;
    out[6] = ae.tExpManual.nSysTotalGain;
    out[7] = ae.tExpManual.nSnsTotalAGain;
    out[8] = status.tExpStatus.nShutter;
    out[9] = status.tExpStatus.nAGain;
    out[10] = status.tExpStatus.nDgain;
    out[11] = status.tExpStatus.nIspGain;
    out[12] = status.tExpStatus.nHcgLcg;
    out[13] = status.tExpStatus.nSysTotalGain;
    out[14] = status.tExpStatus.nSnsTotalAGain;
    out[15] = status.tAlgStatus.nFps;
    return 0;
}
