#
# This file is part of the Pico FIDO distribution (https://github.com/polhenarejos/pico-fido).
# Copyright (c) 2022 Pol Henarejos.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, version 3.
#
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU
# General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.
#

cmake_minimum_required(VERSION 3.13)

set(USB_VID 0x2E8A)
set(USB_PID 0x10FE)

option(ENABLE_FIDO_BLE "Enable experimental ESP32-S3 FIDO BLE transport" ON)
set(FIDO_ESP_BOARD "generic" CACHE STRING "ESP board profile: generic or xiao_esp32s3")
set_property(CACHE FIDO_ESP_BOARD PROPERTY STRINGS generic xiao_esp32s3)
if(FIDO_ESP_BOARD STREQUAL "xiao_esp32s3")
    if(NOT ESP_PLATFORM OR NOT IDF_TARGET STREQUAL "esp32s3")
        message(FATAL_ERROR "xiao_esp32s3 requires ESP-IDF with IDF_TARGET=esp32s3")
    endif()
    add_compile_definitions(
        PICOKEYS_ESP_GPIO_LED_PIN=21
        PICOKEYS_ESP_GPIO_LED_ACTIVE_LEVEL=0
        BUTTON_USE_TTP223=1
        BUTTON_TTP223_GPIO=7
        BUTTON_TTP223_ACTIVE_LEVEL=1
    )
    message(STATUS "Board: XIAO ESP32S3; TTP223 D8/GPIO7; GPIO21 active-low LED")
elseif(NOT FIDO_ESP_BOARD STREQUAL "generic")
    message(FATAL_ERROR "Unknown FIDO_ESP_BOARD: ${FIDO_ESP_BOARD}")
endif()
if(ESP_PLATFORM AND ENABLE_FIDO_BLE)
    add_compile_definitions(ENABLE_FIDO_BLE=1)
endif()

if(ESP_PLATFORM)
    set(PICOKEYS_COMPONENTS fido)
    include($ENV{IDF_PATH}/tools/cmake/project.cmake)
else()
    if(NOT ENABLE_EMULATION)
        set(PICO_USE_FASTEST_SUPPORTED_CLOCK 1)
        include(pico_sdk_import.cmake)
    endif()

    project(pico_fido C CXX ASM)

    set(CMAKE_C_STANDARD 11)
    set(CMAKE_CXX_STANDARD 17)

    add_executable(pico_fido)
endif()

include(pico-keys-sdk/cmake/options.cmake)

option(ENABLE_POWER_ON_RESET "Enable/disable power cycle on reset" ON)
configure_bool_option(
    ENABLE_POWER_ON_RESET
    ENABLE_POWER_ON_RESET
    "Power cycle on reset: \t enabled"
    "Power cycle on reset: \t disabled"
)

option(ENABLE_OATH_APP "Enable/disable OATH application" ON)
configure_bool_option(
    ENABLE_OATH_APP
    ENABLE_OATH_APP
    "OATH Application: \t\t enabled"
    "OATH Application: \t\t disabled"
)

option(ENABLE_OTP_APP "Enable/disable OTP application" ON)
configure_bool_option(
    ENABLE_OTP_APP
    ENABLE_OTP_APP
    "OTP Application: \t\t enabled"
    "OTP Application: \t\t disabled"
)

option(ENABLE_PIV_APP "Enable standard PIV smart-card application" ON)
option(PIV_BUILD_TEST_HARNESS "Build host-only explicit PIV presence fixture executable" OFF)
if(PIV_BUILD_TEST_HARNESS AND (ESP_PLATFORM OR NOT ENABLE_EMULATION))
    message(FATAL_ERROR "PIV test presence fixtures are restricted to host emulation")
endif()
configure_bool_option(ENABLE_PIV_APP ENABLE_PIV_APP
    "PIV Application: enabled" "PIV Application: disabled")

if(FORBID_DISABLE_AUV)
    add_compile_definitions(FORBID_DISABLE_AUV=1)
endif()

option(DEFAULT_MCUV_NOT_REQUIRED "Default makeCredUvNotRqd to true" ON)
if(DEFAULT_MCUV_NOT_REQUIRED)
    add_compile_definitions(DEFAULT_MCUV_NOT_REQUIRED=1)
