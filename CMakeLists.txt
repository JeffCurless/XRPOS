cmake_minimum_required(VERSION 3.18)   # 3.18: TARGET_DIRECTORY below

# ---------------------------------------------------------------------------
# XRPOS — robot OS for the XRP Beta controller (Raspberry Pi Pico W), built
# on picoOS (git submodule).  See README.md and docs/.
# ---------------------------------------------------------------------------

# Board name aliases — mirrors picoOS/CMakeLists.txt.  Required here because
# we call add_subdirectory(picoOS/src) directly, bypassing picoOS's root.
if(NOT PICO_BOARD)
    set(PICO_BOARD "pico_w" CACHE STRING "" FORCE)
elseif(PICO_BOARD STREQUAL "picow")
    set(PICO_BOARD "pico_w" CACHE STRING "" FORCE)
endif()
if(NOT PICO_BOARD STREQUAL "pico_w")
    message(FATAL_ERROR "XRPOS targets the XRP Beta controller (pico_w) only, not '${PICO_BOARD}'")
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
# The XRP Beta has no Display Pack and never will: the Display Pack's LED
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

# Absolute paths are required — picoOS/src resolves relative paths against
# its own source directory.
set(XRP_LIB_SOURCES
    ${CMAKE_CURRENT_SOURCE_DIR}/xrp/xrp_board.c
    ${CMAKE_CURRENT_SOURCE_DIR}/xrp/motor.c
    ${CMAKE_CURRENT_SOURCE_DIR}/xrp/encoder.c
    ${CMAKE_CURRENT_SOURCE_DIR}/xrp/encoded_motor.c
    ${CMAKE_CURRENT_SOURCE_DIR}/xrp/pid.c
    ${CMAKE_CURRENT_SOURCE_DIR}/xrp/drivetrain.c
    ${CMAKE_CURRENT_SOURCE_DIR}/xrp/rangefinder.c
    ${CMAKE_CURRENT_SOURCE_DIR}/xrp/reflectance.c
    ${CMAKE_CURRENT_SOURCE_DIR}/xrp/servo.c
    ${CMAKE_CURRENT_SOURCE_DIR}/xrp/imu.c
    ${CMAKE_CURRENT_SOURCE_DIR}/xrp/control.c
    ${CMAKE_CURRENT_SOURCE_DIR}/xrp/net.c
    ${CMAKE_CURRENT_SOURCE_DIR}/xrp/xrp_shell.c
)
set(XRP_APP_SOURCES
    ${CMAKE_CURRENT_SOURCE_DIR}/apps/app_table.c
    ${CMAKE_CURRENT_SOURCE_DIR}/apps/xrptest.c
    ${CMAKE_CURRENT_SOURCE_DIR}/apps/demos.c
    ${CMAKE_CURRENT_SOURCE_DIR}/apps/prog.c
    ${CMAKE_CURRENT_SOURCE_DIR}/vm/xvm.c
)
set(PICOOS_APP_SOURCES ${XRP_LIB_SOURCES} ${XRP_APP_SOURCES})
set(PICOOS_APP_INCLUDE_DIRS
    ${CMAKE_CURRENT_SOURCE_DIR}
    ${CMAKE_CURRENT_SOURCE_DIR}/apps
)

# XRPOS version — read from VERSION at the repo root.
file(READ "${CMAKE_CURRENT_SOURCE_DIR}/VERSION" XRPOS_VERSION)
string(STRIP "${XRPOS_VERSION}" XRPOS_VERSION)
add_compile_definitions(XRPOS_VERSION="${XRPOS_VERSION}")

add_subdirectory(picoOS/src)

# ---------------------------------------------------------------------------
# Hardware libraries the XRP drivers (xrp/) need on top of what picoOS links.
# Only code under xrp/ touches the Pico SDK; apps/ use xrp/*.h + picoOS APIs.
# ---------------------------------------------------------------------------
target_link_libraries(picoos
    hardware_pio
    hardware_adc
    hardware_i2c
    hardware_pwm
    hardware_gpio
    pico_rand
)
pico_generate_pio_header(picoos ${CMAKE_CURRENT_SOURCE_DIR}/xrp/quadrature.pio)

# Hold the XRPOS sources to the picoOS warning set (-Wall -Wextra ... -Werror).
# TARGET_DIRECTORY picoos is required: the target lives in picoOS/src.
set_source_files_properties(${PICOOS_APP_SOURCES}
    TARGET_DIRECTORY picoos
    PROPERTIES COMPILE_OPTIONS "${PICOOS_WARNINGS}")
