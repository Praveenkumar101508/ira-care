# Host tests of the bench prototype's firmware core: no board, no modem, no sensor.
#   cmake -S hardware/bench-prototype/tests -B build/bench-tests && cmake --build build/bench-tests && ctest --test-dir build/bench-tests
cmake_minimum_required(VERSION 3.16)
project(ira_bench_tests C)
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CORE ${CMAKE_CURRENT_SOURCE_DIR}/../firmware/core)
add_compile_options(-Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all)
add_link_options(-fsanitize=address,undefined)
add_library(ira_core STATIC
    ${CORE}/ira_fall_model.c ${CORE}/ira_fall_detector.c ${CORE}/ira_alert.c
    ${CORE}/ira_modem_a76xx.c ${CORE}/ira_imu_lsm6dsox.c ${CORE}/ira_device.c)
target_include_directories(ira_core PUBLIC ${CORE})
target_link_libraries(ira_core PUBLIC m)
enable_testing()
foreach(t test_fall_model test_fall_detector test_modem_and_alert test_imu test_device)
    add_executable(${t} ${t}.c)
    target_include_directories(${t} PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})
    target_link_libraries(${t} PRIVATE ira_core)
    add_test(NAME ${t} COMMAND ${t})
endforeach()
