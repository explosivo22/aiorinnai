"""The app's GraphQL operations, as APK 5.1.1 sends them.

Each document is the app's byte for byte (docs/reference/graphql/), except
that none selects the SmartThings tokens or OAuth callback values the app
does (``st_accesstoken``, ``st_refreshtoken``, ``callbackurl_oauthtoken``,
``callbackurl_statecallback``): nothing uses them, and a response should not
carry third-party secrets (CODING_STANDARDS.md §10.4). tests/test_graphql.py
fails when a document drifts from the app's.
"""

from __future__ import annotations

from typing import Final

GET_USER_BY_EMAIL: Final = (
    "query GetUserByEmail($email: String, $sortDirection: ModelSortDirection, "
    "$filter: ModelRinnaiUserFilterInput, $limit: Int, $nextToken: String) { "
    "getUserByEmail(email: $email, sortDirection: $sortDirection, filter: "
    "$filter, limit: $limit, nextToken: $nextToken) { items { id name email "
    "admin approved confirmed aws_confirm imported country city state street zip "
    "company username firstname lastname phone_country_code phone "
    "primary_contact terms_accepted terms_accepted_at terms_email_sent_at "
    "terms_token io_company_guid io_user_id roles app_version createdAt "
    "updatedAt app_version } nextToken } }"
)

DEVICE_BY_USER: Final = (
    "query DeviceByUser($user_uuid: ID, $sortDirection: ModelSortDirection, "
    "$filter: ModelDeviceFilterInput, $limit: Int, $nextToken: String) { "
    "deviceByUser(user_uuid: $user_uuid, sortDirection: $sortDirection, filter: "
    "$filter, limit: $limit, nextToken: $nextToken) { items { id thing_name "
    "device_name dealer_uuid city state street zip country firmware model dsn "
    "user_uuid connected_at key lat lng address vacation createdAt updatedAt "
    "activity { clientId serial_id timestamp eventType } shadow { "
    "heater_serial_number ayla_dsn rinnai_registered do_maintenance_retrieval "
    "model module_log_level set_priority_status set_recirculation_enable "
    "set_recirculation_enabled set_domestic_temperature set_operation_enabled "
    "schedule schedule_holiday schedule_enabled do_zigbee timezone "
    "timezone_encoded priority_status recirculation_enabled "
    "recirculation_duration lock_enabled operation_enabled "
    "module_firmware_version recirculation_not_configured "
    "maximum_domestic_temperature minimum_domestic_temperature createdAt "
    "updatedAt } monitoring { serial_id dealer_uuid user_uuid request_state "
    "createdAt updatedAt dealer { id name email admin approved confirmed "
    "aws_confirm imported country city state street zip company username "
    "firstname lastname phone_country_code phone primary_contact terms_accepted "
    "terms_accepted_at terms_email_sent_at terms_token roles createdAt updatedAt "
    "} } schedule { items { id serial_id name schedule days times schedule_date "
    "active createdAt updatedAt } nextToken } info { serial_id ayla_dsn name "
    "domestic_combustion domestic_temperature wifi_ssid wifi_signal_strength "
    "wifi_channel_frequency local_ip public_ip ap_mac_addr "
    "recirculation_temperature recirculation_duration zigbee_inventory "
    "zigbee_status lime_scale_error mc__total_calories type unix_time "
    "m01_water_flow_rate_raw do_maintenance_retrieval aft_tml tot_cli unt_mmp "
    "aft_tmh bod_tmp m09_fan_current m02_outlet_temperature firmware_version "
    "bur_thm tot_clm exh_tmp m05_fan_frequency thermal_fuse_temperature "
    "m04_combustion_cycles hardware_version "
    "m11_heat_exchanger_outlet_temperature bur_tmp tot_wrl "
    "m12_bypass_servo_position m08_inlet_temperature m20_pump_cycles "
    "module_firmware_version error_code warning_code internal_temperature "
    "tot_wrm unknown_b rem_idn m07_water_flow_control_position operation_hours "
    "thermocouple tot_wrh recirculation_capable maintenance_list tot_clh "
    "temperature_table m19_pump_hours oem_host_version schedule_a_name "
    "zigbee_pairing_count schedule_c_name schedule_b_name model schedule_d_name "
    "total_bath_fill_volume dt createdAt updatedAt } errorLogs { items { id "
    "serial_id ayla_dsn name lime_scale_error m01_water_flow_rate_raw "
    "m02_outlet_temperature m04_combustion_cycles m08_inlet_temperature "
    "error_code warning_code operation_hours active createdAt updatedAt } "
    "nextToken } registration { items { serial dealer_id device_id user_uuid "
    "model gateway_dsn application_type recirculation_type install_datetime "
    "registration_type dealer_user_email active createdAt updatedAt } nextToken "
    "} } nextToken } }"
)

