if(CONFIG_TPS43)
  target_include_directories(app PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src
    ${CMAKE_CURRENT_SOURCE_DIR}/src/sensor)
  target_sources(app PRIVATE
    src/sensor/bus.c src/sensor/iqs.c src/sensor/profile.c src/sensor/sensor_config.c
    src/sensor/supervisor.c src/sensor/track.c src/transport.c src/control.c src/link_history.c
    src/apple/service.c src/apple/encoder.c src/apple/features.c)
endif()
if(CONFIG_TPS43_LEFT)
  target_sources(app PRIVATE src/control.c src/link_history.c)
endif()
if(CONFIG_TPS43_LEFT OR CONFIG_TPS43)
  target_sources(app PRIVATE src/split.c)
endif()
