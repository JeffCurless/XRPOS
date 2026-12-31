cmake_minimum_required(VERSION 3.18)   # 3.18: TARGET_DIRECTORY below

# ---------------------------------------------------------------------------
# XRPOS — robot OS for the XRP Beta controller (Raspberry Pi Pico W) and, not
# tested on a robot yet, the SparkFun XRP Controller (RP2350).  Built on
# picoOS (git submodule).  See README.md and docs/.
# ---------------------------------------------------------------------------

# Board name aliases — mirrors picoOS/CMakeLists.txt.  Required here because
# we call add_subdirectory(picoOS/src) directly, bypassing picoOS's root.
if(NOT PICO_BOARD)
    set(PICO_BOARD "pico_w" CACHE STRING "" FORCE)
elseif(PICO_BOARD STREQUAL "picow")
    set(PICO_BOARD "pico_w" CACHE STRING "" FORCE)
endif()
# src/xrp/xrp_board.h picks its pin map by XRP_BOARD_RP2350.
if(PICO_BOARD STREQUAL "pico_w")
    set(XRP_BOARD_RP2350 0)
elseif(PICO_BOARD STREQUAL "sparkfun_xrp_controller")
    set(XRP_BOARD_RP2350 1)
else()
    message(FATAL_ERROR "XRPOS runs on pico_w (XRP Beta) and sparkfun_xrp_controller, not '${PICO_BOARD}'")
endif()

# -Os by default — mirrors picoOS/CMakeLists.txt.  Must precede the SDK import.
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE MinSizeRel CACHE STRING
        "Choose the type of build, options are: 'Debug', 'Release', 'MinSizeRel', 'RelWithDebInfo'.")
endif()

include(pico_sdk_import.cmake)

project(xrpos C CXX ASM)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)

pico_sdk_init()

# ---------------------------------------------------------------------------
# picoOS configuration.
#
# An XRP has no Display Pack and never will: on the Beta the Display Pack's LED
# (GPIO 6-8) and buttons (GPIO 12-15) would land on the motor and encoder
# pins, so the display is forced off here, not left to a -D flag.
#
# These are normal variables (not CACHE) set before add_subdirectory(), so
# they shadow picoOS's option() declarations (docs/project-submodule.md).
# ---------------------------------------------------------------------------
set(PICOOS_DISPLAY_ENABLE OFF)
set(PICOOS_DISPLAY_PACK2  OFF)
set(PICOOS_DISPLAY_SHELL  OFF)
set(PICOOS_LED_ENABLE     OFF)
set(PICOOS_LED_SHELL      OFF)
set(PICOOS_INCLUDE_DEMO_APPS OFF)
# The Bluetooth game controller (src/xrp/gamepad.c) needs connections; picoOS
# on its own only scans.
set(PICOOS_BTSTACK_CONFIG ${CMAKE_CURRENT_SOURCE_DIR}/src/xrp/xrp_btstack_config.h)

# Absolute paths are required — picoOS/src resolves relative paths against
# its own source directory.  Everything that runs on the XRP lives in src/.
set(XRP_SRC ${CMAKE_CURRENT_SOURCE_DIR}/src)
set(XRP_LIB_SOURCES
    ${XRP_SRC}/xrp/xrp_board.c
    ${XRP_SRC}/xrp/motor.c
    ${XRP_SRC}/xrp/encoder.c
    ${XRP_SRC}/xrp/encoded_motor.c
    ${XRP_SRC}/xrp/pid.c
    ${XRP_SRC}/xrp/drivetrain.c
    ${XRP_SRC}/xrp/rangefinder.c
    ${XRP_SRC}/xrp/reflectance.c
    ${XRP_SRC}/xrp/servo.c
    ${XRP_SRC}/xrp/imu.c
    ${XRP_SRC}/xrp/control.c
    ${XRP_SRC}/xrp/gamepad.c
    ${XRP_SRC}/xrp/net.c
    ${XRP_SRC}/xrp/xrp_shell.c
)
set(XRP_APP_SOURCES
    ${XRP_SRC}/apps/app_table.c
    ${XRP_SRC}/apps/xrptest.c
    ${XRP_SRC}/apps/demos.c
    ${XRP_SRC}/apps/prog.c
    ${XRP_SRC}/apps/drive.c
    ${XRP_SRC}/vm/xvm.c
)
set(PICOOS_APP_SOURCES ${XRP_LIB_SOURCES} ${XRP_APP_SOURCES})
set(PICOOS_APP_INCLUDE_DIRS
    ${XRP_SRC}
    ${XRP_SRC}/apps
)

# XRPOS version — read from VERSION at the repo root.
file(READ "${CMAKE_CURRENT_SOURCE_DIR}/VERSION" XRPOS_VERSION)
string(STRIP "${XRPOS_VERSION}" XRPOS_VERSION)
add_compile_definitions(XRPOS_VERSION="${XRPOS_VERSION}" XRP_BOARD_RP2350=${XRP_BOARD_RP2350})

add_subdirectory(picoOS/src)

# ---------------------------------------------------------------------------
# Hardware libraries the XRP drivers (src/xrp/) need on top of what picoOS links.
# Only code under src/xrp/ touches the Pico SDK; src/apps/ use xrp/*.h + picoOS APIs.
# ---------------------------------------------------------------------------
target_link_libraries(picoos
    hardware_pio
    hardware_adc
    hardware_i2c
    hardware_pwm
    hardware_gpio
    pico_rand
)
pico_generate_pio_header(picoos ${XRP_SRC}/xrp/quadrature.pio)

# Hold the XRPOS sources to the picoOS warning set (-Wall -Wextra ... -Werror).
# TARGET_DIRECTORY picoos is required: the target lives in picoOS/src.
set_source_files_properties(${PICOOS_APP_SOURCES}
    TARGET_DIRECTORY picoos
    PROPERTIES COMPILE_OPTIONS "${PICOOS_WARNINGS}")

# The RP2350's FPU can fuse a*b+c into one rounding.  The interpreter must give
# the same numbers as studio/xrpstudio/vm.py, so it may not.
set_property(SOURCE ${XRP_SRC}/vm/xvm.c TARGET_DIRECTORY picoos
    APPEND PROPERTY COMPILE_OPTIONS -ffp-contract=off)