GET_DEVICE: Final = (
    "query GetDevice($id: ID!) { getDevice(id: $id) { id thing_name device_name "
    "dealer_uuid city state street zip country firmware model dsn user_uuid "
    "connected_at key lat lng address vacation createdAt updatedAt user { id "
    "name email admin approved confirmed aws_confirm imported country city state "
    "street zip company username firstname lastname phone_country_code phone "
    "primary_contact terms_accepted terms_accepted_at terms_email_sent_at "
    "terms_token io_company_guid io_user_id roles app_version createdAt "
    "updatedAt } monitoring { serial_id dealer_uuid user_uuid request_state "
    "createdAt updatedAt } activity { clientId serial_id timestamp eventType "
    "clientInitiatedDisconnect sessionIdentifier principalIdentifier "
    "disconnectReason ipAddress versionNumber topics createdAt updatedAt } "
    "schedule { items { id serial_id name schedule days times schedule_date "
    "active createdAt updatedAt } nextToken } info { serial_id ayla_dsn name "
    "baton_info exception domestic_combustion domestic_temperature wifi_ssid "
    "wifi_signal_strength wifi_channel_frequency local_ip public_ip ap_mac_addr "
    "recirculation_temperature recirculation_duration zigbee_inventory "
    "zigbee_status lime_scale_error mc__total_calories type unix_time "
    "m01_water_flow_rate_raw do_maintenance_retrieval aft_tml tot_cli unt_mmp "
    "aft_tmh bod_tmp m09_fan_current m02_outlet_temperature firmware_version "
    "bur_thm tot_clm exh_tmp m05_fan_frequency m10_total_bath_fill_volume "
    "m06_other_system_controllers thermal_fuse_temperature m04_combustion_cycles "
    "hardware_version m11_heat_exchanger_outlet_temperature "
    "m14_internal_temperature m16 m17_outdoor_antifreeze_temperature "
    "m21_exhaust_temperature bur_tmp tot_wrl m12_bypass_servo_position "
    "m08_inlet_temperature m20_pump_cycles module_firmware_version error_code "
    "warning_code internal_temperature tot_wrm unknown_b rem_idn "
    "m07_water_flow_control_position m03_combustion_hours_raw "
    "m15_indoor_antifreeze_temperature operation_hours device_boot thermocouple "
    "tot_wrh recirculation_capable maintenance_list tot_clh temperature_table "
    "m19_pump_hours oem_host_version schedule_a_name zigbee_pairing_count "
    "schedule_c_name schedule_b_name model schedule_d_name "
    "total_bath_fill_volume dt createdAt updatedAt } errorLogs { nextToken } "
    "shadow { heater_serial_number ayla_dsn rinnai_registered "
    "do_maintenance_retrieval model dsn module_log_level set_priority_status "
    "set_priority set_recirculation_enable set_recirculation_enabled "
    "set_recirculation_duration set_domestic_temperature set_operation_enabled "
    "schedule schedule_holiday schedule_enabled do_zigbee timezone "
    "timezone_encoded priority_status recirculation_enabled "
    "recirculation_duration lock_enabled operation_enabled "
    "module_firmware_version recirculation_not_configured "
    "maximum_domestic_temperature minimum_domestic_temperature baton_shadow "
    "createdAt updatedAt } registration { nextToken } } }"
)

ERROR_BY_DATE: Final = (
    "query ErrorByDate($serial_id: ID, $createdAt: ModelStringKeyConditionInput, "
    "$sortDirection: ModelSortDirection, $filter: "
    "ModelDeviceErrorHistoryFilterInput, $limit: Int, $nextToken: String) { "
    "errorByDate(serial_id: $serial_id, createdAt: $createdAt, sortDirection: "
    "$sortDirection, filter: $filter, limit: $limit, nextToken: $nextToken) { "
    "items { id serial_id dealer_id user_id ayla_dsn name lime_scale_error "
    "m01_water_flow_rate_raw m02_outlet_temperature m04_combustion_cycles "
    "m08_inlet_temperature error_code warning_code operation_hours active "
    "createdAt updatedAt } nextToken } }"
)

_SCHEDULE: Final = (
    "{ id serial_id name schedule days times schedule_date active createdAt "
    "updatedAt } }"
)

CREATE_DEVICE_SCHEDULE: Final = (
    "mutation CreateDeviceSchedule($input: CreateDeviceScheduleInput!, "
    "$condition: ModelDeviceScheduleConditionInput) { createDeviceSchedule("
    "input: $input, condition: $condition) " + _SCHEDULE
)

UPDATE_DEVICE_SCHEDULE: Final = (
    "mutation UpdateDeviceSchedule($input: UpdateDeviceScheduleInput!, "
    "$condition: ModelDeviceScheduleConditionInput) { updateDeviceSchedule("
    "input: $input, condition: $condition) " + _SCHEDULE
)

