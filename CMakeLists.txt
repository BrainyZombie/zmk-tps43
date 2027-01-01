if(CONFIG_TPS43)
  target_include_directories(app PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src
    ${CMAKE_CURRENT_SOURCE_DIR}/src/sensor)
  target_sources(app PRIVATE
    src/sensor/bus.c src/sensor/iqs.c src/sensor/profile.c src/sensor/sensor_config.c
    src/sensor/supervisor.c src/sensor/track.c src/transport.c
    src/apple/usb.c src/apple/service.c src/apple/encoder.c src/apple/features.c)
endif()
if(CONFIG_TPS43_LEFT OR CONFIG_TPS43)
  target_sources_ifdef(CONFIG_TPS43_RECOVERY app PRIVATE src/control.c)
  target_sources(app PRIVATE src/split.c)
  if(NOT CONFIG_TPS43_DAILY AND NOT CONFIG_TPS43_RECOVERY)
    message(FATAL_ERROR "Experimental firmware requires independent USB recovery")
  endif()
endif()
