set(FIDO_REQUIRES esp_tinyusb mbedtls efuse pico-keys-sdk bt nvs_flash esp_pm)
idf_component_register(
    SRCS ${SOURCES}
    INCLUDE_DIRS .
    REQUIRES ${FIDO_REQUIRES}
)
idf_component_set_property(${COMPONENT_NAME} WHOLE_ARCHIVE ON)