endif()
if(DEFAULT_PIN_POLICY)
    add_compile_definitions(DEFAULT_PIN_POLICY=1)
endif()
if(MAX_PIN_RETRIES)
    add_compile_definitions(MAX_PIN_RETRIES=${MAX_PIN_RETRIES})
endif()
option(FORCE_BUTTON_WAIT "Force button wait on operations" ON)
if(FORCE_BUTTON_WAIT)
    add_compile_definitions(FORCE_BUTTON_WAIT=1)
endif()

if(ENABLE_OTP_APP OR ENABLE_OATH_APP OR ENABLE_PIV_APP)
    set(USB_ITF_CCID 1)
    set(USB_ITF_WCID 1)
else()
    set(USB_ITF_CCID 0)
endif()

set(USB_ITF_HID 1)
include(pico-keys-sdk/picokeys_sdk_import.cmake)
SET_BUILD_NUMBER("${CMAKE_CURRENT_LIST_DIR}")

if(NOT ESP_PLATFORM)
    set(SOURCES ${PICOKEYS_SOURCES})
endif()

list(APPEND SOURCES
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/fido.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/object_authorization.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/object_provider.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/resident_container.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/files.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/cmd_register.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/cmd_authenticate.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/cmd_version.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/cbor.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/cbor_reset.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/cbor_get_info.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/cbor_make_credential.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/event.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/known_apps.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/cbor_client_pin.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/credential.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/cbor_get_assertion.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/cbor_selection.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/cbor_cred_mgmt.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/cbor_config.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/cbor_vendor.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/fido_vault.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/cbor_large_blobs.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/management.c
    ${CMAKE_CURRENT_LIST_DIR}/src/fido/defs.c
)

if(ESP_PLATFORM AND ENABLE_FIDO_BLE)
    list(APPEND SOURCES
        ${CMAKE_CURRENT_LIST_DIR}/src/fido/ble/fido_ble.c
        ${CMAKE_CURRENT_LIST_DIR}/src/fido/ble/ble_framing.c
    )
endif()

if(ENABLE_OATH_APP)
    list(APPEND SOURCES
        ${CMAKE_CURRENT_LIST_DIR}/src/fido/oath_container.c
        ${CMAKE_CURRENT_LIST_DIR}/src/fido/oath.c
    )
endif()

if(ENABLE_OTP_APP)
    list(APPEND SOURCES
        ${CMAKE_CURRENT_LIST_DIR}/src/fido/otp_container.c
        ${CMAKE_CURRENT_LIST_DIR}/src/fido/otp.c
    )
endif()

if(ENABLE_PIV_APP)
    list(APPEND SOURCES
        ${CMAKE_CURRENT_LIST_DIR}/src/piv/piv.c
        ${CMAKE_CURRENT_LIST_DIR}/src/piv/piv_store.c
        ${CMAKE_CURRENT_LIST_DIR}/src/piv/piv_policy.c
        ${CMAKE_CURRENT_LIST_DIR}/src/piv/piv_device.c
    )
endif()

SET_VERSION(ver_major ver_minor "${CMAKE_CURRENT_LIST_DIR}/src/fido/version.h")
if(ESP_PLATFORM)
    project(pico_fido)
endif()

set(INCLUDES ${INCLUDES}
    ${CMAKE_CURRENT_LIST_DIR}/src/fido
)