DELETE_DEVICE_SCHEDULE: Final = (
    "mutation DeleteDeviceSchedule($input: DeleteDeviceScheduleInput!, "
    "$condition: ModelDeviceScheduleConditionInput) { deleteDeviceSchedule("
    "input: $input, condition: $condition) " + _SCHEDULE
)


UPDATE_DEVICE: Final = (
    "mutation UpdateDevice($input: UpdateDeviceInput!, $condition: "
    "ModelDeviceConditionInput) { updateDevice(input: $input, condition: "
    "$condition) { id thing_name device_name dealer_uuid city state street zip "
    "country firmware model dsn user_uuid connected_at key lat lng address vacation"
    " createdAt updatedAt user { id name email admin approved confirmed aws_confirm"
    " imported country city state street zip company username firstname lastname "
    "phone_country_code phone primary_contact terms_accepted terms_accepted_at "
    "terms_email_sent_at terms_token roles app_version createdAt updatedAt } "
    "monitoring { serial_id dealer_uuid user_uuid request_state createdAt updatedAt"
    " } activity { clientId serial_id timestamp eventType clientInitiatedDisconnect"
    " sessionIdentifier principalIdentifier disconnectReason ipAddress "
    "versionNumber topics createdAt updatedAt } schedule { nextToken } info { "
    "serial_id ayla_dsn name baton_info exception domestic_combustion "
    "domestic_temperature wifi_ssid wifi_signal_strength wifi_channel_frequency "
    "local_ip public_ip ap_mac_addr recirculation_temperature "
    "recirculation_duration zigbee_inventory zigbee_status lime_scale_error "
    "mc__total_calories type unix_time m01_water_flow_rate_raw "
    "do_maintenance_retrieval aft_tml tot_cli unt_mmp aft_tmh bod_tmp "
    "m09_fan_current m02_outlet_temperature firmware_version bur_thm tot_clm "
    "exh_tmp m05_fan_frequency m10_total_bath_fill_volume "
    "m06_other_system_controllers thermal_fuse_temperature m04_combustion_cycles "
    "hardware_version m11_heat_exchanger_outlet_temperature "
    "m14_internal_temperature m16 m17_outdoor_antifreeze_temperature "
    "m21_exhaust_temperature bur_tmp tot_wrl m12_bypass_servo_position "
    "m08_inlet_temperature m20_pump_cycles module_firmware_version error_code "
    "warning_code internal_temperature tot_wrm unknown_b rem_idn "
    "m07_water_flow_control_position m03_combustion_hours_raw "
    "m15_indoor_antifreeze_temperature operation_hours device_boot thermocouple "
    "tot_wrh recirculation_capable maintenance_list tot_clh temperature_table "
    "m19_pump_hours oem_host_version schedule_a_name zigbee_pairing_count "
    "schedule_c_name schedule_b_name model schedule_d_name total_bath_fill_volume "
    "dt createdAt updatedAt } errorLogs { nextToken } shadow { heater_serial_number"
    " ayla_dsn rinnai_registered do_maintenance_retrieval model dsn "
    "module_log_level set_priority_status set_priority set_recirculation_enable "
    "set_recirculation_enabled set_recirculation_duration set_domestic_temperature "
    "set_operation_enabled schedule schedule_holiday schedule_enabled do_zigbee "
    "timezone timezone_encoded priority_status recirculation_enabled "
    "recirculation_duration lock_enabled operation_enabled module_firmware_version "
    "recirculation_not_configured maximum_domestic_temperature "
    "minimum_domestic_temperature baton_shadow createdAt updatedAt } registration {"
    " nextToken } } }"
)


UPDATE_RINNAI_USER: Final = (
    "mutation UpdateRinnaiUser($input: UpdateRinnaiUserInput!, $condition: "
    "ModelRinnaiUserConditionInput) { updateRinnaiUser(input: $input, condition: "
    "$condition) { id name email admin approved confirmed aws_confirm imported "
    "country city state street zip company username firstname lastname "
    "phone_country_code phone primary_contact terms_accepted terms_accepted_at "
    "terms_email_sent_at terms_token roles app_version createdAt updatedAt devices "
    "{ nextToken } } }"
)


CREATE_RINNAI_USER: Final = (
    "mutation CreateRinnaiUser($input: CreateRinnaiUserInput!, $condition: "
    "ModelRinnaiUserConditionInput) { createRinnaiUser(input: $input, condition: "
    "$condition) { id name email admin approved confirmed aws_confirm imported "
    "country city state street zip company username firstname lastname "
    "phone_country_code phone primary_contact terms_accepted terms_accepted_at "
    "terms_email_sent_at terms_token roles app_version createdAt updatedAt devices "
    "{ nextToken } } }"
)
