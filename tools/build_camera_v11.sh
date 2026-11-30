#!/usr/bin/env bash
set -euo pipefail
repo_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
output_dir=${1:-"$repo_dir/build_camera_v11"}
cc_bin=${ARM_CC:-${CC:-cc}}
msp_dir=${AX_MSP_DIR:-${MAIXCDK_PATH:-$HOME/maix/MaixCDK}/dl/extracted/maixcam2_msp_srcs/maixcam2_msp_arm64_glibc_v3.0.0_20250319114413}
if [[ ! -f "$msp_dir/out/arm64_glibc/include/ax_isp_3a_api.h" ]]; then
    printf 'Set AX_MSP_DIR to the board-matched MSP V3.0.0_20250319114413 SDK root.\n' >&2
    exit 2
fi
mkdir -p -- "$output_dir"
output_dir=$(cd -- "$output_dir" && pwd)
"$cc_bin" -shared -fPIC -O2 -std=c11 -Wall -Wextra -Werror \
    -I"$msp_dir/out/arm64_glibc/include" \
    "$repo_dir/tools/camera_v11_i2c.c" "$repo_dir/tools/camera_v11_sensor_bus.c" \
    -ldl -o "$output_dir/camera_v11_i2c.so"
"$cc_bin" -shared -fPIC -O2 -std=c11 -Wall -Wextra -Werror \
    -I"$msp_dir/out/arm64_glibc/include" "$repo_dir/tools/camera_v11_manual.c" \
    -L"$msp_dir/out/arm64_glibc/lib" -Wl,--no-undefined -Wl,-rpath,/opt/lib \
    -lax_ae -o "$output_dir/camera_v11_isp.so"
cp -- "$repo_dir/tools/camera_v11_capture.py" "$repo_dir/tools/run_camera_v11.py" \
    "$repo_dir/tools/maixvision_camera_v11.py" "$repo_dir/tools/camera_v11_manual.py" "$output_dir/"
cp -- "$repo_dir/docs/CAMERA_V1_1.md" "$output_dir/README.md"
cp -- "$repo_dir/docs/camera_v1_1_verified_2026-11-20.json" "$output_dir/"
(
    cd -- "$output_dir"
    sha256sum camera_v11_i2c.so camera_v11_isp.so camera_v11_manual.py \
        camera_v11_capture.py run_camera_v11.py maixvision_camera_v11.py README.md \
        camera_v1_1_verified_2026-11-20.json > SHA256SUMS
)
printf 'Prepared V1.1 camera package: %s\n' "$output_dir"