if(NOT ESP_PLATFORM)
    target_sources(pico_fido PUBLIC ${SOURCES})
    target_include_directories(pico_fido PUBLIC ${INCLUDES})

    set(COMMON_COMPILE_OPTIONS
        -Wall
    )
    target_compile_options(pico_fido PRIVATE ${COMMON_COMPILE_OPTIONS})

    picokeys_apply_strict_flags(
        SOURCES ${SOURCES}
        FILTER_REGEX "/src/fido/|/src/piv/|/pico-keys-sdk/src/|/pico-keys-sdk/config/"
    )

    if(NOT MSVC)
        string(FIND ${CMAKE_C_COMPILER} ":" COMPILER_COLON)
        if(${COMPILER_COLON} GREATER_EQUAL 0)
            target_compile_options(pico_fido PRIVATE
                -Wno-error=use-after-free
            )
        endif()
    endif()

    if(ENABLE_EMULATION)
        enable_testing()
        if(NOT MSVC)
            set(EMULATION_NON_MSVC_COMPILE_OPTIONS
                -fdata-sections
                -ffunction-sections
            )
            target_compile_options(pico_fido PRIVATE ${EMULATION_NON_MSVC_COMPILE_OPTIONS})
        endif()

        if(APPLE)
            set(EMULATION_APPLE_LINK_OPTIONS
                -Wl,-dead_strip
            )
            target_link_options(pico_fido PRIVATE ${EMULATION_APPLE_LINK_OPTIONS})

            if(DEBUG_APDU)
                set(DEBUG_APDU_SANITIZER_OPTIONS
                    -fsanitize=address
                    -g
                    -O1
                    -fno-omit-frame-pointer
                )
                target_compile_options(pico_fido PRIVATE ${DEBUG_APDU_SANITIZER_OPTIONS})
                target_link_options(pico_fido PRIVATE ${DEBUG_APDU_SANITIZER_OPTIONS})
            endif()
        elseif(NOT MSVC)
            set(EMULATION_NON_APPLE_LINK_OPTIONS
                -Wl,--gc-sections
            )
            target_link_options(pico_fido PRIVATE ${EMULATION_NON_APPLE_LINK_OPTIONS})
        endif()

        target_link_libraries(pico_fido PRIVATE picokeys_sdk mbedtls)
        if(NOT MSVC)
            target_link_libraries(pico_fido PRIVATE pthread m)
        endif()

        add_executable(fido_object_provider_test
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_crypto_provider.c
            ${CMAKE_CURRENT_LIST_DIR}/src/fido/object_provider.c
            ${CMAKE_CURRENT_LIST_DIR}/tests/fido_object_provider_test.c
        )
        target_include_directories(fido_object_provider_test PRIVATE ${INCLUDES})
        if(MSVC)
            target_compile_options(fido_object_provider_test PRIVATE /W4 /WX)
        else()
            target_compile_options(fido_object_provider_test PRIVATE -Wall -Wextra -Werror)
        endif()
        target_link_libraries(fido_object_provider_test PRIVATE mbedtls)
        add_test(NAME fido_object_provider_test COMMAND fido_object_provider_test)

        add_executable(fido_object_authorization_test
            ${CMAKE_CURRENT_LIST_DIR}/src/fido/object_authorization.c
            ${CMAKE_CURRENT_LIST_DIR}/tests/fido_object_authorization_test.c
        )
        target_include_directories(fido_object_authorization_test PRIVATE ${INCLUDES})
        if(MSVC)
            target_compile_options(fido_object_authorization_test PRIVATE /W4 /WX)
        else()
            target_compile_options(fido_object_authorization_test PRIVATE -Wall -Wextra -Werror)
        endif()
        target_link_libraries(fido_object_authorization_test PRIVATE mbedtls)
        add_test(NAME fido_object_authorization_test COMMAND fido_object_authorization_test)

        add_executable(fido_resident_container_test
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_container.c
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_container_store.c
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_crypto_provider.c
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_policy.c
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_store_txn.c
            ${CMAKE_CURRENT_LIST_DIR}/src/fido/object_provider.c
            ${CMAKE_CURRENT_LIST_DIR}/src/fido/resident_container.c
            ${CMAKE_CURRENT_LIST_DIR}/tests/fido_resident_container_test.c
        )
        target_include_directories(fido_resident_container_test PRIVATE ${INCLUDES})
        if(MSVC)
            target_compile_options(fido_resident_container_test PRIVATE /W4 /WX)
        else()
            target_compile_options(fido_resident_container_test PRIVATE -Wall -Wextra -Werror)
        endif()
        target_link_libraries(fido_resident_container_test PRIVATE mbedtls)
        add_test(NAME fido_resident_container_test COMMAND fido_resident_container_test)

        add_executable(fido_oath_container_test
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_container.c
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_container_store.c
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_crypto_provider.c
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_policy.c
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_store_txn.c
            ${CMAKE_CURRENT_LIST_DIR}/src/fido/object_provider.c
            ${CMAKE_CURRENT_LIST_DIR}/src/fido/oath_container.c
            ${CMAKE_CURRENT_LIST_DIR}/tests/fido_oath_container_test.c
        )
        target_include_directories(fido_oath_container_test PRIVATE ${INCLUDES})
        if(MSVC)
            target_compile_options(fido_oath_container_test PRIVATE /W4 /WX)
        else()
            target_compile_options(fido_oath_container_test PRIVATE -Wall -Wextra -Werror)
        endif()
        target_link_libraries(fido_oath_container_test PRIVATE mbedtls)
        add_test(NAME fido_oath_container_test COMMAND fido_oath_container_test)

        add_executable(fido_otp_container_test
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_container.c
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_container_store.c
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_crypto_provider.c
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_policy.c
            ${CMAKE_CURRENT_LIST_DIR}/pico-keys-sdk/src/fs/object_store_txn.c
            ${CMAKE_CURRENT_LIST_DIR}/src/fido/object_provider.c
            ${CMAKE_CURRENT_LIST_DIR}/src/fido/otp_container.c
            ${CMAKE_CURRENT_LIST_DIR}/tests/fido_otp_container_test.c
        )
        target_include_directories(fido_otp_container_test PRIVATE ${INCLUDES})
        if(MSVC)
            target_compile_options(fido_otp_container_test PRIVATE /W4 /WX)
        else()
            target_compile_options(fido_otp_container_test PRIVATE -Wall -Wextra -Werror)
        endif()
        target_link_libraries(fido_otp_container_test PRIVATE mbedtls)
        add_test(NAME fido_otp_container_test COMMAND fido_otp_container_test)
    else()
        target_link_libraries(
            pico_fido
            PRIVATE
                picokeys_sdk
                pico_stdlib
                pico_multicore
                hardware_flash
                hardware_sync
                hardware_adc
                pico_unique_id
                pico_aon_timer
                tinyusb_device
                tinyusb_board
        )
        pico_add_extra_outputs(${CMAKE_PROJECT_NAME})
    endif()
endif()

if(PIV_BUILD_TEST_HARNESS AND ENABLE_PIV_APP)
    add_executable(pico_fido_piv_test ${SOURCES} tests/piv_controls/presence_backend.c)
    target_include_directories(pico_fido_piv_test PRIVATE ${INCLUDES})
    set(worker_test_sources ${SOURCES})
    list(FILTER worker_test_sources EXCLUDE REGEX "/src/main[.]c$")
    list(FILTER worker_test_sources EXCLUDE REGEX "/usb/emulation/emulation[.]c$")
    list(FILTER worker_test_sources EXCLUDE REGEX "/src/apdu[.]c$")
    add_executable(usb_worker_exit_test ${worker_test_sources}
        tests/usb/firmware_main.c tests/usb/emulation_io.c tests/usb/apdu_snapshot.c tests/usb/test_worker_exit.c)
    target_include_directories(usb_worker_exit_test PRIVATE ${INCLUDES})
    foreach(test_property COMPILE_OPTIONS COMPILE_DEFINITIONS LINK_LIBRARIES LINK_OPTIONS)
        get_target_property(test_value pico_fido ${test_property})
        if(test_value)
            set_property(TARGET pico_fido_piv_test PROPERTY ${test_property} "${test_value}")
            set(worker_test_value ${test_value})
            if(test_property STREQUAL "LINK_LIBRARIES")
                list(REMOVE_ITEM worker_test_value picokeys_sdk)
                get_target_property(worker_sdk_libraries picokeys_sdk INTERFACE_LINK_LIBRARIES)
                if(worker_sdk_libraries)
                    list(APPEND worker_test_value ${worker_sdk_libraries})
                endif()
            endif()
            set_property(TARGET usb_worker_exit_test PROPERTY ${test_property} "${worker_test_value}")
        endif()
    endforeach()
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(usb_worker_exit_test PRIVATE -fsanitize=address,undefined)
        target_link_options(usb_worker_exit_test PRIVATE -fsanitize=address,undefined)
    endif()
    add_test(NAME usb_worker_exit_test COMMAND usb_worker_exit_test)
    foreach(worker_case otp_minimum short_payload hid_continuation partial_timeout)
        add_test(NAME usb_worker_${worker_case}_test COMMAND usb_worker_exit_test ${worker_case})
    endforeach()
endif()
